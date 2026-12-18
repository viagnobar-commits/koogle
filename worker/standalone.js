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
import portal from './index.js';

// Public distribution: Sites-specific account headers cannot be trusted outside Sites.
// Disable private storage and login until real authentication is configured.
export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (url.pathname.startsWith('/api/transfers')) {
      return Response.json({error:'독립 배포판의 파일 저장소는 비활성화되어 있습니다. 인증 및 사용자별 저장소 연결이 필요합니다.'},
        {status:503,headers:{'Cache-Control':'no-store'}});
    }
    if (url.pathname === '/login') {
      return new Response('<!doctype html><html lang="ko"><meta charset="utf-8"><title>KOOGLE 계정</title><h1>독립 배포판</h1><p>ChatGPT Sites 전용 로그인은 이 배포판에서 사용하지 않습니다. 계정 기능을 사용하려면 인증 시스템을 별도로 구성해야 합니다.</p><a href="/">쿠글 홈</a></html>',{headers:{'Content-Type':'text/html;charset=UTF-8','Cache-Control':'no-store'}});
    }
    const headers=new Headers(request.headers);
    headers.delete('oai-authenticated-user-id');
    return portal.fetch(new Request(request,{headers}), {});
  }
};
