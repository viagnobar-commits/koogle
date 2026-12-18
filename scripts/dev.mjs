/*
 * KOOGLE · SIECO v17
 * Copyright (c) 2026 문선형 (SIECO), to the extent copyright subsists in the original human-authored contributions.
 * Developed with AI assistance (ChatGPT).
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/.
 *
 * SPDX-License-Identifier: MPL-2.0
 */
import http from 'node:http';
import worker from '../worker/standalone.js';
const port=Number(process.env.PORT||3000);
if(!Number.isInteger(port)||port<1||port>65535)throw new Error('Invalid PORT');
http.createServer(async(req,res)=>{
 try{
  const url=new URL(req.url||'/', 'http://127.0.0.1:'+port);
  const response=await worker.fetch(new Request(url,{method:req.method,headers:req.headers,...(!['GET','HEAD'].includes(req.method)?{body:req,duplex:'half'}:{})}));
  res.statusCode=response.status;
  for(const [key,value] of response.headers)res.setHeader(key,value);
  res.end(Buffer.from(await response.arrayBuffer()));
 }catch(err){res.statusCode=500;res.end('Local preview error');console.error(err.message)}
}).listen(port,'127.0.0.1',()=>console.log('KOOGLE: http://127.0.0.1:'+port));
