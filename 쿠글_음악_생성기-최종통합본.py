#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
쿠글 음악 생성기 (Koogle Music Generator v2.0.0 — 통합 올인원 플레이어 & 작곡 스튜디오)
==========================================================================
독립형(Standalone) · 고음질 44.1kHz 스테레오 DSP · 오프라인 멀티트랙 생성기

주요 기능:
  1. AI 음악 생성용 Style Prompt & 장르별 송폼·코드 진행·가사 메타태그 자동 생성
  2. 트랙 분리 재생 및 오프라인 저장:
     - tempo  : 템포·메트로놈·코드 반주 트랙
     - lyrics : 오프라인 한글 음절 포먼트 보컬 가이드 트랙
     - full   : 반주 + 리드 악기 + 보컬이 믹싱된 실제 음악 합본 트랙
  3. 스튜디오급 44.1kHz 16-bit 스테레오 마스터링:
     - 악기별 스테레오 패닝, 뮤제트 듀얼 리드 디튠, 4-탭 스테레오 룸 리버브
     - 아날로그 웜스 소프트 새추레이션 & 피크 마스터링 리미터(-1.0 dBFS)
     - 고음질 MP3(320kbps) 및 1280x720 파형 뮤직비디오 MP4(AAC 256kbps) 출력
"""

from __future__ import annotations

import argparse
import copy
import json
import random
import re
import sys
import unittest
from dataclasses import dataclass, field
from datetime import datetime
import io
import math
import platform
import shutil
import struct
import subprocess
import mimetypes
import threading
import urllib.parse
import wave
import webbrowser
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import numpy as np  # type: ignore
    HAS_NUMPY = True
except ImportError:
    np = None  # type: ignore
    HAS_NUMPY = False


APP_VERSION = "1.6.0"
SCHEMA_VERSION = "1.0.0"
DEFAULT_CONFIG_FILENAME = "genres_config.json"


# ---------------------------------------------------------------------------
# 0. 한국어 조사(받침) 및 음운 판별 유틸리티
# ---------------------------------------------------------------------------

def has_batchim(word: str) -> bool:
    """단어의 마지막 한글 음절에 받침(종성)이 있는지 판별합니다."""
    if not word:
        return False
    ch = word.strip()[-1]
    code = ord(ch)
    if 0xAC00 <= code <= 0xD7A3:
        return (code - 0xAC00) % 28 != 0
    return False


def josa(word: str, pair: str) -> str:
    """단어 받침 유무에 따라 자연스러운 한국어 조사를 붙입니다. (예: '이/가', '을/를', '은/는', '과/와')"""
    first, second = pair.split("/")
    return f"{word}{first if has_batchim(word) else second}"


# ---------------------------------------------------------------------------
# 1. 기본 장르 설정 (JSON으로 내보내기 및 외부 업데이트 가능)
# ---------------------------------------------------------------------------

DEFAULT_CONFIG: Dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "updated_at": "2026-12-18",
    "genres": {
        "traditional_trot": {
            "name_ko": "정통 트롯",
            "aliases": ["트롯", "트로트", "정통트로트", "traditional trot", "trot"],
            "style_tags": [
                "Korean traditional trot",
                "retro 1970s-1980s adult contemporary",
                "accordion and brass section",
                "electric guitar with classic trot rhythm",
                "expressive vocal with ggeokgi twists and vibrato",
                "warm analog production",
            ],
            "default_bpm": 96,
            "bpm_range": [82, 108],
            "time_signature": "2/4 또는 4/4 (뽕짝 리듬)",
            "chord_progression": "Am - Dm - E7 - Am (애절한 마이너 선율 중심)",
            "chord_progression_options": [
                {
                    "key": "trot_minor_classic",
                    "label": "정통 애절 마이너 진행",
                    "progression": "i - iv - V7 - i (Am - Dm - E7 - Am)",
                    "usage": "꺾기와 요성이 돋보이는 가장 클래식한 정통 트롯 진행",
                },
                {
                    "key": "trot_minor_narrative",
                    "label": "8마디 인생 서사 진행",
                    "progression": "i - iv - VII - III - VI - iv - V7 - i (Am - Dm - G - C - F - Dm - E7 - Am)",
                    "usage": "고향·어머니·세월 같은 긴 서사를 구슬프게 풀어낼 때 추천",
                },
                {
                    "key": "trot_major_warm",
                    "label": "정겨운 장조(메이저) 옛가요 진행",
                    "progression": "I - vi - ii - V7 (C - Am - Dm - G7)",
                    "usage": "따뜻하고 푸근한 고향·추억 테마의 정통 트롯에 추천",
                },
                {
                    "key": "trot_pentatonic_turn",
                    "label": "애환 강조 후렴 전환 진행",
                    "progression": "i - VI - iv - V7 (Am - F - Dm - E7)",
                    "usage": "후렴 직전 감정을 묵직하게 끌어올리는 포인트에 추천",
                },
            ],
            "vocal_direction": "비음과 흉성을 섞은 단단한 발성, 어절 끝의 '꺾기'와 깊은 요성(바이브레이션) 강조",
            "structure": [
                {"tag": "Intro | Accordion & Brass Lead", "role": "intro"},
                {"tag": "Verse 1", "role": "verse1"},
                {"tag": "Chorus | Expressive Ggeokgi Vocals", "role": "chorus"},
                {"tag": "Interlude | Brass & Electric Guitar Solo", "role": "interlude"},
                {"tag": "Verse 2", "role": "verse2"},
                {"tag": "Chorus | Emotional Climax", "role": "chorus"},
                {"tag": "Outro | Brass Fade Out", "role": "outro"},
            ],
            "interjections": ["아이고야", "어허야", "세월아"],
            "lyric_tone": "trot_classic",
        },
        "dance_trot": {
            "name_ko": "세미 / 댄스 트롯",
            "aliases": ["세미트롯", "댄스트롯", "신나는트롯", "dance trot", "semi trot"],
            "style_tags": [
                "Korean modern dance trot",
                "upbeat and festive",
                "punchy synth brass and groovy bassline",
                "four-on-the-floor dance beat",
                "energetic bright vocals with subtle trot inflection",
                "polished modern mix",
            ],
            "default_bpm": 126,
            "bpm_range": [118, 136],
            "time_signature": "4/4 (경쾌한 댄스 비트)",
            "chord_progression": "C - G - Am - F (밝고 신나는 메이저 진행)",
            "chord_progression_options": [
                {
                    "key": "dance_trot_bright",
                    "label": "신나는 메이저 세미트롯 진행",
                    "progression": "I - V - vi - IV (C - G - Am - F)",
                    "usage": "누구나 따라 부르기 쉬운 밝고 경쾌한 축제형 댄스 트롯",
                },
                {
                    "key": "dance_trot_disco",
                    "label": "4비트 디스코·일렉트로 트롯 루프",
                    "progression": "vi - IV - I - V (Am - F - C - G)",
                    "usage": "신스 브라스와 4-on-the-floor 비트가 어우러지는 에너지 넘치는 진행",
                },
                {
                    "key": "dance_trot_minor_groove",
                    "label": "라틴·그루브 마이너 댄스 트롯",
                    "progression": "i - VII - VI - V7 (Am - G - F - E7)",
                    "usage": "카리스마 있고 리드미컬한 탱고/라틴풍 세미 트롯에 추천",
                },
                {
                    "key": "dance_trot_retro_twist",
                    "label": "복고풍 트위스트·뽕짝 리듬 진행",
                    "progression": "I - IV - V - I (C - F - G - C)",
                    "usage": "흥겨운 추임새와 어깨춤이 절로 나는 레트로 댄스 트롯에 추천",
                },
            ],
            "vocal_direction": "시원하고 탄력 있는 발성, 후렴구 추임새와 리듬감 있는 꺾기 포인트",
            "structure": [
                {"tag": "Intro | Energetic Synth Brass", "role": "intro"},
                {"tag": "Verse 1", "role": "verse1"},
                {"tag": "Pre-Chorus | Rising Clap & Snare", "role": "pre_chorus"},
                {"tag": "Chorus | Stacked Harmonies & Festive Beat", "role": "chorus"},
                {"tag": "Instrumental Break | Brass Riff", "role": "interlude"},
                {"tag": "Verse 2", "role": "verse2"},
                {"tag": "Chorus | High Energy", "role": "chorus"},
                {"tag": "Outro | Chant & Brass Hit", "role": "outro"},
            ],
            "interjections": ["얼씨구 좋다", "짜짜라짜", "앗싸"],
            "lyric_tone": "trot_upbeat",
        },
        "ballad_trot": {
            "name_ko": "발라드 트롯",
            "aliases": ["트롯발라드", "애절한트롯", "ballad trot"],
            "style_tags": [
                "Korean ballad trot",
                "deeply emotional and nostalgic",
                "grand piano, orchestral strings, acoustic guitar",
                "soulful vocals with gentle trot vibrato",
                "cinematic warm mix",
            ],
            "default_bpm": 78,
            "bpm_range": [68, 88],
            "time_signature": "4/4 (서정적 슬로우 템포)",
            "chord_progression": "F - G - Em - Am (한국형 애절한 감성 진행)",
            "chord_progression_options": [
                {
                    "key": "trot_ballad_classic",
                    "label": "한국형 애절한 정석 진행",
                    "progression": "IV - V - iii - vi (F - G - Em - Am)",
                    "usage": "전반부부터 후렴까지 한과 그리움을 안정적으로 끌고 갈 때 추천",
                },
                {
                    "key": "minor_sorrow",
                    "label": "단조 중심 깊은 서사 진행",
                    "progression": "i - iv - VII - III - VI - iv - V7 - i (Am - Dm - G - C - F - Dm - E7 - Am)",
                    "usage": "이별·회한처럼 어둡고 깊은 정통 트롯 색채를 강조할 때 추천",
                },
                {
                    "key": "warm_nostalgia",
                    "label": "서정적 하행 베이스 진행",
                    "progression": "I - V/VII - vi - iii - IV - I - ii7 - V7 (C - G/B - Am - Em - F - C - Dm7 - G7)",
                    "usage": "담담하게 읊조리다 후렴에서 감정을 터뜨리는 발라드 트롯에 추천",
                },
            ],
            "vocal_direction": "호소력 짙은 호흡과 절제된 꺾기, 브릿지 이후 폭발적인 성량",
            "structure": [
                {"tag": "Intro | Piano & Acoustic Guitar", "role": "intro"},
                {"tag": "Verse 1 | Intimate Vocal", "role": "verse1"},
                {"tag": "Pre-Chorus | Building Strings", "role": "pre_chorus"},
                {"tag": "Chorus | Heartfelt Delivery", "role": "chorus"},
                {"tag": "Verse 2", "role": "verse2"},
                {"tag": "Chorus", "role": "chorus"},
                {"tag": "Bridge | Key Change & Emotional Lift", "role": "bridge"},
                {"tag": "Final Chorus | Orchestral Climax", "role": "chorus"},
                {"tag": "Outro | Soft Piano", "role": "outro"},
            ],
            "interjections": ["아...", "그대여"],
            "lyric_tone": "lyrical_poetic",
        },
        "k_ballad": {
            "name_ko": "한국 대중 발라드 (K-Ballad)",
            "aliases": ["발라드", "대중가요발라드", "k-ballad", "ballad", "가요"],
            "style_tags": [
                "Korean pop ballad",
                "sentimental and dramatic",
                "grand piano, lush orchestral strings, soft acoustic drums",
                "clear emotional vocals with dynamic range",
                "clean studio production",
            ],
            "default_bpm": 74,
            "bpm_range": [64, 84],
            "time_signature": "4/4",
            "chord_progression": "IV - V - iii - vi (F - G - Em - Am 한국 발라드 정석 진행)",
            "chord_progression_options": [
                {
                    "key": "classic_korean",
                    "label": "한국 발라드 정석 (애절함 + 희망)",
                    "progression": "IV - V - iii - vi (F - G - Em - Am)",
                    "usage": "1절·후렴 전반에 걸쳐 애절함과 희망이 공존하는 가장 대중적인 K-발라드 진행",
                },
                {
                    "key": "descending_bass",
                    "label": "하행 베이스 피아노 발라드",
                    "progression": "I - V/VII - vi - V - IV (C - G/B - Am - G - F)",
                    "usage": "솔로 피아노 반주 위에서 담담하게 서사를 쌓아 올리는 1절(Verse 1)에 추천",
                },
                {
                    "key": "canon_ballad",
                    "label": "캐논형 서정 빌드업 진행",
                    "progression": "I - V - vi - iii - IV - I - ii - V (C - G - Am - Em - F - C - Dm - G)",
                    "usage": "기승전결이 뚜렷하고 멜로디 라인이 자연스럽게 흐르는 정통 발라드",
                },
                {
                    "key": "bridge_climax",
                    "label": "브릿지 전조 & 클라이맥스 진행",
                    "progression": "iv - V - I → (반음/온음 전조) IV - V - iii - vi",
                    "usage": "Bridge에서 긴장감을 고조시킨 뒤 Final Chorus로 폭발시키는 편곡에 추천",
                },
                {
                    "key": "jazz_rnb_ballad",
                    "label": "세련된 7화음 R&B/어쿠스틱 발라드",
                    "progression": "ii7 - V7 - Imaj7 - vi7 (Dm7 - G7 - Cmaj7 - Am7)",
                    "usage": "부드럽고 따뜻한 위로·고백 테마의 감성 발라드에 추천",
                },
            ],
            "vocal_direction": "1절은 담담한 읊조림, 후렴은 진성과 가성의 자연스러운 전환, 마지막 코러스 전조 클라이맥스",
            "structure": [
                {"tag": "Intro | Solo Piano", "role": "intro"},
                {"tag": "Verse 1 | Soft & Breathy", "role": "verse1"},
                {"tag": "Pre-Chorus | Rising Tension", "role": "pre_chorus"},
                {"tag": "Chorus | Powerful & Emotional", "role": "chorus"},
                {"tag": "Verse 2 | Full Band Entry", "role": "verse2"},
                {"tag": "Chorus", "role": "chorus"},
                {"tag": "Bridge | Key Change", "role": "bridge"},
                {"tag": "Final Chorus | Stacked Harmonies", "role": "chorus"},
                {"tag": "Outro | Piano Fade Out", "role": "outro"},
            ],
            "interjections": [],
            "lyric_tone": "lyrical_poetic",
        },
        "kpop_dance": {
            "name_ko": "K-Pop 댄스 / 팝",
            "aliases": ["케이팝", "kpop", "k-pop", "댄스", "아이돌", "팝"],
            "style_tags": [
                "modern K-pop dance",
                "bright, catchy, and high energy",
                "punchy synth bass, 808 drums, shimmering synth leads",
                "polished idol vocals with stacked harmonies",
                "crisp modern pop mix",
            ],
            "default_bpm": 122,
            "bpm_range": [112, 134],
            "time_signature": "4/4",
            "chord_progression": "vi - IV - I - V (Am - F - C - G 글로벌 팝 루프)",
            "chord_progression_options": [
                {
                    "key": "kpop_global_loop",
                    "label": "글로벌 K-Pop 댄스 루프",
                    "progression": "vi - IV - I - V (Am - F - C - G)",
                    "usage": "중독성 있는 후렴 훅과 풍성한 화음이 돋보이는 메인스트림 K-Pop 진행",
                },
                {
                    "key": "kpop_retro_synth",
                    "label": "청량 신스팝 / 시티팝 진행",
                    "progression": "IV - V - iii - vi (F - G - Em - Am)",
                    "usage": "아련하면서도 에너제틱한 레트로 신스 댄스·시티팝에 추천",
                },
                {
                    "key": "kpop_girlcrush_minor",
                    "label": "강렬한 마이너 퍼포먼스 진행",
                    "progression": "i - VI - iv - V7 (Am - F - Dm - E7)",
                    "usage": "808 베이스와 묵직한 드롭이 중심이 되는 카리스마 콘셉트 곡에 추천",
                },
                {
                    "key": "kpop_bright_teen",
                    "label": "밝은 하이틴·청량 팝 진행",
                    "progression": "I - V - vi - iii - IV - I - IV - V (C - G - Am - Em - F - C - F - G)",
                    "usage": "희망차고 경쾌한 서사를 담은 청량 아이돌 팝에 추천",
                },
            ],
            "vocal_direction": "리드미컬한 프레이징, 프리코러스 빌드업 후 코러스에서 풍성한 화음과 중독성 있는 훅 강조",
            "structure": [
                {"tag": "Intro | Synth Hook", "role": "intro"},
                {"tag": "Verse 1 | Rhythmic Delivery", "role": "verse1"},
                {"tag": "Pre-Chorus | Rising Synth & Build", "role": "pre_chorus"},
                {"tag": "Chorus | Anthemic & Stacked Harmonies", "role": "chorus"},
                {"tag": "Post-Chorus | Catchy Hook", "role": "post_chorus"},
                {"tag": "Verse 2 | Groovy Beat", "role": "verse2"},
                {"tag": "Chorus", "role": "chorus"},
                {"tag": "Bridge | Half-Time Breakdown", "role": "bridge"},
                {"tag": "Final Chorus | Key Change & Ad-libs", "role": "chorus"},
                {"tag": "Outro | Synth Fade", "role": "outro"},
            ],
            "interjections": ["Yeah", "Oh-oh"],
            "lyric_tone": "modern_pop",
        },
        "indie_folk": {
            "name_ko": "인디 포크 / 어쿠스틱",
            "aliases": ["인디", "포크", "어쿠스틱", "indie", "folk", "acoustic"],
            "style_tags": [
                "Korean indie folk acoustic",
                "warm, nostalgic, and intimate",
                "fingerpicked acoustic guitar, warm upright bass, light brush drums",
                "soft conversational vocals",
                "organic lo-fi studio warmth",
            ],
            "default_bpm": 98,
            "bpm_range": [84, 112],
            "time_signature": "4/4 또는 3/4",
            "chord_progression": "I - V - vi - IV (C - G - Am - F 담백한 어쿠스틱 진행)",
            "chord_progression_options": [
                {
                    "key": "indie_warm_acoustic",
                    "label": "담백한 어쿠스틱 기본 진행",
                    "progression": "I - V - vi - IV (C - G - Am - F)",
                    "usage": "핑거피킹 기타와 대화하듯 부르는 보컬에 가장 잘 어울리는 기본 진행",
                },
                {
                    "key": "indie_maj7_lofi",
                    "label": "포근한 메이저7 로파이(Lo-fi) 진행",
                    "progression": "Imaj7 - vi7 - ii7 - V7 (Cmaj7 - Am7 - Dm7 - G7)",
                    "usage": "새벽·카페·산책 같은 나른하고 따뜻한 일상 스토리텔링에 추천",
                },
                {
                    "key": "indie_folk_waltz",
                    "label": "아련한 서브도미넌트 마이너 진행",
                    "progression": "I - iii - IV - iv (C - Em - F - Fm)",
                    "usage": "담담한 가사 끝에 먹먹한 여운을 남기는 3/4박자·포크 발라드에 추천",
                },
                {
                    "key": "indie_capo_open",
                    "label": "개방현 어쿠스틱 여행 감성 진행",
                    "progression": "I - IV - vi - V (G - C - Em - D)",
                    "usage": "시원한 기타 스트로크와 함께하는 여행·청춘·자유 테마에 추천",
                },
            ],
            "vocal_direction": "꾸미지 않은 담백하고 친밀한 보컬, 대화하듯 자연스러운 호흡",
            "structure": [
                {"tag": "Intro | Fingerpicked Acoustic Guitar", "role": "intro"},
                {"tag": "Verse 1", "role": "verse1"},
                {"tag": "Chorus | Warm Harmonies", "role": "chorus"},
                {"tag": "Verse 2", "role": "verse2"},
                {"tag": "Chorus", "role": "chorus"},
                {"tag": "Bridge | Stripped-Down Acoustic", "role": "bridge"},
                {"tag": "Outro | Gentle Guitar Fade", "role": "outro"},
            ],
            "interjections": [],
            "lyric_tone": "lyrical_poetic",
        },
        "french_chanson": {
            "name_ko": "샹송 (Chanson Française)",
            "aliases": ["샹송", "샹송풍", "프렌치샹송", "chanson", "french chanson", "chanson francaise", "왈츠"],
            "style_tags": [
                "French chanson",
                "chanson française",
                "accordion waltz and Parisian café balladry",
                "upright bass, brushed drums, acoustic piano",
                "intimate theatrical vocals with expressive vibrato",
                "warm vintage analog production",
            ],
            "default_bpm": 88,
            "bpm_range": [68, 114],
            "time_signature": "3/4 (왈츠 · 뮤제트 리듬) 또는 4/4 (스윙 발라드)",
            "chord_progression": "ii7 - V7 - Imaj7 - IVmaj7 - viiø7 - III7 - vi (Dm7 - G7 - Cmaj7 - Fmaj7 - Bm7b5 - E7 - Am)",
            "chord_progression_options": [
                {
                    "key": "chanson_autumn_leaves",
                    "label": "고엽(Autumn Leaves) 순환 샹송 진행",
                    "progression": "ii7 - V7 - Imaj7 - IVmaj7 - viiø7 - III7 - vi (Dm7 - G7 - Cmaj7 - Fmaj7 - Bm7b5 - E7 - Am)",
                    "usage": "가을비, 젖은 거리, 옛 추억을 서정적으로 읊조리는 클래식 샹송 발라드에 추천",
                },
                {
                    "key": "chanson_musette_waltz",
                    "label": "파리 뮤제트 3/4 왈츠 진행",
                    "progression": "i - iv - V7 - i (Am - Dm - E7 - Am)",
                    "usage": "아코디언 벨로우즈의 3박자 흔들림이 돋보이는 낭만·애수 왈츠 샹송에 추천",
                },
                {
                    "key": "chanson_paris_cafe",
                    "label": "카페 테라스 낭만 스탠다드 진행",
                    "progression": "I - vi - ii7 - V7 (C - Am - Dm7 - G7)",
                    "usage": "따뜻하고 시적인 일상·사랑 이야기를 대화하듯 풀어내는 카페 샹송에 추천",
                },
                {
                    "key": "chanson_dramatic_cabaret",
                    "label": "레알리스트 극적 카바레 진행",
                    "progression": "i - VI - III - V7 (Am - F - C - E7)",
                    "usage": "내레이션과 깊은 비브라토로 감정을 극적으로 터뜨리는 무대형 샹송에 추천",
                },
                {
                    "key": "chanson_line_cliche",
                    "label": "크로매틱 하행 베이스(Line Cliché) 진행",
                    "progression": "i - i/VII - i7/bVII - i6/VI - iv7 - V7 (Am - Am/G# - Am/G - Am/F# - Dm7 - E7)",
                    "usage": "베이스가 반음씩 내려가며 비 오는 거리의 깊은 애수와 여운을 자아내는 샹송에 추천",
                },
                {
                    "key": "chanson_la_vie_en_rose",
                    "label": "로맨틱 스탠다드(장밋빛 인생풍) 진행",
                    "progression": "I - Imaj7 - I6 - ii7 - V7 - I (C - Cmaj7 - C6 - Dm7 - G7 - C)",
                    "usage": "따뜻하고 달콤한 사랑의 고백이나 파리의 낭만적인 오후를 노래하는 서정 샹송에 추천",
                },
                {
                    "key": "chanson_gypsy_manouche",
                    "label": "파리 집시 재즈(Manouche) 스윙 진행",
                    "progression": "i - VI7 - iiø7 - V7 (Am - F7 - Bm7b5 - E7)",
                    "usage": "경쾌한 스윙 리듬과 아코디언·어쿠스틱 기타 솔로가 돋보이는 몽마르트르풍 샹송에 추천",
                },
            ],
            "vocal_direction": "가까운 마이크 거리(Close-mic)의 속삭이듯 시적인 1절, 후렴의 극적인 비브라토와 연극적인 호흡",
            "structure": [
                {"tag": "Intro | Accordion & Acoustic Piano Waltz", "role": "intro"},
                {"tag": "Verse 1 | Intimate Café Storytelling", "role": "verse1"},
                {"tag": "Chorus | Expressive Theatrical Vocals", "role": "chorus"},
                {"tag": "Interlude | Accordion Musette Solo", "role": "interlude"},
                {"tag": "Verse 2 | Warm Upright Bass & Brushed Drums", "role": "verse2"},
                {"tag": "Chorus | Dramatic Vibrato", "role": "chorus"},
                {"tag": "Bridge | Spoken Word & Emotional Swell", "role": "bridge"},
                {"tag": "Outro | Accordion & Piano Fade Out", "role": "outro"},
            ],
            "interjections": ["아...", "그대여", "라라라"],
            "lyric_tone": "chanson_poetic",
        },
        "classical_crossover": {
            "name_ko": "클래식 크로스오버 · 네오 클래식 (Classical Crossover)",
            "aliases": [
                "클래식",
                "클래식크로스오버",
                "네오클래식",
                "성악",
                "오페라",
                "피아노협주",
                "현악",
                "classical",
                "classical crossover",
                "neoclassical",
                "chamber pop",
            ],
            "style_tags": [
                "Classical crossover",
                "neoclassical chamber pop and symphonic ballad",
                "grand piano arpeggios, expressive solo cello, lush string quartet, warm concert hall reverb",
                "lyrical phrasing with operatic dynamics and rich harmonic counterpoint",
                "cinematic acoustic studio production",
            ],
            "default_bpm": 72,
            "bpm_range": [54, 120],
            "time_signature": "4/4 (아르페지오 · 소나타) 또는 3/4 (미뉴에트 · 왈츠)",
            "chord_progression": "I - V - vi - iii - IV - I - IV - V (C - G - Am - Em - F - C - F - G)",
            "chord_progression_options": [
                {
                    "key": "pachelbel_canon",
                    "label": "파헬벨 캐논(Pachelbel's Canon) 바로크 순환 진행",
                    "progression": "I - V - vi - iii - IV - I - IV - V (C - G - Am - Em - F - C - F - G)",
                    "usage": "서정적이고 숭고한 바로크 선율과 현악 앙상블이 점층적으로 쌓이는 크로스오버 곡에 추천",
                },
                {
                    "key": "baroque_passacaglia",
                    "label": "바로크 파사칼리아(Passacaglia) 단조 순환 진행",
                    "progression": "i - VII - VI - V7 (Am - G - F - E7)",
                    "usage": "긴장감 있는 하행 진행 위로 비올라·첼로와 드라마틱한 보컬이 교차하는 비장한 곡에 추천",
                },
                {
                    "key": "mozart_sonata",
                    "label": "모차르트 고전 소나타(Classical Sonata) 진행",
                    "progression": "I - IV - V7 - I - vi - ii7 - V7 - I (C - F - G7 - C - Am - Dm7 - G7 - C)",
                    "usage": "맑고 우아한 피아노 아르페지오와 투명한 고전주의 화성이 돋보이는 곡에 추천",
                },
                {
                    "key": "chopin_nocturne",
                    "label": "쇼팽 녹턴(Nocturne) 낭만주의 서정 진행",
                    "progression": "i - iv - VII - III - VI - iiø7 - V7 - i (Am - Dm - G - C - F - Bm7b5 - E7 - Am)",
                    "usage": "깊은 밤 피아노 독주와 애절한 첼로 선율이 어우러지는 낭만파 서정곡에 추천",
                },
                {
                    "key": "vivaldi_chamber_waltz",
                    "label": "실내악 3/4 왈츠 · 미뉴에트 진행",
                    "progression": "i - V7/iv - iv - V7 - i (Am - A7 - Dm - E7 - Am)",
                    "usage": "우아한 3박자 현악 왈츠 리듬에 대중가요 가사를 얹은 클래식 왈츠 크로스오버에 추천",
                },
            ],
            "vocal_direction": "1절은 실내악처럼 절제된 두성·호흡, 후렴은 오케스트라와 함께 웅장하게 열리는 성악적 레가토",
            "structure": [
                {"tag": "Intro | Solo Grand Piano Arpeggio & Cello Prelude", "role": "intro"},
                {"tag": "Verse 1 | Chamber Strings & Lyrical Storytelling", "role": "verse1"},
                {"tag": "Pre-Chorus | Rising String Crescendo", "role": "pre_chorus"},
                {"tag": "Chorus | Full Symphonic Strings & Dramatic Vocals", "role": "chorus"},
                {"tag": "Interlude | Violin & Cello Counterpoint Solo", "role": "interlude"},
                {"tag": "Verse 2 | Grand Piano Arpeggio & Legato Strings", "role": "verse2"},
                {"tag": "Chorus | Grand Concert Hall Climax", "role": "chorus"},
                {"tag": "Bridge | Key Change | Operatic Soprano & Cello Duet", "role": "bridge"},
                {"tag": "Outro | Piano Nocturne & String Fade Out", "role": "outro"},
            ],
            "interjections": ["아...", "오...", "라라라"],
            "lyric_tone": "classical_lyrical",
        },
    },
    "mood_presets": {
        "auto": {"label": "스토리 자동 분석", "en_tags": []},
        "nostalgic": {"label": "그리움 · 아련함", "en_tags": ["nostalgic", "bittersweet", "wistful"]},
        "joyful": {"label": "흥겨움 · 희망", "en_tags": ["uplifting", "joyful", "bright"]},
        "heartbreak": {"label": "이별 · 애절함", "en_tags": ["melancholic", "heartfelt", "yearning"]},
        "comfort": {"label": "위로 · 따뜻함", "en_tags": ["warm", "comforting", "hopeful"]},
        "passionate": {"label": "열정 · 에너지", "en_tags": ["energetic", "passionate", "driving"]},
    },
    "vocal_presets": {
        "female": {"label": "여성 보컬", "en_tag": "female vocals"},
        "male": {"label": "남성 보컬", "en_tag": "male vocals"},
        "duet": {"label": "남녀 듀엣", "en_tag": "male and female duet vocals"},
        "female_chanson_diva": {
            "label": "여성 보컬 · 허스키 파리 카페 디바 (아티스트 스타일)",
            "en_tag": "husky theatrical female chanson vocals, expressive vibrato, intimate close-mic breathiness",
        },
        "male_warm_narrator": {
            "label": "남성 보컬 · 담백한 저음 내레이터 (아티스트 스타일)",
            "en_tag": "warm baritone male storytelling vocals, gentle rasp, poetic phrasing",
        },
        "trot_emotional_kkukki": {
            "label": "여성 보컬 · 애절한 정통 트롯 꺾기 (아티스트 스타일)",
            "en_tag": "soulful Korean trot female vocals, expressive kkukki vocal bends, emotional vibrato",
        },
        "ballad_clear_soprano": {
            "label": "여성 보컬 · 청아한 서정 발라드 디바 (아티스트 스타일)",
            "en_tag": "clear soaring female ballad vocals, delicate head voice, dramatic high-note belt",
        },
        "duet_harmony": {
            "label": "남녀 듀엣 · 서정 교창 하모니 (아티스트 스타일)",
            "en_tag": "male and female duet vocals, call-and-response verse, lush octave and third chorus harmony",
        },
        "child_adult_dialogue": {
            "label": "어린이 · 어른 대화형 가요 (문답식 스토리텔링)",
            "en_tag": "warm adult baritone and bright child soprano conversational duet vocals, gentle call-and-response dialogue, heartwarming family storytelling",
        },
        "father_warm_narration": {
            "label": "아버지의 말씀 · 따뜻한 저음 내레이션 (회상 · 스토리텔링)",
            "en_tag": "warm weathered Korean elder baritone, gentle fatherly spoken-word narration and heartfelt singing, affectionate chuckle, intimate close-mic acoustic storytelling",
        },
        "trot_energetic_tenor": {
            "label": "남성 가수 · 힘찬 정통 트롯 테너 (꺾기 · 호소력)",
            "en_tag": "powerful Korean trot male tenor vocals, bold kkukki bends, resonant vibrato",
        },
        "indie_whisper_acoustic": {
            "label": "여성 가수 · 속삭이는 인디 어쿠스틱 미성 (아티스트 스타일)",
            "en_tag": "intimate breathy indie female vocals, soft airy tone, gentle acoustic phrasing",
        },
        "kpop_group_harmony": {
            "label": "혼성 그룹 · K-Pop 메인 보컬 & 떼창 코러스 (아티스트 스타일)",
            "en_tag": "energetic K-Pop mixed group vocals, crisp lead melody, stacked gang chorus harmonies",
        },
        "opera_crossover_tenor": {
            "label": "남성 성악가 · 웅장한 클래식 테너 (아티스트 스타일)",
            "en_tag": "dramatic classical crossover male tenor vocals, rich operatic resonance, soaring sustain",
        },
    },
}


# ---------------------------------------------------------------------------
# 2. 데이터 모델 & 설정 검증 (버그 방지용 스키마 체크)
# ---------------------------------------------------------------------------

class ConfigError(ValueError):
    """설정 파일 형식 또는 내용 오류."""


@dataclass
class StoryAnalysis:
    raw_story: str
    title_suggestion: str
    detected_mood: str
    keywords: List[str]
    narrative_phrases: List[str]
    core_hook_phrase: str


@dataclass
class MemoDirectives:
    raw_memo: str = ""
    include_words: List[str] = field(default_factory=list)
    exclude_words: List[str] = field(default_factory=list)
    custom_hook: Optional[str] = None
    custom_title: Optional[str] = None
    mood_override: Optional[str] = None
    bpm_override: Optional[int] = None
    bpm_delta: int = 0
    vocal_override: Optional[str] = None
    vocal_style_notes: List[str] = field(default_factory=list)
    custom_interjections: Optional[List[str]] = None
    disable_interjections: bool = False
    section_emphasis: List[str] = field(default_factory=list)
    extra_lyric_line: Optional[str] = None
    classical_infusion: bool = False
    applied_summary: List[str] = field(default_factory=list)


@dataclass
class SongGenerationResult:
    title: str
    genre_key: str
    genre_name: str
    mood_label: str
    vocal_label: str
    bpm: int
    time_signature: str
    chord_progression: str
    vocal_direction: str
    style_prompt: str
    lyrics_with_metatags: str
    story_analysis: StoryAnalysis
    memo: str = ""
    created_at: str = ""
    lyric_breakdown: List[Dict[str, str]] = field(default_factory=list)
    chord_options: List[Dict[str, str]] = field(default_factory=list)
    memo_applied_notes: List[str] = field(default_factory=list)


def validate_config(config: Dict[str, Any]) -> None:
    """외부 JSON 설정이 유효한지 엄격하게 검증합니다."""
    if not isinstance(config, dict):
        raise ConfigError("설정 최상위 구조는 JSON 객체(dict)여야 합니다.")

    if "genres" not in config or not isinstance(config["genres"], dict) or not config["genres"]:
        raise ConfigError("'genres' 항목이 비어 있거나 올바르지 않습니다.")

    required_genre_keys = {
        "name_ko",
        "style_tags",
        "default_bpm",
        "bpm_range",
        "time_signature",
        "chord_progression",
        "vocal_direction",
        "structure",
    }

    for genre_id, g in config["genres"].items():
        if not isinstance(g, dict):
            raise ConfigError(f"장르 '{genre_id}'의 값이 객체가 아닙니다.")
        missing = required_genre_keys - set(g.keys())
        if missing:
            raise ConfigError(f"장르 '{genre_id}'에 필수 필드가 없습니다: {sorted(missing)}")
        if not isinstance(g["style_tags"], list) or not g["style_tags"]:
            raise ConfigError(f"장르 '{genre_id}'의 'style_tags'는 비어 있지 않은 리스트여야 합니다.")
        if not isinstance(g["structure"], list) or not g["structure"]:
            raise ConfigError(f"장르 '{genre_id}'의 'structure'는 비어 있지 않은 리스트여야 합니다.")
        bpm_range = g["bpm_range"]
        if (
            not isinstance(bpm_range, list)
            or len(bpm_range) != 2
            or not all(isinstance(x, int) for x in bpm_range)
            or bpm_range[0] > bpm_range[1]
        ):
            raise ConfigError(f"장르 '{genre_id}'의 'bpm_range'는 [min, max] 정수 리스트여야 합니다.")


def load_config(config_path: Optional[Path] = None) -> Tuple[Dict[str, Any], str]:
    """
    설정 파일을 로드합니다.
    - 지정된 경로가 있으면 해당 JSON을 로드 및 검증합니다.
    - 없으면 현재 디렉터리의 genres_config.json을 확인하고, 없으면 내장 기본값을 사용합니다.
    """
    target = config_path
    if target is None:
        local_default = Path.cwd() / DEFAULT_CONFIG_FILENAME
        if local_default.exists():
            target = local_default

    if target is not None:
        if not target.exists():
            raise FileNotFoundError(f"설정 파일을 찾을 수 없습니다: {target}")
        with target.open("r", encoding="utf-8") as f:
            data = json.load(f)
        merged = copy.deepcopy(DEFAULT_CONFIG)
        merged.update(data)
        validate_config(merged)
        return merged, str(target)

    return copy.deepcopy(DEFAULT_CONFIG), "built-in default"


def export_default_config(output_path: Path) -> Path:
    """업데이트 및 커스터마이징을 위해 기본 설정을 JSON 파일로 저장합니다."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
    return output_path


