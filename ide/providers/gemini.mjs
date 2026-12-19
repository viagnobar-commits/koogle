// SPDX-License-Identifier: MPL-2.0
import {chat} from './client.mjs';
export const gemini = (env,messages,fetcher) => chat({
  url:'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions',
  key:env.GEMINI_API_KEY,model:env.GEMINI_MODEL,messages,limitField:'max_tokens'
},fetcher);
