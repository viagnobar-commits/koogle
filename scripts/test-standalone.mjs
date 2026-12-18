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
import worker from '../worker/standalone.js';
const root='https://koogle.example';
const response=await worker.fetch(new Request(root+'/api/transfers',{headers:{'oai-authenticated-user-id':'fake-id'}}));
assert.equal(response.status,503,'untrusted identity cannot access file storage');
const login=await worker.fetch(new Request(root+'/login',{headers:{'oai-authenticated-user-id':'fake-id'}}));
assert.match(await login.text(),/독립 배포판/);
const home=await worker.fetch(new Request(root+'/'));
assert.equal(home.status,200);
assert.match(await home.text(),/© 2026 문선형 \(SIECO\)/);
const news=await worker.fetch(new Request(root+'/news/world'));
assert.equal(news.status,200);
assert.match(await news.text(),/id="logic-workspace"/);
console.log('PASS: standalone routes, copyright notice, disabled private storage and spoofed identity');