# ---------------------------------------------------------------------------
# 3. 스토리/주제 분석기 (StoryAnalyzer v3 — 한국어 명사 추출 강화)
# ---------------------------------------------------------------------------

class StoryAnalyzer:
    """사용자의 주제나 서술형 스토리에서 감정, 핵심 구절, 명사 중심 키워드를 추출합니다."""

    MOOD_LEXICON: Dict[str, List[str]] = {
        "heartbreak": ["이별", "눈물", "헤어", "떠나", "아프", "슬프", "미련", "울", "홀로", "밤", "잊"],
        "nostalgic": ["고향", "어머니", "아버지", "추억", "옛", "세월", "그리", "기억", "청춘", "강", "바다", "포구"],
        "joyful": ["웃", "춤", "노래", "축제", "행복", "신나", "오늘", "인생", "꽃", "햇살", "함께", "사랑"],
        "comfort": ["위로", "괜찮", "힘내", "버티", "내일", "길", "손", "따뜻", "응원", "희망", "꿈"],
        "passionate": ["달려", "불", "열정", "빛", "무대", "심장", "높이", "끝없이", "도전"],
    }

    # 조사를 떼면 안 되는 복합명사/고유명사/일반명사 보호 목록
    PROTECTED_NOUNS = {
        "바닷가", "강가", "물가", "길가", "창가", "해변가", "선창가", "부둣가", "나뭇가지",
        "어머니", "아버지", "이야기", "노래", "바다", "사랑", "이별", "기억", "추억",
        "청춘", "세월", "인생", "고향", "마음", "눈물", "미소", "하루", "시간", "순간",
        "계절", "미래", "오늘", "어제", "내일", "친구", "동네", "포구", "항구", "마을",
        "약속", "여름", "겨울", "봄날", "가을", "하늘", "구름", "바람", "햇살", "달빛",
        "별빛", "거리", "골목", "고개", "강변", "그림자", "목소리", "발걸음", "한숨",
        "희망", "위로", "아픔", "그리움", "아이", "나이", "종이", "높이", "평생",
    }

    # 제목이나 핵심 키워드로 적합하지 않은 수식어·관형형·부사·기능어
    STOPWORDS = {
        "그리고", "하지만", "그래서", "그런데", "나는", "너는", "우리는", "내가", "네가",
        "정말", "너무", "매우", "아주", "항상", "계속", "대한", "위해", "통해", "있는",
        "없는", "하는", "되는", "같은", "이야기", "주제", "노래", "가사", "만들어", "주세요",
        "싶어요", "싶다", "합니다", "입니다", "있어", "없어", "하면", "되면", "밤이면", "날이면",
        "작은", "큰", "깊은", "높은", "푸른", "붉은", "하얀", "검은", "새로운", "오랜", "먼",
        "기다린", "떠난", "오는", "가는", "보는", "지난", "지나온", "부르시던", "그리워", "납니다",
        "웃던", "울던", "살던", "만날", "약속한", "돌아온", "흘러간", "빛나는", "그리운", "지친",
        "서툰", "아픈", "슬픈", "기쁜", "함께", "다시", "조용히", "신나게", "평생", "매일",
        "주말마다", "아침마다", "날마다", "밤마다", "속삭이는", "도입부", "강조", "느낌", "분위기",
    }

    EMOTION_NOUNS = {
        "그리움", "사랑", "이별", "추억", "기억", "눈물", "희망", "위로", "행복", "미련", "청춘", "세월"
    }

    MULTI_PARTICLES = ("에서는", "으로는", "에게서", "에서", "으로", "에게", "까지", "부터", "처럼", "보다", "마다", "에는", "에도")
    NO_BATCHIM_PARTICLES = ("가", "는", "를", "와")   # 앞 글자 받침 없을 때만 조사
    BATCHIM_PARTICLES = ("은", "을", "과")          # 앞 글자 받침 있을 때만 조사
    COMMON_PARTICLES = ("의", "에", "도", "만")       # 받침 무관하게 흔히 붙는 조사

    # 용언 활용형(관형사형/연결어미/부사형) 추정 패턴
    MODIFIER_ENDINGS = ("시던", "하던", "었던", "았던", "겠던", "하며", "면서", "하고", "이고", "하게", "스런", "로운")

    @classmethod
    def _clean_token(cls, token: str) -> str:
        """한국어 음운(받침) 규칙을 고려해 명사형 키워드만 남기고 조사를 안전하게 제거합니다."""
        if token in cls.PROTECTED_NOUNS:
            return token

        for suf in cls.MULTI_PARTICLES:
            if len(token) > len(suf) + 1 and token.endswith(suf):
                stem = token[: -len(suf)]
                return stem

        if len(token) >= 3:
            last = token[-1]
            stem = token[:-1]
            if stem in cls.PROTECTED_NOUNS:
                return stem
            if last in cls.NO_BATCHIM_PARTICLES and not has_batchim(stem):
                return stem
            if last in cls.BATCHIM_PARTICLES and has_batchim(stem):
                return stem
            if last in cls.COMMON_PARTICLES and len(stem) >= 2:
                return stem

        return token

    @classmethod
    def _is_modifier_or_verb(cls, token: str) -> bool:
        """키워드로 부적합한 수식어·용언 활용형인지 판별합니다."""
        if token in cls.PROTECTED_NOUNS:
            return False
        if token.lower() in cls.STOPWORDS:
            return True
        for end in cls.MODIFIER_ENDINGS:
            if len(token) > len(end) + 1 and token.endswith(end):
                return True
        return False

    @classmethod
    def _trim_incomplete_ending(cls, phrase: str) -> str:
        """구절 끝이 조사('의', '을', '를', '에서' 등)로 어정쩡하게 끝나지 않도록 정리합니다."""
        words = phrase.strip().split()
        while len(words) > 1:
            last = words[-1]
            if last in {"의", "을", "를", "이", "가", "은", "는", "에", "에서", "와", "과"}:
                words.pop()
                continue
            if len(last) >= 2 and last.endswith(("의", "에서", "으로", "에게")) and last not in cls.PROTECTED_NOUNS:
                cleaned = cls._clean_token(last)
                if cleaned != last:
                    words[-1] = cleaned
            break
        return " ".join(words)

    @classmethod
    def analyze(cls, story: str) -> StoryAnalysis:
        cleaned = re.sub(r"\s+", " ", (story or "")).strip()
        if not cleaned:
            cleaned = "지나간 세월을 돌아보며 다시 힘차게 걸어가는 인생 이야기"

        raw_clauses = [
            c.strip()
            for c in re.split(r"[.!?\n,;]+", cleaned)
            if c.strip()
        ]
        if not raw_clauses:
            raw_clauses = [cleaned]

        mood_scores: Dict[str, int] = {m: 0 for m in cls.MOOD_LEXICON}
        for mood, terms in cls.MOOD_LEXICON.items():
            for term in terms:
                if term in cleaned:
                    mood_scores[mood] += cleaned.count(term)

        best_mood = max(mood_scores, key=lambda k: mood_scores[k])
        if mood_scores[best_mood] == 0:
            best_mood = "nostalgic"

        tokens = re.findall(r"[가-힣]{2,}|[a-zA-Z]{3,}", cleaned)
        keywords: List[str] = []
        for raw_tok in tokens:
            if raw_tok.lower() in cls.STOPWORDS:
                continue
            tok = cls._clean_token(raw_tok) if re.match(r"^[가-힣]+$", raw_tok) else raw_tok
            if len(tok) < 2 or cls._is_modifier_or_verb(tok):
                continue
            if tok not in keywords:
                keywords.append(tok)
            if len(keywords) >= 8:
                break

        if not keywords:
            keywords = ["마음", "기억", "노래", "오늘"]

        # 핵심 후렴 훅: 불완전 조사를 제거한 깔끔한 2~4어절 구절
        first_clause = raw_clauses[0]
        hook_words = first_clause.split()
        if len(first_clause) > 18 and len(hook_words) > 3:
            core_hook = " ".join(hook_words[:3])
        else:
            core_hook = first_clause
        core_hook = cls._trim_incomplete_ending(core_hook)

        # 자연스러운 제목 추천: 감정 명사가 있으면 '대상 + 감정' 조합 우선
        emotion_kws = [k for k in keywords if k in cls.EMOTION_NOUNS]
        subject_kws = [k for k in keywords if k not in cls.EMOTION_NOUNS]
        if subject_kws and emotion_kws:
            title_suggestion = f"{subject_kws[0]}의 {emotion_kws[0]}"
        elif len(keywords) >= 2:
            title_suggestion = f"{keywords[0]}, {keywords[1]}"
        else:
            title_suggestion = f"{keywords[0]}의 노래"

        return StoryAnalysis(
            raw_story=cleaned,
            title_suggestion=title_suggestion,
            detected_mood=best_mood,
            keywords=keywords,
            narrative_phrases=raw_clauses,
            core_hook_phrase=core_hook,
        )


# ---------------------------------------------------------------------------
# 3-1. 메모 지시어 파서 (MemoDirectiveParser — 메모에 따른 가사/곡 변형)
# ---------------------------------------------------------------------------

class MemoDirectiveParser:
    """
    '메모 만들기란' 또는 저장된 메모 파일의 지시 내용을 해석해
    실제 가사 단어, 후렴 훅, 분위기, 템포, 추임새, 보컬 표현을 변화시킵니다.
    """

    MOOD_TRIGGERS: Dict[str, List[str]] = {
        "heartbreak": ["애절하게", "슬프게", "이별 느낌", "눈물 나게", "한스럽게", "아프게"],
        "joyful": ["신나게", "밝게", "흥겹게", "경쾌하게", "축제", "희망차게", "유쾌하게"],
        "nostalgic": ["그리움", "아련하게", "추억", "옛날 느낌", "복고"],
        "comfort": ["따뜻하게", "위로", "잔잔하게", "포근하게", "담담하게"],
        "passionate": ["열정적으로", "강렬하게", "파워풀", "폭발적", "시원하게"],
    }

    @staticmethod
    def _split_items(raw: str) -> List[str]:
        items: List[str] = []
        for part in re.split(r"[,/·|]+", raw):
            cleaned = part.strip().strip("'\"“”‘’")
            if cleaned and cleaned not in items:
                items.append(cleaned)
        return items

    @classmethod
    def extract_memo_from_markdown(cls, md_text: str) -> str:
        """저장된 `*_memo.md` 파일에서 '1. 메모 만들기란' 섹션 본문만 추출합니다."""
        m = re.search(
            r"##\s*1\.\s*메모\s*만들기란\s*\n(.*?)(?=\n##\s*2\.|\Z)",
            md_text,
            flags=re.DOTALL,
        )
        if m:
            body = m.group(1).strip()
            # 기본 체크리스트 중 비어있는 줄은 제외하고 실제 적힌 내용만 남김
            lines = []
            for line in body.splitlines():
                stripped = line.strip()
                if stripped in {
                    "- [ ] 작사 의도 / 수정할 구절:",
                    "- [ ] AI 음악 생성 후 보컬·템포 피드백:",
                    "- [ ] 다음 버전 업데이트 메모:",
                }:
                    continue
                lines.append(line)
            return "\n".join(lines).strip()
        return md_text.strip()

    @classmethod
    def parse(cls, memo: str) -> MemoDirectives:
        text = (memo or "").strip()
        directives = MemoDirectives(raw_memo=text)
        if not text:
            return directives

        # 1) 줄바꿈, 세미콜론, 슬래시(/) 단위로 세그먼트를 분리해 서로 섞이지 않도록 파싱
        segments = [seg.strip() for seg in re.split(r"[\n;/]+", text) if seg.strip()]
        for seg in segments:
            m_inc = re.match(r"^(?:포함|키워드\s*추가|단어\s*추가|넣을\s*단어)\s*[:：]\s*(.+)$", seg)
            if m_inc:
                for w in cls._split_items(m_inc.group(1)):
                    if w not in directives.include_words:
                        directives.include_words.append(w)
                continue

            m_exc = re.match(r"^(?:제외|빼기|금지어|제외\s*단어)\s*[:：]\s*(.+)$", seg)
            if m_exc:
                for w in cls._split_items(m_exc.group(1)):
                    if w not in directives.exclude_words:
                        directives.exclude_words.append(w)
                continue

            m_hook = re.match(r"^(?:후렴|훅|핵심\s*구절|포인트\s*구절)\s*[:：]\s*(.+)$", seg)
            if m_hook:
                directives.custom_hook = m_hook.group(1).strip().strip("'\"“”‘’")
                continue

            m_title = re.match(r"^(?:제목|곡명)\s*[:：]\s*(.+)$", seg)
            if m_title:
                directives.custom_title = m_title.group(1).strip().strip("'\"“”‘’")
                continue

            m_line = re.match(r"^(?:추가\s*가사|한\s*줄\s*추가|가사\s*추가)\s*[:：]\s*(.+)$", seg)
            if m_line:
                directives.extra_lyric_line = m_line.group(1).strip().strip("'\"“”‘’")
                continue

            m_interj = re.match(r"^추임새\s*[:：]\s*(.+)$", seg)
            if m_interj:
                items = cls._split_items(m_interj.group(1))
                if items:
                    directives.custom_interjections = items
                continue

        # 자연어 인용부호 기반 포함/제외 패턴: '달빛' 넣어 / "눈물" 빼줘
        for m in re.finditer(r"['\"“”‘’]([^'\"“”‘’]{1,16})['\"“”‘’]\s*(?:꼭\s*)?(?:넣어|포함|추가|강조)", text):
            w = m.group(1).strip()
            if w and w not in directives.include_words:
                directives.include_words.append(w)

        for m in re.finditer(r"['\"“”‘’]([^'\"“”‘’]{1,16})['\"“”‘’]\s*(?:빼|제외|지워|없이)", text):
            w = m.group(1).strip()
            if w and w not in directives.exclude_words:
                directives.exclude_words.append(w)

        if any(k in text for k in ["추임새 없이", "추임새 빼", "추임새 제외", "추임새 없애"]):
            directives.disable_interjections = True

        # 2) 분위기(Mood) 전환 감지
        for mood_key, triggers in cls.MOOD_TRIGGERS.items():
            if any(tr in text for tr in triggers):
                directives.mood_override = mood_key
                break

        # 3) 템포(BPM) 지시 감지
        m_bpm = re.search(r"(\d{2,3})\s*bpm", text, flags=re.IGNORECASE)
        if m_bpm:
            val = int(m_bpm.group(1))
            if 40 <= val <= 220:
                directives.bpm_override = val
        elif any(k in text for k in ["느리게", "천천히", "슬로우"]):
            directives.bpm_delta = -10
        elif any(k in text for k in ["빠르게", "신나게", "업템포", "경쾌하게"]):
            directives.bpm_delta = 12

        # 4) 보컬 구성 / 창법 지시 감지
        low = text.lower()
        if any(k in low for k in ("아버지", "최불암", "아버님")) and any(
            k in low for k in ("말씀", "내레이션", "이야기", "회상", "조언", "narration")
        ):
            directives.vocal_override = "father_warm_narration"
        elif any(k in low for k in ("어린이", "아이", "child")) and any(
            k in low for k in ("어른", "엄마", "아빠", "대화", "문답", "adult", "dialogue")
        ):
            directives.vocal_override = "child_adult_dialogue"
        elif any(k in low for k in ("하모니", "화음", "harmony")) and any(
            k in low for k in ("듀엣", "남녀", "duet")
        ):
            directives.vocal_override = "duet_harmony"
        elif "듀엣" in text or "남녀" in text:
            directives.vocal_override = "duet"
        elif "남성" in text or "남자 보컬" in text:
            directives.vocal_override = "male"
        elif "여성" in text or "여자 보컬" in text:
            directives.vocal_override = "female"

        if "꺾기" in text:
            directives.vocal_style_notes.append("꺾기 강조 (expressive vocal twists)")
        if "허스키" in text:
            directives.vocal_style_notes.append("허스키 보이스 (husky vocal tone)")
        if "전조" in text or "키 업" in text or "고음" in text:
            directives.section_emphasis.append("key_change")
        if "하모니" in text or "떼창" in text or "코러스 강조" in text:
            directives.section_emphasis.append("stacked_harmonies")
        if any(k in low for k in ("클래식", "현악", "스트링", "아르페지오", "첼로", "바이올린", "오케스트라", "협주", "classical", "strings")):
            directives.classical_infusion = True
            directives.applied_summary.append("메모 기반 클래식 현악·피아노 아르페지오 가미")
        if "1절" in text and ("담담" in text or "속삭" in text or "피아노" in text):
            directives.section_emphasis.append("intimate_verse1")

        # 5) 명시적 포함 태그가 없더라도 메모에 적힌 핵심 명사가 있으면 가사 키워드로 반영
        if not directives.include_words:
            memo_analysis = StoryAnalyzer.analyze(text)
            directive_meta_words = {
                "포함", "제외", "후렴", "제목", "추임새", "보컬", "꺾기", "전조", "강조",
                "느리게", "빠르게", "담담하게", "애절하게", "신나게", "따뜻하게", "부르기",
                "포인트", "느낌", "버전", "수정", "업데이트", "메모", "작사", "의도",
            }
            for kw in memo_analysis.keywords:
                if kw not in directive_meta_words and kw not in directives.exclude_words:
                    directives.include_words.append(kw)
                if len(directives.include_words) >= 3:
                    break

        # 요약 생성
        if directives.include_words:
            directives.applied_summary.append(f"가사 핵심어 우선 반영: {', '.join(directives.include_words)}")
        if directives.exclude_words:
            directives.applied_summary.append(f"가사 제외어 필터 적용: {', '.join(directives.exclude_words)}")
        if directives.custom_hook:
            directives.applied_summary.append(f"후렴 훅 지정 반영: '{directives.custom_hook}'")
        if directives.custom_title:
            directives.applied_summary.append(f"메모 제목 지정 반영: '{directives.custom_title}'")
        if directives.mood_override:
            directives.applied_summary.append(f"메모 기반 분위기 전환: {directives.mood_override}")
        if directives.bpm_override is not None:
            directives.applied_summary.append(f"메모 기반 템포 고정: {directives.bpm_override} BPM")
        elif directives.bpm_delta != 0:
            sign = "+" if directives.bpm_delta > 0 else ""
            directives.applied_summary.append(f"메모 기반 템포 보정: {sign}{directives.bpm_delta} BPM")
        if directives.disable_interjections:
            directives.applied_summary.append("추임새 제거 적용")
        elif directives.custom_interjections:
            directives.applied_summary.append(f"사용자 지정 추임새 반영: {', '.join(directives.custom_interjections)}")
        if directives.extra_lyric_line:
            directives.applied_summary.append(f"추가 가사 라인 삽입: '{directives.extra_lyric_line}'")
        if directives.section_emphasis:
            directives.applied_summary.append(f"섹션 메타태그/편곡 강조: {', '.join(directives.section_emphasis)}")

        return directives


