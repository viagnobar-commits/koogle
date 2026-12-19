#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0
"""Reproducible AMD64 PE32+ launcher using GNU as/ld/objcopy; no external dependencies."""
import pathlib, re, struct, subprocess, tempfile, shutil, sys
here=pathlib.Path(__file__).resolve().parent; root=here.parent
output=pathlib.Path(sys.argv[1]).resolve() if len(sys.argv)>1 else root/'KOOGLE_v22_Windows_x64.exe'
worker=(root/'worker/index.js').read_text('utf-8')
worker=re.sub(r'^export (?=(?:async )?function|const )','',worker,flags=re.M).replace('export default {async fetch','const worker = {async fetch',1)
local=(root/'local-server.mjs').read_text('utf-8')
local=re.sub(r"^import worker from .*?;\n",'',local,flags=re.M)
local=re.sub(r"^import (\w+) from '([^']+)';",r"const \1=require('\2');",local,flags=re.M)
local=re.sub(r"^import \{([^}]+)\} from '([^']+)';",r"const {\1}=require('\2');",local,flags=re.M)
local=local.replace("path.dirname(fileURLToPath(import.meta.url))","process.cwd()")
payload="'use strict';\nif(Number(process.versions.node.split('.')[0])<22){console.error('KOOGLE requires Node.js 22 or newer. https://nodejs.org/');process.exit(1)}\n"+worker+'\n'+local
def run(*a): return subprocess.check_output(a,cwd=tmp)
def wide(label,s): return label+': .short '+','.join(map(str,struct.unpack('<'+'H'*(len(s.encode('utf-16le'))//2+1),s.encode('utf-16le')+b'\0\0')))+'\n'
libs={'KERNEL32.dll':['GetEnvironmentVariableW','SearchPathW','GetTempPathW','GetTempFileNameW','CreateFileW','WriteFile','CloseHandle','lstrcpyW','lstrcatW','CreateProcessW','WaitForSingleObject','DeleteFileW','ExitProcess'],'USER32.dll':['MessageBoxW']}
with tempfile.TemporaryDirectory() as td:
 tmp=pathlib.Path(td)
 (tmp/'payload.cjs').write_text(payload,'utf-8')
 run('node','--check','payload.cjs')
 shutil.copy(here/'launcher.S',tmp/'launcher.S')
 (tmp/'strings.inc').write_text(''.join(wide(k,v) for k,v in dict(path_name='PATH',node_name='node.exe',prefix='KGL',cmd_prefix='"node" "',quote='"',title='KOOGLE SIECO v22',error_node='Node.js 22 or newer is required. Install it from https://nodejs.org/ and reopen KOOGLE.',error_create='KOOGLE could not start its local server. Check Node.js and your temporary folder.').items()))
 parts=['.section .idata,"aw"','.balign 8','.global import_directory','import_directory:']
 for i,(dll,funcs) in enumerate(libs.items()):
  parts += [f'.long ilt{i}-0x140000000, 0, 0, dll{i}-0x140000000, iat{i}-0x140000000']
 parts+=['.zero 20','.global import_directory_end','import_directory_end:','.balign 8']
 for i,(dll,funcs) in enumerate(libs.items()):
  parts += [f'ilt{i}:']+[f'.quad hint_{f}-0x140000000' for f in funcs]+['.quad 0']
 parts+=['.global iat_begin','iat_begin:']
 for i,(dll,funcs) in enumerate(libs.items()):
  parts += [f'iat{i}:']
  for f in funcs:parts += [f'iat_{f}: .quad hint_{f}-0x140000000']
  parts+=['.quad 0']
 parts+=['.global iat_end','iat_end:']
 for i,(dll,funcs) in enumerate(libs.items()):
  parts += [f'dll{i}: .asciz "{dll}"']
  for f in funcs: parts+=['.balign 2',f'hint_{f}: .short 0; .asciz "{f}"']
 (tmp/'imports.inc').write_text('\n'.join(parts)+'\n')
 (tmp/'link.ld').write_text('ENTRY(entry)\nSECTIONS { . = 0x140001000; .text : { *(.text) } . = ALIGN(0x1000); .rdata : { *(.rdata) } . = ALIGN(0x1000); .data : { *(.data) } . = ALIGN(0x1000); .idata : { *(.idata) } /DISCARD/ : { *(.note*) *(.comment*) *(.eh_frame*) } }')
 run('as','--64','launcher.S','-o','launcher.o')
 run('ld','-T','link.ld','launcher.o','-o','launcher.elf')
 syms={name:int(addr,16) for addr,typ,name in (ln.split() for ln in run('nm','launcher.elf').decode().splitlines() if len(ln.split())==3)}
 imagebase=0x140000000
 align=lambda n,v:(n+v-1)//v*v
 sections=[]
 for name,size,addr in re.findall(r'^\s*\d+\s+(\.\w+)\s+([0-9a-f]+)\s+([0-9a-f]+)',run('objdump','-h','launcher.elf').decode(),re.M):
  if name not in ['.text','.rdata','.data','.idata']:continue
  run('objcopy','-O','binary','-j',name,'launcher.elf',name[1:]+'.bin')
  data=(tmp/(name[1:]+'.bin')).read_bytes()
  assert len(data)==int(size,16)
  sections.append((name,int(addr,16)-imagebase,data,0x60000020 if name=='.text' else 0x40000040 if name=='.rdata' else 0xc0000040))
 # PE32+ header and section headers. All executable references are RIP-relative.
 pack=lambda fmt,*v:struct.pack('<'+fmt,*v)
 hdrsize=align(0x80+4+20+240+40*len(sections),512)
 rawptr=hdrsize; sheaders=b''; payloads=b''
 for name,rva,data,flags in sections:
  rawsz=align(len(data),512)
  sheaders+=pack('8sIIIIIIHHI',name.encode(),len(data),rva,rawsz,rawptr,0,0,0,0,flags)
  payloads+=data.ljust(rawsz,b'\0');rawptr+=rawsz
 szimage=align(max(rva+len(data) for _,rva,data,_ in sections),4096)
 codsz=sum(align(len(data),512) for name,_,data,_ in sections if name=='.text')
 datasz=sum(align(len(data),512) for name,_,data,_ in sections if name!='.text')
 dos=bytearray(0x80);dos[:2]=b'MZ';struct.pack_into('<I',dos,0x3c,0x80)
 coff=pack('HHIIIHH',0x8664,len(sections),0,0,0,240,0x0023)
 opt=pack('HBBIIIIIQIIHHHHHHIIIIHHQQQQII',0x20b,0,1,codsz,datasz,0,syms['entry']-imagebase,sections[0][1],imagebase,4096,512,6,0,0,0,6,0,0,szimage,hdrsize,0,2,0x8100,0x100000,0x1000,0x100000,0x1000,0,16)
 dirs=[(0,0)]*16
 dirs[1]=(syms['import_directory']-imagebase,syms['import_directory_end']-syms['import_directory'])
 dirs[12]=(syms['iat_begin']-imagebase,syms['iat_end']-syms['iat_begin'])
 opt+=b''.join(pack('II',*d) for d in dirs)
 assert len(opt)==240
 header=(bytes(dos)+b'PE\0\0'+coff+opt+sheaders).ljust(hdrsize,b'\0')
 output.write_bytes(header+payloads)
 print(f'{output.name}: {output.stat().st_size} bytes')
 # Preserve a test copy of the exact executable payload when requested.
 if '--payload' in sys.argv: (root/'native'/'payload.cjs').write_text(payload,'utf-8')
