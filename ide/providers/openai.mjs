// SPDX-License-Identifier: MPL-2.0
import {chat} from './client.mjs';
export const openai = (env,messages,fetcher) => chat({
  url:'https://api.openai.com/v1/chat/completions',key:env.OPENAI_API_KEY,
  model:env.OPENAI_MODEL,messages,limitField:'max_completion_tokens'
},fetcher);