# ---------------------------------------------------------------------------
# 4. 가사 및 프롬프트 생성 엔진 (SongPromptStudio)
# ---------------------------------------------------------------------------

class SongPromptStudio:
    """장르 설정과 스토리 분석을 결합해 정돈된 가사 및 AI 음악 프롬프트를 생성합니다."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        if config is None:
            self.config = copy.deepcopy(DEFAULT_CONFIG)
        else:
            validate_config(config)
            self.config = copy.deepcopy(config)

    def list_genres(self) -> List[Tuple[str, str]]:
        return [(k, v["name_ko"]) for k, v in self.config["genres"].items()]

    def resolve_genre(self, genre_input: str) -> str:
        """장르 키 또는 한국어/영문 별칭을 표준 장르 키로 변환합니다."""
        normalized = (genre_input or "").strip().lower()
        if normalized in self.config["genres"]:
            return normalized
        for key, g in self.config["genres"].items():
            if normalized == g["name_ko"].lower():
                return key
            for alias in g.get("aliases", []):
                if normalized == alias.lower():
                    return key
        available = ", ".join(f"{k}({v['name_ko']})" for k, v in self.config["genres"].items())
        raise ValueError(f"지원하지 않는 장르입니다: '{genre_input}'. 사용 가능: {available}")

    def _pick_kw(self, keywords: List[str], idx: int, fallback: str) -> str:
        if not keywords:
            return fallback
        return keywords[idx % len(keywords)]

    def _format_clause(self, clauses: List[str], idx: int, fallback: str) -> str:
        """문장 절을 단어 단위로 안전하게 자르고 끝 조사를 다듬어 비문을 방지합니다."""
        if not clauses or idx >= len(clauses):
            return fallback
        clause = clauses[idx].strip()
        if len(clause) > 24:
            words = clause.split()
            acc: List[str] = []
            total = 0
            for w in words:
                if total + len(w) + (1 if acc else 0) > 24:
                    break
                acc.append(w)
                total += len(w) + (1 if len(acc) > 1 else 0)
            clause = " ".join(acc) if acc else clause[:24]
        return StoryAnalyzer._trim_incomplete_ending(clause)

    @staticmethod
    def _apply_exclude_filter(lines: List[str], exclude_words: List[str], replacement_kw: str) -> List[str]:
        """메모에서 제외 요청한 단어가 템플릿 고정 어휘에 있더라도 대체어로 치환합니다."""
        if not exclude_words:
            return lines
        fallback_map = {
            "눈물": "한숨",
            "이별": "시간",
            "청춘": "세월",
            "아픔": "기억",
            "슬픔": "여운",
        }
        updated: List[str] = []
        for line in lines:
            new_line = line
            for ex in exclude_words:
                if ex and ex in new_line:
                    rep = fallback_map.get(ex, replacement_kw or "마음")
                    if rep == ex:
                        rep = "마음"
                    new_line = new_line.replace(ex, rep)
            updated.append(new_line)
        return updated

    def _build_child_adult_dialogue_lines(
        self,
        role: str,
        analysis: StoryAnalysis,
        directives: Optional[MemoDirectives] = None,
    ) -> Optional[List[str]]:
        kw = list(analysis.keywords)
        if directives and directives.include_words:
            for w in reversed(directives.include_words):
                if w in kw:
                    kw.remove(w)
                kw.insert(0, w)
        k0 = self._pick_kw(kw, 0, "하늘")
        k1 = self._pick_kw(kw, 1, "마음")
        k2 = self._pick_kw(kw, 2, "시간")
        k3 = self._pick_kw(kw, 3, "추억")
        c0 = self._format_clause(analysis.narrative_phrases, 0, f"{k0}의 이야기가 흐르네")
        c1 = self._format_clause(analysis.narrative_phrases, 1, f"{k1} 속에 담아둔 약속")
        hook = (directives.custom_hook if directives and directives.custom_hook else analysis.core_hook_phrase)

        if role == "intro":
            return ["(Instrumental — 따뜻한 피아노와 어쿠스틱 기타로 여는 대화의 서막)"]
        if role == "interlude":
            return ["(Instrumental Break — 아이의 웃음소리를 닮은 맑은 선율 간주)"]
        if role == "verse1":
            return [
                f'(어린이) "저기 반짝이는 {josa(k0, "은/는")} 어디로 가는 거예요?"',
                f'(어른) "{c0}, 천천히 함께 걸어볼까"',
                f'(어린이) "내 손 꼭 잡은 {josa(k2, "은/는")} 참 따뜻해요"',
                f'(어른) "그래, 오늘도 네 곁엔 {josa(k1, "이/가")} 있단다"',
            ]
        if role == "pre_chorus":
            return [
                '(어린이) "조금 더 크면 나도 다 알 수 있을까요?"',
                f'(어른) "서두르지 마, {josa(k1, "이/가")} 천천히 가르쳐 줄 거야"',
            ]
        if role == "chorus":
            return [
                f'(어린이 & 어른 함께) {hook}',
                f'(어린이) "하늘만큼 땅만큼 {josa(k0, "을/를")} 노래해요"',
                f'(어른) "네 작은 웃음 속에 {josa(k1, "이/가")} 피어나네"',
                '(함께 화음) 오늘도 우리는 같은 꿈을 걸어가네',
            ]
        if role == "post_chorus":
            return [
                f'(어린이) "라라라, {k0} 따라 한 걸음씩"',
                f'(어른) "라라라, {k1} 안고 나란히"',
            ]
        if role == "verse2":
            return [
                f'(어린이) "비 오는 날엔 {josa(k3, "이/가")} 왜 자꾸 생각날까요?"',
                f'(어른) "{c1}, 다 소중한 마음이란다"',
                '(어린이) "그럼 우리 약속해요, 오래오래 기억하기로"',
                '(어른) "물론이지, 언제나 네 편이 되어 줄게"',
            ]
        if role == "bridge":
            return [
                '(어린이) "시간이 지나도 이 노래 잊지 않을 거죠?"',
                f'(어른) "그럼, {josa(k0, "은/는")} 마음속에 영원히 남을 거야"',
                '(함께) 한 걸음씩 나란히 오늘을 노래하네',
            ]
        if role == "outro":
            return [
                f'(어린이) "내일도 또 들려주세요, {k0} 이야기"',
                f'(어른) "그래, 네가 잠들 때까지 {josa(k1, "을/를")} 불러줄게"',
                "(Gentle fade out)",
            ]
        return None

    def _apply_duet_harmony_formatting(self, role: str, lines: List[str]) -> List[str]:
        if role in {"intro", "interlude"}:
            return lines
        formatted: List[str] = []
        if role in {"chorus", "post_chorus"}:
            for idx, ln in enumerate(lines):
                if ln.startswith("("):
                    formatted.append(ln)
                elif idx == 0:
                    formatted.append(f"(함께 하모니) {ln}")
                elif idx == len(lines) - 1:
                    formatted.append(f"(옥타브 & 3도 화음) {ln}")
                else:
                    speaker = "(남성)" if idx % 2 == 1 else "(여성)"
                    formatted.append(f"{speaker} {ln}")
            return formatted
        if role == "outro":
            for idx, ln in enumerate(lines):
                if ln.startswith("(Gentle") or ln.startswith("(Fade"):
                    formatted.append(ln)
                else:
                    formatted.append(f"(함께 하모니) {ln}" if idx > 0 else f"(남성 & 여성) {ln}")
            return formatted
        for idx, ln in enumerate(lines):
            if ln.startswith("("):
                formatted.append(ln)
            else:
                speaker = "(남성)" if idx % 2 == 0 else "(여성)"
                formatted.append(f"{speaker} {ln}")
        return formatted

    def _build_father_warm_narration_lines(
        self,
        role: str,
        analysis: StoryAnalysis,
        directives: Optional[MemoDirectives] = None,
    ) -> Optional[List[str]]:
        kw = list(analysis.keywords)
        if directives and directives.include_words:
            for w in reversed(directives.include_words):
                if w in kw:
                    kw.remove(w)
                kw.insert(0, w)
        k0 = self._pick_kw(kw, 0, "세월")
        k1 = self._pick_kw(kw, 1, "마음")
        k2 = self._pick_kw(kw, 2, "바람")
        k3 = self._pick_kw(kw, 3, "기억")
        c0 = self._format_clause(analysis.narrative_phrases, 0, f"{k0}의 이야기가 흐르네")
        c1 = self._format_clause(analysis.narrative_phrases, 1, f"{k1} 속에 담아둔 그 말씀")
        hook = (directives.custom_hook if directives and directives.custom_hook else analysis.core_hook_phrase)

        if role == "intro":
            return ["(Instrumental — 낡은 나무 의자와 저녁 노을을 닮은 어쿠스틱 기타·하모니카 전주)"]
        if role == "interlude":
            return ["(Instrumental Break — 따뜻한 첼로와 하모니카가 이어지는 회상 간주)"]
        if role == "verse1":
            return [
                '(내레이션 · 낮고 다정하게) "얘야, 오늘 하루도 참 수고 많았구나"',
                f"세월이 흐른 뒤에야 보이는 {k0}의 의미처럼",
                '(내레이션) "사람 사는 게 다 그렇지, 조금 늦어도 괜찮단다"',
                f'조용히 어깨를 두드리던 {josa(k1, "이/가")} 귓가에 남네',
            ]
        if role == "pre_chorus":
            return [
                '(내레이션 · 옅은 미소) "힘들 땐 잠깐 쉬어가도 돼, 아버지도 그랬단다"',
                f"주름진 손등 위로 흐르던 {k2}의 온기",
            ]
        if role == "chorus":
            return [
                f"괜찮다, {hook}",
                f'바람 부는 날에도 {josa(k0, "은/는")} 너의 편이란다',
                f"울고 싶을 땐 언제든 {k1} 안고 돌아오렴",
                "아버지의 그 말씀이 오늘도 나를 일으키네",
            ]
        if role == "post_chorus":
            return [
                f'(내레이션) "그래, 잘하고 있다"',
                f"{k0} 따라 묵묵히 걸어가는 발걸음",
            ]
        if role == "verse2":
            return [
                '(내레이션) "밥은 잘 챙겨 먹었니, 요즘 잠은 좀 어떠니"',
                f"{c0}, 무심한 듯 건네시던 그 한마디",
                f"말없이 등 뒤를 지켜주던 {k3}의 그림자",
                f"{c1}, 이제야 그 마음을 조금은 알 것 같아",
            ]
        if role == "bridge":
            return [
                '(Spoken gently · 깊은 숨결) "내가 먼저 걸어온 길이라서, 네 걸음이 더 아리구나"',
                "주름 깊은 목소리에 담긴 사랑의 무게",
                "세상 어떤 노래보다 따뜻한 아버지의 말씀",
            ]
        if role == "outro":
            return [
                '(내레이션 · 다정한 여운) "잘 해낼 거다. 아버지는 늘 너를 믿는다"',
                f'남겨진 {k0}의 자리마다 그 말씀이 영원히 남으리',
                "(Gentle acoustic fade out)",
            ]
        return None

    def _build_section_lines(
        self,
        role: str,
        genre: Dict[str, Any],
        analysis: StoryAnalysis,
        rng: random.Random,
        directives: Optional[MemoDirectives] = None,
        vocal_key: str = "female",
    ) -> List[str]:
        if vocal_key == "child_adult_dialogue":
            dlg = self._build_child_adult_dialogue_lines(role, analysis, directives=directives)
            if dlg is not None:
                return dlg
        elif vocal_key == "father_warm_narration":
            fth = self._build_father_warm_narration_lines(role, analysis, directives=directives)
            if fth is not None:
                return fth
        d = directives or MemoDirectives()
        kw = list(analysis.keywords)

        # 메모의 제외 단어 제거 후 포함 단어를 최우선 배치
        if d.exclude_words:
            kw = [w for w in kw if w not in d.exclude_words]
        if d.include_words:
            merged_kw: List[str] = []
            for w in d.include_words + kw:
                if w not in d.exclude_words and w not in merged_kw:
                    merged_kw.append(w)
            kw = merged_kw
        if not kw:
            kw = ["마음", "기억", "노래", "오늘"]

        clauses = analysis.narrative_phrases
        hook = d.custom_hook if d.custom_hook else analysis.core_hook_phrase
        tone = genre.get("lyric_tone", "lyrical_poetic")

        # 메모에 따라 가사 화법(lyric_tone)도 유연하게 반영
        if d.mood_override == "heartbreak" and tone == "trot_upbeat":
            tone = "trot_classic"
        elif d.mood_override == "joyful" and tone == "trot_classic":
            tone = "trot_upbeat"

        if d.disable_interjections:
            interjections: List[str] = []
        elif d.custom_interjections is not None:
            interjections = list(d.custom_interjections)
        else:
            interjections = list(genre.get("interjections", []))
        interj = rng.choice(interjections) if interjections else ""

        k0 = self._pick_kw(kw, 0, "오늘")
        k1 = self._pick_kw(kw, 1, "마음")
        k2 = self._pick_kw(kw, 2, "세월")
        k3 = self._pick_kw(kw, 3, "기억")

        c0 = self._format_clause(clauses, 0, f"{k0}의 이야기가 흐르네")
        c1 = self._format_clause(clauses, 1, f"{k1} 속에 묻어둔 그 이름")

        if role == "intro":
            return ["(Instrumental — 곡의 분위기와 주선율을 여는 전주)"]
        if role == "interlude":
            return ["(Instrumental Break — 주요 악기 솔로 및 감정 전환 간주)"]
        if role == "outro":
            if tone == "trot_upbeat":
                return [
                    f"{hook}, 오늘도 힘차게",
                    f"{interj + ' ' if interj else ''}{josa(k0, '과/와')} 함께 웃으며 가자",
                    "(Fade out with bright brass hit)",
                ]
            return [
                f"조용히 남겨진 {k0}의 자리",
                f"그대 향한 {josa(k1, '은/는')} 영원히 남으리",
                "(Gentle fade out)",
            ]

        if role == "verse1":
            if tone == "trot_classic":
                return [
                    f"구비구비 돌아온 {k0}의 길목에서",
                    f"{c0}, 그날이 사무치네",
                    f"말없이 흘러간 {josa(k2, '을/를')} 붙잡고서",
                    f"오늘 밤 {k1} 하나 달래 보누나",
                ]
            if tone == "trot_upbeat":
                return [
                    f"이리 보고 저리 봐도 {josa(k0, '이/가')} 최고야",
                    f"{c0}, 콧노래가 절로 나네",
                    f"걱정은 저 멀리 바람에 날려 보내고",
                    f"자 이제 {k1} 따라 신나게 걸어가자",
                ]
            if tone == "chanson_poetic":
                return [
                    f"비 젖은 유리창 너머 번지는 {k0}의 그림자",
                    f"{c0}, 아코디언 선율에 실려 오네",
                    f"작은 카페 불빛 아래 멈춰 선 {josa(k2, '은/는')}",
                    f"조용히 속삭이듯 {josa(k1, '을/를')} 부르네",
                ]
            if tone == "classical_lyrical":
                return [
                    f"달빛이 스며드는 창가, 울려 퍼지는 {k0}의 서곡",
                    f"{c0}, 피아노 아르페지오 위로 흐르네",
                    f"고요한 현악 선율 속에 피어난 {josa(k2, '은/는')}",
                    f"밤하늘의 별빛처럼 {josa(k1, '을/를')} 비추네",
                ]
            if tone == "modern_pop":
                return [
                    f"어느새 다가온 {k0}의 순간",
                    f"머릿속을 맴도는 {c0}",
                    f"망설이던 시간은 이제 뒤로해",
                    f"내 안의 {josa(k1, '이/가')} 지금 깨어나",
                ]
            return [
                f"창가에 번지는 {k0}의 빛처럼",
                f"{c0}, 조용히 떠올라",
                f"아무 말 없이 지나온 {k2} 속에서",
                f"유독 선명한 건 {k1}뿐이네",
            ]

        if role == "pre_chorus":
            if tone == "trot_upbeat":
                return [
                    f"망설이지 마 {interj + ', ' if interj else ''}지금이 바로 그때야",
                    f"두 손 높이 들고 소리쳐 불러보자",
                ]
            if tone == "modern_pop":
                return [
                    f"점점 커져가는 심장 소리 들려와",
                    f"멈출 수 없어 이 {josa(k1, '을/를')} 향해 Turn it up",
                ]
            return [
                f"참아왔던 말들이 밀려오는 밤",
                f"이젠 숨길 수 없는 {josa(k1, '을/를')} 꺼내어",
            ]

        if role == "chorus":
            if tone == "trot_classic":
                return [
                    f"{interj + ' ' if interj else ''}아아 {hook}",
                    f"눈물도 웃음도 다 {k0}인 것을",
                    f"돌아서면 그리운 {k1}의 세월아",
                    f"오늘도 이 한 곡에 마음을 실어 부르네",
                ]
            if tone == "trot_upbeat":
                return [
                    f"{interj + '! ' if interj else ''}{hook}",
                    f"쿵짝쿵짝 리듬에 몸을 맡겨봐",
                    f"{k0}도 좋고 {k1}도 다 좋아라",
                    f"인생 뭐 있나 오늘이 가장 젊은 날이야",
                ]
            if tone == "chanson_poetic":
                return [
                    f"{interj + ', ' if interj else ''}{hook}",
                    f"세 박자 왈츠처럼 맴도는 {k0}의 기억",
                    f"젖은 돌길 위로 흐르는 {josa(k1, '은/는')}",
                    f"오늘 밤도 촛불처럼 아련히 타오르네",
                ]
            if tone == "classical_lyrical":
                return [
                    f"{interj + ' ' if interj else ''}{hook}",
                    f"웅장한 현악의 물결을 타고 번지는 {k0}의 노래",
                    f"시간을 건너 이어지는 {k1}의 영원한 선율아",
                    f"온 우주에 메아리쳐 끝없이 울려 퍼지네",
                ]
            if tone == "modern_pop":
                return [
                    f"Shine on, {hook}",
                    f"빛나는 {k0} 위로 날아올라",
                    f"우리의 {josa(k1, '은/는')} 멈추지 않아",
                    f"밤하늘 끝까지 울려 퍼지게",
                ]
            return [
                f"그대라는 이름의 {hook}",
                f"지친 하루 끝에 기대고 싶은 {k0}",
                f"계절이 변하고 {josa(k2, '이/가')} 흘러도",
                f"내 안의 {josa(k1, '은/는')} 변하지 않을 거야",
            ]

        if role == "post_chorus":
            return [
                f"Oh-oh, {k0} (Yeah, right here)",
                f"멈추지 않는 {k1}의 리듬 속으로",
            ]

        if role == "verse2":
            if tone == "trot_classic":
                return [
                    f"바람 부는 날에도 {josa(k3, '을/를')} 품고서",
                    f"{c1}, 잊지 못해 서성였네",
                    f"정든 사람 목소리 귓가에 맴돌면",
                    f"다시 한 번 꺾어 부르는 내 청춘아",
                ]
            if tone == "chanson_poetic":
                return [
                    f"외투 깃을 세우고 걷던 {k3}의 밤에도",
                    f"{c1}, 찻잔 끝에 식어가네",
                    f"멀어지는 발걸음 뒤로 흐르는 음악처럼",
                    f"우린 아직 그 거리에 서 있는 듯해",
                ]
            if tone == "classical_lyrical":
                return [
                    f"오래된 악보 위에 남겨진 {k3}의 숨결마다",
                    f"{c1}, 첼로의 낮은 울림이 젖어 드네",
                    f"계절이 몇 번을 돌아 다시 찾아온 밤에도",
                    f"우리의 교향곡은 멈추지 않고 이어지네",
                ]
            if tone == "trot_upbeat":
                return [
                    f"어제 일은 잊어라 내일은 더 밝을 테니",
                    f"{c1}, 어깨춤이 덩실덩실",
                    f"이웃사촌 모두 모여 손뼉을 치면서",
                    f"오늘 밤 끝까지 흥을 돋워보자",
                ]
            return [
                f"조금 서툴렀던 어제의 {k3}도",
                f"{c1}, 이제는 웃으며 말해",
                f"수많은 밤을 건너 여기까지 왔으니",
                f"다시 시작할 용기가 생겼어",
            ]

        if role == "bridge":
            if tone == "chanson_poetic":
                return [
                    f"(Spoken quietly) 혹시 그대도 오늘 이 빗소리를 듣고 있나요",
                    f"오래된 LP 판이 돌아가듯 {josa(k0, '은/는')} 다시 깨어나",
                    f"마지막 한 소절까지 온 마음을 담아 노래하네",
                ]
            if tone == "classical_lyrical":
                return [
                    f"(Soaring soprano & cello) 어둠이 깊어질수록 더 찬란히 빛나는 {k0}",
                    f"수백 년을 이어온 선율처럼 {josa(k3, '은/는')} 다시 태어나",
                    f"마지막 악장의 클라이맥스를 향해 날아오르네",
                ]
            if tone == "modern_pop":
                return [
                    f"잠시 멈춰 서서 하늘을 올려다봐",
                    f"어둠이 걷히면 더 눈부실 {k0}",
                    f"지금 이 순간 모든 걸 걸어봐",
                ]
            return [
                f"혹시 다시 흔들리는 날이 와도",
                f"우리 함께 나눴던 {josa(k3, '이/가')} 있잖아",
                f"한 걸음 더 높이 목소리를 높여",
            ]

        return [f"{k0}의 이야기가 이어지네"]

    def generate(
        self,
        story: str,
        genre_input: str = "traditional_trot",
        mood_key: str = "auto",
        vocal_key: str = "female",
        custom_bpm: Optional[int] = None,
        custom_title: Optional[str] = None,
        chord_key: Optional[str] = None,
        memo: str = "",
        seed: Optional[int] = None,
        classical_infusion: bool = False,
    ) -> SongGenerationResult:
        genre_key = self.resolve_genre(genre_input)
        genre = self.config["genres"][genre_key]
        analysis = StoryAnalyzer.analyze(story)
        directives = MemoDirectiveParser.parse(memo)
        rng = random.Random(seed)

        mood_presets = self.config.get("mood_presets", DEFAULT_CONFIG["mood_presets"])
        if mood_key not in mood_presets:
            raise ValueError(f"지원하지 않는 분위기 키입니다: {mood_key}")
        if mood_key == "auto" and directives.mood_override in mood_presets:
            effective_mood = directives.mood_override
        else:
            effective_mood = analysis.detected_mood if mood_key == "auto" else mood_key
        mood_info = mood_presets.get(effective_mood, mood_presets["nostalgic"])

        vocal_presets = self.config.get("vocal_presets", DEFAULT_CONFIG["vocal_presets"])
        effective_vocal_key = directives.vocal_override if directives.vocal_override in vocal_presets else vocal_key
        if effective_vocal_key not in vocal_presets:
            raise ValueError(f"지원하지 않는 보컬 키입니다: {vocal_key}")
        vocal_info = vocal_presets[effective_vocal_key]

        if custom_bpm is not None:
            bpm = custom_bpm
        elif directives.bpm_override is not None:
            bpm = directives.bpm_override
        else:
            bpm = max(40, min(220, genre["default_bpm"] + directives.bpm_delta))

        if not (40 <= bpm <= 220):
            raise ValueError(f"BPM은 40~220 사이의 정수여야 합니다 (입력값: {bpm}).")

        use_classical = bool(classical_infusion or directives.classical_infusion or genre_key == "classical_crossover")
        style_parts: List[str] = list(genre["style_tags"])
        if mood_info["en_tags"]:
            style_parts.insert(1, ", ".join(mood_info["en_tags"][:2]))
        if (classical_infusion or directives.classical_infusion) and genre_key != "classical_crossover":
            style_parts.append("classical crossover arrangement, lush string quartet, expressive solo cello, grand piano arpeggios")
        if directives.vocal_style_notes:
            style_parts.extend(directives.vocal_style_notes)
        style_parts.append(vocal_info["en_tag"])
        style_parts.append(f"{bpm} BPM")
        style_prompt = ", ".join(style_parts)
        if classical_infusion and genre_key != "classical_crossover":
            note_txt = "클래식 현악 앙상블 · 피아노 아르페지오 편곡 가미"
            if note_txt not in directives.applied_summary:
                directives.applied_summary.append(note_txt)

        lyric_blocks: List[str] = []
        lyric_breakdown: List[Dict[str, str]] = []
        replacement_kw = (directives.include_words[0] if directives.include_words else (analysis.keywords[0] if analysis.keywords else "마음"))
        extra_line_inserted = False

        for section in genre["structure"]:
            tag = section["tag"]
            role = section["role"]
            lines = self._build_section_lines(
                role, genre, analysis, rng, directives=directives, vocal_key=effective_vocal_key
            )
            lines = self._apply_exclude_filter(lines, directives.exclude_words, replacement_kw)
            if effective_vocal_key in {"duet_harmony", "duet", "kpop_group_harmony"}:
                lines = self._apply_duet_harmony_formatting(role, lines)

            # 메모에 '추가 가사:'가 있으면 첫 번째 후렴 또는 2절 끝에 자연스럽게 삽입
            if directives.extra_lyric_line and not extra_line_inserted and role in {"chorus", "verse2"}:
                lines.append(directives.extra_lyric_line)
                extra_line_inserted = True

            # 메모에 섹션 강조 지시어가 있으면 메타태그 속성에 반영
            effective_tag = tag
            if effective_vocal_key == "child_adult_dialogue":
                if role in {"verse1", "verse2", "bridge"}:
                    effective_tag = f"{effective_tag} | Child & Adult Dialogue"
                elif role in {"chorus", "post_chorus"}:
                    effective_tag = f"{effective_tag} | Child & Adult Together"
            elif effective_vocal_key == "father_warm_narration":
                if role in {"verse1", "verse2", "bridge"}:
                    effective_tag = f"{effective_tag} | Spoken Word & Warm Fatherly Narration"
                elif role in {"chorus", "post_chorus"}:
                    effective_tag = f"{effective_tag} | Heartfelt Elder Baritone"
            elif effective_vocal_key == "duet_harmony":
                if role in {"verse1", "verse2"}:
                    effective_tag = f"{effective_tag} | Male & Female Call-and-Response"
                elif role in {"chorus", "post_chorus"}:
                    effective_tag = f"{effective_tag} | Male & Female Harmony"
            elif effective_vocal_key == "kpop_group_harmony":
                if role in {"verse1", "verse2"}:
                    effective_tag = f"{effective_tag} | Mixed Group Verse"
                elif role in {"chorus", "post_chorus"}:
                    effective_tag = f"{effective_tag} | Stacked Gang Chorus"
            if role == "verse1" and "intimate_verse1" in directives.section_emphasis and "|" not in effective_tag:
                effective_tag = f"{effective_tag} | Intimate & Soft"
            elif role == "chorus" and "stacked_harmonies" in directives.section_emphasis and "Harmonies" not in effective_tag:
                effective_tag = f"{effective_tag} | Stacked Harmonies"
            elif role in {"bridge", "chorus"} and "key_change" in directives.section_emphasis and "Final" in effective_tag and "Key Change" not in effective_tag:
                effective_tag = f"{effective_tag} | Key Change"

            joined_lines = "\n".join(lines)
            lyric_blocks.append(f"[{effective_tag}]\n{joined_lines}")
            lyric_breakdown.append({
                "section": effective_tag,
                "role": role,
                "lyrics": joined_lines,
            })

        lyrics_with_metatags = "\n\n".join(lyric_blocks)
        title = (custom_title or directives.custom_title or analysis.title_suggestion).strip()
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        chord_options = list(genre.get("chord_progression_options", []))
        selected_chord = genre["chord_progression"]
        if chord_key:
            matched_chord = None
            norm_chord = chord_key.strip().lower()
            for opt in chord_options:
                if opt.get("key", "").lower() == norm_chord or opt.get("label", "").lower() == norm_chord:
                    matched_chord = f"{opt['progression']} ({opt['label']})"
                    break
            if matched_chord is None:
                available_chords = ", ".join(opt["key"] for opt in chord_options) or "없음"
                raise ValueError(f"지원하지 않는 코드 진행 키입니다: '{chord_key}'. 사용 가능: {available_chords}")
            selected_chord = matched_chord

        return SongGenerationResult(
            title=title,
            genre_key=genre_key,
            genre_name=genre["name_ko"],
            mood_label=mood_info["label"],
            vocal_label=vocal_info["label"],
            bpm=bpm,
            time_signature=genre["time_signature"],
            chord_progression=selected_chord,
            vocal_direction=genre["vocal_direction"],
            style_prompt=style_prompt,
            lyrics_with_metatags=lyrics_with_metatags,
            story_analysis=analysis,
            memo=(memo or "").strip(),
            created_at=created_at,
            lyric_breakdown=lyric_breakdown,
            chord_options=chord_options,
            memo_applied_notes=directives.applied_summary,
        )


# ---------------------------------------------------------------------------
# 5. 출력 포매터 (콘솔 / 마크다운 / 곡별 메모 파일 / JSON 저장)
# ---------------------------------------------------------------------------

def _render_memo_block(memo: str) -> str:
    if memo:
        return memo
    return (
        "- [ ] 작사 의도 / 수정할 구절:\n"
        "- [ ] AI 음악 생성 후 보컬·템포 피드백:\n"
        "- [ ] 다음 버전 업데이트 메모:"
    )


def _render_lyric_breakdown_table(breakdown: List[Dict[str, str]]) -> str:
    if not breakdown:
        return "_섹션별 가사 정보가 없습니다._"
    rows = ["| 섹션 (메타태그) | 들어간 가사 내용 |", "| --- | --- |"]
    for item in breakdown:
        sec = item["section"].replace("|", "\\|")
        lyr = item["lyrics"].replace("\n", " / ").replace("|", "\\|")
        rows.append(f"| `[{sec}]` | {lyr} |")
    return "\n".join(rows)


def _render_chord_options_block(options: List[Dict[str, str]]) -> str:
    if not options:
        return ""
    lines = ["", "### 🎹 어울리는 코드 진행 변형 (선택 참고용)", "| 코드 키 | 스타일 | 코드 진행 | 추천 활용 구간/분위기 |", "| --- | --- | --- | --- |"]
    for opt in options:
        lines.append(
            f"| `{opt.get('key', '')}` | {opt.get('label', '')} | `{opt.get('progression', '')}` | {opt.get('usage', '')} |"
        )
    return "\n".join(lines) + "\n"


def format_result_markdown(res: SongGenerationResult) -> str:
    kws = ", ".join(res.story_analysis.keywords)
    memo_text = _render_memo_block(res.memo)
    breakdown_table = _render_lyric_breakdown_table(res.lyric_breakdown)
    chord_options_block = _render_chord_options_block(res.chord_options)
    return (
        f"# 🎵 {res.title}\n\n"
        f"## 1. 곡 기본 정보 & 곡조 가이드\n"
        f"- **생성 일시**: {res.created_at}\n"
        f"- **장르**: {res.genre_name} (`{res.genre_key}`)\n"
        f"- **분위기**: {res.mood_label}\n"
        f"- **보컬 구성**: {res.vocal_label}\n"
        f"- **템포 / 박자**: {res.bpm} BPM / {res.time_signature}\n"
        f"- **추천 코드 진행**: {res.chord_progression}\n"
        f"- **보컬 디렉팅**: {res.vocal_direction}\n"
        f"- **추출된 핵심 키워드**: {kws}\n"
        f"{chord_options_block}\n"
        f"## 2. AI 음악 생성용 Style Prompt (복사용)\n"
        f"```text\n{res.style_prompt}\n```\n\n"
        f"## 3. 정돈된 가사 & 메타태그 (Lyrics Box 복사용)\n"
        f"```text\n{res.lyrics_with_metatags}\n```\n\n"
        f"## 4. 곡 메모 & 들어간 가사 기록 (메모 만들기란)\n"
        f"### 📝 곡 메모\n"
        f"{memo_text}\n\n"
        + (
            "### ✨ 메모가 가사·곡에 실제 반영된 내역\n"
            + "\n".join(f"- {n}" for n in res.memo_applied_notes)
            + "\n\n"
            if res.memo_applied_notes
            else ""
        )
        + 
        f"### 📌 입력한 원본 스토리 / 주제\n"
        f"> {res.story_analysis.raw_story}\n\n"
        f"### 📋 이 곡에 들어간 가사 요약 (섹션별)\n"
        f"{breakdown_table}\n"
    )


def format_memo_markdown(res: SongGenerationResult) -> str:
    """곡마다 생성되는 전용 메모 & 가사 입력 기록 파일 내용을 만듭니다."""
    kws = ", ".join(res.story_analysis.keywords)
    memo_text = _render_memo_block(res.memo)
    breakdown_table = _render_lyric_breakdown_table(res.lyric_breakdown)
    return (
        f"# 📝 곡 메모 & 가사 기록: {res.title}\n\n"
        f"- **생성 일시**: {res.created_at}\n"
        f"- **장르 / 템포**: {res.genre_name} (`{res.genre_key}`) / {res.bpm} BPM\n"
        f"- **분위기 / 보컬**: {res.mood_label} / {res.vocal_label}\n"
        f"- **핵심 키워드**: {kws}\n"
        f"- **핵심 후렴 훅**: {res.story_analysis.core_hook_phrase}\n\n"
        f"## 1. 메모 만들기란\n"
        f"{memo_text}\n\n"
        + (
            "### ✨ 메모 반영 내역 (이 메모에 의해 달라진 요소)\n"
            + "\n".join(f"- {n}" for n in res.memo_applied_notes)
            + "\n\n"
            if res.memo_applied_notes
            else ""
        )
        + 
        f"## 2. 입력한 원본 주제 / 스토리\n"
        f"> {res.story_analysis.raw_story}\n\n"
        f"## 3. 무엇을 넣었나 — 섹션별 들어간 가사 기록\n"
        f"{breakdown_table}\n\n"
        f"## 4. 전체 가사 및 Style Prompt 백업\n"
        f"**Style Prompt:**\n"
        f"```text\n{res.style_prompt}\n```\n\n"
        f"**Lyrics:**\n"
        f"```text\n{res.lyrics_with_metatags}\n```\n"
    )


def save_result(
    res: SongGenerationResult,
    output_path: Path,
    save_memo_file: bool = True,
) -> Tuple[Path, Optional[Path]]:
    """
    생성된 곡 결과를 저장하고, save_memo_file=True인 경우
    해당 곡에 들어간 가사와 메모를 담은 전용 메모 파일(`*_memo.md`)도 함께 저장합니다.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.suffix.lower() == ".json":
        payload = {
            "title": res.title,
            "created_at": res.created_at,
            "genre_key": res.genre_key,
            "genre_name": res.genre_name,
            "mood_label": res.mood_label,
            "vocal_label": res.vocal_label,
            "bpm": res.bpm,
            "time_signature": res.time_signature,
            "chord_progression": res.chord_progression,
            "vocal_direction": res.vocal_direction,
            "style_prompt": res.style_prompt,
            "lyrics_with_metatags": res.lyrics_with_metatags,
            "keywords": res.story_analysis.keywords,
            "raw_story": res.story_analysis.raw_story,
            "memo": res.memo,
            "lyric_breakdown": res.lyric_breakdown,
        }
        output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        output_path.write_text(format_result_markdown(res), encoding="utf-8")

    memo_path: Optional[Path] = None
    if save_memo_file:
        stem = output_path.stem
        memo_name = f"{stem}.md" if stem.endswith("_memo") else f"{stem}_memo.md"
        memo_path = output_path.with_name(memo_name)
        if memo_path != output_path:
            memo_path.write_text(format_memo_markdown(res), encoding="utf-8")

    return output_path, memo_path


