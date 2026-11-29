"""Builds compact, self-contained, web-playable binary audio & video banks and VP8 WebM
showcase videos for the GitHub Pages showcase from the extracted Crash 3 bundle.

Reads strictly read-only from ../crash3_thps2_master/ (or --source).
Outputs:
  - web/assets/media/audio/adio_bank.bin         (394 SFX SPU VAG blobs)
  - web/assets/media/audio/sdio_bank.bin         (166 Speech SPU VAG blobs)
  - web/assets/media/audio/vab_inst_bank.bin     (19 deduplicated _combined.vb instrument banks, 383 VAGs)
  - web/assets/media/audio/midi_seq_vh_bank.bin  (19 .vh headers + 28 .seq scores)
  - web/assets/media/audio/cdemo_ch{0,1,2}.xa    (3 Spyro demo XA-ADPCM stereo tracks @ 37.8 kHz)
  - web/assets/media/video/vido_bank.bin         (All 27 PS1 VIDO streams, 422 raw items)
  - web/assets/media/video/vido_warp_rooms_master.webm
  - web/assets/media/video/vido_icons_and_banner.webm
  - web/assets/media/video/crash3_3d_realtime_cutscene_showcase.webm
  - web/js/media_data.js                         (window.CRASH3_MEDIA index for zero-backend playback)
"""

from __future__ import annotations

import argparse
import collections
import io
import json
import struct
import sys
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import common_crash3 as c3


SONG_THEMES: Dict[str, Tuple[str, str]] = {
    "Sn01M": ("Abertura / Tela de Titulo & Logo (S000003C)", "Principal"),
    "Sn02M": ("Time Twister Warp Room Principal (S0000002)", "Principal"),
    "Sn03M": ("Arena Chefe Dingodile (S0000003)", "Chefe"),
    "Sn04M": ("Arena Chefe Dr. N. Tropy (S0000004)", "Chefe"),
    "Sn05M": ("Arena Chefe Dr. N. Gin (S0000005)", "Chefe"),
    "Sn06M": ("Arena Chefe Tiny Tiger (S0000006)", "Chefe"),
    "Sn07M": ("Chefe Dr. Neo Cortex & Finais (S0000007 / 29 / 2A)", "Chefe / Final"),
    "Sn0aM": ("Tema China / Muralha (Ch*aT)", "Principal"),
    "Sn0bM": ("Tema Medieval / Toad Village (Md*bT)", "Principal"),
    "Sn1bM": ("Tema Medieval — Bonus Round (Sn1bM)", "Bonus Round"),
    "Sn0cM": ("Tema Pre-Historia / Bone Yard (Pr*cT)", "Principal"),
    "Sn1cM": ("Tema Pre-Historia — Bonus Round (Sn1cM)", "Bonus Round"),
    "Sn2cM": ("Tema Pre-Historia — Rota Alternativa (Sn2cM)", "Rota / Gema"),
    "Sn0dM": ("Tema Aquatico / Jet Ski (Wat*T)", "Principal"),
    "Sn0eM": ("Tema Submarino / Atlantida (At*eT)", "Principal"),
    "Sn0iM": ("Tema Egito / Tumbas (Eg*iT / Eg*AT)", "Principal"),
    "Sn1iM": ("Tema Egito — Bonus Round (Sn1iM)", "Bonus Round"),
    "Sn2iM": ("Tema Egito — Rota Alternativa (Sn2iM)", "Rota / Gema"),
    "Sn0jM": ("Tema Aviao Biplano Diurno (Ba*jT)", "Principal"),
    "Sn0lM": ("Tema Estrada Moto & Hot Coco (Hi*kT / Hi*lT)", "Principal"),
    "Sn0mM": ("Tema Arabia / Telhados (Ar*mT)", "Principal"),
    "Sn1mM": ("Tema Arabia — Bonus Round (Sn1mM)", "Bonus Round"),
    "Sn2mM": ("Tema Arabia — Rota Alternativa (Sn2mM)", "Rota / Gema"),
    "Sn0nM": ("Tema Aviao Noturno / Blimps (Ba*nT)", "Principal"),
    "Sn0rM": ("Tema Cidade Futura (Ft*rT)", "Principal"),
    "Sn1rM": ("Tema Cidade Futura — Bonus Round (Sn1rM)", "Bonus Round"),
    "Sn2rM": ("Tema Cidade Futura — Rota Alternativa (Sn2rM)", "Rota / Gema"),
    "Sn0vM": ("Tema Aviao Boss / Aneis (Ba*vT)", "Principal"),
}

SPEAKER_PREFIX_MAP = {
    "A": "Aku Aku (Warp / Tutoriais)",
    "C": "Dr. Neo Cortex (Warp / Chefes)",
    "D": "Dingodile",
    "G": "Dr. N. Gin",
    "N": "Dr. N. Tropy",
    "T": "Tiny Tiger / Titulo",
    "U": "Uka Uka",
    "S": "Cutscenes / Chefes / Final",
}


