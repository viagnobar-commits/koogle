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
import assert from 'node:assert/strict';
import vm from 'node:vm';
import worker,{logicEvaluate,splitLogicSentences,logicSignals} from '../worker/index.js';
const docs=[{id:'01',sentences:[{id:'01.001',text:'반도체 AI 미국 수출'}]},{id:'02',sentences:[{id:'02.001',text:'반도체 AI 중국 경제'}]},{id:'03',sentences:[{id:'03.001',text:'에너지 금리'}]}];
const same=(expr,values)=>assert.deepEqual([...logicEvaluate(expr,docs).terms].sort(),values.sort(),expr);
same('01 AND 02',['반도체','ai']);
same('01 EOR 02',['미국','수출','중국','경제']);
same('01 EAND 02',['반도체','ai','에너지','금리']);
same('NOT 01',['중국','경제','에너지','금리']);
same('(01 OR 02) AND NOT 02',['미국','수출']);
same('01.001 AND 02.001',['반도체','ai']);
same('01 OR 02 AND 03',['반도체','ai','미국','수출']);
same('NOT (01 OR 02)',['에너지','금리']);
same('01 NAND 02',['미국','수출','중국','경제','에너지','금리']);
same('01 NOR 02',['에너지','금리']);
for(const expr of ['04','01 AND','01 OR (02','01;alert(1)','01 02','01.999'])assert.throws(()=>logicEvaluate(expr,docs),undefined,expr);
assert.equal(splitLogicSentences('정부는 정책을 발표했다. 연구 지원은 내년 예정이다.').length,2);
assert.equal(logicSignals('정부는 확대하지 않을 계획이다.').negative,true);
assert.equal(logicSignals('정부는 확대하지 않을 계획이다.').planned,true);
const translated=[{id:'01',sentences:[{id:'01.001',text:'Samsung chip investment',translation:'삼성 칩 투자'}]},{id:'02',sentences:[{id:'02.001',text:'Samsung investment expands',translation:'삼성전자 투자 확대'}]}];
assert.ok(logicEvaluate('01 AND 02',translated).terms.includes('samsung'));
assert.ok(logicEvaluate('01 AND 02',translated).terms.includes('투자'));
for(const route of ['/','/news/world','/news/domestic','/search-page','/markets','/files','/support','/find?q=HTML']){
 const res=await worker.fetch(new Request('https://koogle.example'+route),{});
 assert.equal(res.status,200,route);
 const html=await res.text();
 for(const m of html.matchAll(/<script>([\s\S]*?)<\/script>/g))new vm.Script(m[1]);
 if(['/news/world','/news/domestic','/search-page'].includes(route))assert.ok(html.includes('id="logic-workspace"'),route);
 console.log('PASS route + JS parse',route);
}
console.log('PASS logic, precedence, invalid input, original/translated tokens, sentence segmentation, negation/plan detection');