def append_memo_log(res: SongGenerationResult, log_path: Path) -> Path:
    """여러 곡의 메모와 들어간 가사를 하나의 누적 메모장 파일에 이어 씁니다."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    entry = "\n---\n\n" + format_memo_markdown(res)
    if log_path.exists():
        existing = log_path.read_text(encoding="utf-8")
        log_path.write_text(existing.rstrip() + "\n" + entry, encoding="utf-8")
    else:
        header = "# 📚 쿠글 음악 생성기 — 누적 곡 메모장\n"
        log_path.write_text(header + entry, encoding="utf-8")
    return log_path



# ---------------------------------------------------------------------------
# 5.5. 내장 오디오 반주 합성기 (WAV 생성 및 OS 직접 재생)
# ---------------------------------------------------------------------------

NOTE_SEMITONES: Dict[str, int] = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8,
    "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11,
}


def midi_to_hz(midi_note: int) -> float:
    return 440.0 * (2.0 ** ((midi_note - 69) / 12.0))


def parse_chord_symbol(symbol: str) -> Tuple[int, List[int]]:
    """코드 기호(예: Am, Dm7, G/B, Bm7b5, Cmaj7)를 (베이스 MIDI, 구성음 MIDI 리스트)로 변환합니다."""
    clean = symbol.strip()
    if "/" in clean:
        main_part, bass_part = clean.split("/", 1)
    else:
        main_part, bass_part = clean, ""

    m = re.match(r"^([A-G][#b]?)(.*)$", main_part.strip())
    if not m:
        return 45, [57, 60, 64]

    root_name, quality = m.group(1), m.group(2).lower()
    root_pc = NOTE_SEMITONES.get(root_name, 9)

    if quality.startswith(("m7b5", "ø")):
        intervals = [0, 3, 6, 10]
    elif quality.startswith("mmaj7"):
        intervals = [0, 3, 7, 11]
    elif quality.startswith("maj7"):
        intervals = [0, 4, 7, 11]
    elif quality.startswith("m7"):
        intervals = [0, 3, 7, 10]
    elif quality.startswith("m6"):
        intervals = [0, 3, 7, 9]
    elif quality.startswith("m"):
        intervals = [0, 3, 7]
    elif quality.startswith("7"):
        intervals = [0, 4, 7, 10]
    elif quality.startswith("6"):
        intervals = [0, 4, 7, 9]
    elif quality.startswith("dim"):
        intervals = [0, 3, 6]
    else:
        intervals = [0, 4, 7]

    bass_pc = NOTE_SEMITONES.get(bass_part.strip(), root_pc) if bass_part else root_pc
    bass_midi = 36 + bass_pc
    if bass_midi < 40:
        bass_midi += 12

    chord_base = 60 + root_pc
    if chord_base > 67:
        chord_base -= 12
    chord_midis = [chord_base + iv for iv in intervals]
    return bass_midi, chord_midis


def extract_chords_from_progression(progression_text: str) -> List[str]:
    """코드 진행 문자열에서 실제 코드 기호 리스트를 추출합니다."""
    paren_matches = re.findall(r"\(([A-G][#b]?[^)]*)\)", progression_text or "")
    for candidate in paren_matches:
        tokens = [
            t.strip()
            for t in re.split(r"\s*-\s*|\s*→\s*", candidate)
            if re.match(r"^[A-G][#b]?", t.strip())
        ]
        if len(tokens) >= 2:
            return tokens

    tokens = [
        t.strip()
        for t in re.split(r"\s*-\s*|\s*→\s*", progression_text or "")
        if re.match(r"^[A-G][#b]?", t.strip())
    ]
    if len(tokens) >= 2:
        return tokens
    return ["Am", "Dm", "E7", "Am"]



# ---------------------------------------------------------------------------
# 5-1. 오프라인 한국어 음절 포먼트 보컬 & 스테레오 마스터링 합성 엔진 (v1.0.0)
# ---------------------------------------------------------------------------

class VocalLyricsSynthesizer:
    """외부 TTS/인터넷 없이 한글 음절을 포먼트 모음 + 멜로디로 합성합니다."""

    VOWEL_FORMANTS: Dict[int, Tuple[float, float]] = {
        0: (730.0, 1090.0),   # ㅏ
        1: (660.0, 1720.0),   # ㅐ
        2: (700.0, 1220.0),   # ㅑ
        3: (640.0, 1780.0),   # ㅒ
        4: (640.0, 1190.0),   # ㅓ
        5: (530.0, 1840.0),   # ㅔ
        6: (600.0, 1300.0),   # ㅕ
        7: (520.0, 1860.0),   # ㅖ
        8: (460.0, 800.0),    # ㅗ
        9: (620.0, 1050.0),   # ㅘ
        10: (580.0, 1550.0),  # ㅙ
        11: (480.0, 1500.0),  # ㅚ
        12: (450.0, 860.0),   # ㅛ
        13: (320.0, 870.0),   # ㅜ
        14: (540.0, 1100.0),  # ㅝ
        15: (500.0, 1650.0),  # ㅞ
        16: (340.0, 1650.0),  # ㅟ
        17: (330.0, 950.0),   # ㅠ
        18: (380.0, 1380.0),  # ㅡ
        19: (340.0, 1950.0),  # ㅢ
        20: (280.0, 2250.0),  # ㅣ
    }

    @classmethod
    def extract_singable_syllables(cls, lyrics_with_metatags: str) -> List[str]:
        """메타태그와 지시문을 제외하고 실제 가사 음절/쉼표 목록을 추출합니다."""
        syllables: List[str] = []
        for raw_line in (lyrics_with_metatags or "").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("[") or line.startswith("(Instrumental") or line.startswith("(Gentle"):
                continue
            line = re.sub(r"\([^)]*\)", "", line).strip()
            if not line:
                continue
            for ch in line:
                if 0xAC00 <= ord(ch) <= 0xD7A3:
                    syllables.append(ch)
                elif ch in (",", ".", "…", "!", "?"):
                    syllables.append("_")
            syllables.append("_")
        return syllables or list("라라라_사랑의_노래_")

    @classmethod
    def render_vocal_events(
        cls,
        res: SongGenerationResult,
        parsed_chords: List[Tuple[int, List[int]]],
        bars: int,
        beats_per_bar: int,
        beat_sec: float,
    ) -> List[Tuple[float, float, float, float, float, float, float]]:
        """보컬 음절 이벤트 (start_sec, dur_sec, f0, f1, f2, breath_amp, pan)을 생성합니다."""
        syllables = cls.extract_singable_syllables(res.lyrics_with_metatags)
        if not syllables:
            return []

        label = res.vocal_label or ""
        sp_low = res.style_prompt.lower()
        is_child_adult = ("어린이" in label) or ("child soprano" in sp_low)
        is_father_narration = ("아버지" in label) or ("fatherly spoken-word" in sp_low)
        is_duet_harmony = (not is_child_adult) and (("듀엣" in label) or ("duet" in sp_low) or ("혼성" in label) or ("mixed group" in sp_low))
        is_male_only = (not is_child_adult) and (not is_duet_harmony) and (
            is_father_narration or ("남성" in label) or ("male" in sp_low)
        )
        base_shift = -9 if is_father_narration else (-7 if is_male_only else 5)

        bar_sec = beat_sec * beats_per_bar
        intro_bars = 2 if bars >= 8 else 0
        slot_sec = beat_sec * 0.5
        cur_time = intro_bars * bar_sec
        end_limit = (bars - 0.5) * bar_sec

        events: List[Tuple[float, float, float, float, float, float, float]] = []
        syl_idx = 0
        while cur_time < end_limit:
            ch = syllables[syl_idx % len(syllables)]
            syl_idx += 1
            if ch == "_":
                cur_time += slot_sec * 0.85
                continue

            bar_idx = min(bars - 1, int(cur_time // bar_sec))
            _, chord_midis = parsed_chords[bar_idx % len(parsed_chords)]
            dur = min(slot_sec * 0.92, end_limit - cur_time)
            if dur <= 0.03:
                break

            code = ord(ch) - 0xAC00
            jung = (code // 28) % 21
            cho = code // (21 * 28)
            base_f1, base_f2 = cls.VOWEL_FORMANTS.get(jung, (500.0, 1400.0))
            breath_amp = 0.028 if cho in (2, 12, 14, 18) else 0.010

            if is_child_adult:
                # 2마디 교대 대화형 + 8마디마다 함께 부르는 후렴 구간
                cycle_pos = bar_idx % 8
                is_together = (cycle_pos >= 6) or (bars >= 16 and bar_idx >= bars - 4)
                is_child_turn = (cycle_pos // 2) % 2 == 0
                if is_together:
                    # 어른(좌) + 어린이(우, 옥타브 위) 함께 화음
                    adult_midi = chord_midis[syl_idx % len(chord_midis)] - 7
                    while adult_midi < 45:
                        adult_midi += 12
                    while adult_midi > 67:
                        adult_midi -= 12
                    child_midi = adult_midi + 12
                    events.append((cur_time, dur, midi_to_hz(adult_midi), base_f1 * 0.90, base_f2 * 0.88, breath_amp * 0.8, -0.22))
                    events.append((cur_time, dur, midi_to_hz(child_midi), base_f1 * 1.22, base_f2 * 1.24, breath_amp * 0.9, 0.22))
                elif is_child_turn:
                    child_midi = chord_midis[syl_idx % len(chord_midis)] + 10
                    while child_midi < 60:
                        child_midi += 12
                    while child_midi > 84:
                        child_midi -= 12
                    events.append((cur_time, dur, midi_to_hz(child_midi), base_f1 * 1.22, base_f2 * 1.24, breath_amp * 1.1, 0.20))
                else:
                    adult_midi = chord_midis[syl_idx % len(chord_midis)] - 7
                    while adult_midi < 45:
                        adult_midi += 12
                    while adult_midi > 67:
                        adult_midi -= 12
                    events.append((cur_time, dur, midi_to_hz(adult_midi), base_f1 * 0.90, base_f2 * 0.88, breath_amp * 0.8, -0.20))
            elif is_duet_harmony:
                # 2마디 교창 후 후렴(cycle 4~7)에서 남녀 3도/옥타브 하모니 동시 가창
                cycle_pos = bar_idx % 8
                if cycle_pos >= 4:
                    male_midi = chord_midis[syl_idx % len(chord_midis)] - 7
                    while male_midi < 46:
                        male_midi += 12
                    while male_midi > 67:
                        male_midi -= 12
                    female_midi = chord_midis[(syl_idx + 1) % len(chord_midis)] + 5
                    while female_midi < 60:
                        female_midi += 12
                    while female_midi > 81:
                        female_midi -= 12
                    events.append((cur_time, dur, midi_to_hz(male_midi), base_f1 * 0.92, base_f2 * 0.90, breath_amp * 0.8, -0.20))
                    events.append((cur_time, dur, midi_to_hz(female_midi), base_f1, base_f2, breath_amp * 0.9, 0.20))
                elif (cycle_pos // 2) % 2 == 0:
                    male_midi = chord_midis[syl_idx % len(chord_midis)] - 7
                    while male_midi < 46:
                        male_midi += 12
                    while male_midi > 67:
                        male_midi -= 12
                    events.append((cur_time, dur, midi_to_hz(male_midi), base_f1 * 0.92, base_f2 * 0.90, breath_amp, -0.18))
                else:
                    female_midi = chord_midis[syl_idx % len(chord_midis)] + 5
                    while female_midi < 57:
                        female_midi += 12
                    while female_midi > 79:
                        female_midi -= 12
                    events.append((cur_time, dur, midi_to_hz(female_midi), base_f1, base_f2, breath_amp, 0.18))
            else:
                note_midi = chord_midis[syl_idx % len(chord_midis)] + base_shift
                min_midi = 42 if is_father_narration else 48
                max_midi = 62 if is_father_narration else 79
                while note_midi < min_midi:
                    note_midi += 12
                while note_midi > max_midi:
                    note_midi -= 12
                if is_father_narration:
                    f1, f2 = base_f1 * 0.85, base_f2 * 0.84
                elif is_male_only:
                    f1, f2 = base_f1 * 0.92, base_f2 * 0.90
                else:
                    f1, f2 = base_f1, base_f2
                events.append((cur_time, dur, midi_to_hz(note_midi), f1, f2, breath_amp, 0.0))

            cur_time += slot_sec

        return events


class BackingTrackSynthesizer:
    """44.1kHz 스테레오 · 리버브 · 마스터링 리미터를 지원하는 고음질 반주/트랙 합성 엔진."""

    SAMPLE_RATE = 44100
    FAST_SAMPLE_RATE = 22050
    CHANNELS = 2
    MIN_DURATION_SEC = 180
    MAX_DURATION_SEC = 300

    @classmethod
    def parse_duration_seconds(cls, raw: Any, clamp_song_range: bool = True) -> int:
        """초('180'), 분('3m', '3.5분'), 'mm:ss'('4:30')를 초 단위로 변환합니다."""
        if raw is None:
            return cls.MIN_DURATION_SEC
        if isinstance(raw, (int, float)):
            sec = int(round(float(raw)))
        else:
            text = str(raw).strip().lower()
            if not text:
                return cls.MIN_DURATION_SEC
            if ":" in text:
                parts = text.split(":", 1)
                sec = int(parts[0]) * 60 + int(float(parts[1]))
            elif text.endswith(("분", "m", "min")):
                num = re.sub(r"(분|min|m)$", "", text).strip()
                sec = int(round(float(num) * 60.0))
            elif text.endswith(("초", "s", "sec")):
                num = re.sub(r"(초|sec|s)$", "", text).strip()
                sec = int(round(float(num)))
            else:
                val = float(text)
                sec = int(round(val * 60.0)) if val <= 10 else int(round(val))
        if clamp_song_range:
            return max(cls.MIN_DURATION_SEC, min(cls.MAX_DURATION_SEC, sec))
        return max(10, sec)

    @classmethod
    def calculate_bars_for_duration(cls, res: SongGenerationResult, duration_sec: int) -> int:
        """곡의 BPM과 박자에 맞춰 목표 시간(3분~5분)에 해당하는 마디 수를 계산합니다."""
        bpm = max(48, min(180, int(res.bpm)))
        beat_sec = 60.0 / bpm
        is_waltz = ("3/4" in res.time_signature) or (res.genre_key == "french_chanson")
        beats_per_bar = 3 if is_waltz else 4
        bar_sec = beat_sec * beats_per_bar
        target_music_sec = max(10.0, float(duration_sec) - 1.4)
        return max(4, int(round(target_music_sec / bar_sec)))

    TRACK_LABELS: Dict[str, str] = {
        "tempo": "템포 · 코드 반주 트랙 (TEMPO TRACK)",
        "lyrics": "가사 보컬 가이드 트랙 (LYRICS VOCAL TRACK)",
        "full": "실제 음악 합본 트랙 (FULL STUDIO MIX)",
    }

    @staticmethod
    def _pan_gains(pan: float) -> Tuple[float, float]:
        """Constant-power 스테레오 패닝 게인 (-1.0=좌, 0.0=중앙, +1.0=우)."""
        clamped = max(-1.0, min(1.0, pan))
        angle = (clamped + 1.0) * (math.pi * 0.25)
        return math.cos(angle), math.sin(angle)

    @classmethod
    def _add_voice_numpy(
        cls,
        left: Any,
        right: Any,
        sr: int,
        start_sec: float,
        dur_sec: float,
        freq: float,
        amp: float,
        timbre: str = "piano",
        pan: float = 0.0,
    ) -> None:
        start_idx = max(0, int(start_sec * sr))
        n_samples = int(dur_sec * sr)
        end_idx = min(len(left), start_idx + n_samples)
        if end_idx <= start_idx:
            return

        t = np.arange(end_idx - start_idx, dtype=np.float64) / sr
        two_pi_f = 2.0 * math.pi * freq

        if timbre == "bass":
            env = np.minimum(1.0, t / 0.012) * np.exp(-3.1 * t)
            sig = (
                0.72 * np.sin(two_pi_f * t)
                + 0.22 * np.sin(2.0 * two_pi_f * t)
                + 0.06 * np.sin(3.0 * two_pi_f * t) * np.exp(-8.0 * t)
            )
        elif timbre == "accordion":
            attack = np.minimum(1.0, t / 0.038)
            release = np.minimum(1.0, np.maximum(0.0, (dur_sec - t) / 0.065))
            vib = 1.0 + 0.0038 * np.sin(2.0 * math.pi * 5.2 * t)
            phase1 = two_pi_f * vib * t
            phase2 = two_pi_f * 1.0018 * vib * t  # 파리 뮤제트 듀얼 리드 디튠
            env = attack * release
            sig = (
                0.42 * np.sin(phase1)
                + 0.34 * np.sin(phase2)
                + 0.16 * np.sin(2.0 * phase1)
                + 0.08 * np.sin(3.0 * phase1)
            )
        elif timbre == "synth":
            env = np.minimum(1.0, t / 0.010) * np.exp(-2.4 * t)
            sig = (
                0.55 * np.sin(two_pi_f * t)
                + 0.25 * np.sin(2.0 * two_pi_f * 1.002 * t)
                + 0.12 * np.tanh(2.2 * np.sin(two_pi_f * t))
            )
        elif timbre == "strings":
            att = np.minimum(1.0, t / 0.085)
            rel = np.minimum(1.0, np.maximum(0.0, (dur_sec - t) / 0.14))
            vib = 1.0 + 0.0042 * np.sin(2.0 * math.pi * 5.6 * t)
            env = att * rel
            p1 = two_pi_f * vib * t
            sig = (
                0.44 * np.sin(p1)
                + 0.28 * np.sin(p1 * 1.0024)
                + 0.16 * np.sin(2.0 * p1)
                + 0.08 * np.sin(3.0 * p1)
                + 0.04 * np.sin(4.0 * p1)
            )
        else:  # piano (해머 트랜지언트 + 배음 감쇠)
            env = np.minimum(1.0, t / 0.008) * np.exp(-3.4 * t)
            hammer = 0.08 * np.exp(-55.0 * t) * np.sin(2.0 * math.pi * min(freq * 4.0, 4200.0) * t)
            sig = (
                0.66 * np.sin(two_pi_f * t)
                + 0.22 * np.sin(2.0 * two_pi_f * t) * np.exp(-1.2 * t)
                + 0.08 * np.sin(3.0 * two_pi_f * t) * np.exp(-2.5 * t)
                + 0.04 * np.sin(4.0 * two_pi_f * t) * np.exp(-4.0 * t)
                + hammer
            )

        wave_seg = (amp * env) * sig
        gl, gr = cls._pan_gains(pan)
        left[start_idx:end_idx] += wave_seg * gl
        right[start_idx:end_idx] += wave_seg * gr

    @classmethod
    def _add_voice_py(
        cls,
        left: List[float],
        right: List[float],
        sr: int,
        start_sec: float,
        dur_sec: float,
        freq: float,
        amp: float,
        timbre: str = "piano",
        pan: float = 0.0,
    ) -> None:
        start_idx = max(0, int(start_sec * sr))
        n_samples = int(dur_sec * sr)
        end_idx = min(len(left), start_idx + n_samples)
        if end_idx <= start_idx:
            return

        two_pi_f = 2.0 * math.pi * freq
        gl, gr = cls._pan_gains(pan)
        inv_sr = 1.0 / sr
        sin = math.sin
        exp = math.exp

        for idx in range(start_idx, end_idx):
            t = (idx - start_idx) * inv_sr
            if timbre == "bass":
                env = min(1.0, t / 0.012) * exp(-3.1 * t)
                sig = 0.72 * sin(two_pi_f * t) + 0.22 * sin(2.0 * two_pi_f * t)
            elif timbre == "accordion":
                att = min(1.0, t / 0.038)
                rel = min(1.0, max(0.0, (dur_sec - t) / 0.065))
                vib = 1.0 + 0.0038 * sin(32.67256 * t)
                env = att * rel
                p1 = two_pi_f * vib * t
                sig = 0.42 * sin(p1) + 0.34 * sin(p1 * 1.0018) + 0.16 * sin(2.0 * p1) + 0.08 * sin(3.0 * p1)
            elif timbre == "synth":
                env = min(1.0, t / 0.010) * exp(-2.4 * t)
                sig = 0.55 * sin(two_pi_f * t) + 0.25 * sin(2.0 * two_pi_f * t) + 0.12 * math.tanh(2.2 * sin(two_pi_f * t))
            elif timbre == "strings":
                att = min(1.0, t / 0.085)
                rel = min(1.0, max(0.0, (dur_sec - t) / 0.14))
                vib = 1.0 + 0.0042 * sin(35.1858 * t)
                env = att * rel
                p1 = two_pi_f * vib * t
                sig = 0.44 * sin(p1) + 0.28 * sin(p1 * 1.0024) + 0.16 * sin(2.0 * p1) + 0.08 * sin(3.0 * p1)
            else:
                env = min(1.0, t / 0.008) * exp(-3.4 * t)
                sig = 0.68 * sin(two_pi_f * t) + 0.22 * sin(2.0 * two_pi_f * t) + 0.10 * sin(3.0 * two_pi_f * t)
            val = amp * env * sig
            left[idx] += val * gl
            right[idx] += val * gr

    @classmethod
    def _add_percussion(
        cls,
        left: Any,
        right: Any,
        sr: int,
        start_sec: float,
        kind: str,
        rng: random.Random,
        amp: float = 0.16,
        pan: float = 0.0,
        use_numpy: bool = True,
    ) -> None:
        start_idx = max(0, int(start_sec * sr))
        dur = 0.14 if kind == "kick" else 0.095
        end_idx = min(len(left), start_idx + int(dur * sr))
        if end_idx <= start_idx:
            return
        gl, gr = cls._pan_gains(pan)

        if use_numpy:
            t = np.arange(end_idx - start_idx, dtype=np.float64) / sr
            if kind == "kick":
                f_inst = 112.0 * np.exp(-19.0 * t) + 45.0
                env = np.exp(-20.0 * t)
                seg = amp * env * np.sin(2.0 * math.pi * f_inst * t)
            else:
                np_rng = np.random.default_rng(rng.randint(0, 2**31 - 1))
                noise = np_rng.uniform(-1.0, 1.0, size=len(t))
                # 브러시 고역대 질감을 살리기 위한 차분 필터
                filtered = np.diff(noise, prepend=0.0) * 0.65
                env = np.exp(-26.0 * t)
                seg = (amp * 0.42) * env * filtered
            left[start_idx:end_idx] += seg * gl
            right[start_idx:end_idx] += seg * gr
        else:
            inv_sr = 1.0 / sr
            for idx in range(start_idx, end_idx):
                t = (idx - start_idx) * inv_sr
                if kind == "kick":
                    f_inst = 112.0 * math.exp(-19.0 * t) + 45.0
                    val = amp * math.exp(-20.0 * t) * math.sin(2.0 * math.pi * f_inst * t)
                else:
                    val = (amp * 0.35) * math.exp(-26.0 * t) * rng.uniform(-1.0, 1.0)
                left[idx] += val * gl
                right[idx] += val * gr

    @classmethod
    def _add_tempo_click(
        cls,
        left: Any,
        right: Any,
        sr: int,
        start_sec: float,
        accent: bool = False,
        use_numpy: bool = True,
    ) -> None:
        start_idx = max(0, int(start_sec * sr))
        dur = 0.045
        end_idx = min(len(left), start_idx + int(dur * sr))
        if end_idx <= start_idx:
            return
        freq = 1280.0 if accent else 860.0
        amp = 0.13 if accent else 0.075
        if use_numpy:
            t = np.arange(end_idx - start_idx, dtype=np.float64) / sr
            seg = amp * np.exp(-75.0 * t) * np.sin(2.0 * math.pi * freq * t)
            left[start_idx:end_idx] += seg * 0.707
            right[start_idx:end_idx] += seg * 0.707
        else:
            inv_sr = 1.0 / sr
            for idx in range(start_idx, end_idx):
                t = (idx - start_idx) * inv_sr
                val = amp * math.exp(-75.0 * t) * math.sin(2.0 * math.pi * freq * t) * 0.707
                left[idx] += val
                right[idx] += val

    @classmethod
    def _render_vocal_events(
        cls,
        left: Any,
        right: Any,
        sr: int,
        events: List[Tuple[float, float, float, float, float, float, float]],
        vocal_gain: float,
        use_numpy: bool = True,
    ) -> None:
        total_samples = len(left)
        if use_numpy:
            for start_sec, dur, f0, f1, f2, breath_amp, pan in events:
                start_idx = max(0, int(start_sec * sr))
                n_samp = int(dur * sr)
                end_idx = min(total_samples, start_idx + n_samp)
                if end_idx <= start_idx:
                    continue
                l_gain, r_gain = cls._pan_gains(pan)
                t = np.arange(end_idx - start_idx, dtype=np.float64) / sr
                att = np.minimum(1.0, t / 0.018)
                rel = np.minimum(1.0, np.maximum(0.0, (dur - t) / 0.035))
                env = att * rel
                vib = 1.0 + 0.0055 * np.sin(2.0 * math.pi * 5.4 * t)
                f0_phase = 2.0 * math.pi * f0 * vib * t
                glottal = 0.52 * np.sin(f0_phase) + 0.24 * np.sin(2.0 * f0_phase)
                carrier = np.sin(2.0 * math.pi * f0 * t)
                formant_sig = (
                    0.22 * np.sin(2.0 * math.pi * f1 * t) * carrier
                    + 0.14 * np.sin(2.0 * math.pi * f2 * t) * carrier
                )
                consonant = breath_amp * np.exp(-45.0 * t) * np.sin(2.0 * math.pi * 2400.0 * t)
                seg = (0.34 * env * (glottal + formant_sig) + consonant) * vocal_gain
                left[start_idx:end_idx] += seg * l_gain
                right[start_idx:end_idx] += seg * r_gain
        else:
            inv_sr = 1.0 / sr
            for start_sec, dur, f0, f1, f2, breath_amp, pan in events:
                start_idx = max(0, int(start_sec * sr))
                end_idx = min(total_samples, start_idx + int(dur * sr))
                l_gain, r_gain = cls._pan_gains(pan)
                for idx in range(start_idx, end_idx):
                    t = (idx - start_idx) * inv_sr
                    env = min(1.0, t / 0.018) * min(1.0, max(0.0, (dur - t) / 0.035))
                    vib = 1.0 + 0.0055 * math.sin(33.9292 * t)
                    glottal = 0.52 * math.sin(2.0 * math.pi * f0 * vib * t) + 0.24 * math.sin(4.0 * math.pi * f0 * vib * t)
                    carrier = math.sin(2.0 * math.pi * f0 * t)
                    formant_sig = 0.22 * math.sin(2.0 * math.pi * f1 * t) * carrier + 0.14 * math.sin(2.0 * math.pi * f2 * t) * carrier
                    consonant = breath_amp * math.exp(-45.0 * t) * math.sin(15079.64 * t)
                    val = (0.34 * env * (glottal + formant_sig) + consonant) * vocal_gain
                    left[idx] += val * l_gain
                    right[idx] += val * r_gain

    @classmethod
    def _apply_stereo_reverb_and_master(
        cls,
        left: Any,
        right: Any,
        sr: int,
        wet_mix: float = 0.16,
        use_numpy: bool = True,
    ) -> bytes:
        """4-탭 스테레오 룸 리버브 + 아날로그 웜스 + -1.0 dBFS 피크 리미터를 적용해 WAV 바이트를 반환합니다."""
        total_samples = len(left)
        fade_len = min(total_samples, int(1.2 * sr))

        if use_numpy:
            wet_l = np.zeros(total_samples, dtype=np.float64)
            wet_r = np.zeros(total_samples, dtype=np.float64)
            taps_l = [(0.023, 0.34), (0.037, 0.25), (0.053, 0.18), (0.079, 0.12)]
            taps_r = [(0.029, 0.34), (0.043, 0.25), (0.061, 0.18), (0.089, 0.12)]
            for d_sec, gain in taps_l:
                d = int(d_sec * sr)
                if 0 < d < total_samples:
                    wet_l[d:] += left[:-d] * gain + right[:-d] * (gain * 0.28)
            for d_sec, gain in taps_r:
                d = int(d_sec * sr)
                if 0 < d < total_samples:
                    wet_r[d:] += right[:-d] * gain + left[:-d] * (gain * 0.28)

            mix_l = left * (1.0 - wet_mix * 0.35) + wet_l * wet_mix
            mix_r = right * (1.0 - wet_mix * 0.35) + wet_r * wet_mix

            # 부드러운 페이드 아웃
            if fade_len > 0:
                fade_curve = np.linspace(1.0, 0.0, fade_len, dtype=np.float64)
                mix_l[-fade_len:] *= fade_curve
                mix_r[-fade_len:] *= fade_curve

            # 아날로그 웜스(Soft Saturation) + -1.0 dBFS 피크 노멀라이제이션
            mix_l = np.tanh(mix_l * 1.12)
            mix_r = np.tanh(mix_r * 1.12)
            peak = max(float(np.max(np.abs(mix_l))), float(np.max(np.abs(mix_r))), 1e-6)
            scale = 0.891 / peak
            interleaved = np.empty(total_samples * 2, dtype=np.int16)
            interleaved[0::2] = np.clip(mix_l * scale * 32767.0, -32767, 32767).astype(np.int16)
            interleaved[1::2] = np.clip(mix_r * scale * 32767.0, -32767, 32767).astype(np.int16)
            pcm_bytes = interleaved.tobytes()
        else:
            d1, d2 = int(0.029 * sr), int(0.053 * sr)
            mix_l = list(left)
            mix_r = list(right)
            for i in range(d2, total_samples):
                mix_l[i] += wet_mix * (0.35 * left[i - d1] + 0.20 * right[i - d2])
                mix_r[i] += wet_mix * (0.35 * right[i - d1] + 0.20 * left[i - d2])
            for i in range(max(0, total_samples - fade_len), total_samples):
                f = (total_samples - i) / max(1, fade_len)
                mix_l[i] *= f
                mix_r[i] *= f
            peak = max(max((abs(x) for x in mix_l), default=1.0), max((abs(x) for x in mix_r), default=1.0), 1e-6)
            scale = 0.891 / peak
            pcm = bytearray(total_samples * 4)
            pack_into = struct.pack_into
            for i in range(total_samples):
                vl = max(-32767, min(32767, int(math.tanh(mix_l[i] * 1.12) * scale * 32767)))
                vr = max(-32767, min(32767, int(math.tanh(mix_r[i] * 1.12) * scale * 32767)))
                pack_into("<hh", pcm, i * 4, vl, vr)
            pcm_bytes = bytes(pcm)

        bio = io.BytesIO()
        with wave.open(bio, "wb") as wf:
            wf.setnchannels(cls.CHANNELS)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm_bytes)
        return bio.getvalue()

    @classmethod
    def synthesize_bytes(
        cls,
        res: SongGenerationResult,
        bars: int = 16,
        track_mode: str = "full",
        quality: str = "studio",
    ) -> bytes:
        """SongGenerationResult를 기반으로 44.1kHz 스테레오 WAV 바이트를 생성합니다."""
        mode = (track_mode or "full").strip().lower()
        if mode not in {"tempo", "lyrics", "full"}:
            raise ValueError("track_mode는 'tempo', 'lyrics', 'full' 중 하나여야 합니다.")

        sr = cls.SAMPLE_RATE if (quality or "studio").lower() == "studio" else cls.FAST_SAMPLE_RATE
        use_numpy = HAS_NUMPY

        bpm = max(48, min(180, int(res.bpm)))
        beat_sec = 60.0 / bpm
        is_classical = (
            res.genre_key == "classical_crossover"
            or "classical crossover" in res.style_prompt.lower()
            or "string quartet" in res.style_prompt.lower()
        )
        is_waltz = (
            ("3/4" in res.time_signature and res.genre_key != "classical_crossover")
            or (res.genre_key == "french_chanson")
            or (res.genre_key == "classical_crossover" and "3/4" in res.chord_progression)
            or (res.genre_key == "classical_crossover" and "A7" in res.chord_progression and "Dm" in res.chord_progression)
        )
        beats_per_bar = 3 if is_waltz else 4
        bar_sec = beat_sec * beats_per_bar
        total_sec = bars * bar_sec + 1.4
        total_samples = int(total_sec * sr)

        if use_numpy:
            left = np.zeros(total_samples, dtype=np.float64)
            right = np.zeros(total_samples, dtype=np.float64)
            add_voice = cls._add_voice_numpy
        else:
            left = [0.0] * total_samples
            right = [0.0] * total_samples
            add_voice = cls._add_voice_py

        rng = random.Random(42)
        chords = extract_chords_from_progression(res.chord_progression)
        parsed_chords = [parse_chord_symbol(c) for c in chords]

        lead_timbre = (
            "strings"
            if res.genre_key == "classical_crossover"
            else (
                "accordion"
                if res.genre_key in {"french_chanson", "traditional_trot"}
                else ("synth" if res.genre_key == "kpop_dance" else "piano")
            )
        )

        if mode in {"tempo", "full"}:
            for bar in range(bars):
                bass_midi, chord_midis = parsed_chords[bar % len(parsed_chords)]
                bar_start = bar * bar_sec

                if mode == "tempo":
                    for b in range(beats_per_bar):
                        cls._add_tempo_click(left, right, sr, bar_start + b * beat_sec, accent=(b == 0), use_numpy=use_numpy)

                if is_waltz:
                    add_voice(left, right, sr, bar_start, beat_sec * 1.15, midi_to_hz(bass_midi), 0.30, "bass", 0.0)
                    cls._add_percussion(left, right, sr, bar_start, "kick", rng, 0.14, 0.0, use_numpy=use_numpy)
                    for b in (1, 2):
                        t_b = bar_start + b * beat_sec
                        cls._add_percussion(left, right, sr, t_b, "brush", rng, 0.09, -0.18 if b == 1 else 0.18, use_numpy=use_numpy)
                        for cm in chord_midis[:3]:
                            add_voice(left, right, sr, t_b, beat_sec * 0.72, midi_to_hz(cm), 0.10, "piano", -0.25)
                elif res.genre_key in {"traditional_trot", "dance_trot", "kpop_dance"}:
                    for b in range(4):
                        t_b = bar_start + b * beat_sec
                        if b % 2 == 0:
                            add_voice(
                                left, right, sr, t_b, beat_sec * 0.85,
                                midi_to_hz(bass_midi if b == 0 else bass_midi + 7),
                                0.28, "bass", 0.0,
                            )
                            cls._add_percussion(left, right, sr, t_b, "kick", rng, 0.16, 0.0, use_numpy=use_numpy)
                        else:
                            cls._add_percussion(left, right, sr, t_b, "brush", rng, 0.12, 0.16, use_numpy=use_numpy)
                            for cm in chord_midis[:3]:
                                add_voice(left, right, sr, t_b, beat_sec * 0.65, midi_to_hz(cm), 0.10, lead_timbre, 0.24)
                elif res.genre_key == "classical_crossover":
                    # 클래식 크로스오버: 첼로 저음 + 그랜드 피아노 분산 아르페지오 + 현악 패드
                    add_voice(left, right, sr, bar_start, bar_sec * 0.95, midi_to_hz(bass_midi), 0.25, "strings", -0.15)
                    arp_notes = [chord_midis[0], chord_midis[1 % len(chord_midis)], chord_midis[2 % len(chord_midis)], chord_midis[0] + 12]
                    sub_steps = beats_per_bar * 2
                    step_sec = beat_sec * 0.5
                    for s_idx in range(sub_steps):
                        t_s = bar_start + s_idx * step_sec
                        an = arp_notes[s_idx % len(arp_notes)]
                        add_voice(left, right, sr, t_s, step_sec * 1.85, midi_to_hz(an), 0.105, "piano", -0.24)
                    # 현악 4중주 화음 패드 (3도/5도)
                    add_voice(left, right, sr, bar_start, bar_sec * 0.92, midi_to_hz(chord_midis[1 % len(chord_midis)] + 12), 0.075, "strings", 0.26)
                else:
                    add_voice(left, right, sr, bar_start, bar_sec * 0.9, midi_to_hz(bass_midi), 0.28, "bass", 0.0)
                    for b in range(4):
                        t_b = bar_start + b * beat_sec
                        cm = chord_midis[b % len(chord_midis)]
                        add_voice(left, right, sr, t_b, beat_sec * 1.4, midi_to_hz(cm), 0.12, "piano", -0.24)
                        if b in (1, 3):
                            cls._add_percussion(left, right, sr, t_b, "brush", rng, 0.055, 0.18, use_numpy=use_numpy)

                if is_classical and res.genre_key != "classical_crossover":
                    # 타 장르에 클래식 가미 시: 현악 앙상블 패드 + 피아노 아르페지오 장식 추가
                    add_voice(left, right, sr, bar_start, bar_sec * 0.9, midi_to_hz(chord_midis[1 % len(chord_midis)] + 12), 0.065, "strings", 0.26)
                    add_voice(left, right, sr, bar_start + beat_sec * 0.5, beat_sec * 1.2, midi_to_hz(chord_midis[-1] + 12), 0.06, "piano", -0.28)

                progress = bar / max(1, bars)
                is_intro = (bars >= 16 and progress < 0.06) or (bars < 16 and bar < 2)
                is_chorus_peak = (0.25 <= progress < 0.42) or (0.72 <= progress < 0.92)
                is_outro = bars >= 16 and progress >= 0.93

                if mode == "full" and not is_intro and not is_outro:
                    lead_amp = 0.135 if is_chorus_peak else 0.10
                    melody_note = chord_midis[bar % len(chord_midis)] + 12
                    add_voice(left, right, sr, bar_start, beat_sec * 1.7, midi_to_hz(melody_note), lead_amp, lead_timbre, 0.28)
                    next_note = chord_midis[(bar + 1) % len(chord_midis)] + 12
                    add_voice(left, right, sr, bar_start + beat_sec * 1.8, beat_sec * 1.1, midi_to_hz(next_note), lead_amp * 0.82, lead_timbre, 0.28)
                    if is_chorus_peak:
                        # 후렴/클라이맥스 구간 옥타브 보강
                        add_voice(left, right, sr, bar_start, beat_sec * 1.35, midi_to_hz(melody_note + 12), 0.055, "piano", -0.18)

        if mode in {"lyrics", "full"}:
            if mode == "lyrics":
                for bar in range(bars):
                    _, chord_midis = parsed_chords[bar % len(parsed_chords)]
                    bar_start = bar * bar_sec
                    cls._add_tempo_click(left, right, sr, bar_start, accent=True, use_numpy=use_numpy)
                    add_voice(left, right, sr, bar_start, bar_sec * 0.85, midi_to_hz(chord_midis[0]), 0.06, "piano", -0.2)

            events = VocalLyricsSynthesizer.render_vocal_events(
                res=res,
                parsed_chords=parsed_chords,
                bars=bars,
                beats_per_bar=beats_per_bar,
                beat_sec=beat_sec,
            )
            vocal_gain = 1.0 if mode == "lyrics" else 0.78
            cls._render_vocal_events(left, right, sr, events, vocal_gain=vocal_gain, use_numpy=use_numpy)

        wet_mix = 0.08 if mode == "tempo" else 0.16
        return cls._apply_stereo_reverb_and_master(left, right, sr, wet_mix=wet_mix, use_numpy=use_numpy)

    @classmethod
    def save_wav(
        cls,
        res: SongGenerationResult,
        output_path: Path,
        bars: int = 16,
        track_mode: str = "full",
        quality: str = "studio",
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        wav_bytes = cls.synthesize_bytes(res, bars=bars, track_mode=track_mode, quality=quality)
        output_path.write_bytes(wav_bytes)
        return output_path

    @classmethod
    def _require_ffmpeg(cls) -> str:
        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            raise RuntimeError(
                "MP3/MP4 변환을 위해 'ffmpeg'가 필요합니다. "
                "시스템에 ffmpeg를 설치한 뒤 다시 실행해 주세요."
            )
        return ffmpeg_bin

    @classmethod
    def save_mp3(
        cls,
        res: SongGenerationResult,
        output_path: Path,
        bars: int = 16,
        track_mode: str = "full",
        quality: str = "studio",
    ) -> Path:
        """합성된 44.1kHz 스테레오 트랙을 320kbps 고음질 MP3(.mp3)로 변환해 저장합니다."""
        import tempfile

        ffmpeg_bin = cls._require_ffmpeg()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_wav = Path(tmpdir) / "temp_track.wav"
            cls.save_wav(res, tmp_wav, bars=bars, track_mode=track_mode, quality=quality)
            cmd = [
                ffmpeg_bin, "-y", "-loglevel", "error",
                "-i", str(tmp_wav),
                "-codec:a", "libmp3lame", "-b:a", "320k", "-ar", "44100", "-ac", "2",
                str(output_path),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode != 0:
                fallback_cmd = [
                    ffmpeg_bin, "-y", "-loglevel", "error",
                    "-i", str(tmp_wav),
                    "-b:a", "320k", "-ar", "44100", "-ac", "2", "-f", "mp3",
                    str(output_path),
                ]
                proc2 = subprocess.run(fallback_cmd, capture_output=True, text=True)
                if proc2.returncode != 0:
                    raise RuntimeError(f"MP3 변환 실패: {proc.stderr or proc2.stderr}")
        return output_path

    @staticmethod
    def _find_korean_font() -> Optional[str]:
        candidates = [
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansKR-Bold.ttf",
            "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
            "C:/Windows/Fonts/malgunbd.ttf",
            "C:/Windows/Fonts/malgun.ttf",
            "/System/Library/Fonts/AppleSDGothicNeo.ttc",
        ]
        for path_str in candidates:
            if Path(path_str).exists():
                return path_str
        try:
            proc = subprocess.run(
                ["fc-list", ":lang=ko", "-f", "%{file}\n"],
                capture_output=True, text=True, check=False,
            )
            for line in proc.stdout.splitlines():
                p = line.strip()
                if p and Path(p).exists():
                    return p
        except Exception:
            pass
        return None

    @classmethod
    def _render_mp4_cover_image(cls, res: SongGenerationResult, png_path: Path, track_mode: str = "full") -> bool:
        """Pillow가 있으면 곡 제목·코드·가사가 담긴 1280x720 앨범 아트 배경을 생성합니다."""
        try:
            from PIL import Image, ImageDraw, ImageFont  # type: ignore
        except ImportError:
            return False

        w, h = 1280, 720
        img = Image.new("RGB", (w, h), (15, 19, 32))
        draw = ImageDraw.Draw(img)

        for y in range(h):
            ratio = y / h
            r = int(14 + 18 * ratio)
            g = int(18 + 14 * ratio)
            b = int(34 + 28 * (1.0 - ratio))
            draw.line([(0, y), (w, y)], fill=(r, g, b))

        draw.rounded_rectangle([42, 38, w - 42, h - 38], radius=24, outline=(212, 168, 83), width=2)
        draw.rounded_rectangle([68, 62, w - 68, 495], radius=18, fill=(22, 27, 45), outline=(54, 65, 98), width=1)

        font_path = cls._find_korean_font()
        def load_font(size: int):
            if font_path:
                try:
                    return ImageFont.truetype(font_path, size)
                except Exception:
                    pass
            return ImageFont.load_default()

        f_badge = load_font(20)
        f_title = load_font(42)
        f_meta = load_font(22)
        f_lyric_hdr = load_font(20)
        f_lyric = load_font(24)

        track_badge = cls.TRACK_LABELS.get(track_mode, "FULL STUDIO MIX")
        draw.text((100, 86), f"KOOGLE MUSIC GENERATOR v{APP_VERSION}  ·  {track_badge}", fill=(245, 196, 105), font=f_badge)
        draw.text((100, 128), res.title[:34], fill=(248, 250, 252), font=f_title)
        meta_line = f"{res.genre_name}  |  {res.bpm} BPM  |  {res.vocal_label}  |  44.1kHz Stereo"
        draw.text((100, 188), meta_line[:68], fill=(165, 180, 212), font=f_meta)
        chord_line = f"Chord: {res.chord_progression}"
        draw.text((100, 222), chord_line[:74], fill=(134, 211, 200), font=f_meta)

        draw.line([(100, 266), (w - 100, 266)], fill=(54, 65, 98), width=1)
        draw.text((100, 282), "LYRICS PREVIEW", fill=(245, 196, 105), font=f_lyric_hdr)

        preview_lines: List[str] = []
        for raw_line in res.lyrics_with_metatags.splitlines():
            s = raw_line.strip()
            if not s or s.startswith("[") or s.startswith("(Instrumental"):
                continue
            preview_lines.append(s[:54])
            if len(preview_lines) >= 5:
                break
        for idx, line_txt in enumerate(preview_lines):
            draw.text((100, 318 + idx * 34), line_txt, fill=(230, 236, 245), font=f_lyric)

        img.save(png_path, format="PNG")
        return True

    @classmethod
    def save_mp4(
        cls,
        res: SongGenerationResult,
        output_path: Path,
        bars: int = 16,
        track_mode: str = "full",
        quality: str = "studio",
    ) -> Path:
        """44.1kHz 스테레오 트랙과 앨범 커버·가사·오디오 파형을 합성해 AAC 256kbps MP4 영상을 생성합니다."""
        import tempfile

        ffmpeg_bin = cls._require_ffmpeg()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_dir = Path(tmpdir)
            tmp_wav = tmp_dir / "track.wav"
            tmp_png = tmp_dir / "cover.png"
            cls.save_wav(res, tmp_wav, bars=bars, track_mode=track_mode, quality=quality)
            has_cover = cls._render_mp4_cover_image(res, tmp_png, track_mode=track_mode)

            if has_cover:
                filter_complex = (
                    "[1:a]showwaves=s=1120x130:mode=cline:colors=#f5c469|#7aa2f7:rate=30,format=rgba[waves];"
                    "[0:v][waves]overlay=(W-w)/2:H-185:format=auto,format=yuv420p[v]"
                )
                cmd = [
                    ffmpeg_bin, "-y", "-loglevel", "error",
                    "-loop", "1", "-framerate", "30", "-i", str(tmp_png),
                    "-i", str(tmp_wav),
                    "-filter_complex", filter_complex,
                    "-map", "[v]", "-map", "1:a",
                    "-c:v", "libx264", "-tune", "stillimage", "-preset", "veryfast", "-crf", "20",
                    "-c:a", "aac", "-b:a", "256k", "-ar", "44100", "-ac", "2",
                    "-shortest",
                    str(output_path),
                ]
            else:
                filter_complex = (
                    "[1:a]showwaves=s=1120x180:mode=cline:colors=#f5c469|#7aa2f7:rate=30,format=rgba[waves];"
                    "[0:v][waves]overlay=(W-w)/2:(H-h)/2,format=yuv420p[v]"
                )
                cmd = [
                    ffmpeg_bin, "-y", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=#101422:s=1280x720:r=30",
                    "-i", str(tmp_wav),
                    "-filter_complex", filter_complex,
                    "-map", "[v]", "-map", "1:a",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-c:a", "aac", "-b:a", "256k", "-ar", "44100", "-ac", "2",
                    "-shortest",
                    str(output_path),
                ]

            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"MP4 변환 실패: {proc.stderr}")
        return output_path

    @classmethod
    def save_offline_bundle(
        cls,
        res: SongGenerationResult,
        target_dir: Path,
        bars: int = 16,
        quality: str = "studio",
    ) -> List[Path]:
        """템포 반주, 가사 보컬, 실제 음악 합본(.wav/.mp3/.mp4)을 오프라인 폴더에 일괄 저장합니다."""
        target_dir.mkdir(parents=True, exist_ok=True)
        safe_title = re.sub(r"[^\w가-힣-]+", "_", res.title).strip("_") or "koogle_song"
        saved: List[Path] = []
        md_path, memo_path = save_result(res, target_dir / f"{safe_title}.md", save_memo_file=True)
        saved.append(md_path)
        if memo_path:
            saved.append(memo_path)
        for t_mode in ("tempo", "lyrics", "full"):
            wav_p = cls.save_wav(res, target_dir / f"{safe_title}_{t_mode}.wav", bars=bars, track_mode=t_mode, quality=quality)
            saved.append(wav_p)
            if shutil.which("ffmpeg"):
                mp3_p = cls.save_mp3(res, target_dir / f"{safe_title}_{t_mode}.mp3", bars=bars, track_mode=t_mode, quality=quality)
                saved.append(mp3_p)
        if shutil.which("ffmpeg"):
            mp4_p = cls.save_mp4(res, target_dir / f"{safe_title}_full_music.mp4", bars=bars, track_mode="full", quality=quality)
            saved.append(mp4_p)
        return saved


    @classmethod
    def save_offline_zip(
        cls,
        res: SongGenerationResult,
        zip_path: Path,
        bars: int = 16,
        quality: str = "studio",
    ) -> Path:
        """템포·가사·실제음악(.wav/.mp3/.mp4)과 가사/메모 문서를 하나의 ZIP으로 일괄 저장합니다."""
        import tempfile

        zip_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmpdir:
            bundle_files = cls.save_offline_bundle(res, Path(tmpdir), bars=bars, quality=quality)
            with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for fp in bundle_files:
                    comp = zipfile.ZIP_STORED if fp.suffix.lower() in {".mp3", ".mp4"} else zipfile.ZIP_DEFLATED
                    zf.write(fp, arcname=fp.name, compress_type=comp)
        return zip_path


def pack_directory_to_zip(
    source_dir: Path,
    zip_path: Path,
    extensions: Tuple[str, ...] = (".mp3", ".mp4", ".wav", ".md"),
) -> Tuple[Path, int]:
    """폴더 내 완성된 곡(.mp3/.mp4/.wav)과 가사(.md) 파일을 하나의 ZIP 파일로 일괄 압축합니다."""
    if not source_dir.exists():
        raise FileNotFoundError(f"대상 폴더를 찾을 수 없습니다: {source_dir}")
    ext_set = {e.lower() for e in extensions}
    targets = sorted(
        [p for p in source_dir.iterdir() if p.is_file() and p.suffix.lower() in ext_set],
        key=lambda p: p.name,
    )
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in targets:
            comp = zipfile.ZIP_STORED if fp.suffix.lower() in {".mp3", ".mp4"} else zipfile.ZIP_DEFLATED
            zf.write(fp, arcname=fp.name, compress_type=comp)
    return zip_path, len(targets)


def play_audio_file(audio_path: Path) -> Tuple[bool, str]:
    """운영체제 기본 오디오 장치로 WAV 파일을 재생합니다."""
    system = platform.system()
    if system == "Windows":
        try:
            import winsound  # type: ignore
            winsound.PlaySound(str(audio_path), winsound.SND_FILENAME)
            return True, "Windows 기본 오디오로 재생을 완료했습니다."
        except Exception as e:
            return False, f"Windows 재생 실패: {e}"

    candidates: List[List[str]] = []
    if system == "Darwin":
        candidates.append(["afplay", str(audio_path)])
    else:
        for cmd in ("aplay", "paplay", "ffplay", "mpv"):
            if shutil.which(cmd):
                if cmd == "ffplay":
                    candidates.append([cmd, "-nodisp", "-autoexit", "-loglevel", "quiet", str(audio_path)])
                elif cmd == "mpv":
                    candidates.append([cmd, "--no-video", "--really-quiet", str(audio_path)])
                else:
                    candidates.append([cmd, str(audio_path)])

    for argv_cmd in candidates:
        try:
            proc = subprocess.run(argv_cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if proc.returncode == 0:
                return True, f"'{argv_cmd[0]}'로 재생을 완료했습니다."
        except Exception:
            continue

    return False, "이 환경에서는 시스템 오디오 플레이어를 찾을 수 없어 파일 저장만 완료했습니다."


# ---------------------------------------------------------------------------
# 5-2. 독립 로컬 웹 플레이어 & 일괄 다운로드 서버 (--web 모드)
# ---------------------------------------------------------------------------

WEB_PLAYER_HTML = r"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>쿠글 음악 생성기 v2.0 — 통합 올인원 플레이어 &amp; 작곡 스튜디오</title>
<style>
  :root {
    --bg: #0a0e1a;
    --panel: #131a2e;
    --panel-2: #1b2440;
    --border: #2b3759;
    --text: #eef2ff;
    --muted: #9aa7c7;
    --gold: #f5c469;
    --accent: #6ea8fe;
    --green: #4ade80;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans KR", sans-serif;
    background: radial-gradient(circle at top right, #1c2647 0%, var(--bg) 58%);
    color: var(--text); line-height: 1.55;
  }
  header {
    padding: 18px 28px; border-bottom: 1px solid var(--border);
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px;
    background: rgba(10, 14, 26, 0.9); backdrop-filter: blur(10px); position: sticky; top: 0; z-index: 20;
  }
  header h1 { margin: 0; font-size: 1.25rem; color: var(--gold); }
  header p { margin: 2px 0 0; font-size: 0.85rem; color: var(--muted); }
  .container { max-width: 1260px; margin: 22px auto; padding: 0 20px 56px; display: grid; grid-template-columns: 1fr 1.15fr; gap: 20px; }
  @media (max-width: 960px) { .container { grid-template-columns: 1fr; } }
  .card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 16px;
    padding: 20px; box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
  }
  .card h2 { margin: 0 0 14px; font-size: 1.05rem; color: var(--gold); display: flex; align-items: center; gap: 8px; }
  .field { margin-bottom: 12px; }
  label { display: block; font-size: 0.84rem; color: var(--muted); margin-bottom: 5px; font-weight: 600; }
  input[type="text"], input[type="number"], select, textarea {
    width: 100%; background: var(--panel-2); color: var(--text); border: 1px solid var(--border);
    border-radius: 10px; padding: 9px 12px; font-size: 0.92rem; font-family: inherit;
  }
  textarea { min-height: 78px; resize: vertical; }
  .row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .btn {
    border: 0; border-radius: 10px; padding: 10px 16px; font-size: 0.92rem; font-weight: 700;
    cursor: pointer; transition: transform 0.08s ease, opacity 0.15s ease; display: inline-flex; align-items: center; justify-content: center; gap: 7px;
  }
  .btn:active { transform: scale(0.98); }
  .btn:disabled { opacity: 0.55; cursor: wait; }
  .btn-hero {
    width: 100%; padding: 14px 18px; font-size: 1rem; border-radius: 12px;
    background: linear-gradient(135deg, #f5c469, #e39b3b); color: #16120a;
    box-shadow: 0 6px 20px rgba(245, 196, 105, 0.25);
  }
  .btn-primary { background: linear-gradient(135deg, #f5c469, #e39b3b); color: #16120a; }
  .btn-secondary { background: #263356; color: var(--text); border: 1px solid var(--border); }
  .btn-green { background: linear-gradient(135deg, #4ade80, #16a34a); color: #062110; text-decoration: none; }
  .hero-player {
    background: linear-gradient(160deg, #1a2340, #12182b); border: 1px solid #3a4a78;
    border-radius: 14px; padding: 16px; margin-bottom: 14px;
  }
  .track-box {
    background: var(--panel-2); border: 1px solid var(--border); border-radius: 12px; padding: 11px 14px; margin-bottom: 10px;
  }
  .track-box .t-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; font-size: 0.88rem; font-weight: 700; }
  audio, video { width: 100%; border-radius: 8px; outline: none; }
  .radio-group { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 6px; }
  .radio-pill {
    display: inline-flex; align-items: center; gap: 6px; padding: 7px 11px; border-radius: 999px;
    background: var(--panel-2); border: 1px solid var(--border); font-size: 0.84rem; cursor: pointer;
  }
  .radio-pill input { accent-color: var(--gold); }
  .lyrics-live {
    background: #0a0e1a; border: 1px solid var(--border); border-radius: 12px; padding: 14px;
    max-height: 310px; overflow-y: auto; font-size: 0.9rem;
  }
  .lyric-sec { padding: 8px 10px; border-radius: 8px; margin-bottom: 8px; border-left: 3px solid transparent; transition: background 0.2s ease, border-color 0.2s ease; }
  .lyric-sec.active { background: rgba(245, 196, 105, 0.12); border-left-color: var(--gold); }
  .lyric-sec .tag { font-size: 0.78rem; color: var(--gold); font-weight: 700; margin-bottom: 3px; }
  .lyric-sec .lines { white-space: pre-wrap; color: #e2e8f0; }
  .pre-box {
    background: #0a0e1a; border: 1px solid var(--border); border-radius: 10px; padding: 11px;
    font-size: 0.83rem; white-space: pre-wrap; max-height: 150px; overflow-y: auto; color: #dbeafe;
  }
  details summary { cursor: pointer; color: var(--accent); font-size: 0.88rem; font-weight: 700; margin: 10px 0; }
  .lib-list { display: flex; flex-direction: column; gap: 8px; max-height: 300px; overflow-y: auto; }
  .lib-item {
    display: flex; justify-content: space-between; align-items: center; gap: 10px;
    padding: 10px 12px; background: var(--panel-2); border: 1px solid var(--border); border-radius: 10px;
  }
  .lib-item .name { font-size: 0.88rem; font-weight: 600; word-break: break-all; }
  .lib-item .meta { font-size: 0.76rem; color: var(--muted); }
  .status { font-size: 0.85rem; color: var(--gold); min-height: 20px; margin-top: 8px; }
</style>
</head>
<body>
<header>
  <div>
    <h1>🎵 쿠글 음악 생성기 v2.0 · 올인원 통합 스튜디오</h1>
    <p>작곡 · 가사 동시 감상 원클릭 재생 · 트랙 분리 · 오프라인 일괄 다운로드</p>
  </div>
  <div style="display:flex; gap:10px; flex-wrap:wrap;">
    <a class="btn btn-green" href="/api/library/download-all" download>📦 완성곡 전체 일괄 다운로드 (.zip)</a>
  </div>
</header>

<main class="container">
  <section class="card">
    <h2>1. 곡 설정 &amp; 원클릭 통합 재생</h2>
    <div class="row-2">
      <div class="field">
        <label for="genre">장르</label>
        <select id="genre"></select>
      </div>
      <div class="field">
        <label for="chord">코드 진행</label>
        <select id="chord"></select>
      </div>
    </div>
    <div class="row-2">
      <div class="field">
        <label for="vocal">보컬 · 아티스트 스타일</label>
        <select id="vocal"></select>
      </div>
      <div class="field">
        <label for="mood">분위기</label>
        <select id="mood"></select>
      </div>
    </div>
    <div class="row-2">
      <div class="field">
        <label for="bpm">템포 (BPM, 비우면 장르 기본값)</label>
        <input id="bpm" type="number" min="40" max="220" placeholder="예: 76" />
      </div>
      <div class="field">
        <label for="duration">곡 길이 (3분 ~ 5분)</label>
        <select id="duration">
          <option value="180">3분 (180초)</option>
          <option value="210">3분 30초 (210초)</option>
          <option value="240">4분 (240초)</option>
          <option value="300">5분 (300초, 최대)</option>
        </select>
      </div>
    </div>
    <div class="field">
      <label><input id="classical" type="checkbox" style="width:auto; margin-right:6px;" /> 클래식 현악 4중주 · 피아노 아르페지오 편곡 가미</label>
    </div>
    <div class="field">
      <label for="story">노래 주제 / 스토리</label>
      <textarea id="story" placeholder="예: 비 오는 명동거리, 고요한 골목 불빛 속에서 옛사랑을 떠올리는 밤"></textarea>
    </div>
    <div class="field">
      <label for="memo">곡 메모 (포함/제외 단어, 후렴, 제목 등)</label>
      <input id="memo" type="text" placeholder="예: 포함: 빗소리, 아코디언 / 제목: 비 오는 날의 왈츠" />
    </div>
    <button id="genPlayBtn" class="btn btn-hero" onclick="generateAndPlayAll()">▶ 가사 · 곡 한꺼번에 생성하고 바로 듣기</button>
    <div id="status" class="status"></div>
  </section>

  <section class="card">
    <h2>2. 가사 &amp; 곡 동시 감상 플레이어</h2>
    <div class="hero-player">
      <div id="songHeader" style="font-size:0.9rem; color:var(--gold); font-weight:700; margin-bottom:8px;">
        왼쪽에서 '▶ 가사 · 곡 한꺼번에 생성하고 바로 듣기'를 누르세요.
      </div>
      <audio id="audioFull" controls preload="none"></audio>
      <div style="display:flex; gap:8px; margin-top:10px; flex-wrap:wrap;">
        <button id="quickZipBtn" class="btn btn-green" style="flex:1;" onclick="quickDownloadAll()" disabled>💾 이 곡(가사+음악) 한꺼번에 다운로드 (.zip)</button>
      </div>
    </div>

    <label>실시간 가사 &amp; 섹션 하이라이트 (음악 재생에 맞춰 자동 표시)</label>
    <div id="lyricsLive" class="lyrics-live">
      <div style="color:var(--muted);">곡을 생성하면 가사가 섹션별로 표시되며 재생 위치에 맞춰 하이라이트됩니다.</div>
    </div>

    <details>
      <summary>🎛️ 트랙 분리 듣기 (템포 반주만 / 가사 보컬만) &amp; 포맷별 다운로드</summary>
      <div class="track-box">
        <div class="t-head"><span>🥁 템포 · 코드 반주만 듣기</span><span id="tempoTag">대기 중</span></div>
        <audio id="audioTempo" controls preload="none"></audio>
      </div>
      <div class="track-box">
        <div class="t-head"><span>🎤 가사 보컬 가이드만 듣기</span><span id="lyricsTag">대기 중</span></div>
        <audio id="audioLyrics" controls preload="none"></audio>
      </div>
      <div class="field" style="margin-top:10px;">
        <label>다운로드할 트랙</label>
        <div class="radio-group">
          <label class="radio-pill"><input type="radio" name="dlTrack" value="full" checked /> 실제 음악 합본</label>
          <label class="radio-pill"><input type="radio" name="dlTrack" value="tempo" /> 템포 반주</label>
          <label class="radio-pill"><input type="radio" name="dlTrack" value="lyrics" /> 가사 보컬</label>
        </div>
      </div>
      <div class="field">
        <label>파일 형식</label>
        <div class="radio-group">
          <label class="radio-pill"><input type="radio" name="dlFmt" value="mp3" checked /> MP3 (320kbps)</label>
          <label class="radio-pill"><input type="radio" name="dlFmt" value="wav" /> WAV (44.1kHz)</label>
          <label class="radio-pill"><input type="radio" name="dlFmt" value="mp4" /> MP4 영상</label>
          <label class="radio-pill"><input type="radio" name="dlFmt" value="md" /> 가사·프롬프트 (.md)</label>
          <label class="radio-pill"><input type="radio" name="dlFmt" value="zip" /> 이 곡 전체 (.zip)</label>
        </div>
      </div>
      <button id="dlBtn" class="btn btn-secondary" onclick="downloadSelected()" disabled>💾 선택한 형식으로 다운로드</button>
    </details>
  </section>

  <section class="card">
    <h2>3. Suno AI용 Style Prompt (복사용)</h2>
    <div id="stylePrompt" class="pre-box">-</div>
  </section>

  <section class="card">
    <h2>4. 완성곡 라이브러리 (재생 &amp; 전체 일괄 다운로드)</h2>
    <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px; flex-wrap:wrap;">
      <button class="btn btn-secondary" onclick="loadLibrary()">🔄 목록 새로고침</button>
      <a class="btn btn-green" href="/api/library/download-all" download>📦 전체 ZIP 일괄 다운로드</a>
    </div>
    <div id="libPreview" style="margin-bottom:10px; display:none;">
      <div id="libPreviewTitle" style="font-size:0.84rem; color:var(--gold); margin-bottom:4px;"></div>
      <audio id="libAudio" controls style="display:none;"></audio>
      <video id="libVideo" controls style="display:none; max-height:220px;"></video>
    </div>
    <div id="libList" class="lib-list">불러오는 중...</div>
  </section>
</main>

<script>
let CONFIG = null;
let CURRENT_SONG_ID = null;
let LYRIC_SECTIONS = [];

async function init() {
  const res = await fetch('/api/config');
  CONFIG = await res.json();

  const gSel = document.getElementById('genre');
  gSel.innerHTML = CONFIG.genres.map(g => `<option value="${g.key}">${g.name} (${g.default_bpm} BPM)</option>`).join('');
  gSel.onchange = updateChords;
  updateChords();

  const vSel = document.getElementById('vocal');
  vSel.innerHTML = CONFIG.vocals.map(v => `<option value="${v.key}">${v.label}</option>`).join('');

  const mSel = document.getElementById('mood');
  mSel.innerHTML = CONFIG.moods.map(m => `<option value="${m.key}">${m.label}</option>`).join('');

  const audFull = document.getElementById('audioFull');
  audFull.addEventListener('timeupdate', syncLyricsHighlight);

  await loadLibrary();
}

function updateChords() {
  const gKey = document.getElementById('genre').value;
  const g = CONFIG.genres.find(x => x.key === gKey);
  const cSel = document.getElementById('chord');
  if (!g || !g.chords.length) {
    cSel.innerHTML = '<option value="">기본 진행</option>';
    return;
  }
  cSel.innerHTML = g.chords.map(c => `<option value="${c.key}">${c.label}</option>`).join('');
}

function renderLyricsSections(rawLyrics) {
  const blocks = (rawLyrics || '').split(/\n\s*\n/).filter(Boolean);
  LYRIC_SECTIONS = blocks.map(b => {
    const lines = b.split('\n');
    const tag = lines[0].startsWith('[') ? lines[0] : '[Lyrics]';
    const body = lines[0].startsWith('[') ? lines.slice(1).join('\n') : b;
    return { tag, body };
  });
  const box = document.getElementById('lyricsLive');
  box.innerHTML = LYRIC_SECTIONS.map((sec, idx) =>
    `<div class="lyric-sec" id="lsec-${idx}">
      <div class="tag">${sec.tag}</div>
      <div class="lines">${sec.body}</div>
    </div>`
  ).join('');
}

function syncLyricsHighlight() {
  const aud = document.getElementById('audioFull');
  if (!aud.duration || !LYRIC_SECTIONS.length) return;
  const ratio = Math.min(0.999, Math.max(0, aud.currentTime / aud.duration));
  const activeIdx = Math.floor(ratio * LYRIC_SECTIONS.length);
  LYRIC_SECTIONS.forEach((_, idx) => {
    const el = document.getElementById(`lsec-${idx}`);
    if (el) el.classList.toggle('active', idx === activeIdx);
  });
  const activeEl = document.getElementById(`lsec-${activeIdx}`);
  if (activeEl) activeEl.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
}

async function generateAndPlayAll() {
  const btn = document.getElementById('genPlayBtn');
  const st = document.getElementById('status');
  btn.disabled = true;
  st.textContent = '곡과 가사를 생성하고 바로 재생을 준비 중입니다...';
  try {
    const payload = {
      genre: document.getElementById('genre').value,
      chord: document.getElementById('chord').value || null,
      vocal: document.getElementById('vocal').value,
      mood: document.getElementById('mood').value,
      bpm: document.getElementById('bpm').value ? parseInt(document.getElementById('bpm').value, 10) : null,
      duration: document.getElementById('duration').value,
      classical: document.getElementById('classical').checked,
      story: document.getElementById('story').value || '비 오는 저녁 창가에 앉아 떠올리는 그리운 추억',
      memo: document.getElementById('memo').value || ''
    };
    const resp = await fetch('/api/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || '생성 실패');
    CURRENT_SONG_ID = data.song_id;

    document.getElementById('songHeader').textContent =
      `🎵 ${data.title} · ${data.genre_name} · ${data.bpm} BPM · ${data.duration_label}`;
    document.getElementById('stylePrompt').textContent = data.style_prompt;
    renderLyricsSections(data.lyrics);

    const audFull = document.getElementById('audioFull');
    audFull.src = `/api/track?id=${CURRENT_SONG_ID}&mode=full&fmt=wav`;
    document.getElementById('audioTempo').src = `/api/track?id=${CURRENT_SONG_ID}&mode=tempo&fmt=wav`;
    document.getElementById('audioLyrics').src = `/api/track?id=${CURRENT_SONG_ID}&mode=lyrics&fmt=wav`;
    document.getElementById('tempoTag').textContent = '준비 완료';
    document.getElementById('lyricsTag').textContent = '준비 완료';
    document.getElementById('dlBtn').disabled = false;
    document.getElementById('quickZipBtn').disabled = false;

    try { await audFull.play(); } catch (_) {}
    st.textContent = '✅ 생성 완료! 가사를 보며 음악을 감상하거나 바로 다운로드할 수 있습니다.';
    await loadLibrary();
  } catch (e) {
    st.textContent = '❌ 오류: ' + e.message;
  } finally {
    btn.disabled = false;
  }
}

function quickDownloadAll() {
  if (!CURRENT_SONG_ID) return;
  const a = document.createElement('a');
  a.href = `/api/track?id=${encodeURIComponent(CURRENT_SONG_ID)}&mode=full&fmt=zip&download=1`;
  a.download = '';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

function downloadSelected() {
  if (!CURRENT_SONG_ID) return;
  const track = document.querySelector('input[name="dlTrack"]:checked').value;
  const fmt = document.querySelector('input[name="dlFmt"]:checked').value;
  const url = `/api/track?id=${encodeURIComponent(CURRENT_SONG_ID)}&mode=${encodeURIComponent(track)}&fmt=${encodeURIComponent(fmt)}&download=1`;
  const a = document.createElement('a');
  a.href = url;
  a.download = '';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function loadLibrary() {
  const box = document.getElementById('libList');
  const res = await fetch('/api/library');
  const data = await res.json();
  if (!data.files.length) {
    box.innerHTML = '<div style="color:var(--muted); font-size:0.86rem;">아직 저장된 완성곡이 없습니다. 위에서 곡을 생성해 보세요.</div>';
    return;
  }
  box.innerHTML = data.files.map(f => {
    const enc = encodeURIComponent(f.name);
    const playBtn = (f.ext === '.mp3' || f.ext === '.wav' || f.ext === '.mp4')
      ? `<button class="btn btn-secondary" style="padding:6px 10px; font-size:0.8rem;" onclick="playLib('${enc}', '${f.ext}', '${f.name.replace(/'/g, '')}')">▶ 재생</button>`
      : '';
    return `<div class="lib-item">
      <div><div class="name">${f.name}</div><div class="meta">${f.size_human}</div></div>
      <div style="display:flex; gap:6px; flex-shrink:0;">
        ${playBtn}
        <a class="btn btn-secondary" style="padding:6px 10px; font-size:0.8rem; text-decoration:none;" href="/api/library/file?name=${enc}&download=1" download>⬇ 저장</a>
      </div>
    </div>`;
  }).join('');
}

function playLib(encName, ext, rawName) {
  const wrap = document.getElementById('libPreview');
  const aud = document.getElementById('libAudio');
  const vid = document.getElementById('libVideo');
  const ttl = document.getElementById('libPreviewTitle');
  wrap.style.display = 'block';
  ttl.textContent = '재생 중: ' + rawName;
  const src = `/api/library/file?name=${encName}`;
  if (ext === '.mp4') {
    aud.pause(); aud.style.display = 'none';
    vid.style.display = 'block'; vid.src = src; vid.play();
  } else {
    vid.pause(); vid.style.display = 'none';
    aud.style.display = 'block'; aud.src = src; aud.play();
  }
}

init();
</script>
</body>
</html>
"""