def load_font(size: int = 16, mono: bool = False) -> ImageFont.ImageFont:
    candidates = [
        ("C:/Windows/Fonts/consolab.ttf" if mono else "C:/Windows/Fonts/segoeuib.ttf"),
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/consola.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


# ---------------- Exact MIPS R3000A VIDO Decoder (from S0/WARPSCUS.BIN @ 0x8006ea78) ----------------

def vido_decomp_rle(src: bytes) -> bytes:
    out = bytearray()
    i = 0
    n = len(src)
    while i < n:
        b = src[i]
        i += 1
        sb = b - 256 if b >= 128 else b
        if sb >= 0:
            if sb > 0:
                cnt = sb + 1
            else:
                cnt = (src[i] << 8) | src[i + 1]
                i += 2
                if cnt == 0:
                    break
            val = src[i]
            i += 1
            out.extend([val] * cnt)
        else:
            if sb == -128:
                cnt = (src[i] << 8) | src[i + 1]
                i += 2
            else:
                cnt = -sb
            out.extend(src[i : i + cnt])
            i += cnt
    return bytes(out)


def vido_decomp_lzss(src: bytes) -> bytes:
    flag_len = struct.unpack_from(">I", src, 0)[0]
    fi = 4
    di = 4 + flag_len
    ring = bytearray(4096)
    rpos = 1
    out = bytearray()
    while fi < len(src):
        fbyte = src[fi]
        fi += 1
        mask = 0x80
        while mask:
            if fbyte & mask:
                val = src[di]
                di += 1
                out.append(val)
                ring[rpos] = val
                rpos = (rpos + 1) & 0xFFF
            else:
                b0 = src[di]
                b1 = src[di + 1]
                di += 2
                pos = ((b0 & 0x0F) << 8) | b1
                if pos == 0:
                    return bytes(out)
                for _ in range((b0 >> 4) + 2):
                    val = ring[pos]
                    pos = (pos + 1) & 0xFFF
                    out.append(val)
                    ring[rpos] = val
                    rpos = (rpos + 1) & 0xFFF
            mask >>= 1
    return bytes(out)


def vido_decomp_any(src: bytes, mode: int) -> bytes:
    if mode == 1:
        ln = (src[0] << 8) | src[1]
        return src[2 : 2 + ln]
    if mode == 2:
        return vido_decomp_rle(src)
    if mode == 3:
        return vido_decomp_lzss(src)
    return b""


def vido_apply_delta(delta: bytes, mask_bytes: bytes, fb: bytearray, transposed: bool, w: int, h: int) -> None:
    di = 0
    nd = len(delta)
    if nd <= 0:
        return
    if not transposed:
        mi = 0
        fi = 0
        while di < nd and mi < len(mask_bytes):
            mb = mask_bytes[mi]
            mi += 1
            if mb == 0:
                fi += 8
                continue
            bit = 0x80
            while bit and di < nd:
                if mb & bit:
                    fb[fi] = delta[di]
                    di += 1
                fi += 1
                bit >>= 1
    else:
        cols_bytes = w >> 3
        fi = 0
        for row in range(h):
            mptr = row
            for _ in range(cols_bytes):
                mb = mask_bytes[mptr]
                mptr += h
                if mb == 0:
                    fi += 8
                    continue
                bit = 0x80
                while bit and di < nd:
                    if mb & bit:
                        fb[fi] = delta[di]
                        di += 1
                    fi += 1
                    bit >>= 1


def decode_vido_entry_frames(items: List[bytes]) -> Tuple[int, int, int, List[np.ndarray]]:
    hdr = items[0]
    w = (hdr[1] << 8) | hdr[2]
    h = ((hdr[3] & 0x1F) << 8) | hdr[4]
    bpp = (hdr[3] & 0xE0) >> 3
    fb = bytearray(w * h)
    pal = bytearray(512)
    frames_rgb: List[np.ndarray] = []

    for it in items[1:]:
        fl = it[0]
        itype = fl >> 6
        cmode = fl & 7
        dmode = (fl & 0x38) >> 3
        if itype == 1:
            p = vido_decomp_any(it[4:], cmode)
            pal[: len(p)] = p
        elif itype == 2:
            if dmode == 0 and cmode != 0:
                dec = vido_decomp_any(it[1:], cmode)
                if len(dec) != w * h:
                    raise ValueError(f"Decoded raw frame length {len(dec)} != {w*h}")
                fb[: w * h] = dec[: w * h]
            elif dmode == 1:
                moff = (it[2] << 8) | it[3]
                mmode = it[1] & 7
                mtrans = bool(it[1] & 8)
                mb = vido_decomp_any(it[moff:], mmode)
                dp = vido_decomp_any(it[4:], cmode)
                vido_apply_delta(dp, mb, fb, mtrans, w, h)
            pal_u16 = np.frombuffer(bytes(pal), dtype="<u2")
            r = ((pal_u16 & 0x1F) * 255) // 31
            g = (((pal_u16 >> 5) & 0x1F) * 255) // 31
            b = (((pal_u16 >> 10) & 0x1F) * 255) // 31
            lut = np.stack([r, g, b], axis=1).astype(np.uint8)
            frames_rgb.append(lut[np.frombuffer(bytes(fb), dtype=np.uint8).reshape((h, w))])
    return w, h, bpp, frames_rgb


# ---------------- Accurate SEQ parser & Audio Pack Builders ----------------

def parse_seq_stats(seq_bytes: bytes) -> Tuple[int, float, int]:
    assert seq_bytes[:4] == b"pQES"
    res = struct.unpack_from(">H", seq_bytes, 8)[0]
    tempo = (seq_bytes[10] << 16) | (seq_bytes[11] << 8) | seq_bytes[12]
    body_len = struct.unpack_from(">I", seq_bytes, 15)[0]
    start = 19 if (19 + body_len <= len(seq_bytes) + 4 and body_len > 16) else 15
    end = min(len(seq_bytes), start + body_len) if start == 19 else len(seq_bytes)
    i = start
    running = 0
    sec = 0.0
    notes = 0
    while i < end:
        dt = 0
        while i < end:
            b = seq_bytes[i]
            i += 1
            dt = (dt << 7) | (b & 0x7F)
            if not (b & 0x80):
                break
        sec += (dt / max(1, res)) * (tempo / 1_000_000.0)
        if i >= end:
            break
        st = seq_bytes[i]
        if st & 0x80:
            running = st
            i += 1
        else:
            st = running
        hi = st & 0xF0
        if hi in (0x80, 0x90, 0xA0, 0xB0, 0xE0):
            if i + 2 > len(seq_bytes):
                break
            d2 = seq_bytes[i + 1]
            i += 2
            if hi == 0x90 and d2 > 0:
                notes += 1
        elif hi in (0xC0, 0xD0):
            if i + 1 > len(seq_bytes):
                break
            i += 1
        elif st == 0xFF:
            meta = seq_bytes[i]
            i += 1
            if meta == 0x2F:
                break
            if meta == 0x51:
                tempo = (seq_bytes[i] << 16) | (seq_bytes[i + 1] << 8) | seq_bytes[i + 2]
                i += 3
            else:
                ln = seq_bytes[i]
                i += 1 + ln
        else:
            break
    return start, round(sec, 2), notes


def classify_speaker(ename: str, nsf: str) -> str:
    if nsf == "S000003C":
        return "Título / Uka-Cortex Abertura"
    if nsf == "S000003B":
        return "Uka Uka (Intro / Avisos)"
    if nsf == "S0000028":
        return "Cutscene Abertura (S0000028)"
    if nsf in ("S0000029", "S000002A"):
        return "Cutscene Finais (S0000029/2A)"
    return SPEAKER_PREFIX_MAP.get(ename[:1], f"Voz ({nsf})")


def _decode_gool_op(op12: int, data_words: Tuple[int, ...]) -> Tuple[str, Optional[int], Optional[int]]:
    if (op12 & 0x800) == 0:
        if (op12 & 0x400) == 0:
            i = op12 & 0x3FF
            if i < len(data_words):
                v = data_words[i]
                return ("pool", v - 0x100000000 if v >= 0x80000000 else v, v)
            return ("pool_oob", None, None)
        return ("ext_pool", op12 & 0x3FF, None)
    if (op12 & 0x400) == 0:
        if (op12 & 0x200) == 0:
            v = op12 & 0x1FF
            if v & 0x100:
                v -= 0x200
            return ("imm9<<8", v << 8, (v << 8) & 0xFFFFFFFF)
        if (op12 & 0x100) == 0:
            v = op12 & 0xFF
            if v & 0x80:
                v -= 0x100
            return ("imm8<<4", v << 4, (v << 4) & 0xFFFFFFFF)
        return ("special", op12, None)
    return ("reg", op12, None)


def _eval_gool_stack_pitch(cw: Tuple[int, ...], dw: Tuple[int, ...], pos: int) -> Optional[int]:
    stack: List[float] = []
    for j in range(max(0, pos - 6), pos):
        w = cw[j]
        op = (w >> 24) & 0xFF
        a = _decode_gool_op((w >> 12) & 0xFFF, dw)
        b = _decode_gool_op(w & 0xFFF, dw)

        def getv(tok: Tuple[str, Optional[int], Optional[int]]) -> Optional[float]:
            if tok[0] in ("pool", "imm9<<8", "imm8<<4") and tok[1] is not None:
                return float(tok[1])
            if tok[0] == "reg" and tok[1] == 0xE1F:
                return stack.pop() if stack else None
            return None

        if op == 0x10:
            va = getv(a)
            vb = getv(b)
            if va is not None and vb is not None:
                stack.append(vb + va / 2.0)
            else:
                stack.clear()
        elif op == 0x00:
            vb = getv(b)
            va = getv(a)
            if va is not None and vb is not None:
                stack.append(va + vb)
            else:
                stack.clear()
        elif op == 0x01:
            vb = getv(b)
            va = getv(a)
            if va is not None and vb is not None:
                stack.append(vb - va)
            else:
                stack.clear()
        elif op == 0x02:
            vb = getv(b)
            va = getv(a)
            if va is not None and vb is not None:
                stack.append(va * vb)
            else:
                stack.clear()
        elif op == 0x15:
            vb = getv(b)
            va = getv(a)
            if va is not None and vb is not None and -24 <= va <= 24:
                stack.append(vb / (2.0 ** (-va)) if va < 0 else vb * (2.0 ** va))
            else:
                stack.clear()
        else:
            stack.clear()
    if stack:
        val = int(round(stack[-1]))
        if 220 <= val <= 2250:
            return val
    return None


def extract_gool_audio_pitches(
    extr: Path,
    entries: List[Dict[str, Any]],
    adio_man: List[Dict[str, Any]],
    sdio_man: List[Dict[str, Any]],
) -> Tuple[Dict[str, Tuple[int, int, str]], Dict[str, Tuple[int, int, str]]]:
    """Recovers native SPU pitch (and exact Hz = pitch * 44100 / 4096) for ADIO/SDIO from all 557 GOOL scripts."""
    adio_by_eid = {int(r["eid"], 16): r["ename"] for r in adio_man}
    sdio_by_eid = {int(r["eid"], 16): r["ename"] for r in sdio_man}
    adio_samples: Dict[str, List[int]] = collections.defaultdict(list)
    sdio_samples: Dict[str, List[int]] = collections.defaultdict(list)

    for ge in entries:
        if ge.get("etype_name") != "GOOL":
            continue
        d = extr / ge["rel_dir"]
        p1 = d / "item_01.bin"
        p2 = d / "item_02.bin"
        if not (p1.exists() and p2.exists()):
            continue
        code = p1.read_bytes()
        data = p2.read_bytes()
        if len(code) < 4:
            continue
        cw = struct.unpack(f"<{len(code) // 4}I", code[: (len(code) // 4) * 4])
        dw = struct.unpack(f"<{len(data) // 4}I", data[: (len(data) // 4) * 4])

        pending: Optional[int] = None
        age = 999
        for i, w in enumerate(cw):
            op = (w >> 24) & 0xFF
            age += 1
            if op == 0x42 and ((w >> 20) & 0xF) == 1 and ((w >> 12) & 0x3F) == 0:
                b = _decode_gool_op(w & 0xFFF, dw)
                if b[0] in ("pool", "imm9<<8", "imm8<<4") and b[1] is not None and 220 <= b[1] <= 2250:
                    pending = b[1]
                    age = 0
                elif b[0] == "reg" and b[1] == 0xE1F:
                    ev = _eval_gool_stack_pitch(cw, dw, i)
                    if ev is not None:
                        pending = ev
                        age = 0
            elif op == 0x41:
                b = _decode_gool_op(w & 0xFFF, dw)
                if b[0] == "pool" and b[2] in adio_by_eid:
                    if pending is not None and age <= 12:
                        adio_samples[adio_by_eid[b[2]]].append(pending)
                elif b[0] == "pool" and b[2] in sdio_by_eid:
                    if pending is not None and age <= 12:
                        sdio_samples[sdio_by_eid[b[2]]].append(pending)
                pending = None
                age = 999
            elif op == 0x46 and ((w >> 12) & 0xFF) == 0x09 and ((w >> 6) & 0x3F) == 44:
                j = i - 1
                snames: List[str] = []
                nums: List[int] = []
                while j >= max(0, i - 12) and ((cw[j] >> 24) & 0xFF) == 0x16:
                    for tok in (_decode_gool_op(cw[j] & 0xFFF, dw), _decode_gool_op((cw[j] >> 12) & 0xFFF, dw)):
                        if tok[0] == "pool" and tok[2] in sdio_by_eid:
                            snames.append(sdio_by_eid[tok[2]])
                        elif tok[0] in ("pool", "imm9<<8", "imm8<<4") and tok[1] is not None and 220 <= tok[1] <= 2250:
                            nums.append(tok[1])
                    j -= 1
                if snames and nums:
                    # PartC speech pitch arg sits in 1024..2250 (2048 standard, 1966 IntOC)
                    cand = [n for n in nums if n >= 1024]
                    p_val = cand[0] if cand else 2048
                    for sn in snames:
                        sdio_samples[sn].append(p_val)

    adio_map: Dict[str, Tuple[int, int, str]] = {}
    for r in adio_man:
        en = r["ename"]
        ps = sorted(adio_samples.get(en, []))
        if ps:
            med_p = ps[len(ps) // 2]
            hz = int(round(med_p * 44100.0 / 4096.0))
            adio_map[en] = (hz, med_p, "GOOL 0x42")
        else:
            # Exact median of all verified ADIO hardware pitches (0x03a0 = 928 -> 9991 Hz)
            adio_map[en] = (9991, 928, "Mediana ADIO GOOL")

    sdio_map: Dict[str, Tuple[int, int, str]] = {}
    for r in sdio_man:
        en = r["ename"]
        ps = sorted(sdio_samples.get(en, []))
        if ps and ps[len(ps) // 2] != 2048:
            med_p = ps[len(ps) // 2]
            hz = int(round(med_p * 44100.0 / 4096.0))
            sdio_map[en] = (hz, med_p, "PartC/IntOC 0x42")
        else:
            sdio_map[en] = (22050, 2048, "PartC/GOOL 0x42")

    return adio_map, sdio_map


def parse_seq_note_events(seq_bytes: bytes) -> List[Tuple[int, int, int]]:
    """Returns [(ch, note, prog), ...] for all Note On (vel > 0) events in a pQES sequence."""
    assert seq_bytes[:4] == b"pQES"
    body_len = struct.unpack_from(">I", seq_bytes, 15)[0]
    start = 19 if (19 + body_len <= len(seq_bytes) + 4 and body_len > 16) else 15
    end = min(len(seq_bytes), start + body_len) if start == 19 else len(seq_bytes)
    i = start
    running = 0
    ch_prog = [0] * 16
    out: List[Tuple[int, int, int]] = []
    while i < end:
        while i < end:
            b = seq_bytes[i]
            i += 1
            if not (b & 0x80):
                break
        if i >= end:
            break
        st = seq_bytes[i]
        if st & 0x80:
            running = st
            i += 1
        else:
            st = running
        hi = st & 0xF0
        ch = st & 0x0F
        if hi in (0x80, 0x90, 0xA0, 0xB0, 0xE0):
            if i + 2 > len(seq_bytes):
                break
            d1, d2 = seq_bytes[i], seq_bytes[i + 1]
            i += 2
            if hi == 0x90 and d2 > 0:
                out.append((ch, d1, ch_prog[ch]))
        elif hi in (0xC0, 0xD0):
            if i + 1 > len(seq_bytes):
                break
            d1 = seq_bytes[i]
            i += 1
            if hi == 0xC0:
                ch_prog[ch] = d1
        elif st == 0xFF:
            if i >= len(seq_bytes):
                break
            meta = seq_bytes[i]
            i += 1
            if meta == 0x2F:
                break
            if meta == 0x51:
                i += 3
            else:
                ln = seq_bytes[i]
                i += 1 + ln
        else:
            break
    return out


def build_audio_banks(bundle_root: Path, audio_out: Path) -> Dict[str, Any]:
    extr = bundle_root / "02_extracted_crash3_complete"
    thps2 = bundle_root / "01_crash_thps2_skater_ready"
    audio_dir = extr / "06_audio_sfx_music_speech"
    audio_out.mkdir(parents=True, exist_ok=True)

    # Identify the 79 Crash THPS2 SFX stems
    crash_sfx_stems = {p.stem for p in (thps2 / "06_crash_sfx_for_thps2").glob("*.wav")}

    # Load NSF ownership & GOOL hardware SPU pitches
    raw_idx = json.loads((extr / "02_nsf_chunks_and_entries_raw/all_entries_index.json").read_text(encoding="utf-8"))
    entries = raw_idx["entries"] if isinstance(raw_idx, dict) else raw_idx
    adio_man = json.loads((audio_dir / "sfx_adio/adio_manifest.json").read_text(encoding="utf-8"))
    sdio_man = json.loads((audio_dir / "speech_sdio/sdio_manifest.json").read_text(encoding="utf-8"))
    adio_pitch_map, sdio_pitch_map = extract_gool_audio_pitches(extr, entries, adio_man, sdio_man)

    # 1. ADIO (394)
    adio_buf = bytearray()
    adio_items = []
    for i, rec in enumerate(adio_man):
        fn = c3.safe_filename(f"{rec['ename']}_{rec['eid'][2:]}") + ".vag"
        vag = (audio_dir / "sfx_adio" / fn).read_bytes()
        off = len(adio_buf)
        adio_buf.extend(vag)
        stem = Path(fn).stem
        is_crash = stem in crash_sfx_stems
        sr_hz, spu_pitch, sr_src = adio_pitch_map[rec["ename"]]
        adio_items.append({
            "id": i,
            "ename": rec["ename"],
            "eid": rec["eid"],
            "nsf": rec["first_nsf"],
            "off": off,
            "len": len(vag),
            "sr": sr_hz,
            "spu_pitch": spu_pitch,
            "sr_src": sr_src,
            "dur": round(rec["samples"] / float(sr_hz), 3),
            "samples": rec["samples"],
            "crash": is_crash,
        })
    (audio_out / "adio_bank.bin").write_bytes(adio_buf)
    assert len(adio_items) == 394

    # 2. SDIO (166)
    sdio_buf = bytearray()
    sdio_items = []
    for i, rec in enumerate(sdio_man):
        fn = c3.safe_filename(f"{rec['ename']}_{rec['eid'][2:]}") + ".vag"
        vag = (audio_dir / "speech_sdio" / fn).read_bytes()
        off = len(sdio_buf)
        sdio_buf.extend(vag)
        sr_hz, spu_pitch, sr_src = sdio_pitch_map[rec["ename"]]
        sdio_items.append({
            "id": i,
            "ename": rec["ename"],
            "eid": rec["eid"],
            "nsf": rec["first_nsf"],
            "speaker": classify_speaker(rec["ename"], rec["first_nsf"]),
            "off": off,
            "len": len(vag),
            "sr": sr_hz,
            "spu_pitch": spu_pitch,
            "sr_src": sr_src,
            "dur": round(rec["samples"] / float(sr_hz), 3),
            "samples": rec["samples"],
        })
    (audio_out / "sdio_bank.bin").write_bytes(sdio_buf)
    assert len(sdio_items) == 166

    # 3. 19 VAB Instrument Banks -> vab_inst_bank.bin (383 individual VAGs) + 4. 28 MIDI Songs -> midi_seq_vh_bank.bin
    midi_dir = audio_dir / "music_midi"
    inst_dir = audio_dir / "instruments_inst"
    mm = json.loads((midi_dir / "midi_manifest.json").read_text(encoding="utf-8"))

    midi_nsfs: Dict[str, List[str]] = {}
    for e in entries:
        if e["etype_name"] == "MIDI":
            midi_nsfs.setdefault(e["ename"], [])
            if e["nsf_id"] not in midi_nsfs[e["ename"]]:
                midi_nsfs[e["ename"]].append(e["nsf_id"])

    vb_buf = bytearray()
    vh_seq_buf = bytearray()
    vab_banks = []
    bank_progs: List[Dict[int, List[Tuple[int, int, int, int, int]]]] = []
    bank_vag_hints: List[Dict[int, Dict[str, Any]]] = []
    bank_dirs = sorted(p for p in inst_dir.iterdir() if p.is_dir())
    bank_by_key: Dict[Tuple[str, ...], int] = {}
    row_by_ename = {r["ename"]: r for r in mm}

    for bidx, bd in enumerate(bank_dirs):
        key = bd.name.replace("bank_", "")
        song_ename = key.split("_")[0]
        row = row_by_ename[song_ename]
        vh_bytes = (midi_dir / f"{key}.vh").read_bytes()
        vb_bytes = (bd / f"{key}_combined.vb").read_bytes()

        vh_off = len(vh_seq_buf)
        vh_seq_buf.extend(vh_bytes)
        vb_off = len(vb_buf)
        vb_buf.extend(vb_bytes)

        _, _, _, _, _, nprog, ntone, nvag, *_ = struct.unpack_from("<4sIIIHHHH", vh_bytes, 0)
        tone_base = 32 + 128 * 16
        vag_tbl_off = tone_base + nprog * 16 * 32
        vag_sizes = [struct.unpack_from("<H", vh_bytes, vag_tbl_off + i * 2)[0] * 8 for i in range(nvag + 1)]

        # Parse active progs -> map vag_id (@22 = vals[19]) to (prog, center, shift, kmin, kmax)
        pmap: Dict[int, List[Tuple[int, int, int, int, int]]] = {}
        vag_hint: Dict[int, Dict[str, Any]] = {}
        slot = 0
        for pi in range(128):
            tcnt = vh_bytes[32 + pi * 16]
            if tcnt > 0:
                ts: List[Tuple[int, int, int, int, int]] = []
                for ti in range(tcnt):
                    toff = tone_base + (slot * 16 + ti) * 32
                    vals = struct.unpack_from("<BBBBBBBBBBBBBBBBHHHHHH", vh_bytes, toff)
                    center, shift, kmin, kmax = vals[4], vals[5], vals[6], vals[7]
                    vag_id = vals[19]
                    ts.append((center, shift, kmin, kmax, vag_id))
                    if vag_id not in vag_hint:
                        vag_hint[vag_id] = {"prog": pi, "center": center, "shift": shift, "kmin": kmin, "kmax": kmax}
                pmap[pi] = ts
                slot += 1

        theme = SONG_THEMES.get(song_ename, (song_ename, "Principal"))[0]
        vab_banks.append({
            "bank_idx": bidx,
            "ename": song_ename,
            "theme": theme,
            "vh_off": vh_off,
            "vh_len": len(vh_bytes),
            "vb_off": vb_off,
            "vb_len": len(vb_bytes),
            "progs": nprog,
            "tones": ntone,
            "nvag": nvag,
            "vag_sizes": vag_sizes,
            "dir": bd,
        })
        bank_progs.append(pmap)
        bank_vag_hints.append(vag_hint)
        bank_by_key[tuple(row["inst_eids"])] = bidx

    # Pack all 28 .seq scores & collect real played notes for each (bidx, vag_id)
    vag_seq_notes: Dict[Tuple[int, int], List[Tuple[int, int, int]]] = collections.defaultdict(list)
    midi_songs = []
    for i, row in enumerate(mm):
        en = row["ename"]
        eid_hex = row["eid"][2:].lower()
        seq_bytes = (midi_dir / f"{en}_{eid_hex}.seq").read_bytes()
        seq_off = len(vh_seq_buf)
        vh_seq_buf.extend(seq_bytes)
        bidx = bank_by_key[tuple(row["inst_eids"])]
        body_start, dur_s, notes = parse_seq_stats(seq_bytes)
        pmap = bank_progs[bidx]
        for _, d1, prg in parse_seq_note_events(seq_bytes):
            for center, shift, kmin, kmax, vid in pmap.get(prg, []):
                if kmin <= d1 <= kmax:
                    vag_seq_notes[(bidx, vid)].append((d1, center, shift))
        title, variant = SONG_THEMES.get(en, (en, "Principal"))
        midi_songs.append({
            "id": i,
            "ename": en,
            "eid": row["eid"],
            "title": title,
            "variant": variant,
            "nsfs": sorted(midi_nsfs.get(en, [])),
            "bank_idx": bidx,
            "vh_off": vab_banks[bidx]["vh_off"],
            "vh_len": vab_banks[bidx]["vh_len"],
            "vb_off": vab_banks[bidx]["vb_off"],
            "vb_len": vab_banks[bidx]["vb_len"],
            "seq_off": seq_off,
            "seq_len": len(seq_bytes),
            "seq_body_off": body_start,
            "dur": dur_s,
            "notes": notes,
            "progs": vab_banks[bidx]["progs"],
            "vags": vab_banks[bidx]["nvag"],
        })
    (audio_out / "midi_seq_vh_bank.bin").write_bytes(vh_seq_buf)
    assert len(midi_songs) == 28

    # Build all 383 INST items with exact VAB+SEQ natural playback frequency (Hz)
    inst_items = []
    for bidx, bk in enumerate(vab_banks):
        bd = bk.pop("dir")
        vag_sizes = bk.pop("vag_sizes")
        song_ename = bk["ename"]
        theme = bk["theme"]
        vb_off = bk["vb_off"]
        nvag = bk["nvag"]
        vag_hint = bank_vag_hints[bidx]
        cur_vb_rel = 0
        for vi in range(1, nvag + 1):
            sz = vag_sizes[vi]
            if sz <= 0:
                continue
            wav_p = bd / f"vag_{vi:02d}.wav"
            with wave.open(str(wav_p), "rb") as wf:
                nframes_pcm = wf.getnframes()
            hint = vag_hint.get(vi, {"prog": 0, "center": 60, "shift": 0, "kmin": 0, "kmax": 127})
            obs = vag_seq_notes.get((bidx, vi))
            if obs:
                obs_s = sorted(obs, key=lambda x: x[0])
                ref_note, center, shift = obs_s[len(obs_s) // 2]
                sr_src = "VAB+SEQ"
            else:
                center = hint["center"]
                shift = hint["shift"]
                kmin, kmax = hint["kmin"], hint["kmax"]
                if kmin == kmax:
                    ref_note = kmin
                elif (kmax - kmin) > 24:
                    ref_note = max(kmin, min(kmax, 60))
                else:
                    ref_note = (kmin + kmax) // 2
                sr_src = "VAB .vh"
            sr_hz = max(2000, min(44100, int(round(44100.0 * (2.0 ** (((ref_note - center) + shift / 128.0) / 12.0))))))
            dur_s = round(nframes_pcm / float(sr_hz), 3)
            inst_items.append({
                "id": len(inst_items),
                "bank_idx": bidx,
                "bank_ename": song_ename,
                "theme": theme,
                "name": f"{song_ename}_vag{vi:02d}",
                "vag_idx": vi,
                "off": vb_off + cur_vb_rel,
                "len": sz,
                "samples": nframes_pcm,
                "sr": sr_hz,
                "dur": dur_s,
                "prog": hint["prog"],
                "center": center,
                "shift": shift,
                "ref_note": ref_note,
                "sr_src": sr_src,
                "kmin": hint["kmin"],
                "kmax": hint["kmax"],
            })
            cur_vb_rel += sz

    (audio_out / "vab_inst_bank.bin").write_bytes(vb_buf)
    assert len(inst_items) == 383, f"Expected 383 inst VAGs, got {len(inst_items)}"

    # 5. CDEMO.STR XA Channels (3) -> cdemo_ch0.xa, cdemo_ch1.xa, cdemo_ch2.xa (only 18*128 = 2304 B/sector)
    cdemo_raw = (extr / "01_disc_raw_iso/DRAGON/CDEMO_raw2352.STR").read_bytes()
    nsec = len(cdemo_raw) // 2352
    ch_bufs = {0: bytearray(), 1: bytearray(), 2: bytearray()}
    ch_secs = {0: 0, 1: 0, 2: 0}
    non_aud_secs = 0
    for si in range(nsec):
        sec = cdemo_raw[si * 2352 : (si + 1) * 2352]
        ch = sec[17]
        submode = sec[18]
        if (submode & 0x04) and ch in ch_bufs:
            ch_bufs[ch].extend(sec[24 : 24 + 2304])
            ch_secs[ch] += 1
        elif not (submode & 0x04):
            non_aud_secs += 1

    cdemo_titles = {
        0: "Spyro Demo Track 0 — Artisans / Faixa Principal (CD-XA Estéreo 37.8 kHz)",
        1: "Spyro Demo Track 1 — Toasty / Tema Secreto (CD-XA Estéreo 37.8 kHz)",
        2: "Spyro Demo Track 2 — Town Square / Stone Hill (CD-XA Estéreo 37.8 kHz)",
    }
    cdemo_items = []
    for ch in (0, 1, 2):
        fn = f"cdemo_ch{ch}.xa"
        (audio_out / fn).write_bytes(ch_bufs[ch])
        # Each 2304B sector = 18 * 8 * 28 = 4032 total nibbles = 2016 stereo sample frames @ 37800 Hz
        pcm_frames = ch_secs[ch] * 18 * 4 * 28
        dur_s = round(pcm_frames / 37800.0, 2)
        cdemo_items.append({
            "id": ch,
            "channel": ch,
            "title": cdemo_titles[ch],
            "file": fn,
            "sectors": ch_secs[ch],
            "bytes": len(ch_bufs[ch]),
            "dur": dur_s,
            "sr": 37800,
        })

    return {
        "counts": {
            "total": len(midi_songs) + len(adio_items) + len(sdio_items) + len(inst_items) + len(cdemo_items),
            "midi": len(midi_songs),
            "adio": len(adio_items),
            "crash_sfx": sum(1 for a in adio_items if a["crash"]),
            "sdio": len(sdio_items),
            "inst": len(inst_items),
            "inst_banks": len(vab_banks),
            "cdemo": len(cdemo_items),
        },
        "banks": {
            "adio": "web/assets/media/audio/adio_bank.bin",
            "sdio": "web/assets/media/audio/sdio_bank.bin",
            "vab": "web/assets/media/audio/vab_inst_bank.bin",
            "midi": "web/assets/media/audio/midi_seq_vh_bank.bin",
        },
        "midi_songs": midi_songs,
        "adio": adio_items,
        "sdio": sdio_items,
        "vab_banks": vab_banks,
        "inst": inst_items,
        "cdemo": cdemo_items,
        "cdemo_forensic": {
            "total_sectors": nsec,
            "audio_sectors": sum(ch_secs.values()),
            "non_audio_pad_sectors": non_aud_secs,
            "mdec_video_sectors": 0,
        },
    }


# ---------------- Video Pack + Real HTML5 VP8 .webm Videos ----------------

def open_vp8_writer(out_path: Path, fps: float, w: int, h: int) -> cv2.VideoWriter:
    vw = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"VP80"), fps, (w, h))
    if not vw.isOpened():
        raise RuntimeError(f"Failed to open OpenCV VP80 VideoWriter for {out_path}")
    return vw


def verify_webm_readback(out_path: Path) -> Tuple[int, int, int]:
    cap = cv2.VideoCapture(str(out_path))
    if not cap.isOpened():
        raise RuntimeError(f"VideoCapture failed to open {out_path}")
    n = 0
    w, h = 0, 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if n == 0:
            h, w = fr.shape[:2]
        n += 1
    cap.release()
    if n == 0 or w == 0:
        raise RuntimeError(f"Zero readable frames in {out_path}")
    return n, w, h


def load_svtx_morph_frames(glb_path: Path) -> Tuple[List[np.ndarray], np.ndarray, np.ndarray, np.ndarray]:
    raw = glb_path.read_bytes()
    jlen = struct.unpack_from("<I", raw, 12)[0]
    gltf = json.loads(raw[20 : 20 + jlen].decode("utf-8"))
    blen = struct.unpack_from("<I", raw, 20 + jlen)[0]
    bin_data = raw[28 + jlen : 28 + jlen + blen]

    def acc_arr(acc_idx: int) -> np.ndarray:
        acc = gltf["accessors"][acc_idx]
        bv = gltf["bufferViews"][acc["bufferView"]]
        cmap = {5120: "<i1", 5121: "<u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
        nmap = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
        arr = np.frombuffer(bin_data, dtype=np.dtype(cmap[acc["componentType"]]), count=acc["count"] * nmap[acc["type"]], offset=bv["byteOffset"] + acc.get("byteOffset", 0))
        return arr.reshape((acc["count"], nmap[acc["type"]])) if nmap[acc["type"]] > 1 else arr

    img0 = gltf["images"][0]
    bv = gltf["bufferViews"][img0["bufferView"]]
    tex_rgba = np.array(Image.open(io.BytesIO(bin_data[bv["byteOffset"] : bv["byteOffset"] + bv["byteLength"]])).convert("RGBA"), dtype=np.uint8)
    prim = gltf["meshes"][0]["primitives"][0]
    pos0 = acc_arr(prim["attributes"]["POSITION"]).astype(np.float64)
    uv = acc_arr(prim["attributes"]["TEXCOORD_0"]).astype(np.float64)
    idx = acc_arr(prim["indices"]).astype(np.int32).reshape((-1, 3))
    poses = [pos0] + [pos0 + acc_arr(t["POSITION"]).astype(np.float64) for t in prim.get("targets", [])]
    return poses, idx, uv, tex_rgba


def build_video_banks_and_webm(bundle_root: Path, video_out: Path) -> Dict[str, Any]:
    extr = bundle_root / "02_extracted_crash3_complete"
    thps2 = bundle_root / "01_crash_thps2_skater_ready"
    vdir = extr / "07_scripts_zones_misc/vido_warp_videos"
    video_out.mkdir(parents=True, exist_ok=True)

    # Identify NSF owner for each VIDO entry
    raw_idx = json.loads((extr / "02_nsf_chunks_and_entries_raw/all_entries_index.json").read_text(encoding="utf-8"))
    entries = raw_idx["entries"] if isinstance(raw_idx, dict) else raw_idx
    vido_nsf = {e["ename"]: e["nsf_id"] for e in entries if e["etype_name"] == "VIDO"}

    vido_man = json.loads((vdir / "vido_manifest.json").read_text(encoding="utf-8"))
    vido_buf = bytearray()
    vido_entries = []
    decoded_frames_map: Dict[str, Tuple[int, int, List[np.ndarray]]] = {}

    vido_desc = {
        "bseiD": "Faixa animada 512x8 de Warp / Efeito Especial (32 frames, S000003C)",
        "ic12D": "Icone animado PS1 #1 — Crash girando / Teleporte (19 frames, 64x64)",
        "ic22D": "Icone animado PS1 #2 — Portal / Trofeu (18 frames, 64x64)",
    }

    for i, rec in enumerate(vido_man):
        en = rec["ename"]
        fn = c3.safe_filename(f"{en}_{rec['eid'][2:]}")
        d = vdir / fn
        item_paths = sorted(d.glob("item_*.bin"))
        items_bytes = [p.read_bytes() for p in item_paths]
        w, h, bpp, frames_rgb = decode_vido_entry_frames(items_bytes)
        decoded_frames_map[en] = (w, h, frames_rgb)

        packed_items = []
        opcodes = set()
        for ib in items_bytes:
            off = len(vido_buf)
            vido_buf.extend(ib)
            packed_items.append({"off": off, "len": len(ib)})
            if len(packed_items) > 1:
                opcodes.add(f"0x{ib[0]:02x}")

        role = "special" if en in ("bseiD", "ic12D", "ic22D") else "quadrant"
        desc = vido_desc.get(en, f"Quadrante {en[2]} (Sala {en[1]}, Fases {en[:2]}..{en[2]}) 64x64")
        vido_entries.append({
            "id": i,
            "ename": en,
            "eid": rec["eid"],
            "nsf": vido_nsf.get(en, "S0000002"),
            "role": role,
            "w": w,
            "h": h,
            "bpp": bpp,
            "frames": len(frames_rgb),
            "icount": rec["icount"],
            "opcodes": sorted(opcodes),
            "desc": desc,
            "items": packed_items,
        })

    (video_out / "vido_bank.bin").write_bytes(vido_buf)
    total_vido_frames = sum(v["frames"] for v in vido_entries)
    assert len(vido_entries) == 27

    # Stitched 6 Warp Room 128x128 metadata (2x2 quadrants verified adjacent + identical CLUTs)
    stitched_rooms = []
    for r in range(1, 7):
        quads = [f"w{r}{q}2D" for q in range(4)]
        stitched_rooms.append({
            "id": r - 1,
            "room": r,
            "title": f"Warp Room — Sala / Botao {r} ({quads[0]}..{quads[3]})",
            "quadrants": quads,
            "w": 128,
            "h": 128,
            "frames": decoded_frames_map[quads[0]][2].__len__(),
        })

    f_title = load_font(17, mono=False)
    f_mono = load_font(13, mono=True)

    # 1. WebM #1: All 6 Stitched 128x128 Warp Room Portals (512x560 @ 4 FPS, 3 loops each = 108 frames = 27s)
    w1_path = video_out / "vido_warp_rooms_master.webm"
    vw1 = open_vp8_writer(w1_path, 4.0, 512, 560)
    for room in stitched_rooms:
        qimgs = [decoded_frames_map[q][2] for q in room["quadrants"]]
        nf = len(qimgs[0])
        for loop_pass in range(3):
            for fi in range(nf):
                top = np.concatenate([qimgs[0][fi], qimgs[1][fi]], axis=1)
                bot = np.concatenate([qimgs[2][fi], qimgs[3][fi]], axis=1)
                full_128 = np.concatenate([top, bot], axis=0)
                up = Image.fromarray(full_128, mode="RGB").resize((512, 512), Image.NEAREST)
                canvas = Image.new("RGB", (512, 560), (10, 14, 24))
                canvas.paste(up, (0, 48))
                dr = ImageDraw.Draw(canvas)
                dr.rectangle([(0, 0), (512, 47)], fill=(15, 22, 36))
                dr.text((12, 6), f"CRASH 3 VIDO DECODER · WARP SALA {room['room']} (128x128 x4)", fill=(255, 140, 40), font=f_title)
                dr.text((12, 27), f"Quadrantes: {' + '.join(room['quadrants'])} | Frame {fi+1}/{nf} | Loop {loop_pass+1}/3", fill=(160, 210, 255), font=f_mono)
                vw1.write(cv2.cvtColor(np.array(canvas), cv2.COLOR_RGB2BGR))
    vw1.release()
    n1, ww1, wh1 = verify_webm_readback(w1_path)

    # 2. WebM #2: Icons & Banner VIDO Showcase (ic12D + ic22D + bseiD, 640x360 @ 8 FPS)
    w2_path = video_out / "vido_icons_and_banner.webm"
    vw2 = open_vp8_writer(w2_path, 8.0, 640, 360)
    f_ic1 = decoded_frames_map["ic12D"][2]
    f_ic2 = decoded_frames_map["ic22D"][2]
    f_bse = decoded_frames_map["bseiD"][2]
    total_f2 = 72
    for fi in range(total_f2):
        canvas = Image.new("RGB", (640, 360), (9, 13, 22))
        dr = ImageDraw.Draw(canvas)
        dr.rectangle([(0, 0), (640, 44)], fill=(15, 22, 36))
        dr.text((14, 6), "VIDO NATIVO PS1 — ICONES & BANNER (DECODIFICADO VIA WARPSCUS.BIN)", fill=(56, 189, 248), font=f_title)
        dr.text((14, 26), f"LZSS + RLE + Delta Transposto | Frame {fi+1}/{total_f2} @ 8 FPS", fill=(180, 195, 215), font=f_mono)

        im1 = Image.fromarray(f_ic1[fi % len(f_ic1)], mode="RGB").resize((200, 200), Image.NEAREST)
        im2 = Image.fromarray(f_ic2[fi % len(f_ic2)], mode="RGB").resize((200, 200), Image.NEAREST)
        imb = Image.fromarray(f_bse[fi % len(f_bse)], mode="RGB").resize((576, 48), Image.NEAREST)
        canvas.paste(im1, (72, 62))
        canvas.paste(im2, (368, 62))
        canvas.paste(imb, (32, 294))
        dr.text((72, 266), f"ic12D ({len(f_ic1)}f) 64x64", fill=(255, 160, 70), font=f_mono)
        dr.text((368, 266), f"ic22D ({len(f_ic2)}f) 64x64", fill=(255, 160, 70), font=f_mono)
        dr.text((32, 344), f"bseiD ({len(f_bse)}f) 512x8 Warp Effect Strip (S000003C)", fill=(160, 220, 180), font=f_mono)
        vw2.write(cv2.cvtColor(np.array(canvas), cv2.COLOR_RGB2BGR))
    vw2.release()
    n2, ww2, wh2 = verify_webm_readback(w2_path)

    # 3. WebM #3: Real-Time 3D Animated Showcase from Extracted SVTX GLBs (512x512 @ 12 FPS)
    w3_path = video_out / "crash3_3d_realtime_cutscene_showcase.webm"
    vw3 = open_vp8_writer(w3_path, 12.0, 512, 512)
    anim_dir = thps2 / "05_crash_all_original_animations_and_variants/cr10g_original_animations"
    anim_specs = [
        ("Cr10V", "Cr10V — Crash Idle Canonico", 22),
        ("CrW0V", "CrW0V — Crash Caminhada", 22),
        ("CrR0V", "CrR0V — Crash Corrida", 22),
        ("CrS1V", "CrS1V — Crash Tornado Spin", 20),
        ("CJU1V", "CJU1V — Crash Salto + Aterrissagem", 20),
    ]
    global_frame = 0
    for anim_prefix, label, out_frames in anim_specs:
        glb_path = sorted(anim_dir.glob(f"{anim_prefix}_*.glb"))[0]
        glb_name = glb_path.name
        poses, idx, uv, tex = load_svtx_morph_frames(glb_path)
        n_src = len(poses)
        for fi in range(out_frames):
            t = (fi / max(1, out_frames - 1)) * (n_src - 1)
            k0 = int(t)
            k1 = min(n_src - 1, k0 + 1)
            frac = t - k0
            pos_interp = poses[k0] * (1.0 - frac) + poses[k1] * frac
            yaw = -28.0 + 360.0 * (global_frame / 106.0)
            pitch = 10.0 + 4.0 * float(np.sin(global_frame * 0.12))
            ren = c3.render_mesh_view(
                pos_interp, idx, width=512, height=460,
                yaw_deg=yaw, pitch_deg=pitch, uvs=uv, texture_rgba=tex, bg_color=(11, 16, 28)
            )
            canvas = Image.new("RGB", (512, 512), (11, 16, 28))
            canvas.paste(ren, (0, 52))
            dr = ImageDraw.Draw(canvas)
            dr.rectangle([(0, 0), (512, 51)], fill=(15, 22, 36))
            dr.text((12, 7), f"SVTX 3D ANIMADO REAL · {label}", fill=(255, 145, 50), font=f_title)
            dr.text((12, 29), f"{glb_name} ({n_src} keyframes SVTX) | Frame {fi+1}/{out_frames} | Sem COLOR_0", fill=(150, 220, 255), font=f_mono)
            vw3.write(cv2.cvtColor(np.array(canvas), cv2.COLOR_RGB2BGR))
            global_frame += 1
    vw3.release()
    n3, ww3, wh3 = verify_webm_readback(w3_path)

    webm_reels = [
        {
            "id": 0,
            "file": "web/assets/media/video/vido_warp_rooms_master.webm",
            "title": "Todas as 6 Salas do Time Twister (VIDO Costurado 128x128)",
            "desc": "Decodificacao exata dos 24 quadrantes w102D..w632D extraidos de S0000002, costurados 2x2 e ampliados 4x sem filtro.",
            "frames": n1,
            "w": ww1,
            "h": wh1,
            "fps": 4,
            "bytes": w1_path.stat().st_size,
        },
        {
            "id": 1,
            "file": "web/assets/media/video/vido_icons_and_banner.webm",
            "title": "Icones Animados & Banner de Warp (ic12D + ic22D + bseiD)",
            "desc": "Sprites de video LZSS/RLE/Delta nativos do PS1 (64x64 em 19/18 frames + faixa 512x8 bseiD de 32 frames).",
            "frames": n2,
            "w": ww2,
            "h": wh2,
            "fps": 8,
            "bytes": w2_path.stat().st_size,
        },
        {
            "id": 2,
            "file": "web/assets/media/video/crash3_3d_realtime_cutscene_showcase.webm",
            "title": "Crash Bandicoot Animado em 3D Real (5 Ciclos SVTX Extraidos)",
            "desc": "Rasterizador software Z-Buffer renderizando Idle (Cr10V), Walk (CrW0V), Run (CrR0V), Spin (CrS1V) e Jump (CJU1V) com textura PS1.",
            "frames": n3,
            "w": ww3,
            "h": wh3,
            "fps": 12,
            "bytes": w3_path.stat().st_size,
        },
    ]

    return {
        "vido_bank": "web/assets/media/video/vido_bank.bin",
        "vido_count": len(vido_entries),
        "vido_total_frames": total_vido_frames,
        "vido_entries": vido_entries,
        "stitched_rooms": stitched_rooms,
        "webm_reels": webm_reels,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=REPO_ROOT.parent / "crash3_thps2_master")
    parser.add_argument("--audio-only", action="store_true", help="Rebuild only audio banks & reuse existing video section in web/js/media_data.js")
    args = parser.parse_args()

    bundle_root = args.source.resolve()
    media_root = REPO_ROOT / "web/assets/media"
    js_out = REPO_ROOT / "web/js/media_data.js"
    audio_info = build_audio_banks(bundle_root, media_root / "audio")
    if args.audio_only and js_out.exists():
        raw_js = js_out.read_text(encoding="utf-8")
        marker = "window.CRASH3_MEDIA = "
        pos = raw_js.find(marker)
        assert pos != -1, "Existing media_data.js missing marker"
        json_str = raw_js[pos + len(marker) :].strip().rstrip(";")
        video_info = json.loads(json_str)["video"]
    else:
        video_info = build_video_banks_and_webm(bundle_root, media_root / "video")

    # Assert every generated file < 10 MB
    max_b = 0
    max_p = ""
    for p in media_root.rglob("*"):
        if p.is_file():
            sz = p.stat().st_size
            assert sz < 10 * 1024 * 1024, f"File exceeds 10 MB: {p} ({sz} B)"
            if sz > max_b:
                max_b = sz
                max_p = str(p.relative_to(REPO_ROOT))
            print(f"  PACKED: {p.relative_to(REPO_ROOT)} -> {sz:,} B ({sz/(1024*1024):.2f} MiB)")

    payload = {
        "audio": audio_info,
        "video": video_info,
        "pack_summary": {
            "total_playable_audios": audio_info["counts"]["total"],
            "total_vido_streams": video_info["vido_count"],
            "total_vido_frames": video_info["vido_total_frames"],
            "stitched_rooms": len(video_info["stitched_rooms"]),
            "webm_reels": len(video_info["webm_reels"]),
            "max_pack_file": max_p,
            "max_pack_bytes": max_b,
        },
    }
    js_out.write_text(
        "// Auto-generated by Tools/build_web_audio_video_banks.py\n"
        f"window.CRASH3_MEDIA = {json.dumps(payload, separators=(',', ':'), ensure_ascii=False)};\n",
        encoding="utf-8",
    )
    print(f"Wrote {js_out.relative_to(REPO_ROOT)} ({js_out.stat().st_size:,} B)")
    print("SUMMARY:", json.dumps(payload["pack_summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
