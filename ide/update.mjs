// SPDX-License-Identifier: MPL-2.0
import {createHash} from 'node:crypto';
const repo='viagnobar-commits/koogle';
const page='https://github.com/'+repo+'/releases';
const assetName='KOOGLE-source.zip';
const maxBytes=50*1024*1024;
export function compareVersions(a,b) {
 const parse=v=>/^v?(\d+)\.(\d+)\.(\d+)$/.exec(v)?.slice(1).map(Number);
 const x=parse(a),y=parse(b); if(!x||!y||[...x,...y].some(n=>!Number.isSafeInteger(n))) throw Error('Unsupported version');
 for(let i=0;i<3;i++) if(x[i]!==y[i]) return x[i]>y[i]?1:-1; return 0;
}
export async function checkUpdate(current, fetcher=fetch) {
 const response=await fetcher('https://api.github.com/repos/'+repo+'/releases/latest',{headers:{Accept:'application/vnd.github+json','User-Agent':'KOOGLE-IDE'},redirect:'error',signal:AbortSignal.timeout(15_000)});
 if(response.status===404) return {available:false,state:'no-release',current,page};
 if(!response.ok) throw Error('GitHub release query failed');
 const r=await response.json();
 if(r.draft||r.prerelease) throw Error('Stable releases only');
 let available=compareVersions(r.tag_name,current)>0;
 const a=r.assets?.find(x=>x.name===assetName);
 const url='https://github.com/'+repo+'/releases/download/'+r.tag_name+'/'+assetName;
 const verifiedAsset=available&&a?.browser_download_url===url&&/^sha256:[a-f0-9]{64}$/i.test(a.digest)&&Number.isSafeInteger(a.size)&&a.size>0&&a.size<=maxBytes;
 return {available,state:available?'new-version':'current',current,latest:r.tag_name,page,
   asset:verifiedAsset?{url,digest:a.digest.toLowerCase(),size:a.size}:null};
}
export async function downloadUpdate(current,fetcher=fetch) {
 const info=await checkUpdate(current,fetcher);
 if(!info.asset) throw Error('No compatible checksum-verified update');
 const signal=AbortSignal.timeout(90_000);
 let url=info.asset.url; let res;
 for(let i=0;i<4;i++){
  res=await fetcher(url,{redirect:'manual',signal});
  if(![301,302,303,307,308].includes(res.status)) break;
  const next=new URL(res.headers.get('location'),url);
  if(next.protocol!=='https:'||next.username||next.password||next.port||!['github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'].includes(next.hostname)) throw Error('Unexpected download host');
  url=next.href;
 }
 if(!res?.ok||!res.body) throw Error('Download failed');
 const chunks=[]; let n=0;
 for await(const c of res.body){ n+=c.length;if(n>info.asset.size||n>maxBytes)throw Error('Download size mismatch');chunks.push(c); }
 const bytes=Buffer.concat(chunks);
 if(n!==info.asset.size||'sha256:'+createHash('sha256').update(bytes).digest('hex')!==info.asset.digest) throw Error('Checksum mismatch');
 return {bytes,version:info.latest};
}
