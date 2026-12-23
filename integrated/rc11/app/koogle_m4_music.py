# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
# -*- coding: utf-8 -*-
"""
KOOGLE 모듈 4 · AI 음악 & 100% 무료 가수 보컬 스튜디오 (koogle_m4_music.py, 기본 포트 8794)
================================================================================
[v4 업그레이드 — 최대 3분 30초~4분 풀송 + 100% 무료(0원) 가수 보컬 + 원클릭 다운로드]
  1. 최대 3분 30초 ~ 4분(약 210~240초) 한 곡 전체(Full Song) 기본 지원
     - Intro -> Verse1 -> PreChorus1 -> Chorus1 -> Interlude -> Verse2
       -> PreChorus2 -> Chorus2 -> Bridge -> Final Chorus -> Outro
     - 기본값: 88마디 (92 BPM 기준 약 3분 50초) · '3분 30초~4분 자동 맞춤' 지원
     - 최대 4분(240초)까지 완전 무료(0원) 로컬 합성 · 구글 유료 API 미사용
  2. 가수가 노래를 부르는 듯한 무료(0원) 포먼트 가창 엔진 고도화
     - 한글 자모 분해(초성 파열음/마찰음·중성 F1/F2/F3 포먼트·종성 비강 공명)
     - 섹션별 선율 아크(Melodic Arc), 프레이즈 숨 쉬기, 글로탈 펄스 배음 모델
     - 비브라토, 피치 글라이드(포르타멘토), 후렴구 3도+옥타브 화음 코러스, 스테레오 더블링
  3. 곡 파일(보컬+반주 WAV, MR WAV, MIDI) 원클릭 다운로드 완벽 보장
     - 스트리밍 재생(?inline=1)과 파일 다운로드(Content-Disposition: attachment) 분리
     - 기존 윈도우 폼(HTML UI 배치·컨트롤·피아노롤·대화형 창·#koogle-tip) 100% 유지
================================================================================
"""

import koogle_errors as guard
import argparse
import array
import base64
import hashlib
import hmac
import json
import math
import os
import py_compile
import re
import secrets
import shutil
import smtplib
import socket
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import wave
import webbrowser
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

try:
    import numpy as np
    HAS_NUMPY = True
except Exception:
    np = None
    HAS_NUMPY = False

# ==============================================================================
# [1] 기본 경로 · 상수 · 공통 보안 금고 (sys.frozen 단일 실행파일 대응)
# ==============================================================================
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()

MUSIC_VERSION = "2026.5.2"
DEFAULT_PORT = 8794
MAX_SONG_SEC = 240.0  # 최대 4분(240초) 상한

STATE_PATH = BASE_DIR / "koogle_m4_music_state.json"
OUT_MUSIC_DIR = BASE_DIR / "koogle_music_out"
VAULT_KEY_PATH = BASE_DIR / "koogle_vault.key"
DEV_MAIL_CFG_PATH = BASE_DIR / "koogle_dev_mail_config.json"
DEV_MAIL_QUEUE_PATH = BASE_DIR / "koogle_dev_mail_queue.json"
STAGING_DIR = BASE_DIR / "koogle_staging"
BACKUP_DIR = BASE_DIR / "koogle_backups"

SERVER_REF = {"server": None}
MUSIC_LOCK = threading.Lock()

UPDATER_STATE = {
    "server_url": "",
    "online": False,
    "update_ready": False,
    "pending_file": "",
    "pending_sha": "",
    "pending_ver": "",
    "last_check": "",
    "status_msg": f"독립 실행 모드 (v{MUSIC_VERSION} · 0원 무료 4분 풀송)",
}


def _atomic_write_json(path: Path, data) -> None:
    guard.write_json(path, data)


def _ensure_vault_key() -> bytes:
    return guard.vault(VAULT_KEY_PATH)


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    cnt = 0
    while len(out) < length:
        out.extend(hashlib.sha256(key + nonce + cnt.to_bytes(4, "big")).digest())
        cnt += 1
    return bytes(out[:length])


def vault_encrypt(plain: str) -> str:
    if not plain:
        return ""
    if plain.startswith("ENC1:"):
        return plain
    key = _ensure_vault_key()
    nonce = secrets.token_bytes(16)
    pt = plain.encode("utf-8")
    ks = _keystream(key, nonce, len(pt))
    ct = bytes(a ^ b for a, b in zip(pt, ks))
    tag = hmac.new(key, nonce + ct, hashlib.sha256).digest()
    return "ENC1:" + base64.urlsafe_b64encode(nonce + tag + ct).decode("ascii")


def vault_decrypt(token: str) -> str:
    if not token:
        return ""
    if not token.startswith("ENC1:"):
        return token
    try:
        key = _ensure_vault_key()
        blob = base64.urlsafe_b64decode(token[5:].encode("ascii"))
        nonce, tag, ct = blob[:16], blob[16:48], blob[48:]
        exp = hmac.new(key, nonce + ct, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, exp):
            return ""
        ks = _keystream(key, nonce, len(ct))
        return bytes(a ^ b for a, b in zip(ct, ks)).decode("utf-8")
    except Exception:
        return ""


# ==============================================================================
# [2] 10개 장르 · 조성 · 14종 무료 가수 창법 프리셋 · 한글 음운/포먼트 파서
# ==============================================================================
GENRE_PRESETS = {
    "한국 가요 (K-Pop·발라드)": {"bpm": 92, "key": "C Major", "mood": "감성적·서정적", "prog": [0, 7, 9, 5], "style": "kpop", "singer": "kpop_female"},
    "트로트 (Trot·성인가요)": {"bpm": 116, "key": "A Minor", "mood": "흥겹고 구수한", "prog": [0, 3, 7, 0], "style": "trot", "singer": "trot_king"},
    "시티팝 (City Pop)": {"bpm": 108, "key": "F Major", "mood": "레트로·청량한", "prog": [5, 7, 4, 9], "style": "citypop", "singer": "citypop_breeze"},
    "R&B 소울": {"bpm": 82, "key": "Eb Major", "mood": "그루비·감미로운", "prog": [2, 7, 0, 9], "style": "rnb", "singer": "rnb_soul"},
    "Lo-Fi Chill": {"bpm": 78, "key": "D Minor", "mood": "차분하고 몽환적인", "prog": [0, 5, 3, 7], "style": "lofi", "singer": "indie_dream"},
    "Jazz Café": {"bpm": 96, "key": "Bb Major", "mood": "따뜻하고 세련된", "prog": [2, 7, 0, 9], "style": "jazz", "singer": "jazz_crooner"},
    "Acoustic Healing": {"bpm": 86, "key": "G Major", "mood": "편안한 힐링", "prog": [0, 7, 9, 5], "style": "acoustic", "singer": "acoustic_folk"},
    "Cinematic Ambient": {"bpm": 72, "key": "C Minor", "mood": "웅장하고 서사적인", "prog": [0, 8, 3, 10], "style": "ambient", "singer": "choir_harmony"},
    "Synth Pop": {"bpm": 118, "key": "A Minor", "mood": "경쾌하고 역동적인", "prog": [0, 5, 7, 9], "style": "synth", "singer": "synth_vocaloid"},
    "Classical Piano": {"bpm": 84, "key": "C Major", "mood": "우아하고 서정적인", "prog": [0, 5, 7, 0], "style": "classical", "singer": "ballad_diva"},
}

KEY_ROOT_MIDI = {
    "C Major": 60, "G Major": 67, "F Major": 65, "Bb Major": 58, "Eb Major": 63,
    "A Minor": 57, "D Minor": 62, "C Minor": 60,
}

# 14종 무료(0원) 가수 · 아티스트 창법 프리셋
SINGER_PRESETS = {
    "kpop_female": {"label": "🎤 감성 여가수 (소프라노)", "octave": 1, "vib_hz": 5.4, "vib_depth": 0.017, "scoop": 0.022, "breath": 0.06, "bright": 1.16, "harmony": True},
    "kpop_male": {"label": "🎤 감성 남가수 (테너)", "octave": 0, "vib_hz": 5.1, "vib_depth": 0.015, "scoop": 0.019, "breath": 0.05, "bright": 0.96, "harmony": True},
    "ballad_diva": {"label": "💎 파워 발라드 디바", "octave": 1, "vib_hz": 5.8, "vib_depth": 0.025, "scoop": 0.028, "breath": 0.07, "bright": 1.28, "harmony": True},
    "trot_king": {"label": "🎶 트로트 정통 (꺾기 창법)", "octave": 0, "vib_hz": 6.4, "vib_depth": 0.036, "scoop": 0.068, "breath": 0.04, "bright": 1.10, "harmony": False},
    "trot_queen": {"label": "🎶 트로트 여왕 (애교 꺾기)", "octave": 1, "vib_hz": 6.6, "vib_depth": 0.034, "scoop": 0.062, "breath": 0.05, "bright": 1.22, "harmony": False},
    "citypop_breeze": {"label": "🌆 시티팝 청량 보컬", "octave": 1, "vib_hz": 5.0, "vib_depth": 0.012, "scoop": 0.015, "breath": 0.09, "bright": 1.18, "harmony": True},
    "rnb_soul": {"label": "🎷 R&B 소울 (그루브·런)", "octave": 0, "vib_hz": 5.6, "vib_depth": 0.022, "scoop": 0.045, "breath": 0.08, "bright": 1.05, "harmony": True},
    "acoustic_folk": {"label": "🎸 어쿠스틱 포크 (담백함)", "octave": 0, "vib_hz": 4.6, "vib_depth": 0.010, "scoop": 0.012, "breath": 0.07, "bright": 0.92, "harmony": False},
    "indie_dream": {"label": "🌙 인디 드림 (몽환 톤)", "octave": 1, "vib_hz": 4.8, "vib_depth": 0.012, "scoop": 0.015, "breath": 0.12, "bright": 0.96, "harmony": True},
    "choir_harmony": {"label": "✨ 합창 하모니 (3도+옥타브)", "octave": 0, "vib_hz": 5.2, "vib_depth": 0.015, "scoop": 0.010, "breath": 0.04, "bright": 1.12, "harmony": True},
    "synth_vocaloid": {"label": "🎹 신스 보컬 (또렷한 포먼트)", "octave": 1, "vib_hz": 5.5, "vib_depth": 0.010, "scoop": 0.008, "breath": 0.02, "bright": 1.32, "harmony": True},
    "jazz_crooner": {"label": "☕ 재즈 크루너 (따뜻한 저음)", "octave": -1, "vib_hz": 4.9, "vib_depth": 0.018, "scoop": 0.030, "breath": 0.09, "bright": 0.85, "harmony": False},
    "rock_power": {"label": "⚡ 록 파워 보컬 (강렬 배음)", "octave": 0, "vib_hz": 5.9, "vib_depth": 0.020, "scoop": 0.022, "breath": 0.05, "bright": 1.35, "harmony": True},
    "child_bright": {"label": "🌸 맑은 청아 보컬", "octave": 1, "vib_hz": 4.4, "vib_depth": 0.008, "scoop": 0.010, "breath": 0.03, "bright": 1.25, "harmony": False},
}

# 모음별 성도 공명 포먼트 주파수 (F1, F2, F3) Hz
VOWEL_FORMANTS = {
    "a": (730.0, 1090.0, 2440.0),    # ㅏ, ㅑ
    "eo": (570.0, 840.0, 2410.0),    # ㅓ, ㅕ
    "o": (450.0, 700.0, 2400.0),     # ㅗ, ㅛ
    "u": (300.0, 870.0, 2240.0),     # ㅜ, ㅠ
    "eu": (400.0, 1400.0, 2300.0),   # ㅡ
    "i": (270.0, 2290.0, 3010.0),    # ㅣ
    "e": (530.0, 1840.0, 2480.0),    # ㅐ, ㅔ
}

_JUNG_TO_VOWEL = [
    "a", "e", "a", "e", "eo", "e", "eo", "e", "o", "a", "e",
    "e", "o", "u", "eo", "e", "i", "u", "eu", "i", "i",
]
_CHO_BREATH = {"ㅎ", "ㅅ", "ㅆ", "ㅊ", "ㅋ", "ㅌ", "ㅍ"}
_CHO_PLOSIVE = {"ㄱ", "ㄲ", "ㄷ", "ㄸ", "ㅂ", "ㅃ", "ㅈ", "ㅉ", "ㅋ", "ㅌ", "ㅍ"}
_CHO_LIST = list("ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ")

DEFAULT_SAMPLE_LYRICS = (
    "바람이 불어오는 창가에 서서\n"
    "오늘도 너의 이름을 불러보네\n"
    "시간이 흘러가도 변하지 않을\n"
    "우리의 노래가 하늘에 퍼져가\n"
    "빛나는 별빛 아래 손을 잡고서\n"
    "끝없이 이어지는 멜로디를 따라\n"
    "마음이 닿는 곳에 언제나 함께해\n"
    "영원히 기억될 이 밤의 노래\n"
    "달빛이 비추는 길 위를 걸으며\n"
    "숨겨온 진심을 조용히 전해봐\n"
    "어둠이 깊어질수록 더 밝아지는\n"
    "우리의 목소리 세상에 울려 퍼져"
)


