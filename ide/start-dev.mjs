// SPDX-License-Identifier: MPL-2.0
import {spawn} from 'node:child_process';
const portalEnv={...process.env};
delete portalEnv.OPENAI_API_KEY;delete portalEnv.GEMINI_API_KEY;
const children=[spawn(process.execPath,['local-server.mjs'],{env:portalEnv,stdio:'inherit'}),spawn(process.execPath,['--env-file-if-exists=.env','ide/server.mjs'],{stdio:'inherit'})];
let stopping=false;
function stop(code){if(stopping)return;stopping=true;process.exitCode=code;for(const c of children)c.kill();}
for(const child of children){child.on('error',()=>stop(1));child.on('exit',code=>stop(code||0));}
for(const signal of ['SIGINT','SIGTERM'])process.on(signal,()=>stop(0));