class KoogleWebPlayerServer:
    """표준 라이브러리(ThreadingHTTPServer) 기반의 독립 오프라인 웹 플레이어 서버."""

    def __init__(
        self,
        studio: SongPromptStudio,
        library_dir: Path,
        host: str = "127.0.0.1",
        port: int = 8765,
    ) -> None:
        self.studio = studio
        self.library_dir = library_dir
        self.library_dir.mkdir(parents=True, exist_ok=True)
        self.host = host
        self.port = port
        self.songs: Dict[str, Tuple[SongGenerationResult, int]] = {}
        self.lock = threading.Lock()
        self.httpd = self._build_server()

    def _build_server(self) -> ThreadingHTTPServer:
        app = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def _send_json(self, obj: Any, status: int = 200) -> None:
                raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _send_bytes(
                self,
                data: bytes,
                content_type: str,
                filename: Optional[str] = None,
                as_download: bool = False,
            ) -> None:
                total = len(data)
                range_hdr = self.headers.get("Range")
                if range_hdr and range_hdr.startswith("bytes="):
                    spec = range_hdr.split("=", 1)[1].strip()
                    start_s, _, end_s = spec.partition("-")
                    start = int(start_s) if start_s else 0
                    end = int(end_s) if end_s else total - 1
                    end = min(end, total - 1)
                    if start <= end < total:
                        chunk = data[start : end + 1]
                        self.send_response(HTTPStatus.PARTIAL_CONTENT)
                        self.send_header("Content-Type", content_type)
                        self.send_header("Accept-Ranges", "bytes")
                        self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
                        self.send_header("Content-Length", str(len(chunk)))
                        self.end_headers()
                        self.wfile.write(chunk)
                        return

                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", content_type)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(total))
                if filename and as_download:
                    enc = urllib.parse.quote(filename)
                    self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{enc}")
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                qs = urllib.parse.parse_qs(parsed.query)

                if parsed.path == "/":
                    self._send_bytes(WEB_PLAYER_HTML.encode("utf-8"), "text/html; charset=utf-8")
                    return

                if parsed.path == "/api/config":
                    genres = []
                    for gk, gn in app.studio.list_genres():
                        g = app.studio.config["genres"][gk]
                        genres.append({
                            "key": gk,
                            "name": gn,
                            "default_bpm": g["default_bpm"],
                            "chords": g.get("chord_progression_options", []),
                        })
                    vp = app.studio.config.get("vocal_presets", DEFAULT_CONFIG["vocal_presets"])
                    mp = app.studio.config.get("mood_presets", DEFAULT_CONFIG["mood_presets"])
                    self._send_json({
                        "genres": genres,
                        "vocals": [{"key": k, "label": v["label"]} for k, v in vp.items()],
                        "moods": [{"key": k, "label": v["label"]} for k, v in mp.items()],
                    })
                    return

                if parsed.path == "/api/library":
                    files = []
                    exts = {".mp3", ".mp4", ".wav", ".md", ".zip"}
                    for p in sorted(app.library_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
                        if p.is_file() and p.suffix.lower() in exts:
                            sz = p.stat().st_size
                            sz_h = f"{sz / (1024 * 1024):.1f} MB" if sz >= 1024 * 1024 else f"{max(1, sz // 1024)} KB"
                            files.append({"name": p.name, "ext": p.suffix.lower(), "size": sz, "size_human": sz_h})
                    self._send_json({"files": files})
                    return

                if parsed.path == "/api/library/file":
                    name = (qs.get("name") or [""])[0]
                    target = (app.library_dir / Path(name).name).resolve()
                    if not target.exists() or target.parent != app.library_dir.resolve():
                        self._send_json({"error": "파일을 찾을 수 없습니다."}, status=404)
                        return
                    ctype, _ = mimetypes.guess_type(str(target))
                    as_dl = (qs.get("download") or ["0"])[0] == "1"
                    self._send_bytes(target.read_bytes(), ctype or "application/octet-stream", target.name, as_dl)
                    return

                if parsed.path == "/api/library/download-all":
                    import tempfile
                    with tempfile.TemporaryDirectory() as tmpd:
                        zpath = Path(tmpd) / "koogle_all_songs.zip"
                        _, count = pack_directory_to_zip(app.library_dir, zpath)
                        if count == 0:
                            self._send_json({"error": "라이브러리에 압축할 완성곡이 없습니다."}, status=404)
                            return
                        self._send_bytes(zpath.read_bytes(), "application/zip", "쿠글_완성곡_전체_일괄다운로드.zip", True)
                    return

                if parsed.path == "/api/track":
                    song_id = (qs.get("id") or [""])[0]
                    mode = (qs.get("mode") or ["full"])[0]
                    fmt = (qs.get("fmt") or ["wav"])[0].lower()
                    as_dl = (qs.get("download") or ["0"])[0] == "1"
                    with app.lock:
                        item = app.songs.get(song_id)
                    if item is None:
                        self._send_json({"error": "곡 ID를 찾을 수 없습니다."}, status=404)
                        return
                    res, bars_cnt = item
                    safe = re.sub(r"[^\w가-힣-]+", "_", res.title).strip("_") or "koogle_song"
                    import tempfile
                    try:
                        if fmt == "md":
                            md_bytes = format_result_markdown(res).encode("utf-8")
                            self._send_bytes(md_bytes, "text/markdown; charset=utf-8", f"{safe}.md", as_dl)
                        elif fmt == "zip":
                            with tempfile.TemporaryDirectory() as tmpd:
                                zp = Path(tmpd) / f"{safe}_bundle.zip"
                                BackingTrackSynthesizer.save_offline_zip(res, zp, bars=bars_cnt, quality="studio")
                                self._send_bytes(zp.read_bytes(), "application/zip", f"{safe}_전체패키지.zip", True)
                        elif fmt == "mp3":
                            with tempfile.TemporaryDirectory() as tmpd:
                                mp = Path(tmpd) / f"{safe}_{mode}.mp3"
                                BackingTrackSynthesizer.save_mp3(res, mp, bars=bars_cnt, track_mode=mode, quality="studio")
                                self._send_bytes(mp.read_bytes(), "audio/mpeg", mp.name, as_dl)
                        elif fmt == "mp4":
                            with tempfile.TemporaryDirectory() as tmpd:
                                vp = Path(tmpd) / f"{safe}_{mode}.mp4"
                                BackingTrackSynthesizer.save_mp4(res, vp, bars=bars_cnt, track_mode=mode, quality="studio")
                                self._send_bytes(vp.read_bytes(), "video/mp4", vp.name, as_dl)
                        else:
                            wav_bytes = BackingTrackSynthesizer.synthesize_bytes(res, bars=bars_cnt, track_mode=mode, quality="studio")
                            self._send_bytes(wav_bytes, "audio/wav", f"{safe}_{mode}.wav", as_dl)
                    except Exception as exc:
                        self._send_json({"error": str(exc)}, status=500)
                    return

                self._send_json({"error": "Not found"}, status=404)

            def do_POST(self) -> None:
                if self.path != "/api/generate":
                    self._send_json({"error": "Not found"}, status=404)
                    return
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                try:
                    res = app.studio.generate(
                        story=body.get("story", ""),
                        genre_input=body.get("genre", "traditional_trot"),
                        mood_key=body.get("mood", "auto"),
                        vocal_key=body.get("vocal", "female"),
                        custom_bpm=body.get("bpm"),
                        chord_key=body.get("chord"),
                        memo=body.get("memo", ""),
                        classical_infusion=bool(body.get("classical", False)),
                    )
                    dur_sec = BackingTrackSynthesizer.parse_duration_seconds(body.get("duration", 180), clamp_song_range=True)
                    bars_cnt = BackingTrackSynthesizer.calculate_bars_for_duration(res, dur_sec)
                    safe = re.sub(r"[^\w가-힣-]+", "_", res.title).strip("_") or "koogle_song"
                    save_result(res, app.library_dir / f"{safe}.md", save_memo_file=True)
                    song_id = f"s{len(app.songs) + 1}_{int(datetime.now().timestamp())}"
                    with app.lock:
                        app.songs[song_id] = (res, bars_cnt)
                    self._send_json({
                        "song_id": song_id,
                        "title": res.title,
                        "genre_name": res.genre_name,
                        "bpm": res.bpm,
                        "duration_label": f"{dur_sec // 60}분 {dur_sec % 60:02d}초 ({bars_cnt}마디)",
                        "style_prompt": res.style_prompt,
                        "lyrics": res.lyrics_with_metatags,
                    })
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=400)

        return ThreadingHTTPServer((self.host, self.port), Handler)

    @property
    def url(self) -> str:
        actual_port = self.httpd.server_address[1]
        return f"http://{self.host}:{actual_port}"

    def serve_forever(self, open_browser: bool = True) -> None:
        print("=" * 64)
        print(f" 🌐 쿠글 음악 생성기 웹 플레이어 v{APP_VERSION} 실행 중")
        print(f" 접속 주소 : {self.url}")
        print(f" 라이브러리: {self.library_dir.resolve()}")
        print(" 종료하려면 Ctrl+C 를 누르세요.")
        print("=" * 64)
        if open_browser:
            threading.Timer(0.6, lambda: webbrowser.open(self.url)).start()
        try:
            self.httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n🛑 웹 플레이어 서버를 종료했습니다.")
        finally:
            self.httpd.server_close()