def parse_lyrics_to_syllables(lyrics: str) -> list[dict]:
    """가사(한국어/영어)를 음절별 포먼트·자음(파열/숨소리)·종성(비음) 특성으로 분해합니다."""
    text = (lyrics or "").strip() or DEFAULT_SAMPLE_LYRICS
    sylls = []
    for ch in text:
        code = ord(ch)
        if 0xAC00 <= code <= 0xD7A3:
            idx = code - 0xAC00
            cho = _CHO_LIST[idx // 588]
            jung = (idx % 588) // 28
            jong = idx % 28
            vowel = _JUNG_TO_VOWEL[jung]
            sylls.append({
                "char": ch,
                "vowel": vowel,
                "breath": 0.16 if cho in _CHO_BREATH else 0.04,
                "plosive": cho in _CHO_PLOSIVE,
                "nasal": jong in (4, 16, 21),  # ㄴ, ㅁ, ㅇ
            })
        elif ch.lower() in "aeiouy":
            vmap = {"a": "a", "e": "e", "i": "i", "o": "o", "u": "u", "y": "i"}
            sylls.append({"char": ch, "vowel": vmap[ch.lower()], "breath": 0.05, "plosive": False, "nasal": False})
    if not sylls:
        for v in ("a", "eo", "o", "u", "i", "e"):
            sylls.append({"char": v, "vowel": v, "breath": 0.05, "plosive": False, "nasal": False})
    return sylls

# ==============================================================================
# [3] 최대 3분30초~4분 한 곡(Full Song) 심볼릭 작곡 · 무료 가수 보컬 합성 엔진
# ==============================================================================
def _midi_to_freq(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def calc_bars_for_duration(bpm: int, target_sec: float = 225.0) -> int:
    """목표 재생 시간(기본 225초 = 3분 45초, 3분 30초~4분 범위)에 맞는 4의 배수 마디 수를 계산합니다."""
    bar_sec = (60.0 / max(55, min(170, bpm))) * 4.0
    raw_bars = int(round(min(MAX_SONG_SEC, max(16.0, target_sec)) / bar_sec))
    aligned = max(8, min(160, ((raw_bars + 2) // 4) * 4))
    while aligned * bar_sec > MAX_SONG_SEC + 2.0 and aligned > 8:
        aligned -= 4
    return aligned


def _section_map(bars: int) -> list[tuple[str, int]]:
    """마디 수에 맞는 한 곡(Full Song) 기승전결 송 폼을 반환합니다."""
    if bars >= 96:
        rem = bars - 96
        return [
            ("intro", 4), ("verse1", 16), ("prechorus", 8), ("chorus1", 16),
            ("interlude", 4), ("verse2", 16), ("prechorus2", 8), ("chorus2", 16),
            ("bridge", 4), ("outro", 4 + rem),
        ]
    if bars >= 84:
        return [
            ("intro", 4), ("verse1", 16), ("prechorus", 8), ("chorus1", 16),
            ("interlude", 4), ("verse2", 12), ("bridge", 8), ("chorus2", 12),
            ("outro", max(4, bars - 80)),
        ]
    if bars >= 64:
        return [("intro", 4), ("verse1", 16), ("chorus1", 16), ("verse2", 12), ("bridge", 4), ("chorus2", 8), ("outro", max(4, bars - 60))]
    if bars >= 32:
        return [("intro", 2), ("verse1", 10), ("chorus1", 12), ("bridge", 4), ("outro", max(4, bars - 28))]
    if bars >= 16:
        return [("intro", 2), ("verse1", 6), ("chorus1", 6), ("outro", max(2, bars - 14))]
    return [("verse1", max(1, bars // 2)), ("chorus1", max(1, bars - bars // 2))]


def parse_music_prompt(prompt_text: str) -> dict:
    raw = re.sub(r"\s+", " ", (prompt_text or "").strip())
    low = raw.lower()
    genre = "한국 가요 (K-Pop·발라드)"
    for g in GENRE_PRESETS:
        if any(tok in low for tok in [g.lower(), g.split("(")[0].strip().lower()]):
            genre = g
            break
    if "트로트" in raw or "trot" in low or "꺾기" in raw:
        genre = "트로트 (Trot·성인가요)"
    elif "시티팝" in raw or "city" in low:
        genre = "시티팝 (City Pop)"
    elif "r&b" in low or "알앤비" in raw or "소울" in raw:
        genre = "R&B 소울"
    elif "로파이" in raw or "lofi" in low or "lo-fi" in low:
        genre = "Lo-Fi Chill"
    elif "재즈" in raw or "jazz" in low:
        genre = "Jazz Café"
    elif "어쿠스틱" in raw or "힐링" in raw:
        genre = "Acoustic Healing"
    elif "시네마" in raw or "웅장" in raw:
        genre = "Cinematic Ambient"
    elif "신스" in raw or "synth" in low:
        genre = "Synth Pop"
    elif "클래식" in raw or "피아노" in raw:
        genre = "Classical Piano"

    preset = GENRE_PRESETS[genre]
    bpm = preset["bpm"]
    m_bpm = re.search(r"(\d{2,3})\s*bpm", low)
    if m_bpm:
        bpm = max(55, min(170, int(m_bpm.group(1))))

    bars = calc_bars_for_duration(bpm, 225.0)  # 기본 3분 45초(3분30초~4분 풀송)
    m_bars = re.search(r"(\d{1,3})\s*마디", raw)
    if m_bars:
        bars = max(4, min(160, int(m_bars.group(1))))
    elif re.search(r"4\s*분",raw):
        bars = calc_bars_for_duration(bpm, 238.0)
    elif re.search(r"3\s*분",raw):
        bars = calc_bars_for_duration(bpm, 212.0)

    mood = preset["mood"]
    for m in ["신나는·경쾌한", "감성적·서정적", "흥겹고 구수한", "차분하고 몽환적인", "레트로·청량한", "웅장하고 서사적인"]:
        if any(w in raw for w in m.split("·")):
            mood = m
            break

    singer = preset["singer"]
    if "여가수" in raw or "소프라노" in raw:
        singer = "kpop_female"
    elif "남가수" in raw or "테너" in raw:
        singer = "kpop_male"
    elif "디바" in raw or "파워 발라드" in raw:
        singer = "ballad_diva"
    elif "합창" in raw or "하모니" in raw:
        singer = "choir_harmony"
    elif "꺾기" in raw:
        singer = "trot_king"

    return {"genre": genre, "mood": mood, "bpm": bpm, "key": preset["key"], "bars": bars, "singer": singer}


def compose_song(
    prompt: str = "",
    genre: str = "한국 가요 (K-Pop·발라드)",
    mood: str = "감성적·서정적",
    bpm: int = 92,
    key_name: str = "C Major",
    bars: int = 88,
    singer_preset: str = "kpop_female",
    lyrics: str = "",
) -> dict:
    """최대 3분30초~4분 한 곡 전체(Intro-Verse-PreChorus-Chorus-Interlude-Bridge-Outro) + 가사 보컬 악보를 생성합니다."""
    preset = GENRE_PRESETS.get(genre, GENRE_PRESETS["한국 가요 (K-Pop·발라드)"])
    style = preset["style"]
    bpm = max(55, min(170, int(bpm or preset["bpm"])))
    if int(bars or 0) <= 0:
        bars = calc_bars_for_duration(bpm, 225.0)
    bars = max(4, min(160, int(bars)))
    # 최대 4분(240초) 초과 시 마디 수 자동 제한
    bar_sec = (60.0 / bpm) * 4.0
    while bars > 8 and bars * bar_sec > MAX_SONG_SEC + 2.0:
        bars -= 1

    root_midi = KEY_ROOT_MIDI.get(key_name, 60)
    is_minor = "Minor" in key_name
    scale = [0, 2, 3, 5, 7, 8, 10] if is_minor else [0, 2, 4, 5, 7, 9, 11]
    prog = preset["prog"]

    if singer_preset not in SINGER_PRESETS:
        singer_preset = preset["singer"]
    sp = SINGER_PRESETS[singer_preset]
    syllables = parse_lyrics_to_syllables(lyrics)

    beat_sec = 60.0 / bpm
    total_sec = bars * bar_sec

    seed_int = int(hashlib.sha256(f"{prompt}|{genre}|{bpm}|{key_name}|{bars}|{singer_preset}".encode("utf-8")).hexdigest()[:8], 16)
    sections = _section_map(bars)
    bar_roles = []
    for sec_name, sec_cnt in sections:
        for idx_in_sec in range(sec_cnt):
            bar_roles.append((sec_name, idx_in_sec, sec_cnt))

    melody, harmony, bass, drums, vocal_notes = [], [], [], [], []
    syll_idx = 0
    prev_deg = 2  # 선율 순차 진행용 이전 음계 인덱스

    for b in range(bars):
        sec_name, idx_in_sec, sec_cnt = bar_roles[b]
        is_intro = sec_name == "intro"
        is_interlude = sec_name == "interlude"
        is_outro = sec_name == "outro"
        is_pre = "prechorus" in sec_name
        is_chorus = "chorus" in sec_name
        is_bridge = sec_name == "bridge"
        is_fill = (b % 4 == 3) and not is_outro

        chord_off = prog[(b + (2 if is_bridge else 0)) % len(prog)]
        chord_root = root_midi + chord_off
        third = 3 if is_minor else 4
        fifth = 7
        t0 = b * bar_sec

        # 1. 화음(Harmony Pad / Arpeggio)
        if not is_outro or idx_in_sec < sec_cnt - 1:
            vel_h = 52 if (is_intro or is_interlude) else (84 if is_chorus else (74 if is_pre else 66))
            for iv in (0, third, fifth, 12 if is_chorus else (11 if style in ("citypop", "jazz", "rnb") else 7)):
                if iv == 7 and style not in ("citypop", "jazz", "rnb") and not is_chorus:
                    continue
                harmony.append({"start": round(t0, 4), "dur": round(bar_sec * 0.94, 4), "pitch": chord_root + iv, "vel": vel_h})

        # 2. 베이스(Bass)
        if not is_intro and not (is_outro and idx_in_sec >= sec_cnt - 1):
            b_pitch = chord_root - 12
            if style == "trot":
                for k in range(4):
                    p = b_pitch if k % 2 == 0 else (b_pitch + fifth)
                    bass.append({"start": round(t0 + k * beat_sec, 4), "dur": round(beat_sec * 0.72, 4), "pitch": p, "vel": 96 if k % 2 == 0 else 78})
            elif style in ("citypop", "synth"):
                for k in range(8):
                    p = b_pitch + (12 if k in (3, 7) else 0)
                    bass.append({"start": round(t0 + k * beat_sec * 0.5, 4), "dur": round(beat_sec * 0.42, 4), "pitch": p, "vel": 88 if k % 2 == 0 else 72})
            else:
                for k in range(2):
                    p = b_pitch if k == 0 else (b_pitch + fifth)
                    bass.append({"start": round(t0 + k * beat_sec * 2.0, 4), "dur": round(beat_sec * 1.8, 4), "pitch": p, "vel": 84})

        # 3. 드럼(Drums)
        if not (is_intro and idx_in_sec < 2) and not (is_outro and idx_in_sec >= sec_cnt - 1):
            for step in range(8):
                ts = round(t0 + step * beat_sec * 0.5, 4)
                if step in (0, 4) or (is_chorus and step == 5):
                    drums.append({"start": ts, "dur": 0.12, "pitch": 36, "vel": 98 if is_chorus else 84})
                if step in (2, 6) or (is_fill and step >= 6):
                    drums.append({"start": ts, "dur": 0.12, "pitch": 38, "vel": 94 if is_fill else 82})
                drums.append({"start": ts, "dur": 0.08, "pitch": 42, "vel": 72 if step % 2 == 0 else 56})

        # 4. 멜로디 + 가수 가사 보컬 (섹션별 선율 아크 + 4마디 프레이즈 숨 쉬기)
        if not is_intro and not is_interlude and not is_outro:
            # 4마디마다 끝박(3.5박)은 가수 숨 쉬는 휴지기로 비워 자연스러운 프레이징 형성
            phrase_end = (b % 4 == 3)
            if is_chorus:
                pat = [0.0, 0.75, 1.5, 2.0, 2.75] if phrase_end else [0.0, 0.75, 1.5, 2.0, 2.75, 3.5]
            elif is_pre:
                pat = [0.0, 0.75, 1.5, 2.5] if phrase_end else [0.0, 0.75, 1.5, 2.25, 3.0]
            else:
                pat = [0.0, 1.0, 2.0] if phrase_end else [0.0, 1.0, 2.0, 3.0]

            for pi, bt in enumerate(pat):
                dur_b = (pat[pi + 1] - bt) if pi + 1 < len(pat) else (3.35 - bt if phrase_end else 4.0 - bt)
                dur_s = round(max(0.20, dur_b * beat_sec * 0.90), 4)
                # 순차 진행 위주 + 가끔 3도 도약으로 사람 노래 같은 선율 윤곽 생성
                step_choice = ((seed_int >> ((b + pi) % 16)) & 3)
                delta = [-1, 0, 1, 2 if is_chorus or is_pre else -1][step_choice]
                if pi == len(pat) - 1 and phrase_end:
                    prev_deg = 0 if is_chorus else 2  # 프레이즈 종지감
                else:
                    prev_deg = max(0, min(len(scale) - 1, prev_deg + delta))
                oct_lift = 12 if is_chorus else (5 if is_pre and idx_in_sec >= sec_cnt // 2 else 0)
                pitch_m = root_midi + scale[prev_deg] + oct_lift
                ts = round(t0 + bt * beat_sec, 4)
                vel_m = 106 if is_chorus else (96 if is_pre else 88)
                melody.append({"start": ts, "dur": dur_s, "pitch": pitch_m, "vel": vel_m})

                syl = syllables[syll_idx % len(syllables)]
                syll_idx += 1
                v_pitch = pitch_m + (sp["octave"] * 12)
                vocal_notes.append({
                    "start": ts,
                    "dur": dur_s,
                    "pitch": max(45, min(88, v_pitch)),
                    "vel": vel_m,
                    "vowel": syl["vowel"],
                    "breath": syl["breath"],
                    "plosive": syl.get("plosive", False),
                    "nasal": syl["nasal"],
                    "char": syl["char"],
                    "is_chorus": is_chorus,
                })
        elif is_intro or is_interlude:
            for pi in range(2):
                p = root_midi + scale[(b + pi * 2) % len(scale)]
                melody.append({"start": round(t0 + pi * 2.0 * beat_sec, 4), "dur": round(beat_sec * 1.6, 4), "pitch": p, "vel": 68})

    return {
        "id": uuid.uuid4().hex[:10],
        "title": f"{genre.split('(')[0].strip()} · {bars}마디 완성곡",
        "prompt": prompt or f"{genre} {mood} {bpm}BPM {bars}마디 1곡",
        "genre": genre,
        "mood": mood,
        "bpm": bpm,
        "key": key_name,
        "bars": bars,
        "singer_preset": singer_preset,
        "singer_label": sp["label"],
        "duration_sec": round(total_sec, 2),
        "sections": sections,
        "tracks": {"melody": melody, "harmony": harmony, "bass": bass, "drums": drums, "vocal": vocal_notes},
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }

def _render_vocal_pure_python(vocal_notes: list[dict], total_samples: int, sr: int, sp: dict, vocal_chorus: float) -> tuple[array.array, array.array]:
    """순수 Python 표준 라이브러리만으로 포먼트 가창 보컬(Lead + 후렴 3도 화음)을 합성합니다."""
    vl = array.array("f", [0.0]) * total_samples
    vr = array.array("f", [0.0]) * total_samples
    tbl_sz = 1024
    sin_tbl = array.array("f", [math.sin(2.0 * math.pi * i / tbl_sz) for i in range(tbl_sz)])

    vib_hz = sp["vib_hz"]
    vib_depth = sp["vib_depth"]
    scoop = sp["scoop"]
    bright = sp["bright"]
    breath_base = sp["breath"]
    harmony_on = vocal_chorus > 0

    prev_freq = None
    for idx, vn in enumerate(vocal_notes):
        s0 = max(0, int(vn["start"] * sr))
        n_len = max(64, int(vn["dur"] * sr))
        s1 = min(total_samples, s0 + n_len)
        if s1 <= s0:
            continue
        f0_target = _midi_to_freq(vn["pitch"])
        f_start = prev_freq if prev_freq else f0_target * (1.0 - scoop)
        prev_freq = f0_target

        f1, f2, f3 = VOWEL_FORMANTS.get(vn["vowel"], (570.0, 1200.0, 2400.0))
        if vn.get("nasal"):
            f1 = min(f1, 340.0)
        amp = (vn["vel"] / 127.0) * (0.50 if vn.get("is_chorus") else 0.41)
        glide_n = max(1, int(0.048 * sr))
        att_n = max(1, int((0.014 if vn.get("plosive") else 0.028) * sr))
        rel_n = max(1, int((0.085 if vn.get("nasal") else 0.055) * sr))
        breath_amt = min(0.24, breath_base + vn.get("breath", 0.04))

        harm_w = []
        for h in range(1, 15):
            hf = f0_target * h
            if hf > sr * 0.44:
                break
            w1 = math.exp(-((hf - f1) / 230.0) ** 2) * 1.15
            w2 = math.exp(-((hf - f2) / 310.0) ** 2) * 0.74 * bright
            w3 = math.exp(-((hf - f3) / 420.0) ** 2) * 0.35 * bright
            wn = math.exp(-((hf - 260.0) / 110.0) ** 2) * 0.45 if vn.get("nasal") else 0.0
            harm_w.append((h, (0.52 / (h ** 0.78)) + w1 + w2 + w3 + wn))

        phase = 0.0
        harm_phase = 0.0
        noise_seed = (idx * 2654435761 + 17) & 0xFFFFFFFF
        do_harm = harmony_on and vn.get("is_chorus")

        for k in range(s1 - s0):
            if k < att_n:
                env = k / att_n
            elif k > (s1 - s0 - rel_n):
                env = max(0.0, (s1 - s0 - k) / rel_n)
            else:
                env = 1.0

            t_sec = k / sr
            cur_f = f_start + (f0_target - f_start) * (k / glide_n) if k < glide_n else f0_target
            if t_sec > 0.16:
                cur_f *= (1.0 + vib_depth * math.sin(2.0 * math.pi * vib_hz * (t_sec - 0.16)))

            phase += cur_f * tbl_sz / sr
            if phase >= tbl_sz:
                phase %= tbl_sz

            val = 0.0
            for h, hw in harm_w:
                val += sin_tbl[int(phase * h) & 1023] * hw

            if k < att_n * 2:
                noise_seed = (1664525 * noise_seed + 1013904223) & 0xFFFFFFFF
                rnd = ((noise_seed >> 16) / 32768.0) - 1.0
                val += rnd * breath_amt * (1.0 - k / (att_n * 2))

            out = val * env * amp * 0.34
            pos = s0 + k
            vl[pos] += out
            vr[pos] += out

            if do_harm:
                harm_phase += (cur_f * 1.2599) * tbl_sz / sr
                if harm_phase >= tbl_sz:
                    harm_phase %= tbl_sz
                hv = (sin_tbl[int(harm_phase) & 1023] * 0.7 + sin_tbl[int(harm_phase * 2) & 1023] * 0.3) * env * amp * 0.19 * min(1.0, max(0.0, vocal_chorus))
                vl[pos] += hv * 0.75
                vr[pos] += hv * 1.10

    return vl, vr


def _render_song_numpy(song: dict, include_vocal: bool, vocal_chorus: float) -> tuple[bytes, int]:
    """NumPy 벡터화로 최대 4분(240초) 완성곡 + 포먼트 가수 보컬을 고속 합성합니다."""
    sr = 44100
    dur = float(song["duration_sec"]) + 1.5
    n = int(sr * dur)
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)

    tracks = song["tracks"]
    for tname, notes in [("harmony", tracks["harmony"]), ("bass", tracks["bass"]), ("melody", tracks["melody"])]:
        gain = 0.06 if (tname == "melody" and include_vocal) else (0.17 if tname == "harmony" else (0.26 if tname == "bass" else 0.16))
        for nt in notes:
            s0 = max(0, int(nt["start"] * sr))
            ln = max(64, int(nt["dur"] * sr))
            s1 = min(n, s0 + ln)
            if s1 <= s0:
                continue
            m = s1 - s0
            t = np.arange(m, dtype=np.float32) / sr
            freq = _midi_to_freq(nt["pitch"])
            env = np.minimum(1.0, t / 0.018) * np.exp(-t * (1.2 if tname == "bass" else 0.85))
            if tname == "bass":
                w = np.sin(2.0 * np.pi * freq * t) + 0.35 * np.sin(4.0 * np.pi * freq * t)
            elif tname == "harmony":
                w = np.sin(2.0 * np.pi * freq * t) + 0.3 * np.sin(2.0 * np.pi * freq * 1.003 * t) + 0.2 * np.sin(4.0 * np.pi * freq * t)
            else:
                w = np.sin(2.0 * np.pi * freq * t) + 0.28 * np.sin(4.0 * np.pi * freq * t)
            sig = w * env * (nt["vel"] / 127.0) * gain
            pan = 0.44 if tname == "harmony" else 0.5
            left[s0:s1] += sig * (1.0 - pan * 0.2)
            right[s0:s1] += sig * (0.8 + pan * 0.2)

    rng = np.random.default_rng(42)
    for dt in tracks["drums"]:
        s0 = max(0, int(dt["start"] * sr))
        ln = min(n - s0, int(0.16 * sr))
        if ln <= 16:
            continue
        t = np.arange(ln, dtype=np.float32) / sr
        vel = (dt["vel"] / 127.0) * 0.26
        if dt["pitch"] == 36:
            f_env = 52.0 + 95.0 * np.exp(-t * 38.0)
            sig = np.sin(2.0 * np.pi * np.cumsum(f_env) / sr) * np.exp(-t * 16.0) * vel
        elif dt["pitch"] == 38:
            sig = (rng.uniform(-1.0, 1.0, ln).astype(np.float32) * 0.7 + np.sin(2.0 * np.pi * 185.0 * t) * 0.4) * np.exp(-t * 22.0) * vel
        else:
            sig = rng.uniform(-1.0, 1.0, ln).astype(np.float32) * np.exp(-t * 48.0) * vel * 0.42
        left[s0:s0 + ln] += sig
        right[s0:s0 + ln] += sig

    if include_vocal and tracks.get("vocal"):
        sp = SINGER_PRESETS.get(song.get("singer_preset", "kpop_female"), SINGER_PRESETS["kpop_female"])
        vl = np.zeros(n, dtype=np.float32)
        vr = np.zeros(n, dtype=np.float32)
        prev_f = None
        for vn in tracks["vocal"]:
            s0 = max(0, int(vn["start"] * sr))
            ln = max(64, int(vn["dur"] * sr))
            s1 = min(n, s0 + ln)
            if s1 <= s0:
                continue
            m = s1 - s0
            t = np.arange(m, dtype=np.float32) / sr
            f_tgt = _midi_to_freq(vn["pitch"])
            f_st = prev_f if prev_f else f_tgt * (1.0 - sp["scoop"])
            prev_f = f_tgt
            f1, f2, f3 = VOWEL_FORMANTS.get(vn["vowel"], (570.0, 1200.0, 2400.0))
            if vn.get("nasal"):
                f1 = min(f1, 340.0)

            glide_t = np.minimum(1.0, t / 0.048)
            f_curve = f_st + (f_tgt - f_st) * glide_t
            vib = np.where(t > 0.16, 1.0 + sp["vib_depth"] * np.sin(2.0 * np.pi * sp["vib_hz"] * (t - 0.16)), 1.0)
            phase = 2.0 * np.pi * np.cumsum(f_curve * vib) / sr

            wave_v = np.zeros(m, dtype=np.float32)
            for h in range(1, 15):
                hf = f_tgt * h
                if hf > sr * 0.44:
                    break
                wn = math.exp(-((hf - 260.0) / 110.0) ** 2) * 0.45 if vn.get("nasal") else 0.0
                w = (0.52 / (h ** 0.78)) + math.exp(-((hf - f1) / 230.0) ** 2) * 1.15 + math.exp(-((hf - f2) / 310.0) ** 2) * 0.74 * sp["bright"] + math.exp(-((hf - f3) / 420.0) ** 2) * 0.35 * sp["bright"] + wn
                wave_v += np.sin(phase * h) * np.float32(w)

            att_sec = 0.014 if vn.get("plosive") else 0.028
            rel_sec = 0.085 if vn.get("nasal") else 0.055
            att = np.minimum(1.0, t / att_sec)
            rel = np.minimum(1.0, (t[-1] - t + 1.0 / sr) / rel_sec)
            breath = rng.uniform(-1.0, 1.0, m).astype(np.float32) * (sp["breath"] + vn.get("breath", 0.04)) * np.exp(-t * 32.0)
            amp = (vn["vel"] / 127.0) * (0.50 if vn.get("is_chorus") else 0.41) * 0.34
            sig_v = (wave_v + breath) * att * rel * amp
            vl[s0:s1] += sig_v
            vr[s0:s1] += sig_v

            if vocal_chorus > 0 and vn.get("is_chorus"):
                h_sig = (np.sin(phase * 1.2599) * 0.7 + np.sin(phase * 2.5198) * 0.3) * att * rel * amp * 0.52 * min(1.0, max(0.0, vocal_chorus))
                vl[s0:s1] += h_sig * 0.78
                vr[s0:s1] += h_sig * 1.12

        d1, d2 = int(0.018 * sr), int(0.037 * sr)
        if d2 < n:
            vl[d1:] += vr[:-d1] * 0.22
            vr[d2:] += vl[:-d2] * 0.22
        left += vl
        right += vr

    r1, r2 = int(0.037 * sr), int(0.061 * sr)
    if r2 < n:
        left[r1:] += right[:-r1] * 0.16
        right[r2:] += left[:-r2] * 0.14
    left = np.tanh(left * 0.92)
    right = np.tanh(right * 0.92)
    stereo = np.empty(n * 2, dtype=np.int16)
    stereo[0::2] = np.clip(left * 32767.0, -32767, 32767).astype(np.int16)
    stereo[1::2] = np.clip(right * 32767.0, -32767, 32767).astype(np.int16)
    return stereo.tobytes(), sr


def render_song_wav(song: dict, out_path: Path, include_vocal: bool = True, vocal_chorus: float = 0.35) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if HAS_NUMPY:
        pcm_bytes, sr = _render_song_numpy(song, include_vocal=include_vocal, vocal_chorus=vocal_chorus)
    else:
        sr = 22050
        n = int(sr * (float(song["duration_sec"]) + 1.5))
        left = array.array("f", [0.0]) * n
        right = array.array("f", [0.0]) * n
        tbl_sz = 1024
        sin_tbl = array.array("f", [math.sin(2.0 * math.pi * i / tbl_sz) for i in range(tbl_sz)])
        tracks = song["tracks"]
        for tname in ("harmony", "bass", "melody"):
            gain = 0.06 if (tname == "melody" and include_vocal) else (0.17 if tname == "harmony" else (0.25 if tname == "bass" else 0.16))
            for nt in tracks[tname]:
                s0 = max(0, int(nt["start"] * sr))
                s1 = min(n, s0 + max(32, int(nt["dur"] * sr)))
                step = _midi_to_freq(nt["pitch"]) * tbl_sz / sr
                ph = 0.0
                amp = (nt["vel"] / 127.0) * gain
                for k in range(s1 - s0):
                    env = (k / 200.0 if k < 200 else 1.0) * math.exp(-k / (sr * 1.1))
                    v = sin_tbl[int(ph) & 1023] * env * amp
                    left[s0 + k] += v
                    right[s0 + k] += v
                    ph += step
        if include_vocal and tracks.get("vocal"):
            sp = SINGER_PRESETS.get(song.get("singer_preset", "kpop_female"), SINGER_PRESETS["kpop_female"])
            vl, vr = _render_vocal_pure_python(tracks["vocal"], n, sr, sp, vocal_chorus)
            for i in range(n):
                left[i] += vl[i]
                right[i] += vr[i]
        pcm = array.array("h", [0]) * (n * 2)
        for i in range(n):
            pcm[i * 2] = int(max(-32767, min(32767, math.tanh(left[i] * 0.92) * 32767)))
            pcm[i * 2 + 1] = int(max(-32767, min(32767, math.tanh(right[i] * 0.92) * 32767)))
        pcm_bytes = pcm.tobytes()

    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm_bytes)
    return out_path


def _vlq(val: int) -> bytes:
    buf = [val & 0x7F]
    val >>= 7
    while val:
        buf.append((val & 0x7F) | 0x80)
        val >>= 7
    return bytes(reversed(buf))


def render_song_midi(song: dict, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tpq = 480
    bpm = int(song["bpm"])
    tempo_us = int(60_000_000 / max(40, bpm))
    tracks_bin = []
    t0 = b"\x00\xff\x51\x03" + tempo_us.to_bytes(3, "big") + b"\x00\xff\x2f\x00"
    tracks_bin.append(b"MTrk" + len(t0).to_bytes(4, "big") + t0)
    for ch, name in enumerate(["melody", "harmony", "bass", "drums"]):
        real_ch = 9 if name == "drums" else ch
        evs = []
        for nt in song["tracks"].get(name, []):
            t_on = int((nt["start"] * bpm / 60.0) * tpq)
            t_off = max(t_on + 24, int(((nt["start"] + nt["dur"]) * bpm / 60.0) * tpq))
            p = max(0, min(127, int(nt["pitch"])))
            v = max(1, min(127, int(nt["vel"])))
            evs.append((t_on, bytes([0x90 | real_ch, p, v])))
            evs.append((t_off, bytes([0x80 | real_ch, p, 0])))
        evs.sort(key=lambda x: x[0])
        raw = bytearray()
        prev = 0
        for tk, msg in evs:
            raw.extend(_vlq(max(0, tk - prev)))
            raw.extend(msg)
            prev = tk
        raw.extend(b"\x00\xff\x2f\x00")
        tracks_bin.append(b"MTrk" + len(raw).to_bytes(4, "big") + bytes(raw))
    hdr = b"MThd" + (6).to_bytes(4, "big") + (1).to_bytes(2, "big") + len(tracks_bin).to_bytes(2, "big") + tpq.to_bytes(2, "big")
    out_path.write_bytes(hdr + b"".join(tracks_bin))
    return out_path


def mix_mr_and_vocal_wav(mr_path: Path, vocal_bytes: bytes, out_path: Path, mr_vol: float = 0.85, vocal_vol: float = 1.0, offset_ms: int = 0, chorus_amt: float = 0.35, clear_eq: bool = False) -> Path:
    import io
    def read_pcm(source):
        with wave.open(source, "rb") as wav:
            rate, channels, frames = wav.getframerate(), wav.getnchannels(), wav.getnframes()
            if wav.getsampwidth()!=2 or channels not in (1,2) or not 8000<=rate<=96000:
                raise ValueError("16비트 PCM WAV(모노 또는 스테레오)가 필요합니다.")
            if frames > rate * (MAX_SONG_SEC + 4):
                raise ValueError("보컬 또는 반주가 4분 제한을 초과합니다.")
            pcm=array.array("h")
            pcm.frombytes(wav.readframes(frames))
            if len(pcm)!=frames*channels:
                raise ValueError("WAV 파일이 완전하지 않습니다.")
            return rate,channels,pcm
    mr_sr,mr_ch,mr_pcm=read_pcm(str(mr_path))
    v_sr,v_ch,v_pcm=read_pcm(io.BytesIO(vocal_bytes))
    if v_sr!=mr_sr:
        # 선형 보간으로 샘플레이트 변환; 보컬 재생 시간 및 피치 유지.
        frames=len(v_pcm)//v_ch
        converted=array.array("h")
        for i in range(round(frames*mr_sr/v_sr)):
            pos=i*v_sr/mr_sr
            a=min(frames-1,int(pos)); b=min(frames-1,a+1)
            frac=pos-a
            for ch in range(v_ch):
                converted.append(round(v_pcm[a*v_ch+ch]*(1-frac)+v_pcm[b*v_ch+ch]*frac))
        v_pcm=converted
    offset_ms=max(-1000,min(1000,int(offset_ms)))
    chorus_amt=max(0.0,min(1.0,float(chorus_amt)))
    if clear_eq:
        for j in range(len(v_pcm)-1,v_ch-1,-1):
            v_pcm[j]=max(-32767,min(32767,v_pcm[j]+int(0.25*(v_pcm[j]-v_pcm[j-v_ch]))))
    shift = int((offset_ms / 1000.0) * mr_sr)
    n_frames = max(len(mr_pcm) // mr_ch, len(v_pcm) // v_ch + shift)
    out = array.array("h", [0]) * (n_frames * 2)
    d1 = int(0.018 * mr_sr)
    for i in range(n_frames):
        ml = mr_pcm[i * mr_ch] if (i * mr_ch) < len(mr_pcm) else 0
        mr_s = mr_pcm[i * mr_ch + (1 if mr_ch > 1 else 0)] if (i * mr_ch + (1 if mr_ch > 1 else 0)) < len(mr_pcm) else ml
        vi = i - shift
        vl = v_pcm[vi * v_ch] if 0 <= vi < (len(v_pcm) // v_ch) else 0
        vr = v_pcm[vi * v_ch + (1 if v_ch > 1 else 0)] if 0 <= vi < (len(v_pcm) // v_ch) else vl
        if chorus_amt > 0 and 0 <= (vi - d1) < (len(v_pcm) // v_ch):
            vl = int(vl + v_pcm[(vi - d1) * v_ch] * chorus_amt * 0.35)
        out[i * 2] = max(-32767, min(32767, int(ml * mr_vol + vl * vocal_vol)))
        out[i * 2 + 1] = max(-32767, min(32767, int(mr_s * mr_vol + vr * vocal_vol)))
    with wave.open(str(out_path), "wb") as ow:
        ow.setnchannels(2)
        ow.setsampwidth(2)
        ow.setframerate(mr_sr)
        ow.writeframes(out.tobytes())
    return out_path

# ==============================================================================
# [4] 상태 저장 · 무료 완성곡(3분30초~4분) 생성기 · 자연어 창 · 업데이터/롤백
# ==============================================================================
DEFAULT_STATE = {
    "vocal_mode": "free_studio",
    "singer_preset": "kpop_female",
    "genre": "한국 가요 (K-Pop·발라드)",
    "mood": "감성적·서정적",
    "bpm": 92,
    "key": "C Major",
    "bars": 88,  # 기본값: 88마디 (92 BPM 기준 약 3분 50초 · 3분30초~4분 풀송)
    "lyrics": DEFAULT_SAMPLE_LYRICS,
    "vocal_offset_ms": 0,
    "vocal_chorus": 35,
    "vocal_eq": True,
    "current_song": None,
    "last_wav": "",
    "last_mr_wav": "",
    "last_mid": "",
    "last_mix_wav": "",
    "songs_history": [],
    "chat_history": [],
}


def _load_state() -> dict:
    st = json.loads(json.dumps(DEFAULT_STATE))
    if STATE_PATH.exists():
        try:
            saved = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            for k, v in saved.items():
                st[k] = v
        except Exception:
            pass
    return st


def _save_state(st: dict) -> None:
    _atomic_write_json(STATE_PATH, st)


def _append_chat(role: str, text: str) -> None:
    with MUSIC_LOCK:
        st = _load_state()
        hist = st.get("chat_history") or []
        hist.append({"role": role, "text": text, "ts": time.strftime("%H:%M:%S")})
        st["chat_history"] = hist[-40:]
        _save_state(st)


def normalize_lyrics(text: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", line.strip()) for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines).strip())


def generate_and_save_song(
    prompt: str = "",
    genre: str = "",
    mood: str = "",
    bpm: int = 0,
    key_name: str = "",
    bars: int | None = None,
    singer_preset: str = "",
    lyrics: str = "",
    include_vocal: bool = True,
) -> dict:
    """최대 3분30초~4분(기본 88마디) 한 곡을 0원 무료로 작곡하고 보컬+MR WAV, MR WAV, MIDI를 생성합니다."""
    with MUSIC_LOCK:
        st = _load_state()
        g = genre or st.get("genre") or "한국 가요 (K-Pop·발라드)"
        m = mood or st.get("mood") or "감성적·서정적"
        b = int(bpm or st.get("bpm") or 92)
        k = key_name or st.get("key") or "C Major"
        if bars is None:
            br = int(st.get("bars") or 88)
        elif int(bars) <= 0:
            br = calc_bars_for_duration(b, 225.0)  # 0이면 BPM에 맞춰 3분45초(3분30초~4분) 자동 맞춤
        else:
            br = int(bars)
        sp = singer_preset or st.get("singer_preset") or GENRE_PRESETS.get(g, {}).get("singer", "kpop_female")
        lyr = (lyrics if lyrics is not None and lyrics.strip() else st.get("lyrics") or DEFAULT_SAMPLE_LYRICS)
        chorus_amt = float(st.get("vocal_chorus",35)) / 100.0

    prompt = re.sub(r"\s+", " ", (prompt or "").strip())
    lyr = normalize_lyrics(lyr)
    song = compose_song(prompt=prompt, genre=g, mood=m, bpm=b, key_name=k, bars=br, singer_preset=sp, lyrics=lyr)
    OUT_MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    stem = f"koogle_song_{song['id']}"
    full_wav = OUT_MUSIC_DIR / f"{stem}_full_vocal.wav"
    mr_wav = OUT_MUSIC_DIR / f"{stem}_mr.wav"
    mid_file = OUT_MUSIC_DIR / f"{stem}.mid"

    t0 = time.monotonic()
    render_song_wav(song, full_wav, include_vocal=include_vocal, vocal_chorus=chorus_amt)
    render_song_wav(song, mr_wav, include_vocal=False, vocal_chorus=0.0)
    render_song_midi(song, mid_file)
    elapsed = round(time.monotonic() - t0, 2)

    dur_sec = float(song["duration_sec"])
    dur_fmt = f"{int(dur_sec // 60)}분 {int(round(dur_sec % 60)):02d}초"

    song_meta = {
        "id": song["id"],
        "title": song["title"],
        "prompt": song["prompt"],
        "genre": song["genre"],
        "mood": song["mood"],
        "bpm": song["bpm"],
        "key": song["key"],
        "bars": song["bars"],
        "singer_preset": song["singer_preset"],
        "singer_label": song["singer_label"],
        "duration_sec": song["duration_sec"],
        "duration_label": dur_fmt,
        "sections": song["sections"],
        "render_sec": elapsed,
        "tracks": {
            "melody": song["tracks"]["melody"][:180],
            "harmony": song["tracks"]["harmony"][:180],
            "bass": song["tracks"]["bass"][:180],
            "drums": song["tracks"]["drums"][:180],
            "vocal": song["tracks"]["vocal"][:180],
        },
        "created_at": song["created_at"],
    }

    with MUSIC_LOCK:
        st = _load_state()
        st.update({
            "genre": g, "mood": m, "bpm": b, "key": k, "bars": song["bars"],
            "singer_preset": sp, "lyrics": lyr, "current_song": song_meta,
            "last_wav": full_wav.name, "last_mr_wav": mr_wav.name, "last_mid": mid_file.name,
        })
        hist = st.get("songs_history") or []
        hist.insert(0, {
            "id": song["id"], "title": song["title"], "bars": song["bars"],
            "duration_sec": song["duration_sec"], "duration_label": dur_fmt,
            "singer": song["singer_label"], "wav": full_wav.name, "mr": mr_wav.name, "mid": mid_file.name,
            "created_at": song["created_at"],
        })
        st["songs_history"] = hist[:20]
        _save_state(st)

    return {
        "ok": True,
        "song": song_meta,
        "wav_file": full_wav.name,
        "mr_file": mr_wav.name,
        "mid_file": mid_file.name,
        "render_sec": elapsed,
        "cost_krw": 0,
        "message": f"🎤 [0원 무료 완성곡] {song['title']} ({dur_fmt} · {song['singer_label']}) 생성 완료! ({elapsed}초 소요)",
    }


def _apply_nl_settings_to_state(raw: str) -> tuple[dict, list[str]]:
    """자연어 명령에서 장르·분위기·BPM·조성·마디·가수·코러스·싱크·가사 변경 사항을 추출해 상태에 반영합니다."""
    command, sep, lyric = raw.partition("가사:")
    if sep:raw=command.strip()
    low = raw.lower()
    changes: list[str] = []
    with MUSIC_LOCK:
        st = _load_state()
        # 1) 장르 감지
        for g in GENRE_PRESETS:
            if g.lower() in low or g.split("(")[0].strip().lower() in low:
                st["genre"] = g
                changes.append(f"장르→{g}")
                break
        else:
            if any(k in raw for k in ["트로트", "성인가요", "트롯", "꺾기"]) or "trot" in low:
                st["genre"] = "트로트 (Trot·성인가요)"
                changes.append(f"장르→{st['genre']}")
            elif "시티팝" in raw or "city" in low:
                st["genre"] = "시티팝 (City Pop)"
                changes.append(f"장르→{st['genre']}")
            elif "r&b" in low or "알앤비" in raw or "소울" in raw:
                st["genre"] = "R&B 소울"
                changes.append(f"장르→{st['genre']}")
            elif "로파이" in raw or "lofi" in low or "lo-fi" in low:
                st["genre"] = "Lo-Fi Chill"
                changes.append(f"장르→{st['genre']}")
            elif "재즈" in raw or "jazz" in low:
                st["genre"] = "Jazz Café"
                changes.append(f"장르→{st['genre']}")
            elif "어쿠스틱" in raw or "힐링" in raw:
                st["genre"] = "Acoustic Healing"
                changes.append(f"장르→{st['genre']}")
            elif "시네마" in raw or "웅장" in raw:
                st["genre"] = "Cinematic Ambient"
                changes.append(f"장르→{st['genre']}")
            elif "신스" in raw or "synth" in low:
                st["genre"] = "Synth Pop"
                changes.append(f"장르→{st['genre']}")
            elif "클래식" in raw or "피아노" in raw:
                st["genre"] = "Classical Piano"
                changes.append(f"장르→{st['genre']}")
            elif "가요" in raw or "발라드" in raw or "케이팝" in raw or "k-pop" in low:
                st["genre"] = "한국 가요 (K-Pop·발라드)"
                changes.append(f"장르→{st['genre']}")

        # 2) 분위기 감지
        for m in ["신나는·경쾌한", "감성적·서정적", "흥겹고 구수한", "차분하고 몽환적인", "레트로·청량한", "웅장하고 서사적인"]:
            if any(w in raw for w in m.split("·")):
                st["mood"] = m
                changes.append(f"분위기→{m}")
                break

        # 3) BPM(템포) 감지 (직접 지정 또는 + / - 증감)
        m_bpm = re.search(r"(\d{2,3})\s*(?:bpm|템포)", low) or re.search(r"(?:템포|bpm)\s*(\d{2,3})", low)
        if m_bpm:
            new_bpm = max(55, min(170, int(m_bpm.group(1))))
            st["bpm"] = new_bpm
            changes.append(f"템포→{new_bpm} BPM")
        elif any(k in raw for k in ["빠르게", "템포 올", "bpm 올", "신나게"]):
            st["bpm"] = max(55, min(170, int(st.get("bpm", 92)) + 12))
            changes.append(f"템포→{st['bpm']} BPM")
        elif any(k in raw for k in ["느리게", "천천히", "템포 내", "bpm 내", "잔잔하게"]):
            st["bpm"] = max(55, min(170, int(st.get("bpm", 92)) - 12))
            changes.append(f"템포→{st['bpm']} BPM")

        # 4) 조성(Key) 감지
        for kname in ["C Major", "G Major", "F Major", "Bb Major", "Eb Major", "A Minor", "D Minor", "C Minor"]:
            if kname.lower() in low:
                st["key"] = kname
                changes.append(f"조성→{kname}")
                break

        # 5) 길이(마디) 감지
        m_bars = re.search(r"(\d{1,3})\s*마디", raw)
        if m_bars:
            nb = max(4, min(160, int(m_bars.group(1))))
            st["bars"] = nb
            changes.append(f"길이→{nb}마디")
        elif re.search(r"4\s*분",raw):
            st["bars"] = calc_bars_for_duration(int(st.get("bpm", 92)), 238.0)
            changes.append(f"길이→{st['bars']}마디(약 4분)")
        elif re.search(r"3\s*분",raw):
            secs=re.search(r"3\s*분\s*(\d{1,2})\s*초",raw)
            st["bars"] = calc_bars_for_duration(int(st.get("bpm", 92)),180+min(int(secs[1]),59) if secs else 180)
            changes.append(f"길이→{st['bars']}마디")

        # 6) 가수 창법(14종) & 상단 보컬 모드 감지
        singer_kw = [
            ("trot_queen", ["트로트 여왕","여왕 꺾기","여가수 트로트","여성 트로트","트로트 여가수","트로트 여성","트로트 여자"]),
            ("choir_harmony", ["합창","하모니"]),
            ("trot_king", ["트로트","트롯","꺾기","성인가요","trot"]),
            ("ballad_diva", ["파워 발라드","디바"]),
            ("citypop_breeze", ["시티팝","시티 팝","city pop"]),
            ("rnb_soul", ["r&b","소울","알앤비"]),
            ("acoustic_folk", ["포크","어쿠스틱"]),
            ("indie_dream", ["인디"]),
            ("jazz_crooner", ["재즈","크루너","jazz"]),
            ("synth_vocaloid", ["보코더","신스","보컬로이드"]),
            ("rock_power", ["로큰롤","록 보컬","록 파워","락 보컬","샤우팅","rock"]),
            ("child_bright", ["청아","맑은 보컬"]),
            ("kpop_female", ["여가수","소프라노","여성","여자"]),
            ("kpop_male", ["남가수","테너","남성","남자"]),
        ]
        if any(w in raw for w in ("여성","여가수","여자")) and any(w in raw for w in ("트롯","트로트","꺾기")):
            singer_kw.insert(0,("trot_queen",["트롯","트로트","꺾기"]))
        for sk, kws in singer_kw:
            if any(w in low or w in raw for w in kws):
                st["singer_preset"] = sk
                changes.append(f"가수→{SINGER_PRESETS[sk]['label']}")
                if sk in ("trot_king", "trot_queen"):
                    st["vocal_mode"] = "trot_vocal"
                elif sk == "choir_harmony":
                    st["vocal_mode"] = "choir_vocal"
                elif sk == "kpop_female":
                    st["vocal_mode"] = "kpop_vocal"
                else:
                    st["vocal_mode"] = "free_studio"
                break

        # 7) 코러스(%) / 싱크(ms) / 선명 EQ 감지
        m_ch = re.search(r"코러스\s*(\d{1,3})", raw)
        if m_ch:
            st["vocal_chorus"] = max(0, min(100, int(m_ch.group(1))))
            changes.append(f"코러스→{st['vocal_chorus']}%")
        m_off = re.search(r"싱크\s*(-?\d{1,4})", raw)
        if m_off:
            st["vocal_offset_ms"] = max(-1000, min(1000, int(m_off.group(1))))
            changes.append(f"싱크→{st['vocal_offset_ms']}ms")
        if "eq" in low or "선명" in raw:
            if any(w in low for w in ["꺼", "해제", "끄기", "off"]):
                st["vocal_eq"] = False
                changes.append("선명EQ→OFF")
            elif any(w in low for w in ["켜", "적용", "사용", "on"]):
                st["vocal_eq"] = True
                changes.append("선명EQ→ON")

        # 8) 가사 변경 감지
        if sep:
            text=re.sub(r"\s+(?:으로|로)\s*(?:만들어줘|작곡해줘|불러줘|설정해줘|변경해줘)\s*$","",lyric.strip()).strip()
            if text:
                st["lyrics"]=text
                changes.append(f"가사({len(text)}자 반영)")
        m_lyr = re.search(r"가사(?:를|는|:|\s)+(.{4,})", raw)
        if m_lyr and any(k in raw for k in ["가사:", "가사 ", "바꿔", "변경", "넣어", "입력"]):
            lyr_txt = re.sub(r"(?:로|으로)\s*(?:바꿔|변경|설정|만들어|작곡|불러).*$", "", m_lyr.group(1)).strip()
            if len(lyr_txt) >= 3:
                st["lyrics"] = lyr_txt
                changes.append(f"가사({len(lyr_txt)}자 반영)")

        _save_state(st)
        return st, changes


def run_nl_command(cmd: str) -> dict:
    raw = (cmd or "").strip()
    if not raw:
        return {"ok": False, "error": "명령어를 입력해 주세요."}
    _append_chat("user", raw)
    full_command=raw
    raw=raw.partition("가사:")[0].strip()
    try:
        # 1) 사용법 / 도움말 / 프리셋 안내
        if any(k in raw for k in ["사용법", "도움", "명령어", "프리셋", "가이드"]):
            singers = ", ".join(v["label"] for v in list(SINGER_PRESETS.values()))
            rep = (
                f"🎵 KOOGLE 모듈 4 중심 자연어 실행창 안내 (v{MUSIC_VERSION} · 0원 무료):\n"
                "• [1] 한 곡 바로 작곡: '트로트 꺾기로 4분 한 곡 만들어줘', '감성 가요 여가수 100BPM 작곡'\n"
                "• [2] 설정만 바꾸기: '템포 116BPM으로 바꿔줘', '가수 남가수로 변경', '코러스 55% 설정'\n"
                "• [3] 가사 넣고 부르기: '가사: 밤하늘 별빛 아래 우리 노래 불러요 로 만들어줘'\n"
                "• [4] 상태·다운로드 확인: '현재 상태 요약', '방금 만든 곡 다운로드 안내'\n"
                f"• 지원 가수 창법(14종): {singers}"
            )
            _append_chat("bot", rep)
            return {"ok": True, "reply": rep}

        # 2) 현재 상태 / 곡 요약
        if any(k in raw for k in ["상태", "요약", "현재 설정", "지금 설정", "곡 정보"]):
            with MUSIC_LOCK:
                st = _load_state()
            cur = st.get("current_song") or {}
            s_lbl = SINGER_PRESETS.get(st.get("singer_preset", "kpop_female"), {}).get("label", st.get("singer_preset", ""))
            rep = (
                "📊 현재 모듈 4 스튜디오 상태 요약:\n"
                f"• 장르/분위기: {st.get('genre')} | {st.get('mood')}\n"
                f"• 템포/조성/길이: {st.get('bpm')} BPM | {st.get('key')} | {st.get('bars')}마디\n"
                f"• 가수 창법/코러스: {s_lbl} | 코러스 {st.get('vocal_chorus', 35)}% | 선명EQ {'ON' if st.get('vocal_eq', True) else 'OFF'}\n"
                f"• 최근 완성곡: {cur.get('title', '없음')} ({cur.get('duration_label', '-')})\n"
                f"• 저장 파일: 보컬+반주({st.get('last_wav') or '없음'}), MR({st.get('last_mr_wav') or '없음'}), MIDI({st.get('last_mid') or '없음'})"
            )
            _append_chat("bot", rep)
            return {"ok": True, "reply": rep}

        # 3) 다운로드 / 파일 안내
        if any(k in raw for k in ["다운로드", "파일", "링크"]) and not any(k in raw for k in ["작곡", "만들", "생성", "불러"]):
            with MUSIC_LOCK:
                st = _load_state()
            if not st.get("last_wav"):
                rep = "📥 아직 생성된 완성곡이 없습니다. 채팅창에 '트로트 4분 한 곡 만들어줘'처럼 입력하시면 보컬+반주 WAV, MR WAV, MIDI를 바로 만들어 드립니다."
            else:
                rep = (
                    "📥 방금 만든 완성곡을 상단 버튼이나 아래 '최근 생성된 완성곡' 목록에서 바로 내려받으실 수 있습니다:\n"
                    f"• 보컬+반주 완성곡(WAV): {st.get('last_wav')}\n"
                    f"• 반주 전용 MR(WAV): {st.get('last_mr_wav')}\n"
                    f"• 4트랙 악보(MIDI): {st.get('last_mid')}"
                )
            _append_chat("bot", rep)
            return {"ok": True, "reply": rep}

        # 4) 자연어 설정 반영 (모든 컨트롤 상태와 동기화)
        if any(w in raw for w in ("듀엣","오페라","성악")):
            rep="해당 창법은 지원하지 않습니다. 합창 하모니 또는 다른 보컬을 골라 주세요."
            _append_chat("bot",rep)
            return dict(ok=True,reply=rep)
        # 질문·부정 명령 및 가사 자체는 작곡 요청으로 해석하지 않는다.
        if "?" in raw or re.search(r"하지\s*마|하지\s*않|하지\s*말|생성\s*안|작곡\s*안", raw):
            rep="작곡을 실행하지 않았습니다. 설정 또는 작곡을 명확히 요청해 주세요."
            _append_chat("bot", rep)
            return dict(ok=True,reply=rep)
        st_after, changes = _apply_nl_settings_to_state(full_command)
        wants_song=bool(re.search(r"(?:작곡|생성|만들어|불러|완성)(?:해|줘|주세요|해줘|해 주세요|해줘요|하기|해요)?[.!]?\s*$",raw))
        if "가사:" in full_command and re.search(r"\s+(?:으로|로)\s*(?:만들어줘|작곡해줘|불러줘)\s*$",full_command):
            wants_song=True
        if not wants_song and not changes:
            rep="설정을 찾지 못했습니다. ‘사용법’ 또는 ‘트로트 여가수 110 BPM 8마디 작곡’처럼 입력하세요."
            _append_chat("bot",rep)
            return dict(ok=True,reply=rep)
        is_setting_only = not wants_song
        if is_setting_only:
            rep = (
                "🎛 요청하신 설정을 모듈 4 스튜디오에 바로 반영했습니다:\n"
                f"• 변경 내역: {', '.join(changes)}\n"
                "• 이제 [🎵 한 곡 작곡 (보컬+MR)]을 누르거나 '방금 설정으로 만들어줘'라고 입력하시면 가수가 부르는 완성곡을 생성합니다."
            )
            _append_chat("bot", rep)
            return {"ok": True, "reply": rep, "changes": changes}

        # 5) 한 곡 작곡 + 무료 가수 보컬 생성 (변경된 설정 + 기존 가사/상태 결합)
        res = generate_and_save_song(
            prompt=raw or "가사로 작곡",
            genre=st_after["genre"],
            mood=st_after["mood"],
            bpm=int(st_after["bpm"]),
            key_name=st_after["key"],
            bars=int(st_after["bars"]),
            singer_preset=st_after["singer_preset"],
            lyrics=st_after.get("lyrics", ""),
            include_vocal=True,
        )
        chg_line = f"\n• 반영된 요청: {', '.join(changes)}" if changes else ""
        rep = (
            f"🎤 {res['message']}{chg_line}\n"
            f"• 곡 구성: {res['song']['genre']} | {res['song']['bpm']} BPM | {res['song']['key']} | {res['song']['bars']}마디 ({res['song']['duration_label']})\n"
            f"• 다운로드 준비 완료: 보컬+반주({res['wav_file']}), MR({res['mr_file']}), MIDI({res['mid_file']})"
        )
        _append_chat("bot", rep)
        return {**res, "reply": rep}
    except Exception:
        raise


def send_or_queue_dev_mail(subject: str, message: str) -> dict:
    import koogle_feedback
    return koogle_feedback.submit(DEV_MAIL_QUEUE_PATH,4,subject,message)


# The local hub controls the module's process. Remote releases use module 6.
_UPDATE_LOCK = threading.RLock()
_LOCAL = "http://127.0.0.1:8790"
_FILE = "koogle_m4_music.py"
_PLAN = None

def _reset_update():
    global _PLAN
    _PLAN=None
    UPDATER_STATE.update(update_ready=False,pending_file="",pending_sha="",pending_ver="")

def check_update_once(server_url: str) -> dict:
    global _PLAN
    import koogle_client_updater as client
    with _UPDATE_LOCK:
        _reset_update()
        srv=(server_url or UPDATER_STATE.get("server_url") or _LOCAL).strip().rstrip("/")
        if srv not in (_LOCAL,"http://localhost:8790"):
            return dict(ok=False,error="다른 PC에서 배포한 파일은 모듈 6에서 확인 코드를 대조한 후 적용하세요.")
        UPDATER_STATE.update(server_url=_LOCAL,last_check=time.strftime("%H:%M:%S"))
        try:
            info=client._remote(_LOCAL).get(_FILE)
            UPDATER_STATE['online']=True
            current=(BASE_DIR/_FILE).read_bytes()
            if not info or info.get("sha256")==hashlib.sha256(current).hexdigest():
                return dict(ok=True,update_ready=False,message="새로 적용할 파일이 없습니다.")
            version=str(info.get('version',''))
            if not re.fullmatch(r"[0-9]+(?:[.][0-9]+)*",version):
                raise ValueError("배포 버전 오류")
            if not client._is_newer_version(version,client._load_local_versions().get(_FILE,'1.0')):
                return dict(ok=True,update_ready=False,message="기존 배포보다 높은 버전이 필요합니다.")
            raw=client._get_bytes(_LOCAL+'/api/release/file?name='+_FILE,5000000)
            client._validate(_FILE,raw,info)
            client._write(STAGING_DIR/'m4_checked'/_FILE,raw)
            _PLAN=(info,hashlib.sha256(current).hexdigest())
            UPDATER_STATE.update(update_ready=True,pending_file=_FILE,pending_sha=info['sha256'],pending_ver=version)
            return dict(ok=True,update_ready=True,sha=info["sha256"],message=f"적용 준비 완료 · v{version}")
        except Exception:
            UPDATER_STATE['online']=False
            return dict(ok=False,error="배포 확인 실패. 허브 연결, 버전, 파일과 고정 표기를 확인하세요.")

def _updater_loop():
    while True:
        time.sleep(300)
        check_update_once(UPDATER_STATE.get('server_url'))

def apply_update_and_restart(expected=''):
    import koogle_client_updater as client
    with _UPDATE_LOCK:
        if not _PLAN or expected!=_PLAN[0]['sha256']:
            return dict(ok=False,error="먼저 확인을 눌러 적용할 버전을 확인하세요.")
        info,base=_PLAN
        _reset_update()
        try:
            target=BASE_DIR/_FILE
            old=target.read_bytes()
            if base!=hashlib.sha256(old).hexdigest() or client._remote(_LOCAL).get(_FILE)!=info:
                raise ValueError('changed')
            raw=(STAGING_DIR/'m4_checked'/_FILE).read_bytes()
            client._validate(_FILE,raw,info)
            vers=client._load_local_versions()
            if not client._is_newer_version(info['version'],vers.get(_FILE,'1.0')):
                raise ValueError('old')
            client._write(BACKUP_DIR/'koogle_m4_music_latest_good.py',old)
            client._write(BACKUP_DIR/'m4_previous_version.txt',vers.get(_FILE,'1.0').encode())
            client._write(BACKUP_DIR/(_FILE+'.'+str(time.time_ns())+'.bak'),old)
            client._write(target,raw)
            try:
                client._validate(_FILE,target.read_bytes(),info)
                client._save_local_versions(dict(vers,**{_FILE:info['version']}))
            except Exception:
                client._write(target,old)
                raise
            return dict(ok=True,message="교체 완료. 음악 모듈을 다시 시작합니다.")
        except Exception:
            return dict(ok=False,error="업데이트 재검증 또는 교체 실패. 다시 확인해 주세요.")

def rollback_latest_backup():
    import koogle_client_updater as client
    with _UPDATE_LOCK:
        _reset_update()
        backup=BACKUP_DIR/'koogle_m4_music_latest_good.py'
        if not backup.is_file():return dict(ok=False,error="복구할 백업이 없습니다.")
        data=backup.read_bytes()
        if not guard.credited(data):return dict(ok=False,error=guard.LOCK_MESSAGE)
        compile(data,_FILE,'exec')
        target=BASE_DIR/_FILE
        old=target.read_bytes()
        if data==old:return dict(ok=False,error="현재 파일과 백업이 같습니다.")
        prev=BACKUP_DIR/'m4_previous_version.txt'
        versions=client._load_local_versions()
        versions[_FILE]=prev.read_text() if prev.exists() else "1.0"
        client._write(BACKUP_DIR/(_FILE+'.'+str(time.time_ns())+'.bak'),old)
        client._write(target,data)
        try:client._save_local_versions(versions)
        except Exception:
            client._write(target,old)
            raise
        return dict(ok=True,message="이전 파일을 복구했습니다. 음악 모듈을 다시 시작합니다.")


# ==============================================================================
# [5] 웹 포털 UI (기존 윈도우 폼 유지 + 3분30초~4분 풀송 + 원클릭 파일 다운로드)
# ==============================================================================
HTML_MUSIC = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>KOOGLE 모듈 4 · 100% 무료 AI 음악 & 가수 보컬 스튜디오</title>
<style>
  :root{--bg:#09111f;--panel:#111c33;--line:#263659;--txt:#e8f0ff;--muted:#9cb0d1;--blue:#4f8cff;--green:#22c55e;--amber:#f59e0b;--purple:#a855f7}
  *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--txt);font-family:"Malgun Gothic",system-ui,sans-serif;font-size:13.5px}
  .wrap{max-width:1440px;margin:0 auto;padding:12px}
  .topbar,.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:11px 13px;margin-bottom:10px}
  .topbar{display:flex;flex-wrap:wrap;gap:8px;justify-content:space-between;align-items:center}
  .row{display:flex;flex-wrap:wrap;gap:7px;align-items:center}
  .grid-2{display:grid;grid-template-columns:1.25fr 1fr;gap:10px}
  @media(max-width:1050px){.grid-2{grid-template-columns:1fr}}
  button,input,select,textarea{background:#0b1426;color:var(--txt);border:1px solid var(--line);border-radius:8px;padding:6px 10px;font-size:12.5px}
  button{cursor:pointer;font-weight:700} button.primary{background:var(--blue);border-color:var(--blue);color:#fff}
  button.green{background:#15803d;border-color:#15803d;color:#fff} button.active-mode{background:#6d28d9;border-color:#a855f7;color:#fff}
  .badge{font-size:11.5px;padding:3px 9px;border-radius:999px;background:#162442;border:1px solid var(--line)}
  canvas{width:100%;height:175px;background:#070d19;border:1px solid var(--line);border-radius:8px;display:block}
  .chat-feed{height:190px;overflow:auto;background:#08101e;border:1px solid var(--line);border-radius:8px;padding:8px;display:flex;flex-direction:column;gap:6px}
  .msg{padding:7px 9px;border-radius:8px;white-space:pre-wrap;font-size:12.5px}
  .msg.user{align-self:flex-end;background:#1d3b72} .msg.bot{align-self:flex-start;background:#13203b;border:1px solid var(--line)}
  .modal-bg{position:fixed;inset:0;background:rgba(0,0,0,.65);display:flex;align-items:center;justify-content:center;z-index:100}
  .modal-bg[hidden]{display:none}
  .modal-win{width:min(520px,95vw);background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px}
  #koogle-tip{position:fixed;z-index:9999;max-width:300px;background:#060c18;border:1px solid #4f8cff;border-radius:8px;padding:7px 10px;font-size:12px;pointer-events:none;opacity:0;transition:opacity .1s}
  #koogle-tip.show{opacity:1}
  .toast{position:fixed;right:14px;bottom:14px;background:#142342;border:1px solid var(--blue);padding:9px 13px;border-radius:9px;z-index:9999}
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <div class="row">
      <strong style="font-size:15.5px">🎵 모듈 4 · AI 음악 & 무료 가수 보컬 스튜디오 (v""" + MUSIC_VERSION + r""")</strong>
      <span class="badge" style="color:#4ade80">0원 완전 무료 · 최대 4분 풀송</span>
      <div class="row" id="mode-btns">
        <button type="button" data-mode="free_studio" onclick="setVocalMode('free_studio')" title="로컬 최대 4분 풀송 + 무료 가수 포먼트 보컬 + 내 보컬 믹싱">🎧 0원 무료 스튜디오</button>
        <button type="button" data-mode="kpop_vocal" onclick="setVocalMode('kpop_vocal')" title="감성 가요 여가수 창법으로 한 곡 전체 가창">🎤 가요 감성 보컬</button>
        <button type="button" data-mode="trot_vocal" onclick="setVocalMode('trot_vocal')" title="트로트 정통 꺾기 창법으로 한 곡 전체 가창">🎶 트로트 꺾기 보컬</button>
        <button type="button" data-mode="choir_vocal" onclick="setVocalMode('choir_vocal')" title="후렴구 3도 화음 합창 하모니 보컬">✨ 합창 하모니 보컬</button>
      </div>
    </div>
    <div class="row">
      <button type="button" onclick="$('upd-modal').hidden=false" title="중앙 허브 업데이트 확인">🔄 업데이트</button>
      <button type="button" onclick="rollbackBak()" title="직전 정상 백업본으로 복구">⏪ 백업 복구</button>
      <button type="button" onclick="$('mail-modal').hidden=false" title="개발자 문의 저장">📧 개발자 문의</button>
      <label class="badge"><input id="tip-enabled" type="checkbox" checked /> 풍선도움말</label>
    </div>
  </div>

  <div class="panel">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong>🎛 5대 음악 변인 & 14종 무료 가수 창법 (기본: 3분 30초~4분 풀송 · 기승전결 완곡)</strong>
      <span id="song-badge" class="badge">대기 중</span>
    </div>
    <div class="row" style="margin-bottom:8px">
      <select id="p-genre" title="10개 장르 프리셋을 선택합니다.">""" + "".join(f'<option value="{g}">{g}</option>' for g in GENRE_PRESETS) + r"""</select>
      <select id="p-mood" title="곡의 분위기를 선택합니다.">
        <option>감성적·서정적</option><option>신나는·경쾌한</option><option>흥겹고 구수한</option>
        <option>차분하고 몽환적인</option><option>레트로·청량한</option><option>웅장하고 서사적인</option>
      </select>
      <input id="p-bpm" type="number" min="55" max="170" value="92" style="width:76px" title="템포(BPM 55~170)" />
      <select id="p-key" title="조성(Key)">
        <option>C Major</option><option>G Major</option><option>F Major</option><option>Bb Major</option>
        <option>Eb Major</option><option>A Minor</option><option>D Minor</option><option>C Minor</option>
      </select>
      <select id="p-bars" title="곡 길이를 선택합니다 (기본 3분30초~4분 풀송).">
        <option value="88" selected>88마디 (약 3분 50초 풀송)</option>
        <option value="0">자동 맞춤 (3분 30초~4분)</option>
        <option value="96">96마디 (최대 4분 대곡)</option>
        <option value="64">64마디 (약 2분 45초)</option>
        <option value="32">32마디 (미니 1곡)</option>
      </select>
      <select id="p-singer" title="14종 무료(0원) 가수·아티스트 창법 프리셋">""" + "".join(f'<option value="{k}">{v["label"]}</option>' for k, v in SINGER_PRESETS.items()) + r"""</select>
    </div>
    <div class="row">
      <input id="p-prompt" type="text" style="flex:1" placeholder="자연어 작곡 요청 (예: 감성적인 한국 가요 여가수 4분 한 곡)" />
      <button type="button" class="primary" onclick="composeSong()">🎵 한 곡 작곡 (보컬+MR)</button>
      <button type="button" class="green" onclick="downloadFile('wav')" title="가수 보컬과 반주가 합쳐진 완성곡 WAV 파일 다운로드">📥 보컬+반주 WAV</button>
      <button type="button" onclick="downloadFile('mr')" title="반주 전용(MR) WAV 파일 다운로드">🎹 반주(MR) WAV</button>
      <button type="button" onclick="downloadFile('mid')" title="4트랙 표준 MIDI 파일 다운로드">🎼 MIDI 저장</button>
    </div>
    <div class="row" style="margin-top:8px">
      <details style="width:100%"><summary>Google Lyria 4 · 유료 음악 생성</summary>
      <p>가사와 작곡 설정이 Google에 전송됩니다. 키는 파일에 저장하지 않습니다.</p>
      <input type="password" autocomplete="off" id="lyKey" placeholder="Gemini API 키">
      <button onclick="lySong(this)">유료 생성</button>
      <span id="lyStatus" role="status"></span>
      <audio id="lyPlayer" controls hidden></audio> <a hidden id="lySave">생성곡 저장</a></details>
      <audio id="audio-player" controls style="width:100%"></audio>
    </div>
  </div>

  <div class="grid-2">
    <div>
      <div class="panel">
        <div class="row" style="justify-content:space-between;margin-bottom:6px">
          <strong>🎤 보컬 · 가수 믹싱 스튜디오 (0원 무료 가사 가창 & 내 보컬 합본)</strong>
          <div class="row">
            <button type="button" onclick="toggleRec()" id="btn-rec">🎙 마이크 녹음</button>
            <input id="vocal-file" type="file" accept="audio/*" style="width:185px" onchange="uploadVocal(this)" />
          </div>
        </div>
        <textarea id="p-lyrics" rows="5" style="width:100%;margin-bottom:7px" placeholder="가수가 부를 가사를 입력하세요..."></textarea>
        <div class="row">
          <label class="badge">싱크(ms) <input id="v-offset" type="number" min="-1000" max="1000" value="0" style="width:72px" /></label>
          <label class="badge">코러스(%) <input id="v-chorus" type="number" min="0" max="100" value="35" style="width:62px" /></label>
          <label class="badge"><input id="v-eq" type="checkbox" checked /> 선명 EQ</label>
          <button type="button" class="primary" onclick="mixUserVocal()">🎧 내 보컬+MR 합본 저장</button>
        </div>
      </div>

      <div class="panel">
        <div class="row" style="justify-content:space-between;margin-bottom:6px">
          <strong>🎹 피아노 롤 & Web Audio 실시간 신디사이저 · Web MIDI</strong>
          <div class="row">
            <button type="button" onclick="playWebAudioPreview()">▶ Web Audio 미리듣기</button>
            <button type="button" onclick="connectWebMidi()">🎹 외장 MIDI 연결</button>
          </div>
        </div>
        <canvas id="piano-roll" width="760" height="175"></canvas>
      </div>
    </div>

    <div>
      <div class="panel">
        <div class="row" style="justify-content:space-between;margin-bottom:8px">
          <h4 style="margin:0">💬 대화형 자연어 실행 창 (모듈 4 중심 제어)</h4>
          <div class="row">
            <button type="button" onclick="openBigChat()" title="대화형 자연어 실행 창을 큰 모달로 열어 봅니다.">🪟 큰 창으로 보기</button>
            <button type="button" onclick="clearChat()" title="자연어 대화 이력을 비웁니다.">🗑 대화 비우기</button>
          </div>
        </div>
        <div class="row" style="margin-bottom:6px">
          <button type="button" style="font-size:11.5px;padding:3px 8px" onclick="quickNl('사용법')">사용법</button>
          <button type="button" style="font-size:11.5px;padding:3px 8px" onclick="quickNl('현재 상태 요약')">현재 상태</button>
          <button type="button" style="font-size:11.5px;padding:3px 8px" onclick="quickNl('트로트 꺾기 창법으로 4분 한 곡 만들어줘')">트로트 4분 작곡</button>
          <button type="button" style="font-size:11.5px;padding:3px 8px" onclick="quickNl('템포 110BPM으로 바꿔줘')">템포 110BPM</button>
          <button type="button" style="font-size:11.5px;padding:3px 8px" onclick="quickNl('방금 만든 곡 다운로드 안내')">다운로드 안내</button>
        </div>
        <div id="chat-feed" class="chat-feed"></div>
        <div class="row" style="margin-top:8px">
          <input id="nl-input" type="text" style="flex:1" placeholder="예: 트로트 꺾기로 4분 한 곡 만들어줘 / 템포 110BPM으로 바꿔줘 / 가사: ..." onkeydown="if(event.key==='Enter'&&!event.isComposing&&!event.repeat)sendNl()" />
          <button type="button" class="primary" onclick="sendNl()">실행</button>
        </div>
      </div>
      <div class="panel">
        <h4 style="margin:0 0 8px 0">📂 최근 생성된 완성곡 (원클릭 파일 다운로드)</h4>
        <div id="songs-hist" style="max-height:155px;overflow:auto;font-size:12px;color:var(--muted)"></div>
      </div>
    </div>
  </div>
</div>

<div id="upd-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px"><strong>🔄 중앙 허브 업데이트</strong><button type="button" onclick="$('upd-modal').hidden=true">닫기</button></div>
    <div class="row">
      <input id="u-srv" type="text" style="flex:1" placeholder="http://localhost:8790" />
      <button type="button" class="primary" onclick="checkUpd()">확인</button>
      <button type="button" class="green" onclick="applyUpd()">⚡ 적용·재시작</button>
    </div>
    <div id="u-msg" style="margin-top:8px;color:var(--muted)"></div>
  </div>
</div>

<div id="chat-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win" style="width:min(820px,96vw)">
    <div class="row" style="justify-content:space-between;margin-bottom:8px"><strong>💬 모듈 4 중심 자연어 실행 창 (큰 창)</strong><button type="button" onclick="$('chat-modal').hidden=true">닫기</button></div>
    <div id="chat-feed-big" class="chat-feed" style="height:360px"></div>
    <div class="row" style="margin-top:8px">
      <input id="nl-input-big" type="text" style="flex:1" placeholder="자연어로 작곡·가수·템포·가사·다운로드를 제어하세요..." onkeydown="if(event.key==='Enter'&&!event.isComposing&&!event.repeat)sendNlBig()" />
      <button type="button" class="primary" onclick="sendNlBig()">실행</button>
    </div>
  </div>
</div>

<div id="mail-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px"><strong>📧 개발자 문의</strong><button type="button" onclick="$('mail-modal').hidden=true">닫기</button></div>
    <textarea id="m-body" rows="4" style="width:100%;margin-bottom:8px" placeholder="개선 요청이나 문의 사항을 입력하세요."></textarea>
    <button type="button" class="primary" onclick="sendMail()">문의 저장</button>
  </div>
</div>

<div id="koogle-tip"></div>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s||'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[c]));
let CUR_SONG=null, LAST_WAV='', LAST_MR='', LAST_MID='', REC_MEDIA=null, REC_CHUNKS=[], UPLOADED_WAV_B64='';
function toast(m){const d=document.createElement('div');d.className='toast';d.textContent=m;document.body.append(d);setTimeout(()=>d.remove(),2600);}
async function apiJson(u,o){const r=await fetch(u,o),d=await r.json();if(!r.ok||d.ok===false)throw Error(d.error||d.message||'오류');return d;}

async function loadState(){
  const d=await apiJson('/api/music/state');
  $('p-genre').value=d.genre; $('p-mood').value=d.mood; $('p-bpm').value=d.bpm; $('p-key').value=d.key;
  const bSel=$('p-bars'); if(![...bSel.options].some(o=>o.value===String(d.bars))) bSel.add(new Option(d.bars+'마디',String(d.bars))); bSel.value=String(d.bars);
  $('p-singer').value=d.singer_preset||'kpop_female';
  $('p-lyrics').value=d.lyrics||''; $('v-offset').value=d.vocal_offset_ms||0; $('v-chorus').value=d.vocal_chorus??35;
  $('v-eq').checked=d.vocal_eq!==false;
  LAST_WAV=d.last_wav||''; LAST_MR=d.last_mr_wav||''; LAST_MID=d.last_mid||'';
  CUR_SONG=d.current_song||null;
  document.querySelectorAll('#mode-btns button').forEach(b=>b.classList.toggle('active-mode', b.dataset.mode===d.vocal_mode));
  if(!$('u-srv').value)$('u-srv').value=d.updater?.server_url||'http://127.0.0.1:8790';
  if(CUR_SONG){
    $('song-badge').textContent=`${CUR_SONG.title} · ${CUR_SONG.duration_label||CUR_SONG.duration_sec+'초'} · ${CUR_SONG.singer_label||''}`;
    drawPianoRoll(CUR_SONG);
  }
  if(LAST_WAV&&$('audio-player').dataset.song!==LAST_WAV){$('audio-player').dataset.song=LAST_WAV;$('audio-player').src='/api/music/download?file='+encodeURIComponent(LAST_WAV)+'&inline=1&t='+Date.now();}
  const chatHtml=(d.chat_history&&d.chat_history.length?d.chat_history:[{role:'bot',text:'안녕하세요! 모듈 4 중심 자연어 실행창입니다. 작곡, 가수 창법, 템포, 가사, 다운로드까지 말로 제어해 보세요.'}]).map(m=>`<div class="msg ${m.role==='user'?'user':'bot'}">${esc(m.text)}</div>`).join('');
  $('chat-feed').innerHTML=chatHtml; $('chat-feed').scrollTop=$('chat-feed').scrollHeight;
  if($('chat-feed-big')){$('chat-feed-big').innerHTML=chatHtml; $('chat-feed-big').scrollTop=$('chat-feed-big').scrollHeight;}
  $('songs-hist').innerHTML=(d.songs_history||[]).map(s=>`<div style="padding:4px 0;border-bottom:1px solid var(--line)">• <b>${esc(s.title)}</b> (${esc(s.duration_label||s.duration_sec+'초')} · ${esc(s.singer)}) — <a href="/api/music/download?file=${encodeURIComponent(s.wav)}" download="${esc(s.wav)}" style="color:#4ade80;font-weight:700">📥 보컬+반주</a> | <a href="/api/music/download?file=${encodeURIComponent(s.mr)}" download="${esc(s.mr)}" style="color:#93c5fd">🎹 MR</a> | <a href="/api/music/download?file=${encodeURIComponent(s.mid)}" download="${esc(s.mid)}" style="color:#c4b5fd">🎼 MIDI</a></div>`).join('')||'아직 생성된 곡이 없습니다.';
}

async function setVocalMode(mode){
  const map={free_studio:'kpop_female',kpop_vocal:'kpop_female',trot_vocal:'trot_king',choir_vocal:'choir_harmony'};
  if(map[mode])$('p-singer').value=map[mode];
  await apiJson('/api/music/mode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({vocal_mode:mode,singer_preset:$('p-singer').value})});
  toast('무료 보컬 모드 변경 완료 (0원)'); loadState();
}

let composeBusy=false;
async function composeSong(){
  if(composeBusy||nlBusy)return toast('이전 요청을 처리 중입니다.');
  composeBusy=true;
  toast('최대 4분 한 곡 + 무료 가수 보컬 합성 중...');
  try{
    const d=await apiJson('/api/music/compose',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      prompt:$('p-prompt').value, genre:$('p-genre').value, mood:$('p-mood').value,
      bpm:Number($('p-bpm').value||92), key:$('p-key').value, bars:Number($('p-bars').value),
      singer_preset:$('p-singer').value, lyrics:$('p-lyrics').value, vocal_chorus:Number($('v-chorus').value||35)
    })});
    toast(d.message); await loadState();
  }catch(e){toast(e.message);}finally{composeBusy=false;}
}

async function downloadFile(kind){
  const f=kind==='wav'?LAST_WAV:(kind==='mr'?LAST_MR:LAST_MID);
  if(!f){toast('먼저 한 곡 작곡을 실행해 주세요.');return;}
  const url='/api/music/download?file='+encodeURIComponent(f);
  try{
    const resp=await fetch(url);
    if(!resp.ok)throw Error('다운로드 실패');
    const blob=await resp.blob();
    const objUrl=URL.createObjectURL(blob);
    const a=document.createElement('a');
    a.href=objUrl; a.download=f; document.body.append(a); a.click(); a.remove();
    setTimeout(()=>URL.revokeObjectURL(objUrl), 2500);
    toast('📥 파일 다운로드 시작: '+f);
  }catch(e){
    const a=document.createElement('a'); a.href=url; a.download=f; document.body.append(a); a.click(); a.remove();
  }
}

function drawPianoRoll(song){
  const cv=$('piano-roll'), ctx=cv.getContext('2d');
  ctx.clearRect(0,0,cv.width,cv.height);
  if(!song||!song.tracks)return;
  const cols={melody:'#60a5fa',harmony:'#a855f7',bass:'#22c55e',vocal:'#f59e0b'};
  const maxT=Math.max(8,...(song.tracks.melody||[]).map(n=>n.start+n.dur));
  for(const [tname,col] of Object.entries(cols)){
    ctx.fillStyle=col;
    for(const n of (song.tracks[tname]||[])){
      const x=(n.start/maxT)*cv.width, w=Math.max(2,(n.dur/maxT)*cv.width), y=cv.height-((n.pitch-30)/65)*cv.height;
      ctx.fillRect(x,Math.max(2,Math.min(cv.height-6,y)),w,4);
    }
  }
}

function playWebAudioPreview(){
  if(!CUR_SONG||!CUR_SONG.tracks||!CUR_SONG.tracks.melody){toast('먼저 곡을 생성하세요.');return;}
  const AC=window.AudioContext||window.webkitAudioContext, ctx=new AC(), now=ctx.currentTime;
  for(const n of CUR_SONG.tracks.melody.slice(0,24)){
    const osc=ctx.createOscillator(), g=ctx.createGain();
    osc.type='triangle'; osc.frequency.value=440*Math.pow(2,(n.pitch-69)/12);
    g.gain.setValueAtTime(0.001,now+n.start); g.gain.linearRampToValueAtTime(0.14,now+n.start+0.02); g.gain.exponentialRampToValueAtTime(0.001,now+n.start+Math.max(0.12,n.dur));
    osc.connect(g); g.connect(ctx.destination); osc.start(now+n.start); osc.stop(now+n.start+Math.max(0.15,n.dur));
  }
  toast('Web Audio 미리듣기 재생 중');
}

async function connectWebMidi(){
  if(!navigator.requestMIDIAccess){toast('이 브라우저는 Web MIDI를 지원하지 않습니다.');return;}
  try{const m=await navigator.requestMIDIAccess(); toast('MIDI 장치 '+m.inputs.size+'개 연결 확인');}catch(e){toast('MIDI 연결 실패');}
}

async function toggleRec(){
  if(REC_MEDIA&&REC_MEDIA.state==='recording'){REC_MEDIA.stop();$('btn-rec').textContent='🎙 마이크 녹음';return;}
  try{
    const st=await navigator.mediaDevices.getUserMedia({audio:true});
    REC_CHUNKS=[]; REC_MEDIA=new MediaRecorder(st);
    REC_MEDIA.ondataavailable=e=>{if(e.data.size>0)REC_CHUNKS.push(e.data);};
    REC_MEDIA.onstop=async()=>{let ctx;try{
      const b=new Blob(REC_CHUNKS,{type:REC_MEDIA.mimeType});
      ctx=new AudioContext();
      const audio=await ctx.decodeAudioData(await b.arrayBuffer());
      if(audio.duration>240)throw Error('녹음은 4분 이내로 해 주세요.');
      const n=audio.length, ch=Math.min(2,audio.numberOfChannels), bytes=n*ch*2;
      const v=new DataView(new ArrayBuffer(44+bytes));
      const str=(off,s)=>{for(let i=0;i<s.length;i++)v.setUint8(off+i,s.charCodeAt(i));};
      str(0,'RIFF');v.setUint32(4,36+bytes,true);str(8,'WAVE');str(12,'fmt ');
      v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,ch,true);
      v.setUint32(24,audio.sampleRate,true);v.setUint32(28,audio.sampleRate*ch*2,true);
      v.setUint16(32,ch*2,true);v.setUint16(34,16,true);str(36,'data');v.setUint32(40,bytes,true);
      const channels=Array.from({length:ch},(_,c)=>audio.getChannelData(c));
      for(let i=0;i<n;i++)for(let c=0;c<ch;c++){const x=Math.max(-1,Math.min(1,channels[c][i]));v.setInt16(44+2*(i*ch+c),Math.round(x*(x<0?32768:32767)),true);}
      const wav=new Blob([v.buffer],{type:'audio/wav'});
      if(wav.size>18000000)throw Error('녹음 파일이 너무 큽니다. 길이를 줄여 주세요.');
      UPLOADED_WAV_B64=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(String(r.result).split(',')[1]);r.onerror=reject;r.readAsDataURL(wav);});
      toast('녹음 완료! 합본 버튼을 눌러 주세요.');
    }catch(e){UPLOADED_WAV_B64='';toast('녹음 WAV 변환 실패: '+e.message);}
    finally{st.getTracks().forEach(t=>t.stop());if(ctx)ctx.close().catch(()=>{});}};
    REC_MEDIA.start(); $('btn-rec').textContent='⏹ 녹음 중지';
  }catch(e){toast('마이크 권한이 필요합니다.');}
}

function uploadVocal(inp){
  const f=inp.files[0]; if(!f)return;
  const r=new FileReader();
  r.onload=()=>{UPLOADED_WAV_B64=String(r.result).split(',')[1]||'';toast('보컬 파일 준비 완료: '+f.name);};
  r.readAsDataURL(f);
}

async function mixUserVocal(){
  if(!UPLOADED_WAV_B64){toast('먼저 보컬 WAV 파일을 업로드하거나 녹음하세요.');return;}
  try{
    const d=await apiJson('/api/music/mix_vocal',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      vocal_b64:UPLOADED_WAV_B64, clear_eq:$('v-eq').checked, offset_ms:Number($('v-offset').value||0), chorus_pct:Number($('v-chorus').value||35)
    })});
    toast(d.message); LAST_WAV=d.mix_file; $('audio-player').src='/api/music/download?file='+encodeURIComponent(d.mix_file)+'&inline=1&t='+Date.now();
  }catch(e){toast(e.message);}
}

let nlBusy=false;async function sendNl(){if(nlBusy||composeBusy)return toast('이전 요청을 처리 중입니다.');const v=$('nl-input').value.trim();if(!v)return;nlBusy=true;$('nl-input').value='';toast('자연어 명령 실행 중...');try{const d=await apiJson('/api/music/nl',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cmd:v})});if(d.message)toast(d.message);await loadState();}catch(e){toast(e.message);}finally{nlBusy=false;}}
async function sendNlBig(){if(nlBusy)return toast('이전 요청을 처리 중입니다.');const v=$('nl-input-big').value.trim();if(!v)return;$('nl-input-big').value='';$('nl-input').value=v;await sendNl();}
function quickNl(t){if(nlBusy)return toast('이전 요청을 처리 중입니다.');$('nl-input').value=t;sendNl();}
function openBigChat(){$('chat-modal').hidden=false;}
async function clearChat(){if(!confirm('대화 기록만 지울까요? 만든 곡은 남습니다.'))return;await apiJson('/api/music/chat_clear',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});loadState();}
let pendingSha='';
async function checkUpd(){
 pendingSha='';
 try{const d=await apiJson('/api/updater/check',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({server_url:$('u-srv').value})});
 pendingSha=d.sha||'';$('u-msg').textContent=d.message;}catch(e){$('u-msg').textContent=e.message;}
}
$('u-srv').addEventListener('input',()=>{pendingSha='';});
async function changeMusic(rollback){
 if(nlBusy||composeBusy)return toast('작곡이 끝난 뒤 다시 시도하세요.');
 if(!rollback&&!pendingSha)return toast('먼저 업데이트 확인을 누르세요.');
 if(!confirm((rollback?'백업을 복구':'확인한 파일을 적용')+'하고 음악 모듈을 다시 시작할까요? 작업을 먼저 저장하세요.'))return;
 try{
 const d=await apiJson('/api/updater/'+(rollback?'rollback':'apply'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sha:pendingSha})});
 pendingSha='';
 if(window.parent!==window){
 $('u-msg').textContent=d.message;
 for(const host of ['127.0.0.1','localhost'])window.parent.postMessage({kind:'music-restart'},'http://'+host+':8790');
 }else $('u-msg').textContent='파일 교체 완료. 허브에서 모듈 4를 종료하고 다시 열어 주세요.';
 }catch(e){$('u-msg').textContent=e.message;toast(e.message);}
}
function applyUpd(){return changeMusic(false);}
function rollbackBak(){return changeMusic(true);}
async function sendMail(){try{const d=await apiJson('/api/devmail/send',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({subject:'[KOOGLE M4] 문의',message:$('m-body').value})});toast(d.message);$('mail-modal').hidden=true;}catch(e){toast(e.message);}}
document.addEventListener('mouseover',e=>{const t=e.target.closest('[title]');const tip=$('koogle-tip');if(!t||!$('tip-enabled').checked){tip.classList.remove('show');return;}tip.textContent=t.getAttribute('title');tip.style.left=Math.min(innerWidth-310,e.clientX+12)+'px';tip.style.top=Math.min(innerHeight-80,e.clientY+12)+'px';tip.classList.add('show');});
loadState();
</script>
<script>async function externalRequest(data){
 const r=await fetch('/api/music/lyria',{method:'POST',headers:{'Content-Type':'application/json','X-Koogle':'manual'},body:JSON.stringify(data)});
 return await r.json();
}
async function lySong(btn){
 const key=$('lyKey').value.trim(),status=$('lyStatus');
 if(!key){status.textContent='API 키를 입력하세요.';return}
 if(!confirm('Google에 가사와 설정을 전송하고 유료 음악 1곡을 생성할까요?'))return;
 btn.disabled=true;status.textContent='생성 중…';$('lySave').hidden=$('lyPlayer').hidden=true;
 try{
 const prompt=['한국어 노래',...['genre','mood','bpm','key','singer','prompt','lyrics'].map(x=>x+' '+$('p-'+x).value)].join(String.fromCharCode(10));
 const r=await externalRequest({key,prompt});
 if(!r.ok){status.textContent=r.error;return}
 const url='/api/music/download?file='+encodeURIComponent(r.file);
 $('lySave').href=url;$('lyPlayer').src=url+'&inline=1';$('lySave').hidden=$('lyPlayer').hidden=false;
 status.textContent='저장 완료 · '+r.file;
 }catch{status.textContent='응답을 확인하지 못했습니다. 재시도 전 사용량을 확인하세요.'}
 finally{btn.disabled=false}
}
</script></body>
</html>
"""


# ==============================================================================
# [6] HTTP 서버 핸들러 및 진입점
# ==============================================================================
class MusicHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _reply(self, code: int, body, ctype: str):
        raw = body if isinstance(body, bytes) else str(body).encode("utf-8")
        self._reply_started = True
        self.send_response(code)
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Type", f"{ctype}; charset=utf-8" if "text/" in ctype or "json" in ctype else ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _json(self, code: int, obj: dict):
        self._reply(code, json.dumps(obj, ensure_ascii=False), "application/json")

    timeout = 20

    @guard.request
    def do_GET(self):
        u = urlsplit(self.path)
        if u.path == "/":
            return self._reply(200, guard.help_page(HTML_MUSIC, 4), "text/html")
        if u.path == "/api/music/state":
            with MUSIC_LOCK:
                st = _load_state()
                st["ok"] = True
                st["version"] = MUSIC_VERSION
                st["updater"] = UPDATER_STATE
                return self._json(200, st)
        if u.path == "/api/music/download":
            qs = parse_qs(u.query)
            fname = Path((qs.get("file") or [""])[0]).name
            is_inline = (qs.get("inline") or ["0"])[0] == "1"
            fpath = OUT_MUSIC_DIR / fname
            if not fname or not fpath.exists():
                return self._reply(404, "파일을 찾을 수 없습니다.", "text/plain")
            ctype = "audio/mpeg" if fname.endswith(".mp3") else "audio/wav" if fname.endswith(".wav") else ("audio/midi" if fname.endswith(".mid") else "application/octet-stream")
            raw = fpath.read_bytes()
            self._reply_started = True
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            disp = "inline" if is_inline else "attachment"
            self.send_header("Content-Disposition", f'{disp}; filename="{fname}"; filename*=UTF-8\'\'{quote(fname)}')
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        return self._reply(404, "지원하지 않는 경로", "text/plain")

    @guard.request
    def do_POST(self):
        u = urlsplit(self.path)
        try:
            host_only = (self.headers.get("Host") or "").split(":")[0]
            if host_only not in ("localhost", "127.0.0.1"):
                return self._json(403, {"ok": False, "error": "로컬 호스트에서만 접근할 수 있습니다."})
            body = guard.body(self,25_000_000)
            if u.path == "/api/music/lyria":
                import koogle_external as ext
                if not ext.local(self):
                    return self._json(403, ext.fail("로컬 화면에서만 요청하세요."))
                return self._json(200, ext.music(body,OUT_MUSIC_DIR))
            if u.path == "/api/shutdown":
                self._json(200, {"ok": True, "message": "모듈 4 서버를 종료합니다."})
                if SERVER_REF["server"]:
                    threading.Thread(target=SERVER_REF["server"].shutdown, daemon=True).start()
                return
            if u.path == "/api/music/mode":
                with MUSIC_LOCK:
                    st = _load_state()
                    st["vocal_mode"] = body.get("vocal_mode") or "free_studio"
                    if body.get("singer_preset") in SINGER_PRESETS:
                        st["singer_preset"] = body["singer_preset"]
                    _save_state(st)
                return self._json(200, {"ok": True})
            if u.path == "/api/music/compose":
                if 'vocal_chorus' in body:
                    with MUSIC_LOCK:
                        st=_load_state()
                        st['vocal_chorus']=max(0,min(100,int(body['vocal_chorus'])))
                        _save_state(st)
                bars_val = int(body["bars"]) if "bars" in body and body["bars"] is not None else None
                r = generate_and_save_song(
                    prompt=body.get("prompt", ""), genre=body.get("genre", ""),
                    mood=body.get("mood", ""), bpm=int(body.get("bpm") or 0),
                    key_name=body.get("key", ""), bars=bars_val,
                    singer_preset=body.get("singer_preset", ""), lyrics=body.get("lyrics", ""),
                    include_vocal=True,
                )
                return self._json(200, r)
            if u.path == "/api/music/mix_vocal":
                st = _load_state()
                mr_name = st.get("last_mr_wav") or st.get("last_wav")
                if not mr_name or not (OUT_MUSIC_DIR / mr_name).exists():
                    return self._json(400, {"ok": False, "error": "먼저 한 곡 작곡을 실행해 MR을 생성하세요."})
                vb = base64.b64decode(body.get("vocal_b64") or "")
                out_mix = OUT_MUSIC_DIR / f"koogle_mix_{uuid.uuid4().hex[:8]}.wav"
                mix_mr_and_vocal_wav(OUT_MUSIC_DIR / mr_name, vb, out_mix, offset_ms=int(body.get("offset_ms") or 0), chorus_amt=float(body.get("chorus_pct",35)) / 100.0, clear_eq=bool(body.get("clear_eq",st.get("vocal_eq",True))))
                return self._json(200, {"ok": True, "mix_file": out_mix.name, "message": "🎧 보컬+MR 0원 합본 WAV 저장 완료!"})
            if u.path == "/api/music/nl":
                return self._json(200, run_nl_command(body.get("cmd", "")))
            if u.path == "/api/music/chat_clear":
                with MUSIC_LOCK:
                    st = _load_state()
                    st["chat_history"] = []
                    _save_state(st)
                return self._json(200, {"ok": True})
            if u.path == "/api/devmail/send":
                return self._json(200, send_or_queue_dev_mail(body.get("subject", "[KOOGLE M4] 문의"), body.get("message", "")))
            if u.path == "/api/updater/check":
                r = check_update_once(body.get("server_url", ""))
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/updater/apply":
                r = apply_update_and_restart(body.get("sha",""))
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/updater/rollback":
                r = rollback_latest_backup()
                return self._json(200 if r.get("ok") else 400, r)
            return self._json(404, {"ok": False, "error": "지원하지 않는 API 경로"})
        except Exception:
            raise


if __name__ == "__main__":
    guard.install(__file__)
    ap = argparse.ArgumentParser(description="KOOGLE 모듈 4 · 100% 무료 AI 음악 & 가수 보컬 스튜디오")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--server", type=str, default="", help="중앙 허브 주소")
    args, _ = ap.parse_known_args()

    _ensure_vault_key()
    OUT_MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    if args.server:
        UPDATER_STATE["server_url"] = args.server.strip().rstrip("/")
        threading.Thread(target=_updater_loop, daemon=True).start()
    if not (BACKUP_DIR / "koogle_m4_music_latest_good.py").exists() and not getattr(sys, "frozen", False):
        try:
            BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(__file__), BACKUP_DIR / "koogle_m4_music_latest_good.py")
        except Exception:
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", args.port), MusicHandler)
    SERVER_REF["server"] = srv
    print(f"KOOGLE 모듈 4 (v{MUSIC_VERSION} · 0원 무료 4분 풀송) 실행 중: http://127.0.0.1:{args.port}/")
    if not os.environ.get("KOOGLE_NO_BROWSER"):
        threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{args.port}/")).start()
    srv.serve_forever()