# ---------------------------------------------------------------------------
# 6. 내장 단위 테스트 (버그 최소화 검증용)
# ---------------------------------------------------------------------------

class TestSongPromptStudio(unittest.TestCase):
    def setUp(self) -> None:
        self.studio = SongPromptStudio()

    def test_all_default_genres_generate_valid_output(self) -> None:
        story = "고향 떠난 지 삼십 년, 비 오는 밤이면 어머니가 부르시던 옛 노래가 그리워 눈물이 납니다."
        for genre_key, _ in self.studio.list_genres():
            res = self.studio.generate(story=story, genre_input=genre_key, seed=42)
            self.assertTrue(res.style_prompt)
            self.assertIn(f"{res.bpm} BPM", res.style_prompt)
            self.assertIn("[Verse 1", res.lyrics_with_metatags)
            self.assertIn("Chorus", res.lyrics_with_metatags)
            self.assertTrue(len(res.lyric_breakdown) >= 5)

    def test_josa_batchim_accuracy(self) -> None:
        self.assertEqual(josa("고향", "이/가"), "고향이")
        self.assertEqual(josa("어머니", "이/가"), "어머니가")
        self.assertEqual(josa("눈물", "을/를"), "눈물을")
        self.assertEqual(josa("노래", "은/는"), "노래는")

    def test_korean_noun_extraction_preserves_compounds(self) -> None:
        story = "바닷가 작은 포구에서 평생을 기다린 어머니의 사랑과 그리움"
        analysis = StoryAnalyzer.analyze(story)
        self.assertIn("바닷가", analysis.keywords)
        self.assertNotIn("바닷", analysis.keywords)
        self.assertNotIn("작은", analysis.keywords)
        self.assertIn("어머니", analysis.keywords)
        self.assertEqual(analysis.title_suggestion, "바닷가의 사랑")
        self.assertFalse(analysis.core_hook_phrase.endswith(("의", "을", "를", "에서")))

    def test_ballad_chord_progression_options(self) -> None:
        res_default = self.studio.generate(
            story="비 내리는 밤 창밖을 보며 옛사랑을 떠올리는 발라드",
            genre_input="k_ballad",
            seed=10,
        )
        self.assertTrue(len(res_default.chord_options) >= 4)
        res_custom = self.studio.generate(
            story="비 내리는 밤 창밖을 보며 옛사랑을 떠올리는 발라드",
            genre_input="k_ballad",
            chord_key="descending_bass",
            seed=10,
        )
        self.assertIn("C - G/B - Am - G - F", res_custom.chord_progression)
        md = format_result_markdown(res_custom)
        self.assertIn("어울리는 코드 진행 변형", md)
        with self.assertRaises(ValueError):
            self.studio.generate(story="테스트", genre_input="k_ballad", chord_key="not_exist")

    def test_all_genres_have_chord_progression_options(self) -> None:
        sample_keys = {
            "traditional_trot": "trot_minor_narrative",
            "dance_trot": "dance_trot_disco",
            "ballad_trot": "minor_sorrow",
            "k_ballad": "canon_ballad",
            "kpop_dance": "kpop_retro_synth",
            "indie_folk": "indie_maj7_lofi",
            "french_chanson": "chanson_autumn_leaves",
            "classical_crossover": "pachelbel_canon",
        }
        for genre_key, _ in self.studio.list_genres():
            opts = self.studio.config["genres"][genre_key].get("chord_progression_options", [])
            self.assertGreaterEqual(len(opts), 3, f"{genre_key} should have >=3 chord options")
            target_chord = sample_keys[genre_key]
            res = self.studio.generate(
                story="노을 지는 강변을 걸으며 추억을 떠올리는 이야기",
                genre_input=genre_key,
                chord_key=target_chord,
                seed=5,
            )
            expected_prog = next(o["progression"] for o in opts if o["key"] == target_chord)
            self.assertIn(expected_prog, res.chord_progression)

    def test_alias_resolution(self) -> None:
        self.assertEqual(self.studio.resolve_genre("정통 트롯"), "traditional_trot")
        self.assertEqual(self.studio.resolve_genre("세미트롯"), "dance_trot")
        self.assertEqual(self.studio.resolve_genre("발라드"), "k_ballad")
        self.assertEqual(self.studio.resolve_genre("케이팝"), "kpop_dance")

    def test_empty_story_graceful_fallback(self) -> None:
        res = self.studio.generate(story="   ", genre_input="dance_trot", seed=1)
        self.assertTrue(res.title)
        self.assertTrue(len(res.story_analysis.keywords) >= 1)

    def test_invalid_inputs_raise_clear_errors(self) -> None:
        with self.assertRaises(ValueError):
            self.studio.generate(story="테스트", genre_input="unknown_genre")
        with self.assertRaises(ValueError):
            self.studio.generate(story="테스트", genre_input="traditional_trot", custom_bpm=999)

    def test_config_validation_catches_broken_schema(self) -> None:
        broken = {"genres": {"bad": {"name_ko": "잘못된장르"}}}
        with self.assertRaises(ConfigError):
            validate_config(broken)

    def test_memo_directives_change_lyrics_and_prompt(self) -> None:
        story = "고향 떠난 지 십 년, 다시 돌아가고 싶은 마음"
        res_base = self.studio.generate(story=story, genre_input="k_ballad", seed=42)
        memo = (
            "포함: 등대, 별빛\n"
            "제외: 고향\n"
            "후렴: 다시 빛나는 우리의 밤\n"
            "제목: 등대 아래서\n"
            "추가 가사: 그날의 약속을 난 기억해\n"
            "느리게, 듀엣, 전조"
        )
        res_memo = self.studio.generate(story=story, genre_input="k_ballad", memo=memo, seed=42)

        self.assertNotEqual(res_base.lyrics_with_metatags, res_memo.lyrics_with_metatags)
        self.assertEqual(res_memo.title, "등대 아래서")
        self.assertIn("등대", res_memo.lyrics_with_metatags)
        self.assertIn("별빛", res_memo.lyrics_with_metatags)
        self.assertIn("다시 빛나는 우리의 밤", res_memo.lyrics_with_metatags)
        self.assertIn("그날의 약속을 난 기억해", res_memo.lyrics_with_metatags)
        self.assertNotIn("고향", res_memo.lyrics_with_metatags)
        self.assertIn("male and female duet vocals", res_memo.style_prompt)
        self.assertLess(res_memo.bpm, res_base.bpm)
        self.assertTrue(len(res_memo.memo_applied_notes) >= 4)


    def test_french_chanson_preset_and_aliases(self) -> None:
        self.assertEqual(self.studio.resolve_genre("샹송"), "french_chanson")
        self.assertEqual(self.studio.resolve_genre("샹송풍"), "french_chanson")
        res = self.studio.generate(
            story="비 오는 명동거리의 불빛과 아코디언 선율 속에 스치는 그리움",
            genre_input="샹송풍",
            chord_key="chanson_musette_waltz",
            seed=42,
        )
        self.assertEqual(res.genre_key, "french_chanson")
        self.assertIn("French chanson", res.style_prompt)
        self.assertIn("Am - Dm - E7 - Am", res.chord_progression)
        for extra_chord, expected_token in [
            ("chanson_line_cliche", "Am/G#"),
            ("chanson_la_vie_en_rose", "C6"),
            ("chanson_gypsy_manouche", "Bm7b5"),
        ]:
            extra_res = self.studio.generate(
                story="비 오는 명동거리의 밤",
                genre_input="샹송",
                chord_key=extra_chord,
                seed=7,
            )
            self.assertIn(expected_token, extra_res.chord_progression)
            wav_bytes = BackingTrackSynthesizer.synthesize_bytes(extra_res, bars=4)
            self.assertTrue(wav_bytes.startswith(b"RIFF"))
        self.assertIn("Accordion", res.lyrics_with_metatags)
        self.assertIn("왈츠", res.lyrics_with_metatags)

    def test_memo_file_reload_regenerates_lyrics(self) -> None:
        import tempfile
        story = "바닷가 작은 포구에서 어머니를 떠올리는 이야기"
        res1 = self.studio.generate(
            story=story,
            genre_input="traditional_trot",
            memo="포함: 동백꽃, 갈매기 / 추임새: 어허야",
            seed=5,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            memo_file = Path(tmpdir) / "song_memo.md"
            memo_file.write_text(format_memo_markdown(res1), encoding="utf-8")
            extracted = MemoDirectiveParser.extract_memo_from_markdown(memo_file.read_text(encoding="utf-8"))
            self.assertIn("동백꽃", extracted)
            res2 = self.studio.generate(story=story, genre_input="traditional_trot", memo=extracted, seed=5)
            self.assertIn("동백꽃", res2.lyrics_with_metatags)
            self.assertIn("갈매기", res2.lyrics_with_metatags)

    def test_memo_and_companion_file_creation(self) -> None:
        import tempfile
        story = "바닷가 작은 마을에서 다시 만날 날을 약속한 여름 이야기"
        memo = "1절 후렴 꺾기 포인트를 강하게, 브릿지 전조 테스트"
        res = self.studio.generate(story=story, genre_input="traditional_trot", memo=memo, seed=7)

        with tempfile.TemporaryDirectory() as tmpdir:
            out_md = Path(tmpdir) / "summer_trot.md"
            main_path, memo_path = save_result(res, out_md, save_memo_file=True)
            self.assertTrue(main_path.exists())
            self.assertIsNotNone(memo_path)
            assert memo_path is not None
            self.assertTrue(memo_path.exists())

            main_text = main_path.read_text(encoding="utf-8")
            memo_text = memo_path.read_text(encoding="utf-8")
            self.assertIn(memo, main_text)
            self.assertIn(memo, memo_text)
            self.assertIn("무엇을 넣었나", memo_text)
            self.assertIn("[Verse 1]", memo_text)

            log_path = append_memo_log(res, Path(tmpdir) / "all_memos.md")
            self.assertTrue(log_path.exists())
            self.assertIn(res.title, log_path.read_text(encoding="utf-8"))


    def test_wav_backing_track_synthesis(self) -> None:
        import tempfile
        res = self.studio.generate(
            story="비 오는 명동거리의 왈츠",
            genre_input="french_chanson",
            chord_key="chanson_musette_waltz",
            seed=5,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            wav_path = Path(tmpdir) / "test_waltz.wav"
            BackingTrackSynthesizer.save_wav(res, wav_path, bars=4)
            self.assertTrue(wav_path.exists())
            data = wav_path.read_bytes()
            self.assertTrue(data.startswith(b"RIFF"))
            self.assertGreater(len(data), 10000)

    def test_mp3_and_mp4_export(self) -> None:
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg가 설치되어 있지 않아 MP3/MP4 테스트를 건너뜁니다.")
        import tempfile
        res = self.studio.generate(
            story="비 오는 명동거리의 왈츠",
            genre_input="french_chanson",
            chord_key="chanson_musette_waltz",
            seed=7,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            mp3_path = Path(tmpdir) / "test_waltz.mp3"
            mp4_path = Path(tmpdir) / "test_waltz.mp4"
            BackingTrackSynthesizer.save_mp3(res, mp3_path, bars=4)
            BackingTrackSynthesizer.save_mp4(res, mp4_path, bars=4)
            self.assertTrue(mp3_path.exists())
            self.assertGreater(mp3_path.stat().st_size, 5000)
            self.assertTrue(mp4_path.exists())
            mp4_head = mp4_path.read_bytes()[:32]
            self.assertIn(b"ftyp", mp4_head)
            self.assertGreater(mp4_path.stat().st_size, 15000)


    def test_studio_stereo_44100_quality(self) -> None:
        import tempfile
        res = self.studio.generate(
            story="비 오는 명동거리의 왈츠",
            genre_input="french_chanson",
            chord_key="chanson_autumn_leaves",
            custom_bpm=76,
            seed=7,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            wav_path = Path(tmpdir) / "studio_stereo.wav"
            BackingTrackSynthesizer.save_wav(res, wav_path, bars=4, track_mode="full", quality="studio")
            with wave.open(str(wav_path), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 2)
                self.assertEqual(wf.getframerate(), 44100)
                self.assertEqual(wf.getsampwidth(), 2)
                self.assertGreater(wf.getnframes(), 44100 * 4)

    def test_separate_tracks_tempo_lyrics_full(self) -> None:
        import tempfile
        res = self.studio.generate(
            story="비 오는 명동거리의 왈츠",
            genre_input="french_chanson",
            chord_key="chanson_musette_waltz",
            seed=9,
        )
        b_tempo = BackingTrackSynthesizer.synthesize_bytes(res, bars=4, track_mode="tempo")
        b_lyrics = BackingTrackSynthesizer.synthesize_bytes(res, bars=4, track_mode="lyrics")
        b_full = BackingTrackSynthesizer.synthesize_bytes(res, bars=4, track_mode="full")
        self.assertTrue(b_tempo.startswith(b"RIFF"))
        self.assertTrue(b_lyrics.startswith(b"RIFF"))
        self.assertTrue(b_full.startswith(b"RIFF"))
        self.assertNotEqual(b_tempo, b_lyrics)
        self.assertNotEqual(b_tempo, b_full)
        with tempfile.TemporaryDirectory() as tmpd:
            files = BackingTrackSynthesizer.save_offline_bundle(res, Path(tmpd) / "offline", bars=4)
            self.assertTrue(any(p.name.endswith("_tempo.wav") for p in files))
            self.assertTrue(any(p.name.endswith("_lyrics.wav") for p in files))
            self.assertTrue(any(p.name.endswith("_full.wav") for p in files))


    def test_duration_3_to_5_minutes_mapping(self) -> None:
        self.assertEqual(BackingTrackSynthesizer.parse_duration_seconds("3분"), 180)
        self.assertEqual(BackingTrackSynthesizer.parse_duration_seconds("4:30"), 270)
        self.assertEqual(BackingTrackSynthesizer.parse_duration_seconds("5m"), 300)
        self.assertEqual(BackingTrackSynthesizer.parse_duration_seconds("1분"), 180)
        self.assertEqual(BackingTrackSynthesizer.parse_duration_seconds("10분"), 300)

        res = self.studio.generate(
            story="비 오는 명동거리의 왈츠",
            genre_input="french_chanson",
            chord_key="chanson_autumn_leaves",
            custom_bpm=76,
            seed=11,
        )
        bars_3m = BackingTrackSynthesizer.calculate_bars_for_duration(res, 180)
        bars_5m = BackingTrackSynthesizer.calculate_bars_for_duration(res, 300)
        self.assertTrue(72 <= bars_3m <= 79)
        self.assertTrue(122 <= bars_5m <= 130)



    def test_artist_vocal_presets(self) -> None:
        for v_key, expected_tag in (
            ("female_chanson_diva", "husky theatrical female chanson vocals"),
            ("male_warm_narrator", "warm baritone male storytelling vocals"),
            ("duet_harmony", "call-and-response verse"),
        ):
            res = self.studio.generate(
                story="비 오는 명동거리의 왈츠",
                genre_input="french_chanson",
                vocal_key=v_key,
                chord_key="chanson_autumn_leaves",
                custom_bpm=76,
                seed=11,
            )
            self.assertIn(expected_tag, res.style_prompt)

    def test_duet_harmony_vs_child_adult_dialogue(self) -> None:
        duet_res = self.studio.generate(
            story="비 오는 명동거리의 왈츠",
            genre_input="french_chanson",
            vocal_key="duet_harmony",
            seed=12,
        )
        dlg_res = self.studio.generate(
            story="별이 빛나는 밤하늘 아래 아빠와 아이의 산책",
            genre_input="indie_folk",
            vocal_key="child_adult_dialogue",
            seed=12,
        )
        self.assertIn("(남성)", duet_res.lyrics_with_metatags)
        self.assertIn("(여성)", duet_res.lyrics_with_metatags)
        self.assertIn("(함께 하모니)", duet_res.lyrics_with_metatags)
        self.assertIn("Male & Female Harmony", duet_res.lyrics_with_metatags)

        self.assertIn("(어린이)", dlg_res.lyrics_with_metatags)
        self.assertIn("(어른)", dlg_res.lyrics_with_metatags)
        self.assertIn("Child & Adult Dialogue", dlg_res.lyrics_with_metatags)
        self.assertIn("child soprano", dlg_res.style_prompt.lower())

        chords = [parse_chord_symbol("C"), parse_chord_symbol("Am"), parse_chord_symbol("Dm7"), parse_chord_symbol("G7")]
        duet_events = VocalLyricsSynthesizer.render_vocal_events(duet_res, chords, bars=8, beats_per_bar=4, beat_sec=0.6)
        dlg_events = VocalLyricsSynthesizer.render_vocal_events(dlg_res, chords, bars=8, beats_per_bar=4, beat_sec=0.6)
        self.assertTrue(any(ev[3] > 600 for ev in dlg_events))  # 어린이 포먼트 상향 확인
        self.assertTrue(any(ev[6] < 0 for ev in duet_events) and any(ev[6] > 0 for ev in duet_events))

        b_duet = BackingTrackSynthesizer.synthesize_bytes(duet_res, bars=8, track_mode="lyrics", quality="fast")
        b_dlg = BackingTrackSynthesizer.synthesize_bytes(dlg_res, bars=8, track_mode="lyrics", quality="fast")
        self.assertNotEqual(b_duet, b_dlg)

    def test_classical_crossover_and_classical_infusion(self) -> None:
        self.assertEqual(self.studio.resolve_genre("클래식"), "classical_crossover")
        res_cls = self.studio.generate(
            story="달빛 아래 피아노와 첼로가 들려주는 밤의 소나타",
            genre_input="classical_crossover",
            chord_key="chopin_nocturne",
            seed=17,
        )
        self.assertIn("Classical crossover", res_cls.style_prompt)
        self.assertIn("아르페지오", res_cls.lyrics_with_metatags)
        wav_cls = BackingTrackSynthesizer.synthesize_bytes(res_cls, bars=4, track_mode="full", quality="fast")
        self.assertTrue(wav_cls.startswith(b"RIFF"))

        res_infused = self.studio.generate(
            story="비 오는 명동거리의 왈츠",
            genre_input="french_chanson",
            classical_infusion=True,
            seed=17,
        )
        self.assertIn("string quartet", res_infused.style_prompt.lower())

    def test_extended_singer_presets(self) -> None:
        for v_key, expected_tag in (
            ("trot_energetic_tenor", "bold kkukki bends"),
            ("indie_whisper_acoustic", "intimate breathy indie female vocals"),
            ("kpop_group_harmony", "mixed group vocals"),
            ("opera_crossover_tenor", "rich operatic resonance"),
        ):
            res = self.studio.generate(
                story="비 오는 명동거리의 연가",
                genre_input="ballad_trot",
                vocal_key=v_key,
                seed=31,
            )
            self.assertIn(expected_tag, res.style_prompt)
            wav_b = BackingTrackSynthesizer.synthesize_bytes(res, bars=4, track_mode="full", quality="fast")
            self.assertTrue(wav_b.startswith(b"RIFF"))

    def test_father_warm_narration_preset(self) -> None:
        res = self.studio.generate(
            story="늦은 밤 퇴근길에 떠오른 아버지의 따뜻한 말씀과 손길",
            genre_input="k_ballad",
            vocal_key="father_warm_narration",
            custom_bpm=72,
            seed=19,
        )
        self.assertIn("elder baritone", res.style_prompt)
        self.assertIn("내레이션", res.lyrics_with_metatags)
        self.assertIn("Spoken Word & Warm Fatherly Narration", res.lyrics_with_metatags)
        wav = BackingTrackSynthesizer.synthesize_bytes(res, bars=4, track_mode="full", quality="fast")
        self.assertTrue(wav.startswith(b"RIFF"))

    def test_web_player_and_zip_bundle(self) -> None:
        import tempfile
        import urllib.request

        with tempfile.TemporaryDirectory() as tmpd:
            tmp_path = Path(tmpd)
            res = self.studio.generate(
                story="비 오는 명동거리의 왈츠",
                genre_input="french_chanson",
                seed=21,
            )
            zp = tmp_path / "song_bundle.zip"
            BackingTrackSynthesizer.save_offline_zip(res, zp, bars=4, quality="fast")
            self.assertTrue(zp.exists())
            with zipfile.ZipFile(zp, "r") as zf:
                names = zf.namelist()
                self.assertTrue(any(n.endswith("_tempo.wav") for n in names))
                self.assertTrue(any(n.endswith("_lyrics.wav") for n in names))
                self.assertTrue(any(n.endswith("_full.wav") for n in names))

            srv = KoogleWebPlayerServer(self.studio, library_dir=tmp_path / "lib", port=0)
            th = threading.Thread(target=srv.httpd.serve_forever, daemon=True)
            th.start()
            try:
                html = urllib.request.urlopen(f"{srv.url}/").read().decode("utf-8")
                self.assertIn("generateAndPlayAll", html)
                self.assertIn("download-all", html)

                req_data = json.dumps({"genre": "french_chanson", "story": "별빛 아래 왈츠", "duration": "180"}).encode("utf-8")
                req = urllib.request.Request(f"{srv.url}/api/generate", data=req_data, headers={"Content-Type": "application/json"})
                gen_resp = json.loads(urllib.request.urlopen(req).read().decode("utf-8"))
                self.assertIn("song_id", gen_resp)

                all_zip = urllib.request.urlopen(f"{srv.url}/api/library/download-all").read()
                self.assertTrue(all_zip.startswith(b"PK"))
            finally:
                srv.httpd.shutdown()
                srv.httpd.server_close()


def run_self_tests() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestSongPromptStudio)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


# ---------------------------------------------------------------------------
# 7. 대화형 CLI & 실행 진입점
# ---------------------------------------------------------------------------

def interactive_cli(studio: SongPromptStudio, config_source: str) -> None:
    print("=" * 64)
    print(f" 🎵 쿠글 음악 생성기 (Koogle Music Generator) v{APP_VERSION}")
    print(f" 설정 소스: {config_source}")
    print("=" * 64)

    genres = studio.list_genres()
    print("\n[지원 장르]")
    for idx, (g_key, g_name) in enumerate(genres, start=1):
        print(f"  {idx}. {g_name} ({g_key})")

    choice = input("\n장르 번호 또는 이름을 입력하세요 [기본: 1]: ").strip()
    if not choice:
        selected_genre = genres[0][0]
    elif choice.isdigit() and 1 <= int(choice) <= len(genres):
        selected_genre = genres[int(choice) - 1][0]
    else:
        selected_genre = choice

    story = input("\n노래의 주제나 서술형 스토리를 자유롭게 입력하세요:\n> ").strip()
    vocal_presets = studio.config.get("vocal_presets", DEFAULT_CONFIG["vocal_presets"])
    vocal_keys = list(vocal_presets.keys())
    print("\n[보컬 · 아티스트 창법 스타일]")
    for idx, v_key in enumerate(vocal_keys, start=1):
        print(f"  {idx}. {vocal_presets[v_key]['label']} ({v_key})")
    v_choice = input("보컬 번호 또는 키 입력 [기본: 1]: ").strip()
    if not v_choice:
        vocal = vocal_keys[0]
    elif v_choice.isdigit() and 1 <= int(v_choice) <= len(vocal_keys):
        vocal = vocal_keys[int(v_choice) - 1]
    else:
        vocal = v_choice
    mood = input("분위기 (auto / nostalgic / joyful / heartbreak / comfort / passionate) [기본: auto]: ").strip() or "auto"
    selected_genre_key = studio.resolve_genre(selected_genre)
    chord_opts = studio.config["genres"][selected_genre_key].get("chord_progression_options", [])
    selected_chord = None
    if chord_opts:
        print("\n[추천 코드 진행 옵션]")
        for idx, opt in enumerate(chord_opts, start=1):
            print(f"  {idx}. {opt['label']} — {opt['progression']}")
        c_choice = input("코드 진행 번호 또는 키 입력 [기본: 1]: ").strip()
        if c_choice:
            if c_choice.isdigit() and 1 <= int(c_choice) <= len(chord_opts):
                selected_chord = chord_opts[int(c_choice) - 1]["key"]
            else:
                selected_chord = c_choice
    classical_ans = input("클래식 현악·피아노 아르페지오 편곡을 가미할까요? (y/N): ").strip().lower()
    use_classical_flag = classical_ans in ("y", "yes")
    memo = input("곡 메모를 입력하세요 (작사 의도·수정 포인트 등 / 엔터 시 빈 메모란 생성):\n> ").strip()

    res = studio.generate(
        story=story,
        genre_input=selected_genre,
        mood_key=mood,
        vocal_key=vocal,
        chord_key=selected_chord,
        memo=memo,
        classical_infusion=use_classical_flag,
    )
    print("\n" + format_result_markdown(res))

    save_path_str = input("결과와 곡별 메모 파일을 저장할까요? (예: my_song.md / 엔터 시 건너뜀): ").strip()
    if save_path_str:
        saved, memo_saved = save_result(res, Path(save_path_str), save_memo_file=True)
        print(f"✅ 곡 파일 저장 완료: {saved}")
        if memo_saved:
            print(f"📝 곡 메모·가사 기록 파일 저장 완료: {memo_saved}")

    print("\n[곡 재생 길이 설정 (3분 ~ 최대 5분)]")
    print("  1. 3분 (180초, 기본)")
    print("  2. 3분 30초 (210초)")
    print("  3. 4분 (240초)")
    print("  4. 5분 (300초, 최대)")
    dur_choice = input("길이 번호 또는 시간 입력(예: 3분, 4:30, 240초) [기본: 1]: ").strip()
    dur_preset = {"": "180", "1": "180", "2": "210", "3": "240", "4": "300"}
    target_sec = BackingTrackSynthesizer.parse_duration_seconds(dur_preset.get(dur_choice, dur_choice), clamp_song_range=True)
    target_bars = BackingTrackSynthesizer.calculate_bars_for_duration(res, target_sec)
    print(f"⏱️  설정된 곡 길이: {target_sec // 60}분 {target_sec % 60:02d}초 ({target_sec}초 · {target_bars}마디)")

    print("\n[트랙별 분리 재생 & 프로그램 내 오프라인 다운로드]")
    print("  1. 🥁 템포 · 코드 반주만 재생")
    print("  2. 🎤 가사 보컬 가이드만 재생")
    print("  3. 🎵 실제 음악 합본(반주 + 가사) 재생")
    print("  4. 📁 3개 트랙 + 실제 음악(.wav/.mp3/.mp4) 오프라인 폴더 일괄 저장")
    print("  5. 🗜️  전체 트랙 + 실제 음악 + 가사 한 번에 ZIP 일괄 다운로드/저장")
    audio_choice = input("번호 또는 저장 파일명 입력 (엔터 시 건너뜀): ").strip()
    if audio_choice in {"1", "2", "3"}:
        mode_map = {"1": "tempo", "2": "lyrics", "3": "full"}
        t_mode = mode_map[audio_choice]
        tmp_wav = Path.cwd() / f"koogle_preview_{t_mode}.wav"
        BackingTrackSynthesizer.save_wav(res, tmp_wav, bars=target_bars, track_mode=t_mode)
        print(f"🎹 [{t_mode}] 트랙 생성 완료: {tmp_wav}")
        ok, msg = play_audio_file(tmp_wav)
        print(("🔊 " if ok else "ℹ️ ") + msg)
    elif audio_choice == "4":
        dl_dir = Path.cwd() / "koogle_downloads"
        saved_list = BackingTrackSynthesizer.save_offline_bundle(res, dl_dir, bars=target_bars)
        for p in saved_list:
            print(f"💾 오프라인 저장 완료: {p}")
    elif audio_choice == "5":
        safe_t = re.sub(r"[^\w가-힣-]+", "_", res.title).strip("_") or "koogle_song"
        zp = Path.cwd() / f"{safe_t}_전체패키지.zip"
        BackingTrackSynthesizer.save_offline_zip(res, zp, bars=target_bars)
        print(f"🗜️  전체 일괄 ZIP 저장 완료: {zp}")
    elif audio_choice:
        out_media = Path(audio_choice)
        ext = out_media.suffix.lower()
        try:
            if ext == ".mp3":
                BackingTrackSynthesizer.save_mp3(res, out_media, bars=target_bars, track_mode="full")
                print(f"🎵 MP3 오디오 저장 완료: {out_media}")
            elif ext == ".mp4":
                BackingTrackSynthesizer.save_mp4(res, out_media, bars=target_bars, track_mode="full")
                print(f"🎬 MP4 뮤직비디오 저장 완료: {out_media}")
            else:
                BackingTrackSynthesizer.save_wav(res, out_media, bars=target_bars, track_mode="full")
                print(f"🎹 WAV 오디오 저장 완료: {out_media}")
            play_now = input("지금 바로 재생할까요? (y/N): ").strip().lower()
            if play_now in ("y", "yes"):
                ok, msg = play_audio_file(out_media)
                print(("🔊 " if ok else "ℹ️ ") + msg)
        except RuntimeError as e:
            print(f"❌ 미디어 생성 오류: {e}")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="쿠글 음악 생성기 — AI 대중가요·트롯·샹송 가사·곡 프롬프트 자동 생성 프로그램 (곡별 메모·가사 기록 및 JSON 설정 업데이트 지원)"
    )
    parser.add_argument("--story", "-s", type=str, help="노래 주제 또는 서술형 스토리")
    parser.add_argument("--genre", "-g", type=str, default="traditional_trot", help="장르 키 또는 이름 (예: traditional_trot, 세미트롯, 발라드, kpop)")
    parser.add_argument("--mood", "-m", type=str, default="auto", help="분위기 (auto, nostalgic, joyful, heartbreak, comfort, passionate)")
    parser.add_argument("--vocal", "-v", type=str, default="female", help="보컬 및 아티스트 창법 스타일 (female, male, duet, female_chanson_diva, male_warm_narrator, trot_emotional_kkukki, ballad_clear_soprano, duet_harmony, child_adult_dialogue, father_warm_narration, trot_energetic_tenor, indie_whisper_acoustic, kpop_group_harmony, opera_crossover_tenor)")
    parser.add_argument("--bpm", type=int, default=None, help="사용자 지정 BPM (40~220)")
    parser.add_argument("--chord", type=str, default=None, help="장르별 추천 코드 진행 키 (예: trot_minor_classic, dance_trot_disco, classic_korean, kpop_retro_synth, indie_maj7_lofi)")
    parser.add_argument("--title", type=str, default=None, help="사용자 지정 곡 제목")
    parser.add_argument("--memo", "-M", type=str, default="", help="곡별 메모 만들기란에 기록할 내용 (포함/제외/후렴/분위기/템포 지시 시 가사 자동 반영)")
    parser.add_argument("--memo-file", type=Path, default=None, help="저장된 *_memo.md 또는 텍스트 메모 파일을 읽어 그 내용대로 가사를 재생성")
    parser.add_argument("--seed", type=int, default=None, help="랜덤 시드 (재현 가능한 결과 생성용)")
    parser.add_argument("--config", "-c", type=Path, default=None, help="외부 장르 설정 JSON 파일 경로")
    parser.add_argument("--init-config", type=Path, nargs="?", const=Path(DEFAULT_CONFIG_FILENAME), help="업데이트용 genres_config.json 템플릿 파일 생성")
    parser.add_argument("--list-genres", action="store_true", help="현재 설정된 지원 장르 목록 출력")
    parser.add_argument("--save", "-o", type=Path, default=None, help="생성 결과를 .md 또는 .json 파일로 저장 (함께 *_memo.md 파일 자동 생성)")
    parser.add_argument("--no-memo-file", action="store_true", help="--save 사용 시 별도의 *_memo.md 파일 생성을 생략")
    parser.add_argument("--memo-log", type=Path, default=None, help="생성된 곡의 메모와 들어간 가사를 누적 메모장 파일에 추가")
    parser.add_argument("--audio", type=Path, default=None, help="생성된 곡의 반주 미디어(.wav / .mp3 / .mp4) 저장 경로")
    parser.add_argument("--mp3", type=Path, default=None, help="생성된 곡의 반주 오디오(.mp3) 저장 경로")
    parser.add_argument("--mp4", type=Path, default=None, help="커버·가사·오디오 파형이 포함된 뮤직비디오(.mp4) 저장 경로")
    parser.add_argument("--play", action="store_true", help="생성 후 반주 오디오(.wav)를 바로 재생")
    parser.add_argument("--bars", type=int, default=None, help="반주 오디오 길이(마디 수 직접 지정 시 우선 적용)")
    parser.add_argument("--duration", "-d", type=str, default="180", help="목표 곡 길이 (3분=180초 ~ 최대 5분=300초, 예: 180, 3분, 4:30, 5m)")
    parser.add_argument("--quality", choices=["studio", "fast"], default="studio", help="오디오 음질 (studio=44.1kHz 스테레오 마스터, fast=22kHz 경량)")
    parser.add_argument("--track", choices=["tempo", "lyrics", "full"], default="full", help="오디오 트랙 모드 (tempo=템포반주만, lyrics=가사보컬만, full=실제음악합본)")
    parser.add_argument("--classical", action="store_true", help="선택한 장르에 클래식 현악 4중주·피아노 아르페지오 편곡을 가미")
    parser.add_argument("--offline-dir", type=Path, default=None, help="템포·가사·실제음악(.wav/.mp3/.mp4) 전체를 오프라인 폴더에 일괄 저장")
    parser.add_argument("--bundle-zip", type=Path, default=None, help="전체 트랙과 가사·메모를 하나의 ZIP 파일로 일괄 저장")
    parser.add_argument("--web", action="store_true", help="독립 로컬 웹 플레이어 및 일괄 다운로드 서버 실행 (기본 실행 모드)")
    parser.add_argument("--cli", action="store_true", help="터미널 대화형(CLI) 모드로 실행")
    parser.add_argument("--port", type=int, default=8765, help="웹 플레이어 서버 포트 (기본 8765)")
    parser.add_argument("--library-dir", type=Path, default=Path("./koogle_downloads"), help="웹 플레이어가 스캔할 완성곡 라이브러리 폴더")
    parser.add_argument("--no-browser", action="store_true", help="--web 실행 시 브라우저 자동 열기 비활성화")
    parser.add_argument("--test", action="store_true", help="내장 단위 테스트 실행")

    args = parser.parse_args(argv)

    if args.test:
        return run_self_tests()

    if args.init_config is not None:
        out_cfg = export_default_config(args.init_config)
        print(f"✅ 기본 장르 설정 파일이 생성되었습니다: {out_cfg}")
        print("이 JSON 파일을 수정해 새 장르나 악기, 프롬프트 태그를 손쉽게 업데이트할 수 있습니다.")
        return 0

    try:
        config, config_source = load_config(args.config)
        studio = SongPromptStudio(config)
    except (FileNotFoundError, json.JSONDecodeError, ConfigError) as e:
        print(f"❌ 설정 로드 오류: {e}", file=sys.stderr)
        return 1

    if args.list_genres:
        print(f"[지원 장르 목록 - 설정 출처: {config_source}]")
        for g_key, g_name in studio.list_genres():
            g = studio.config["genres"][g_key]
            print(f"- {g_key}: {g_name} (기본 {g['default_bpm']} BPM)")
        return 0

    if args.web or (not args.cli and not args.story and args.memo_file is None):
        server = KoogleWebPlayerServer(studio=studio, library_dir=args.library_dir, port=args.port)
        server.serve_forever(open_browser=not args.no_browser)
        return 0

    if args.story or args.memo_file is not None:
        effective_story = args.story or ""
        effective_memo = args.memo
        if args.memo_file is not None:
            if not args.memo_file.exists():
                print(f"❌ 메모 파일을 찾을 수 없습니다: {args.memo_file}", file=sys.stderr)
                return 1
            raw_file_text = args.memo_file.read_text(encoding="utf-8")
            extracted = MemoDirectiveParser.extract_memo_from_markdown(raw_file_text)
            effective_memo = f"{extracted}\n{effective_memo}".strip() if effective_memo else extracted
            if not effective_story:
                effective_story = MemoDirectiveParser.extract_story_from_markdown(raw_file_text)

        try:
            res = studio.generate(
                story=effective_story,
                genre_input=args.genre,
                mood_key=args.mood,
                vocal_key=args.vocal,
                custom_bpm=args.bpm,
                custom_title=args.title,
                chord_key=args.chord,
                memo=effective_memo,
                seed=args.seed,
                classical_infusion=args.classical,
            )
        except ValueError as e:
            print(f"❌ 입력 오류: {e}", file=sys.stderr)
            return 1

        print(format_result_markdown(res))
        if args.save:
            saved, memo_saved = save_result(
                res,
                args.save,
                save_memo_file=not args.no_memo_file,
            )
            print(f"✅ 곡 파일 저장 완료: {saved}")
            if memo_saved:
                print(f"📝 곡 메모·가사 기록 파일 저장 완료: {memo_saved}")
        if args.memo_log:
            logged = append_memo_log(res, args.memo_log)
            print(f"📚 누적 메모장에 추가 완료: {logged}")
        if args.bars is not None:
            bars_count = max(4, args.bars)
        else:
            dur_sec = BackingTrackSynthesizer.parse_duration_seconds(args.duration, clamp_song_range=True)
            bars_count = BackingTrackSynthesizer.calculate_bars_for_duration(res, dur_sec)
        play_target: Optional[Path] = None
        if args.audio is not None:
            ext = args.audio.suffix.lower()
            try:
                if ext == ".mp3":
                    BackingTrackSynthesizer.save_mp3(res, args.audio, bars=bars_count, track_mode=args.track, quality=args.quality)
                    print(f"🎵 MP3 오디오 저장 완료: {args.audio}")
                elif ext == ".mp4":
                    BackingTrackSynthesizer.save_mp4(res, args.audio, bars=bars_count, track_mode=args.track, quality=args.quality)
                    print(f"🎬 MP4 뮤직비디오 저장 완료: {args.audio}")
                else:
                    BackingTrackSynthesizer.save_wav(res, args.audio, bars=bars_count, track_mode=args.track, quality=args.quality)
                    print(f"🎹 WAV 오디오 저장 완료: {args.audio}")
                play_target = args.audio
            except RuntimeError as e:
                print(f"❌ 미디어 생성 오류: {e}", file=sys.stderr)
                return 1

        if args.mp3 is not None:
            try:
                BackingTrackSynthesizer.save_mp3(res, args.mp3, bars=bars_count, track_mode=args.track, quality=args.quality)
                print(f"🎵 MP3 오디오 저장 완료: {args.mp3}")
                play_target = play_target or args.mp3
            except RuntimeError as e:
                print(f"❌ MP3 생성 오류: {e}", file=sys.stderr)
                return 1

        if args.mp4 is not None:
            try:
                BackingTrackSynthesizer.save_mp4(res, args.mp4, bars=bars_count, track_mode=args.track, quality=args.quality)
                print(f"🎬 MP4 뮤직비디오 저장 완료: {args.mp4}")
                play_target = play_target or args.mp4
            except RuntimeError as e:
                print(f"❌ MP4 생성 오류: {e}", file=sys.stderr)
                return 1

        if args.offline_dir is not None:
            saved_list = BackingTrackSynthesizer.save_offline_bundle(res, args.offline_dir, bars=bars_count, quality=args.quality)
            for p in saved_list:
                print(f"💾 오프라인 저장 완료: {p}")
        if args.bundle_zip is not None:
            zp = BackingTrackSynthesizer.save_offline_zip(res, args.bundle_zip, bars=bars_count, quality=args.quality)
            print(f"🗜️  전체 일괄 ZIP 저장 완료: {zp}")
        if args.play:
            if play_target is None:
                play_target = (args.save.with_suffix(".wav") if args.save else Path.cwd() / "koogle_preview.wav")
                BackingTrackSynthesizer.save_wav(res, play_target, bars=bars_count, track_mode=args.track, quality=args.quality)
                print(f"🎹 WAV 오디오 저장 완료: {play_target}")
            ok, msg = play_audio_file(play_target)
            print(("🔊 " if ok else "ℹ️ ") + msg)
        return 0

    interactive_cli(studio, config_source)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
