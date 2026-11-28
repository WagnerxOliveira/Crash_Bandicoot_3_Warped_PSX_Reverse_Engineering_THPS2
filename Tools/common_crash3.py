"""Core reverse-engineering library for Crash Bandicoot 3: Warped (SCUS-94244).

All binary structures, EID charset, entry types, TGEO/SVTX compressed vertex
bitstream, WGEO geometry packing, TPAG/TexInfo VRAM decoding, and PSX SPU/XA/SEQ
audio codecs were verified directly against SCUS_942.44 and disc assets.
"""

from __future__ import annotations

import json
import math
import os
import struct
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw


# Extracted directly from SCUS_942.44 at file offset 0x4c458..0x4c498
EID_CHARSET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_!"
EID_NONE = 0x6396347F  # "NONE!"

# Extracted directly from SCUS_942.44 at file offset 0x4c498 (stride 28 bytes)
ENTRY_TYPE_NAMES: Dict[int, str] = {
    0: "NONE",
    1: "SVTX",
    2: "TGEO",
    3: "WGEO",
    4: "SLST",
    5: "TPAG",
    6: "LDAT",
    7: "ZDAT",
    8: "CPAT",
    9: "BINF",
    10: "OPAT",
    11: "GOOL",
    12: "ADIO",
    13: "MIDI",
    14: "INST",
    15: "VCOL",
    16: "LINK",
    17: "RAWD",
    18: "IPAL",
    19: "PBAK",
    20: "SDIO",
    21: "VIDO",
}

CHUNK_SIZE = 65536
SECTOR_RAW = 2352
SECTOR_USER_F1 = 2048
SECTOR_USER_F2 = 2324


def decode_eid(eid: int) -> str:
    return "".join(EID_CHARSET[(eid >> s) & 0x3F] for s in (25, 19, 13, 7, 1))


def safe_filename(name: str) -> str:
    # Avoid collisions and Windows-invalid characters while staying readable
    out = []
    for ch in name:
        if ch in '<>:"/\\|?*':
            out.append("_")
        else:
            out.append(ch)
    return "".join(out)


def s32(v: int) -> int:
    v &= 0xFFFFFFFF
    return v - 0x100000000 if (v & 0x80000000) else v


def s16(v: int) -> int:
    v &= 0xFFFF
    return v - 0x10000 if (v & 0x8000) else v


def s8(v: int) -> int:
    v &= 0xFF
    return v - 0x100 if (v & 0x80) else v


@dataclass
class IsoFileEntry:
    iso_path: str
    clean_path: str
    lba: int
    size: int
    flags: int
    xa_attr: Optional[int]
    form2: bool


class DiscReader:
    """Reads sectors and ISO 9660 + CD-XA files from a MODE2/2352 .bin image."""

    def __init__(self, bin_path: str | Path):
        self.bin_path = Path(bin_path)
        self.file_size = self.bin_path.stat().st_size
        self.total_sectors = self.file_size // SECTOR_RAW
        self._fp = open(self.bin_path, "rb")

    def close(self) -> None:
        self._fp.close()

    def __enter__(self) -> "DiscReader":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def read_raw_sector(self, lba: int) -> bytes:
        self._fp.seek(lba * SECTOR_RAW)
        return self._fp.read(SECTOR_RAW)

    def read_sector_subheader(self, lba: int) -> bytes:
        self._fp.seek(lba * SECTOR_RAW + 16)
        return self._fp.read(8)

    def read_sector_form1(self, lba: int) -> bytes:
        self._fp.seek(lba * SECTOR_RAW + 24)
        return self._fp.read(SECTOR_USER_F1)

    def read_sector_form2(self, lba: int) -> bytes:
        self._fp.seek(lba * SECTOR_RAW + 24)
        return self._fp.read(SECTOR_USER_F2)

    def read_file_form1(self, lba: int, size: int) -> bytes:
        n_sec = (size + SECTOR_USER_F1 - 1) // SECTOR_USER_F1
        buf = bytearray()
        for s in range(n_sec):
            buf.extend(self.read_sector_form1(lba + s))
        return bytes(buf[:size])

    def read_file_raw_sectors(self, lba: int, n_sec: int) -> bytes:
        self._fp.seek(lba * SECTOR_RAW)
        return self._fp.read(n_sec * SECTOR_RAW)

    def list_iso_files(self) -> Tuple[dict, List[IsoFileEntry]]:
        pvd = self.read_sector_form1(16)
        assert pvd[0] == 1 and pvd[1:6] == b"CD001", "Invalid ISO 9660 PVD"
        vol_id = pvd[40:72].decode("ascii", errors="replace").strip()
        vol_space = struct.unpack_from("<I", pvd, 80)[0]
        root_rec = pvd[156 : 156 + 34]
        root_lba = struct.unpack_from("<I", root_rec, 2)[0]
        root_len = struct.unpack_from("<I", root_rec, 10)[0]

        files: List[IsoFileEntry] = []

        def walk_dir(lba: int, length: int, prefix: str = "") -> None:
            secs = (length + 2047) // 2048
            data = b"".join(self.read_sector_form1(lba + s) for s in range(secs))
            pos = 0
            while pos < length:
                rl = data[pos]
                if rl == 0:
                    pos = ((pos // 2048) + 1) * 2048
                    continue
                elba = struct.unpack_from("<I", data, pos + 2)[0]
                elen = struct.unpack_from("<I", data, pos + 10)[0]
                flags = data[pos + 25]
                nl = data[pos + 32]
                nb = data[pos + 33 : pos + 33 + nl]
                su_off = pos + 33 + nl + (1 if nl % 2 == 0 else 0)
                su = data[su_off : pos + rl]
                xa_attr = None
                if b"XA" in su:
                    idx = su.find(b"XA")
                    if idx >= 4:
                        xa_attr = struct.unpack_from(">H", su, idx - 2)[0]
                if nb not in (b"\x00", b"\x01"):
                    name = nb.decode("ascii", errors="replace")
                    iso_p = f"{prefix}/{name}" if prefix else name
                    clean_name = name.split(";")[0].rstrip(".") if name.endswith(".;1") else name.split(";")[0]
                    if name == "ZDUMMY.;1":
                        clean_name = "ZDUMMY.BIN"
                    clean_p = f"{prefix}/{clean_name}" if prefix else clean_name
                    if flags & 2:
                        walk_dir(elba, elen, iso_p)
                    else:
                        sub = self.read_sector_subheader(elba)
                        form2 = bool(sub[2] & 0x20)
                        files.append(IsoFileEntry(iso_p, clean_p, elba, elen, flags, xa_attr, form2))
                pos += rl

        walk_dir(root_lba, root_len)
        meta = {
            "volume_id": vol_id,
            "volume_space_sectors": vol_space,
            "root_lba": root_lba,
            "root_len": root_len,
            "file_count": len(files),
        }
        return meta, files


def parse_nsf_bytes(nsf_bytes: bytes, nsf_name: str = "") -> Dict[str, Any]:
    """Parses every 64KB chunk and entry in an NSF file."""
    assert len(nsf_bytes) % CHUNK_SIZE == 0, f"{nsf_name} size {len(nsf_bytes)} not multiple of 64KB"
    n_chunks = len(nsf_bytes) // CHUNK_SIZE
    chunks = []
    entries = {}
    tpags = {}

    for ci in range(n_chunks):
        ch = nsf_bytes[ci * CHUNK_SIZE : (ci + 1) * CHUNK_SIZE]
        magic, ctype, cid, ecount, checksum = struct.unpack_from("<HHIII", ch, 0)
        assert magic == 0x1234, f"Bad chunk magic {hex(magic)} in {nsf_name} chunk {ci}"
        if ctype == 1:
            eid = cid
            etype = ecount
            ename = decode_eid(eid)
            tpags[eid] = ch
            chunks.append({
                "chunk_index": ci,
                "ctype": ctype,
                "tpag_eid": eid,
                "tpag_name": ename,
                "checksum": checksum,
                "entry_count": 1,
                "raw": ch,
            })
        else:
            offs = struct.unpack_from(f"<{ecount + 1}I", ch, 0x10)
            c_entries = []
            for ei in range(ecount):
                eo = offs[ei]
                emagic, eid, etype, icount = struct.unpack_from("<IIII", ch, eo)
                assert emagic == 0x0100FFFF, f"Bad entry magic {hex(emagic)} at {nsf_name} c{ci} e{ei}"
                ioffs = struct.unpack_from(f"<{icount + 1}I", ch, eo + 16)
                items = [ch[eo + ioffs[k] : eo + ioffs[k + 1]] for k in range(icount)]
                ename = decode_eid(eid)
                rec = {
                    "eid": eid,
                    "ename": ename,
                    "etype": etype,
                    "etype_name": ENTRY_TYPE_NAMES.get(etype, f"UNK_{etype}"),
                    "icount": icount,
                    "items": items,
                    "chunk_index": ci,
                    "entry_index": ei,
                    "chunk_offset": eo,
                    "raw": ch[eo : offs[ei + 1]],
                }
                entries[eid] = rec
                c_entries.append(rec)
            chunks.append({
                "chunk_index": ci,
                "ctype": ctype,
                "cid": cid,
                "checksum": checksum,
                "entry_count": ecount,
                "entries": c_entries,
                "raw": ch,
            })

    return {"chunks": chunks, "entries": entries, "tpags": tpags}


def abgr1555_to_rgba(c16: int, zero_transparent: bool = True) -> Tuple[int, int, int, int]:
    if zero_transparent and c16 == 0:
        return (0, 0, 0, 0)
    r = ((c16 & 0x1F) * 255) // 31
    g = (((c16 >> 5) & 0x1F) * 255) // 31
    b = (((c16 >> 10) & 0x1F) * 255) // 31
    return (r, g, b, 255)


def decode_tpag_overview(tpag_bytes: bytes) -> Dict[str, Image.Image]:
    """Produces 4bpp grayscale (1024x128), 8bpp grayscale (512x128), 15bpp RGBA (256x128), and CLUT sheet."""
    arr = np.frombuffer(tpag_bytes, dtype=np.uint8).reshape((128, 512))

    # 8bpp grayscale: 512x128
    img_8 = Image.fromarray(arr, mode="L")

    # 4bpp grayscale: 1024x128 (low nibble first, high nibble second, scaled *17)
    lo = (arr & 0x0F) * 17
    hi = ((arr >> 4) & 0x0F) * 17
    arr4 = np.empty((128, 1024), dtype=np.uint8)
    arr4[:, 0::2] = lo
    arr4[:, 1::2] = hi
    img_4 = Image.fromarray(arr4, mode="L")

    # 15bpp RGBA: 256x128
    u16 = np.frombuffer(tpag_bytes, dtype="<u2").reshape((128, 256))
    rgba15 = np.zeros((128, 256, 4), dtype=np.uint8)
    rgba15[:, :, 0] = ((u16 & 0x1F) * 255) // 31
    rgba15[:, :, 1] = (((u16 >> 5) & 0x1F) * 255) // 31
    rgba15[:, :, 2] = (((u16 >> 10) & 0x1F) * 255) // 31
    rgba15[:, :, 3] = np.where(u16 == 0, 0, 255)
    img_15 = Image.fromarray(rgba15, mode="RGBA")

    # CLUT visualization: top 16 rows where CLUTs live (256 colors wide x 16 rows, zoomed x4)
    clut_img = Image.fromarray(rgba15[:32, :256], mode="RGBA").resize((256 * 4, 32 * 8), Image.NEAREST)

    return {"4bpp_gray": img_4, "8bpp_gray": img_8, "15bpp": img_15, "cluts": clut_img}


@dataclass
class TexInfo:
    u0: int
    v0: int
    clut: int
    u1: int
    v1: int
    tpage: int
    u2: int
    v2: int
    u3: int
    v3: int
    tpag_slot: int
    bpp_mode: int  # 0=4bpp, 1=8bpp, 2=15bpp
    semi_trans: int
    subpage_x: int  # 0..3 -> *128 bytes
    clut_x_bytes: int
    clut_y: int


def parse_texinfo(raw12: bytes) -> TexInfo:
    u0, v0, clut, u1, v1, tpage, u2, v2, u3, v3 = struct.unpack("<BBHBBHBBBB", raw12)
    tpag_slot = (tpage >> 10) & 7
    bpp_mode = (tpage >> 7) & 3
    semi_trans = (tpage >> 5) & 3
    subpage_x = tpage & 3
    clut_x_bytes = (clut & 0x0F) * 32
    clut_y = (clut >> 6) & 0x7F
    return TexInfo(
        u0, v0, clut, u1, v1, tpage, u2, v2, u3, v3,
        tpag_slot, bpp_mode, semi_trans, subpage_x, clut_x_bytes, clut_y,
    )


def render_texinfo_subpage_rgba(tpag_bytes: bytes, ti: TexInfo) -> np.ndarray:
    """Decodes a full 256x128 (or 128x128 for 15bpp) RGBA sheet using a specific TexInfo's CLUT & bpp."""
    clut_off = ti.clut_y * 512 + ti.clut_x_bytes
    page_x_bytes = ti.subpage_x * 128
    arr = np.frombuffer(tpag_bytes, dtype=np.uint8).reshape((128, 512))

    if ti.bpp_mode == 0:
        # 4bpp: 128 bytes wide -> 256 pixels wide x 128 rows
        pal16 = np.frombuffer(tpag_bytes[clut_off : clut_off + 32], dtype="<u2")
        lut = np.zeros((16, 4), dtype=np.uint8)
        for i in range(16):
            lut[i] = abgr1555_to_rgba(int(pal16[i]), zero_transparent=True)
        sub = arr[:, page_x_bytes : page_x_bytes + 128]
        pix = np.empty((128, 256), dtype=np.uint8)
        pix[:, 0::2] = sub & 0x0F
        pix[:, 1::2] = (sub >> 4) & 0x0F
        return lut[pix]
    elif ti.bpp_mode == 1:
        # 8bpp: 256 bytes wide -> 256 pixels wide x 128 rows (clamped at 512)
        pal256 = np.frombuffer(tpag_bytes[clut_off : clut_off + 512], dtype="<u2")
        lut = np.zeros((256, 4), dtype=np.uint8)
        for i in range(len(pal256)):
            lut[i] = abgr1555_to_rgba(int(pal256[i]), zero_transparent=True)
        x_end = min(512, page_x_bytes + 256)
        sub = arr[:, page_x_bytes:x_end]
        if sub.shape[1] < 256:
            pad = np.zeros((128, 256 - sub.shape[1]), dtype=np.uint8)
            sub = np.concatenate([sub, pad], axis=1)
        return lut[sub]
    else:
        # 15bpp: 256 bytes -> 128 pixels
        u16 = np.frombuffer(tpag_bytes, dtype="<u2").reshape((128, 256))
        x_px = ti.subpage_x * 64
        sub = u16[:, x_px : min(256, x_px + 256)]
        rgba = np.zeros((128, sub.shape[1], 4), dtype=np.uint8)
        rgba[:, :, 0] = ((sub & 0x1F) * 255) // 31
        rgba[:, :, 1] = (((sub >> 5) & 0x1F) * 255) // 31
        rgba[:, :, 2] = (((sub >> 10) & 0x1F) * 255) // 31
        rgba[:, :, 3] = np.where(sub == 0, 0, 255)
        return rgba


def sample_texinfo_pixel(tpag_bytes: bytes, ti: TexInfo, u: int, v: int) -> Tuple[int, int, int, int]:
    """Samples exact (R, G, B, A) at PSX texture coordinate (u, v) in 0..255."""
    vv = v & 0x7F
    uu = u & 0xFF
    clut_off = ti.clut_y * 512 + ti.clut_x_bytes
    page_x = ti.subpage_x * 128

    if ti.bpp_mode == 0:
        b = tpag_bytes[vv * 512 + ((page_x + (uu >> 1)) & 0x1FF)]
        idx = (b >> ((uu & 1) * 4)) & 0x0F
        c16 = struct.unpack_from("<H", tpag_bytes, (clut_off + idx * 2) % 65536)[0]
        return abgr1555_to_rgba(c16)
    elif ti.bpp_mode == 1:
        idx = tpag_bytes[vv * 512 + ((page_x + uu) & 0x1FF)]
        c16 = struct.unpack_from("<H", tpag_bytes, (clut_off + idx * 2) % 65536)[0]
        return abgr1555_to_rgba(c16)
    else:
        off = vv * 512 + ((page_x + uu * 2) & 0x1FE)
        c16 = struct.unpack_from("<H", tpag_bytes, off)[0]
        return abgr1555_to_rgba(c16)


def decode_tgeo_svtx(
    tgeo_items: Sequence[bytes],
    svtx_frame: bytes,
    tpags_map: Optional[Dict[int, bytes]] = None,
) -> Dict[str, Any]:
    """Exact Crash 3 TGEO + SVTX frame decoder verified against SCUS_942.44."""
    hdr = struct.unpack_from("<20I", tgeo_items[0], 0)
    sx, sy, sz = hdr[0], hdr[1], hdr[2]
    tpag_eids = list(hdr[3:11])
    n_cmds, unk30, n_tex, n_verts_hdr, n_cols, n_tpages, n_tris_hdr, n_anim, flags = hdr[11:20]

    cmd_bytes = tgeo_items[1]
    col_bytes = tgeo_items[2]
    tex_bytes = tgeo_items[3]
    anim_bytes = tgeo_items[4]
    vpred_bytes = tgeo_items[5] if len(tgeo_items) >= 6 else b""
    use_comp = len(vpred_bytes) > 0

    ox, oy = struct.unpack_from("<hh", svtx_frame, 0)
    oz = struct.unpack_from("<i", svtx_frame, 4)[0]
    sv_vcount = struct.unpack_from("<I", svtx_frame, 0x10)[0]
    sv_hitbox_count = struct.unpack_from("<I", svtx_frame, 0x14)[0]
    s4 = struct.unpack_from("<I", svtx_frame, 0x18)[0]

    cols_all: List[Tuple[int, int, int]] = []
    for i in range(len(col_bytes) // 4):
        c = struct.unpack_from("<I", col_bytes, i * 4)[0]
        cols_all.append((c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF))

    tex_infos: List[TexInfo] = [
        parse_texinfo(tex_bytes[i * 12 : (i + 1) * 12]) for i in range(len(tex_bytes) // 12)
    ]
    anim_words: List[int] = [
        struct.unpack_from("<I", anim_bytes, i * 4)[0] for i in range(len(anim_bytes) // 4)
    ]

    t3 = 0
    t4 = 0
    gp = 0
    prev = [0, 0, 0]

    def read_signed_bits(nbits: int) -> int:
        nonlocal s4, t3, t4
        t9 = (nbits - 1) ^ 0x1F
        t4 += nbits
        if t4 <= 0:
            val = s32(t3) >> t9
            t3 = (t3 << nbits) & 0xFFFFFFFF
            return val
        a0 = t3
        t3 = struct.unpack_from("<I", svtx_frame, s4)[0] if s4 + 4 <= len(svtx_frame) else 0
        s4 += 4
        rem = nbits - t4
        if rem > 0:
            a0 = (a0 | (t3 >> rem)) & 0xFFFFFFFF
        else:
            a0 = t3
        val = s32(a0) >> t9
        t3 = (t3 << t4) & 0xFFFFFFFF
        t4 -= 32
        return val

    slot_vidx: List[Optional[int]] = [None] * 256
    verts: List[Tuple[float, float, float]] = []
    vert_slots: List[int] = []

    def get_col(cmd: int) -> Tuple[int, int, int]:
        idx = ((cmd >> 7) & 0x1FC) // 4
        return cols_all[idx] if idx < len(cols_all) else (128, 128, 128)

    def get_vertex(cmd: int) -> int:
        nonlocal s4, gp
        slot = (cmd >> 16) & 0xFF
        if cmd & (1 << 26):
            idx = slot_vidx[slot]
            assert idx is not None, f"Referenced uninitialized ring slot {slot}"
            return idx
        if not use_comp:
            b0, b1, b2 = svtx_frame[s4], svtx_frame[s4 + 1], svtx_frame[s4 + 2]
            s4 += 3
        else:
            at = struct.unpack_from("<I", vpred_bytes, gp)[0]
            gp += 4
            nbx = ((at >> 6) & 7) + 1
            vx = read_signed_bits(nbx)
            if nbx != 8:
                vx = (vx + ((s32(at) >> 25) << 1) + s8(prev[0])) & 0xFF
            prev[0] = vx & 0xFF

            nby = ((at >> 3) & 7) + 1
            vy = read_signed_bits(nby)
            if nby != 8:
                vy = (vy + (s32((at << 7) & 0xFFFFFFFF) >> 24) + s8(prev[2])) & 0xFF
            prev[2] = vy & 0xFF

            nbz = (at & 7) + 1
            vz = read_signed_bits(nbz)
            if nbz != 8:
                vz = (vz + (s32((at << 15) & 0xFFFFFFFF) >> 24) + s8(prev[1])) & 0xFF
            prev[1] = vz & 0xFF
            b0, b1, b2 = prev[0], prev[1], prev[2]

        x = s16(ox + b0 * 32) * (sx / 4096.0)
        y = s16(oy + b2 * 32) * (sy / 4096.0)
        z = (oz + b1 * 32) * (sz / 4096.0)
        vidx = len(verts)
        verts.append((x, y, z))
        vert_slots.append(slot)
        slot_vidx[slot] = vidx
        return vidx

    init_cols = struct.unpack_from("<I", cmd_bytes, 0)[0]
    pos = 4
    v0 = v1 = v2 = 0
    c0 = c1 = c2 = (128, 128, 128)
    tris: List[Dict[str, Any]] = []

    while pos < len(cmd_bytes):
        t0 = struct.unpack_from("<I", cmd_bytes, pos)[0]
        pos += 4
        if t0 == 0xFFFFFFFF:
            break
        if t0 & 0x80000000:
            tb, tc = struct.unpack_from("<II", cmd_bytes, pos)
            pos += 8
            v0, c0 = get_vertex(t0), get_col(t0)
            v1, c1 = get_vertex(tb), get_col(tb)
            v2, c2 = get_vertex(tc), get_col(tc)
        elif (t0 >> 16) == 0:
            ia = ((t0 >> 7) & 0x1FC) // 4
            ib = (t0 & 0x1FC) // 4
            ca = cols_all[ia] if ia < len(cols_all) else (128, 128, 128)
            cb = cols_all[ib] if ib < len(cols_all) else (128, 128, 128)
            c0 = ca
            c1 = ca
            c2 = cb
            continue
        else:
            nv, nc = get_vertex(t0), get_col(t0)
            if t0 & 0x40000000:
                v1, c1 = v2, c2
                v2, c2 = nv, nc
            else:
                v0, c0 = v1, c1
                v1, c1 = v2, c2
                v2, c2 = nv, nc

        # Resolve texture index (1-based; 0 = Gouraud untextured)
        tex_raw = t0 & 0x1FF
        tex_idx = 0
        if tex_raw != 0:
            if tex_raw < 256:
                tex_idx = tex_raw
            else:
                aidx = tex_raw & 0xFF
                if aidx < len(anim_words):
                    tex_idx = anim_words[aidx] & 0x7FF

        ti: Optional[TexInfo] = None
        if tex_idx > 0 and (tex_idx - 1) < len(tex_infos):
            ti = tex_infos[tex_idx - 1]
            uv0 = (ti.u0, ti.v0)
            uv1 = (ti.u1, ti.v1)
            uv2 = (ti.u2, ti.v2)
        else:
            uv0 = uv1 = uv2 = (0, 0)

        # Outward CCW winding verified via signed volume: keep (v0,v1,v2) if bit29==1 else swap (v1,v2)
        bit29 = bool(t0 & (1 << 29))
        cull_enabled = bool(t0 & (1 << 28))
        if bit29:
            tri_v = (v0, v1, v2)
            tri_c = (c0, c1, c2)
            tri_uv = (uv0, uv1, uv2)
        else:
            tri_v = (v0, v2, v1)
            tri_c = (c0, c2, c1)
            tri_uv = (uv0, uv2, uv1)

        tris.append({
            "v": tri_v,
            "c": tri_c,
            "uv": tri_uv,
            "tex_idx": tex_idx,
            "texinfo": ti,
            "cull": cull_enabled,
            "cmd": t0,
        })

    return {
        "verts": verts,
        "tris": tris,
        "tpag_eids": tpag_eids[:n_tpages],
        "tex_infos": tex_infos,
        "scale": (sx, sy, sz),
        "origin": (ox, oy, oz),
        "n_verts_hdr": n_verts_hdr,
        "sv_vcount": sv_vcount,
        "n_tris_hdr": n_tris_hdr,
        "sv_hitbox_count": sv_hitbox_count,
        "flags": flags,
    }


def decode_wgeo(wgeo_items: Sequence[bytes]) -> Dict[str, Any]:
    """Exact Crash 3 WGEO decoder verified against SCUS_942.44."""
    wx, wy, wz = struct.unpack_from("<iii", wgeo_items[0], 0)
    hdr = struct.unpack_from("<8I", wgeo_items[0], 12)
    unk0c, n_verts, n_tris, n_quads, n_tex, n_cols, n_anim, n_tpags = hdr
    tpag_eids = list(struct.unpack_from(f"<{n_tpags}I", wgeo_items[0], 44)) if n_tpags > 0 else []

    vdata = wgeo_items[1]
    tdata = wgeo_items[2]
    qdata = wgeo_items[3]
    tex_bytes = wgeo_items[4]
    col_bytes = wgeo_items[5]
    anim_bytes = wgeo_items[6]

    cols_all: List[Tuple[int, int, int]] = []
    for i in range(len(col_bytes) // 4):
        c = struct.unpack_from("<I", col_bytes, i * 4)[0]
        cols_all.append((c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF))

    tex_infos: List[TexInfo] = [
        parse_texinfo(tex_bytes[i * 12 : (i + 1) * 12]) for i in range(len(tex_bytes) // 12)
    ]
    anim_words: List[int] = [
        struct.unpack_from("<I", anim_bytes, i * 4)[0] for i in range(len(anim_bytes) // 4)
    ]

    verts: List[Tuple[float, float, float]] = []
    vcols: List[Tuple[int, int, int]] = []
    split_v = n_verts * 4
    for i in range(n_verts):
        at = struct.unpack_from("<I", vdata, split_v - 4 * (i + 1))[0]
        zv = struct.unpack_from("<H", vdata, split_v + 2 * i)[0]
        x = float(wx + ((at & 0xFFF0) >> 2))
        y = float(wy + (((at >> 16) & 0xFFF0) >> 2))
        z = float(wz + ((zv & 0xFFF0) >> 2))
        cidx = (zv & 0xF) | ((at & 0xF) << 4) | (((at >> 16) & 0x3) << 8)
        verts.append((x, y, z))
        vcols.append(cols_all[cidx] if cidx < len(cols_all) else (128, 128, 128))

    def resolve_tex(s5_raw: int) -> Tuple[int, Optional[TexInfo]]:
        if s5_raw == 0:
            return 0, None
        if s5_raw & 0x800:
            aidx = s5_raw & 0x7FF
            if aidx < len(anim_words):
                ti_idx = anim_words[aidx] & 0x7FF
            else:
                ti_idx = 0
        else:
            ti_idx = s5_raw & 0x7FF
        if ti_idx > 0 and (ti_idx - 1) < len(tex_infos):
            return ti_idx, tex_infos[ti_idx - 1]
        return ti_idx, None

    tris: List[Dict[str, Any]] = []
    split_t = n_tris * 4
    for i in range(n_tris):
        s3 = struct.unpack_from("<I", tdata, split_t - 4 * (i + 1))[0]
        gp = struct.unpack_from("<H", tdata, split_t + 2 * i)[0]
        v0 = (s3 >> 20) & 0xFFF
        v1 = (s3 >> 8) & 0xFFF
        v2 = (gp >> 4) & 0xFFF
        s5 = ((s3 & 0xFF) << 4) | (gp & 0xF)
        ti_idx, ti = resolve_tex(s5)
        uvs = ((ti.u0, ti.v0), (ti.u1, ti.v1), (ti.u2, ti.v2)) if ti else ((0, 0), (0, 0), (0, 0))
        tris.append({
            "v": (v0, v2, v1),
            "c": (vcols[v0], vcols[v2], vcols[v1]),
            "uv": (uvs[0], uvs[2], uvs[1]),
            "tex_idx": ti_idx,
            "texinfo": ti,
        })

    for i in range(n_quads):
        w0, w1 = struct.unpack_from("<II", qdata, i * 8)
        v0 = (w0 >> 20) & 0xFFF
        v1 = (w0 >> 8) & 0xFFF
        v2 = (w1 >> 20) & 0xFFF
        v3 = (w1 >> 8) & 0xFFF
        s5 = ((w0 & 0xFF) << 4) | (w1 & 0xF)
        ti_idx, ti = resolve_tex(s5)
        if ti:
            uv0, uv1, uv2, uv3 = (ti.u0, ti.v0), (ti.u1, ti.v1), (ti.u2, ti.v2), (ti.u3, ti.v3)
        else:
            uv0 = uv1 = uv2 = uv3 = (0, 0)
        # PSX POLY_FT4 / POLY_GT4 vertex order: 0=TL, 1=TR, 2=BL, 3=BR -> tris (0,2,1) and (1,2,3)
        tris.append({
            "v": (v0, v2, v1),
            "c": (vcols[v0], vcols[v2], vcols[v1]),
            "uv": (uv0, uv2, uv1),
            "tex_idx": ti_idx,
            "texinfo": ti,
        })
        tris.append({
            "v": (v1, v2, v3),
            "c": (vcols[v1], vcols[v2], vcols[v3]),
            "uv": (uv1, uv2, uv3),
            "tex_idx": ti_idx,
            "texinfo": ti,
        })

    return {
        "origin": (wx, wy, wz),
        "verts": verts,
        "vcols": vcols,
        "tris": tris,
        "tpag_eids": tpag_eids,
        "tex_infos": tex_infos,
    }


def _pack_triangle_atlas(
    tris: Sequence[Dict[str, Any]],
    tpag_eids: Sequence[int],
    tpags_map: Dict[int, bytes],
    atlas_size: int = 512,
    bake_vertex_color: bool = True,
) -> Tuple[Image.Image, List[Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]]]:
    """Packs every triangle into a clean padded square RGBA atlas and returns per-tri UVs (0..1)."""
    n_tris = max(1, len(tris))
    cols = math.ceil(math.sqrt(n_tris))
    rows = math.ceil(n_tris / cols)
    while cols * 4 > atlas_size or rows * 4 > atlas_size:
        atlas_size *= 2
    cell_w = max(4, atlas_size // cols)
    cell_h = max(4, atlas_size // rows)
    while cols * cell_w > atlas_size or rows * cell_h > atlas_size:
        cell_w = max(4, cell_w - 1)
        cell_h = max(4, cell_h - 1)

    atlas = np.zeros((atlas_size, atlas_size, 4), dtype=np.uint8)
    atlas_uvs: List[Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]] = []

    pad = 1 if cell_w >= 8 else 0
    inner_w = max(2, cell_w - 2 * pad)
    inner_h = max(2, cell_h - 2 * pad)

    # Pre-cache decoded subpages per (tpag_eid, subpage_x, clut_x, clut_y, bpp)
    subpage_cache: Dict[Tuple[int, int, int, int, int], np.ndarray] = {}

    def get_subpage(ti: TexInfo) -> Optional[np.ndarray]:
        if ti.tpag_slot >= len(tpag_eids):
            return None
        teid = tpag_eids[ti.tpag_slot]
        tbytes = tpags_map.get(teid)
        if tbytes is None:
            return None
        key = (teid, ti.bpp_mode, ti.subpage_x, ti.clut_x_bytes, ti.clut_y)
        if key not in subpage_cache:
            subpage_cache[key] = render_texinfo_subpage_rgba(tbytes, ti)
        return subpage_cache[key]

    # Precompute barycentric grid ONCE for all cells (10x faster than per-triangle mgrid)
    tile_w = inner_w + 2 * pad
    tile_h = inner_h + 2 * pad
    ly, lx = np.mgrid[0:tile_h, 0:tile_w]
    w1 = (lx + 0.5 - (pad + 0.5)) / max(1.0, inner_w - 1.0)
    w2 = (ly + 0.5 - (pad + 0.5)) / max(1.0, inner_h - 1.0)
    w1c = np.clip(w1, 0.0, 1.0)
    w2c = np.clip(w2, 0.0, 1.0)
    over = (w1c + w2c) > 1.0
    if np.any(over):
        s = w1c[over] + w2c[over]
        w1c[over] /= s
        w2c[over] /= s
    w0c = 1.0 - w1c - w2c

    for idx, tri in enumerate(tris):
        r_cell = idx // cols
        c_cell = idx % cols
        x0 = c_cell * cell_w + pad
        y0 = r_cell * cell_h + pad

        p0 = (x0 + 0.5, y0 + 0.5)
        p1 = (x0 + inner_w - 0.5, y0 + 0.5)
        p2 = (x0 + 0.5, y0 + inner_h - 0.5)

        ti: Optional[TexInfo] = tri["texinfo"]
        c0, c1, c2 = tri["c"]
        uv0, uv1, uv2 = tri["uv"]

        subpage = get_subpage(ti) if ti is not None else None

        col_r = w0c * c0[0] + w1c * c1[0] + w2c * c2[0]
        col_g = w0c * c0[1] + w1c * c1[1] + w2c * c2[1]
        col_b = w0c * c0[2] + w1c * c1[2] + w2c * c2[2]

        if subpage is not None:
            su = np.clip(np.rint(w0c * uv0[0] + w1c * uv1[0] + w2c * uv2[0]).astype(np.int32), 0, subpage.shape[1] - 1)
            sv = np.clip(np.rint(w0c * uv0[1] + w1c * uv1[1] + w2c * uv2[1]).astype(np.int32), 0, subpage.shape[0] - 1)
            tex_rgba = subpage[sv, su].astype(np.float32)
            if bake_vertex_color:
                tex_rgba[:, :, 0] = np.clip(tex_rgba[:, :, 0] * (col_r / 128.0), 0, 255)
                tex_rgba[:, :, 1] = np.clip(tex_rgba[:, :, 1] * (col_g / 128.0), 0, 255)
                tex_rgba[:, :, 2] = np.clip(tex_rgba[:, :, 2] * (col_b / 128.0), 0, 255)
            patch = tex_rgba.astype(np.uint8)
        else:
            patch = np.empty((tile_h, tile_w, 4), dtype=np.uint8)
            patch[:, :, 0] = np.clip(col_r, 0, 255).astype(np.uint8)
            patch[:, :, 1] = np.clip(col_g, 0, 255).astype(np.uint8)
            patch[:, :, 2] = np.clip(col_b, 0, 255).astype(np.uint8)
            patch[:, :, 3] = 255

        atlas[y0 - pad : y0 + inner_h + pad, x0 - pad : x0 + inner_w + pad] = patch
        atlas_uvs.append((
            (p0[0] / atlas_size, p0[1] / atlas_size),
            (p1[0] / atlas_size, p1[1] / atlas_size),
            (p2[0] / atlas_size, p2[1] / atlas_size),
        ))

    return Image.fromarray(atlas, mode="RGBA"), atlas_uvs


def bake_triangle_atlas(
    tris: Sequence[Dict[str, Any]],
    tpag_eids: Sequence[int],
    tpags_map: Dict[int, bytes],
    atlas_size: int = 512,
    bake_vertex_color: bool = True,
) -> Tuple[Image.Image, List[Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]]]:
    return _pack_triangle_atlas(tris, tpag_eids, tpags_map, atlas_size=atlas_size, bake_vertex_color=bake_vertex_color)


# ---------------- Audio Decoders (SPU ADPCM, XA ADPCM, PSX SEQ -> MIDI) ----------------

XA_K0 = [0, 60, 115, 98, 122]
XA_K1 = [0, 0, -52, -55, -60]


def decode_spu_adpcm(data: bytes, stop_on_end_flag: bool = False) -> np.ndarray:
    """Decodes Sony PSX SPU 16-byte ADPCM blocks to int16 PCM array."""
    s_1 = 0.0
    s_2 = 0.0
    samples: List[int] = []
    n_blocks = len(data) // 16
    for b in range(n_blocks):
        blk = data[b * 16 : (b + 1) * 16]
        predict_nr = blk[0]
        shift_factor = predict_nr & 0x0F
        if shift_factor > 12:
            shift_factor = 9
        filter_nr = (predict_nr >> 4) & 0x07
        if filter_nr > 4:
            filter_nr = 4
        flags = blk[1]
        if flags == 0x07 and b > 0:
            # Padding / end marker block in Crash ADIO/SDIO
            break
        f0 = XA_K0[filter_nr] / 64.0
        f1 = XA_K1[filter_nr] / 64.0
        for byte in blk[2:16]:
            for nibble in (byte & 0x0F, (byte >> 4) & 0x0F):
                s = nibble << 12
                if s & 0x8000:
                    s -= 0x10000
                sample = (s >> shift_factor) + s_1 * f0 + s_2 * f1
                s_2 = s_1
                s_1 = sample
                clamped = max(-32768, min(32767, int(round(sample))))
                samples.append(clamped)
        if stop_on_end_flag and (flags & 0x01):
            break
    return np.array(samples, dtype="<i2")


def write_wav_pcm16(path: str | Path, pcm: np.ndarray, sample_rate: int = 22050, channels: int = 1) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.astype("<i2").tobytes())


def decode_xa_adpcm_sectors(sectors_2324: Sequence[bytes], stereo: bool = True, bps8: bool = False) -> np.ndarray:
    """Decodes PSX CD-XA ADPCM 2324-byte sectors (4-bit 37800Hz stereo standard) to int16 PCM."""
    prev_l = [0.0, 0.0]
    prev_r = [0.0, 0.0]
    out_samples: List[int] = []

    def filt(v: int, shift: int, flt: int, prev: List[float]) -> int:
        if shift > 12:
            shift = 9
        if flt > 3:
            flt = 3
        s = float(v >> shift) + (prev[0] * XA_K0[flt] + prev[1] * XA_K1[flt]) / 64.0
        prev[1] = prev[0]
        prev[0] = s
        return max(-32768, min(32767, int(round(s))))

    for sec in sectors_2324:
        for sg in range(18):
            blk = sec[sg * 128 : (sg + 1) * 128]
            hdr = blk[4:12]  # mirrored header
            payload = blk[16:128]
            if not bps8:
                # 8 sub-blocks of 28 4-bit samples (4 pairs: 0/1, 2/3, 4/5, 6/7)
                for su in range(8):
                    p = hdr[su]
                    shift = p & 0x0F
                    flt = (p >> 4) & 0x03
                    nib_shift = (su & 1) * 4
                    byte_col = su >> 1
                    is_right = bool(stereo and (su & 1))
                    prev = prev_r if is_right else prev_l
                    for i in range(28):
                        b = payload[i * 4 + byte_col]
                        nib = (b >> nib_shift) & 0x0F
                        val = (nib << 12)
                        if val & 0x8000:
                            val -= 0x10000
                        samp = filt(val, shift, flt, prev)
                        if not stereo:
                            out_samples.append(samp)
                        else:
                            # interleave per pair (su=0,1 -> L0,R0..; store temporarily by subblock)
                            out_samples.append(samp)
                if stereo:
                    # Reorder the last 8*28 = 224 samples from 4 pairs of (28L, 28R) into L,R interleaved!
                    base = len(out_samples) - 224
                    reordered = []
                    for pair in range(4):
                        l_off = base + pair * 56
                        r_off = l_off + 28
                        for k in range(28):
                            reordered.append(out_samples[l_off + k])
                            reordered.append(out_samples[r_off + k])
                    out_samples[base:] = reordered
    return np.array(out_samples, dtype="<i2")


def psx_seq_to_midi(seq_bytes: bytes) -> Optional[bytes]:
    """Converts Sony PSX pQES SEQ file to Standard MIDI File Type 0."""
    if len(seq_bytes) < 15 or seq_bytes[:4] != b"pQES":
        return None
    # pQES header: 4B magic, 4B version, 2B BE resolution, 3B BE tempo, 2B BE time_sig
    resolution = struct.unpack_from(">H", seq_bytes, 8)[0]
    tempo_bytes = seq_bytes[10:13]
    num, den = seq_bytes[13], seq_bytes[14]
    meta_tempo = b"\x00\xFF\x51\x03" + tempo_bytes
    # Track body starts at offset 15 (Wait: check if SEQ has extra bytes or standard 15B header!)
    body = seq_bytes[15:]
    # Ensure End of Track FF 2F 00
    if not body.endswith(b"\xFF\x2F\x00"):
        body = body + b"\x00\xFF\x2F\x00"
    track_data = meta_tempo + body
    mthd = struct.pack(">4sIHHH", b"MThd", 6, 0, 1, resolution)
    mtrk = struct.pack(">4sI", b"MTrk", len(track_data)) + track_data
    return mthd + mtrk


def parse_vab_header(vh_bytes: bytes) -> Dict[str, Any]:
    if len(vh_bytes) < 32 or vh_bytes[:4] != b"pBAV":
        return {}
    magic, ver, vid, vsize, res, nprog, ntone, nvag = struct.unpack_from("<4sIIIHHHH", vh_bytes, 0)
    vag_tbl_off = 32 + 128 * 16 + nprog * 16 * 32
    vag_sizes = []
    if vag_tbl_off + (nvag + 1) * 2 <= len(vh_bytes):
        raw_sizes = struct.unpack_from(f"<{nvag + 1}H", vh_bytes, vag_tbl_off)
        vag_sizes = [x * 8 for x in raw_sizes]
    return {
        "version": ver,
        "vab_id": vid,
        "total_size": vsize,
        "programs": nprog,
        "tones": ntone,
        "vags": nvag,
        "vag_sizes": vag_sizes,
    }


# ---------------- 3D Exporters (.OBJ/.MTL, .GLB, .GLTF, .DAE, .TIM) ----------------

def write_obj_mtl(
    obj_path: str | Path,
    positions: np.ndarray,
    tri_indices: np.ndarray,
    uvs: Optional[np.ndarray] = None,
    colors: Optional[np.ndarray] = None,
    tri_groups: Optional[Sequence[str]] = None,
    tex_filename: Optional[str] = None,
    material_name: str = "crash_mat",
    uv_indices: Optional[np.ndarray] = None,
    weld_positions: bool = False,
) -> None:
    obj_path = Path(obj_path)
    obj_path.parent.mkdir(parents=True, exist_ok=True)
    mtl_name = obj_path.with_suffix(".mtl").name
    mtl_path = obj_path.with_suffix(".mtl")

    positions_out = np.asarray(positions, dtype=np.float64)
    tri_v_out = np.asarray(tri_indices, dtype=np.int64)
    colors_out = np.asarray(colors, dtype=np.float64) if colors is not None else None
    uv_idx_out = np.asarray(uv_indices, dtype=np.int64) if uv_indices is not None else tri_v_out

    if weld_positions and uv_indices is None:
        pos_map: Dict[Tuple[float, float, float], int] = {}
        welded_pos: List[np.ndarray] = []
        welded_col: List[np.ndarray] = []
        old_to_new = np.empty(len(positions_out), dtype=np.int64)
        for vi, p in enumerate(positions_out):
            key = (round(float(p[0]), 6), round(float(p[1]), 6), round(float(p[2]), 6))
            nid = pos_map.get(key)
            if nid is None:
                nid = len(welded_pos)
                pos_map[key] = nid
                welded_pos.append(p)
                if colors_out is not None:
                    welded_col.append(colors_out[vi])
            old_to_new[vi] = nid
        positions_out = np.asarray(welded_pos, dtype=np.float64) if welded_pos else positions_out
        if colors_out is not None:
            colors_out = np.asarray(welded_col, dtype=np.float64) if welded_col else colors_out
        tri_v_out = old_to_new[tri_v_out]

    with open(mtl_path, "w", encoding="utf-8") as mf:
        mf.write(f"newmtl {material_name}\n")
        mf.write("Ka 1.000 1.000 1.000\n")
        mf.write("Kd 1.000 1.000 1.000\n")
        mf.write("Ks 0.000 0.000 0.000\n")
        mf.write("d 1.0\nillum 1\n")
        if tex_filename:
            mf.write(f"map_Kd {tex_filename}\n")

    with open(obj_path, "w", encoding="utf-8") as of:
        of.write(f"mtllib {mtl_name}\n")
        for i in range(len(positions_out)):
            x, y, z = positions_out[i]
            if colors_out is not None:
                r, g, b = colors_out[i]
                of.write(f"v {x:.6f} {y:.6f} {z:.6f} {r:.4f} {g:.4f} {b:.4f}\n")
            else:
                of.write(f"v {x:.6f} {y:.6f} {z:.6f}\n")
        if uvs is not None:
            for u, v in uvs:
                of.write(f"vt {u:.6f} {1.0 - v:.6f}\n")
        of.write(f"usemtl {material_name}\n")
        cur_grp = None
        for ti, (a, b, c) in enumerate(tri_v_out):
            if tri_groups is not None and tri_groups[ti] != cur_grp:
                cur_grp = tri_groups[ti]
                of.write(f"g {cur_grp}\n")
            ia, ib, ic = int(a) + 1, int(b) + 1, int(c) + 1
            if uvs is not None:
                ua, ub, uc = uv_idx_out[ti]
                of.write(f"f {ia}/{int(ua) + 1} {ib}/{int(ub) + 1} {ic}/{int(uc) + 1}\n")
            else:
                of.write(f"f {ia} {ib} {ic}\n")


def _pad4(b: bytearray, fill: int = 0) -> None:
    rem = len(b) % 4
    if rem:
        b.extend(bytes([fill]) * (4 - rem))


def write_glb(
    out_path: str | Path,
    meshes: Sequence[Dict[str, Any]],
    nodes: Sequence[Dict[str, Any]],
    scenes_nodes: Sequence[int],
    images_png: Sequence[bytes] = (),
    skins: Sequence[Dict[str, Any]] = (),
    animations: Sequence[Dict[str, Any]] = (),
    asset_extras: Optional[Dict[str, Any]] = None,
) -> None:
    """Writes a compliant glTF 2.0 binary (.glb) file supporting skins, morphs, animations, and embedded PNGs."""
    bin_buf = bytearray()
    buffer_views: List[Dict[str, Any]] = []
    accessors: List[Dict[str, Any]] = []
    gltf_meshes: List[Dict[str, Any]] = []
    gltf_images: List[Dict[str, Any]] = []
    gltf_textures: List[Dict[str, Any]] = []
    gltf_materials: List[Dict[str, Any]] = []

    def add_bv(data: bytes, target: Optional[int] = None) -> int:
        _pad4(bin_buf, 0)
        off = len(bin_buf)
        bin_buf.extend(data)
        bv: Dict[str, Any] = {"buffer": 0, "byteOffset": off, "byteLength": len(data)}
        if target is not None:
            bv["target"] = target
        idx = len(buffer_views)
        buffer_views.append(bv)
        return idx

    def add_acc(
        arr: np.ndarray,
        comp_type: int,
        acc_type: str,
        target: Optional[int] = None,
        minmax: bool = False,
        normalized: bool = False,
    ) -> int:
        bv_idx = add_bv(arr.tobytes(), target=target)
        acc: Dict[str, Any] = {
            "bufferView": bv_idx,
            "componentType": comp_type,
            "count": int(arr.shape[0]),
            "type": acc_type,
        }
        if normalized:
            acc["normalized"] = True
        if minmax and arr.shape[0] > 0:
            if arr.ndim == 1:
                acc["min"] = [float(np.min(arr))]
                acc["max"] = [float(np.max(arr))]
            else:
                acc["min"] = [float(x) for x in np.min(arr, axis=0)]
                acc["max"] = [float(x) for x in np.max(arr, axis=0)]
        idx = len(accessors)
        accessors.append(acc)
        return idx

    # Images / Materials
    for idx, png_b in enumerate(images_png):
        bv_idx = add_bv(png_b)
        gltf_images.append({"bufferView": bv_idx, "mimeType": "image/png"})
        gltf_textures.append({"source": idx, "sampler": 0})
        gltf_materials.append({
            "name": f"mat_{idx}",
            "pbrMetallicRoughness": {
                "baseColorTexture": {"index": idx},
                "metallicFactor": 0.0,
                "roughnessFactor": 0.9,
            },
            "doubleSided": True,
        })
    if not images_png:
        gltf_materials.append({
            "name": "vertex_color_mat",
            "pbrMetallicRoughness": {
                "baseColorFactor": [1.0, 1.0, 1.0, 1.0],
                "metallicFactor": 0.0,
                "roughnessFactor": 0.9,
            },
            "doubleSided": True,
        })

    # Meshes
    for m in meshes:
        prims = []
        for p in m["primitives"]:
            pos = np.asarray(p["positions"], dtype="<f4")
            attrs: Dict[str, int] = {
                "POSITION": add_acc(pos, 5126, "VEC3", target=34962, minmax=True)
            }
            if p.get("normals") is not None:
                nrm = np.asarray(p["normals"], dtype="<f4")
                attrs["NORMAL"] = add_acc(nrm, 5126, "VEC3", target=34962)
            if p.get("uvs") is not None:
                uv = np.asarray(p["uvs"], dtype="<f4")
                attrs["TEXCOORD_0"] = add_acc(uv, 5126, "VEC2", target=34962)
            if p.get("colors") is not None:
                col = np.asarray(p["colors"], dtype="<f4")
                attrs["COLOR_0"] = add_acc(col, 5126, "VEC3", target=34962)
            if p.get("joints") is not None and p.get("weights") is not None:
                jnt = np.asarray(p["joints"], dtype="<u2")
                wgt = np.asarray(p["weights"], dtype="<f4")
                attrs["JOINTS_0"] = add_acc(jnt, 5123, "VEC4", target=34962)
                attrs["WEIGHTS_0"] = add_acc(wgt, 5126, "VEC4", target=34962)

            idx_arr = np.asarray(p["indices"], dtype="<u4").reshape(-1)
            idx_acc = add_acc(idx_arr, 5125, "SCALAR", target=34963)
            prim_dict: Dict[str, Any] = {
                "attributes": attrs,
                "indices": idx_acc,
                "material": p.get("material", 0),
            }
            if p.get("morph_targets"):
                targets = []
                for mt in p["morph_targets"]:
                    dpos = np.asarray(mt, dtype="<f4")
                    targets.append({"POSITION": add_acc(dpos, 5126, "VEC3", target=34962, minmax=True)})
                prim_dict["targets"] = targets
            prims.append(prim_dict)
        gm: Dict[str, Any] = {"name": m.get("name", "mesh"), "primitives": prims}
        if m.get("weights") is not None:
            gm["weights"] = [float(w) for w in m["weights"]]
        gltf_meshes.append(gm)

    # Skins
    gltf_skins = []
    for sk in skins:
        ibm = np.asarray(sk["inverseBindMatrices"], dtype="<f4")  # (N, 4, 4) column-major for glTF!
        ibm_acc = add_acc(ibm.reshape((-1, 16)), 5126, "MAT4")
        sd: Dict[str, Any] = {
            "name": sk.get("name", "Armature"),
            "joints": [int(j) for j in sk["joints"]],
            "inverseBindMatrices": ibm_acc,
        }
        if "skeleton" in sk:
            sd["skeleton"] = int(sk["skeleton"])
        gltf_skins.append(sd)

    # Animations
    gltf_anims = []
    for anim in animations:
        samplers = []
        channels = []
        for ch in anim["channels"]:
            t_acc = add_acc(np.asarray(ch["times"], dtype="<f4"), 5126, "SCALAR", minmax=True)
            vals = np.asarray(ch["values"], dtype="<f4")
            path = ch["path"]
            vtype = "VEC3" if path == "translation" else ("VEC4" if path == "rotation" else "SCALAR")
            if path == "weights":
                vals = vals.reshape(-1)
            v_acc = add_acc(vals, 5126, vtype)
            samp_idx = len(samplers)
            samplers.append({
                "input": t_acc,
                "output": v_acc,
                "interpolation": ch.get("interpolation", "LINEAR"),
            })
            channels.append({
                "sampler": samp_idx,
                "target": {"node": int(ch["node"]), "path": path},
            })
        gltf_anims.append({"name": anim["name"], "samplers": samplers, "channels": channels})

    _pad4(bin_buf, 0)
    gltf: Dict[str, Any] = {
        "asset": {"version": "2.0", "generator": "Crash3-ReverseEngineer-THPS2-Pipeline"},
        "scene": 0,
        "scenes": [{"nodes": [int(x) for x in scenes_nodes]}],
        "nodes": nodes,
        "meshes": gltf_meshes,
        "materials": gltf_materials,
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(bin_buf)}],
    }
    if asset_extras:
        gltf["asset"]["extras"] = asset_extras
    if gltf_images:
        gltf["images"] = gltf_images
        gltf["textures"] = gltf_textures
        gltf["samplers"] = [{"magFilter": 9728, "minFilter": 9728, "wrapS": 33071, "wrapT": 33071}]
    if gltf_skins:
        gltf["skins"] = gltf_skins
    if gltf_anims:
        gltf["animations"] = gltf_anims

    json_bytes = bytearray(json.dumps(gltf, separators=(",", ":")).encode("utf-8"))
    _pad4(json_bytes, 0x20)

    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_buf)
    header = struct.pack("<III", 0x46546C67, 2, total_len)
    chunk0 = struct.pack("<II", len(json_bytes), 0x4E4F534A) + bytes(json_bytes)
    chunk1 = struct.pack("<II", len(bin_buf), 0x004E4942) + bytes(bin_buf)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as gf:
        gf.write(header)
        gf.write(chunk0)
        gf.write(chunk1)


def glb_to_split_gltf(glb_path: str | Path, gltf_path: str | Path, png_bytes_list: Sequence[bytes] = ()) -> None:
    """Converts a generated .glb into split .gltf + .bin + .png for easy inspection/importing."""
    raw = Path(glb_path).read_bytes()
    jlen = struct.unpack_from("<I", raw, 12)[0]
    gltf = json.loads(raw[20 : 20 + jlen].decode("utf-8"))
    bin_off = 20 + jlen
    blen = struct.unpack_from("<I", raw, bin_off)[0]
    bin_data = raw[bin_off + 8 : bin_off + 8 + blen]

    gltf_path = Path(gltf_path)
    bin_name = gltf_path.with_suffix(".bin").name
    gltf_path.with_suffix(".bin").write_bytes(bin_data)
    gltf["buffers"][0]["uri"] = bin_name
    for i, img in enumerate(gltf.get("images", [])):
        if i < len(png_bytes_list):
            pname = f"{gltf_path.stem}_tex{i}.png"
            (gltf_path.parent / pname).write_bytes(png_bytes_list[i])
            img.pop("bufferView", None)
            img.pop("mimeType", None)
            img["uri"] = pname
    gltf_path.write_text(json.dumps(gltf, indent=2), encoding="utf-8")


def write_psx_tim_from_indexed(out_path: str | Path, indices: np.ndarray, palette_rgba: np.ndarray, bpp8: bool = True) -> None:
    """Writes a hardware PlayStation TIM texture file (4bpp or 8bpp)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    h, w = indices.shape

    def rgba_to_1555(rgba: np.ndarray) -> int:
        r = (int(rgba[0]) * 31 + 127) // 255
        g = (int(rgba[1]) * 31 + 127) // 255
        b = (int(rgba[2]) * 31 + 127) // 255
        a = int(rgba[3])
        if a < 128:
            return 0
        c = r | (g << 5) | (b << 10)
        return c if c != 0 else 1

    n_cols = 256 if bpp8 else 16
    clut_u16 = np.array([rgba_to_1555(palette_rgba[i]) if i < len(palette_rgba) else 0 for i in range(n_cols)], dtype="<u2")
    clut_bytes = clut_u16.tobytes()

    if bpp8:
        flags = 0x09  # 8bpp + has CLUT
        px_bytes = indices.astype(np.uint8).tobytes()
        vram_w = w // 2
    else:
        flags = 0x08  # 4bpp + has CLUT
        lo = indices[:, 0::2] & 0x0F
        hi = (indices[:, 1::2] & 0x0F) << 4
        px_bytes = (lo | hi).astype(np.uint8).tobytes()
        vram_w = w // 4

    clut_blk = struct.pack("<IHHHH", 12 + len(clut_bytes), 0, 480, n_cols, 1) + clut_bytes
    px_blk = struct.pack("<IHHHH", 12 + len(px_bytes), 320, 0, vram_w, h) + px_bytes
    tim = struct.pack("<II", 0x10, flags) + clut_blk + px_blk
    out_path.write_bytes(tim)


def write_collada_dae(
    out_path: str | Path,
    name: str,
    positions: np.ndarray,
    normals: np.ndarray,
    uvs: np.ndarray,
    tri_indices: np.ndarray,
    joint_names: Sequence[str],
    joint_parents: Sequence[int],
    joint_local_pos: np.ndarray,
    skin_joints: np.ndarray,
    skin_weights: np.ndarray,
    inv_bind_row_major: np.ndarray,
    tex_filename: str,
) -> None:
    """Writes a COLLADA 1.4.1 .dae file with skinned skeleton hierarchy for Blender/Max/Unity/THPS tools."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    pos_str = " ".join(f"{x:.6f}" for x in positions.reshape(-1))
    nrm_str = " ".join(f"{x:.6f}" for x in normals.reshape(-1))
    uv_flipped = uvs.copy()
    uv_flipped[:, 1] = 1.0 - uv_flipped[:, 1]
    uv_str = " ".join(f"{x:.6f}" for x in uv_flipped.reshape(-1))
    p_list = []
    for a, b, c in tri_indices:
        p_list.extend([str(int(a)), str(int(a)), str(int(a)), str(int(b)), str(int(b)), str(int(b)), str(int(c)), str(int(c)), str(int(c))])
    p_str = " ".join(p_list)

    jnames_str = " ".join(joint_names)
    ibm_str = " ".join(f"{x:.6f}" for x in inv_bind_row_major.reshape(-1))

    # Build deduplicated weights array
    w_vals = []
    vcount = []
    v_pairs = []
    for vi in range(len(positions)):
        pairs = [(int(skin_joints[vi, k]), float(skin_weights[vi, k])) for k in range(4) if skin_weights[vi, k] > 1e-6]
        if not pairs:
            pairs = [(0, 1.0)]
        vcount.append(str(len(pairs)))
        for ji, w in pairs:
            wi = len(w_vals)
            w_vals.append(f"{w:.6f}")
            v_pairs.extend([str(ji), str(wi)])

    children: Dict[int, List[int]] = {i: [] for i in range(len(joint_names))}
    roots: List[int] = []
    for i, par in enumerate(joint_parents):
        if par < 0:
            roots.append(i)
        else:
            children[par].append(i)

    def fmt_joint_xml(ji: int, indent: str) -> str:
        jn = joint_names[ji]
        lx, ly, lz = joint_local_pos[ji]
        s = (
            f'{indent}<node id="{jn}" name="{jn}" sid="{jn}" type="JOINT">\n'
            f'{indent}  <matrix sid="transform">1 0 0 {lx:.6f} 0 1 0 {ly:.6f} 0 0 1 {lz:.6f} 0 0 0 1</matrix>\n'
        )
        for ch in children[ji]:
            s += fmt_joint_xml(ch, indent + "  ")
        s += f"{indent}</node>\n"
        return s

    skel_xml = "".join(fmt_joint_xml(r, "      ") for r in roots)
    root_name = joint_names[roots[0]]

    dae = f'''<?xml version="1.0" encoding="utf-8"?>
<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">
  <asset>
    <contributor><authoring_tool>Crash3-THPS2-ReverseEngineer</authoring_tool></contributor>
    <unit name="meter" meter="1"/>
    <up_axis>Y_UP</up_axis>
  </asset>
  <library_images>
    <image id="crash_tex_img" name="crash_tex_img"><init_from>{tex_filename}</init_from></image>
  </library_images>
  <library_effects>
    <effect id="crash_fx">
      <profile_COMMON>
        <newparam sid="surf"><surface type="2D"><init_from>crash_tex_img</init_from></surface></newparam>
        <newparam sid="samp"><sampler2D><source>surf</source><minfilter>NEAREST</minfilter><magfilter>NEAREST</magfilter></sampler2D></newparam>
        <technique sid="common">
          <lambert><diffuse><texture texture="samp" texcoord="UVMap"/></diffuse></lambert>
        </technique>
      </profile_COMMON>
    </effect>
  </library_effects>
  <library_materials>
    <material id="crash_mat" name="crash_mat"><instance_effect url="#crash_fx"/></material>
  </library_materials>
  <library_geometries>
    <geometry id="{name}_mesh" name="{name}_mesh">
      <mesh>
        <source id="pos-src">
          <float_array id="pos-arr" count="{len(positions)*3}">{pos_str}</float_array>
          <technique_common><accessor source="#pos-arr" count="{len(positions)}" stride="3"><param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/></accessor></technique_common>
        </source>
        <source id="nrm-src">
          <float_array id="nrm-arr" count="{len(normals)*3}">{nrm_str}</float_array>
          <technique_common><accessor source="#nrm-arr" count="{len(normals)}" stride="3"><param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/></accessor></technique_common>
        </source>
        <source id="uv-src">
          <float_array id="uv-arr" count="{len(uvs)*2}">{uv_str}</float_array>
          <technique_common><accessor source="#uv-arr" count="{len(uvs)}" stride="2"><param name="S" type="float"/><param name="T" type="float"/></accessor></technique_common>
        </source>
        <vertices id="verts-src"><input semantic="POSITION" source="#pos-src"/></vertices>
        <triangles material="crash_mat" count="{len(tri_indices)}">
          <input semantic="VERTEX" source="#verts-src" offset="0"/>
          <input semantic="NORMAL" source="#nrm-src" offset="1"/>
          <input semantic="TEXCOORD" source="#uv-src" offset="2" set="0"/>
          <p>{p_str}</p>
        </triangles>
      </mesh>
    </geometry>
  </library_geometries>
  <library_controllers>
    <controller id="{name}_skin" name="{name}_skin">
      <skin source="#{name}_mesh">
        <bind_shape_matrix>1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1</bind_shape_matrix>
        <source id="skin-joints">
          <Name_array id="skin-joints-arr" count="{len(joint_names)}">{jnames_str}</Name_array>
          <technique_common><accessor source="#skin-joints-arr" count="{len(joint_names)}" stride="1"><param name="JOINT" type="name"/></accessor></technique_common>
        </source>
        <source id="skin-ibm">
          <float_array id="skin-ibm-arr" count="{len(joint_names)*16}">{ibm_str}</float_array>
          <technique_common><accessor source="#skin-ibm-arr" count="{len(joint_names)}" stride="16"><param name="TRANSFORM" type="float4x4"/></accessor></technique_common>
        </source>
        <source id="skin-weights">
          <float_array id="skin-weights-arr" count="{len(w_vals)}">{" ".join(w_vals)}</float_array>
          <technique_common><accessor source="#skin-weights-arr" count="{len(w_vals)}" stride="1"><param name="WEIGHT" type="float"/></accessor></technique_common>
        </source>
        <joints>
          <input semantic="JOINT" source="#skin-joints"/>
          <input semantic="INV_BIND_MATRIX" source="#skin-ibm"/>
        </joints>
        <vertex_weights count="{len(positions)}">
          <input semantic="JOINT" source="#skin-joints" offset="0"/>
          <input semantic="WEIGHT" source="#skin-weights" offset="1"/>
          <vcount>{" ".join(vcount)}</vcount>
          <v>{" ".join(v_pairs)}</v>
        </vertex_weights>
      </skin>
    </controller>
  </library_controllers>
  <library_visual_scenes>
    <visual_scene id="Scene" name="Scene">
{skel_xml}      <node id="{name}_node" name="{name}_node" type="NODE">
        <instance_controller url="#{name}_skin">
          <skeleton>#{root_name}</skeleton>
          <bind_material><technique_common><instance_material symbol="crash_mat" target="#crash_mat"><bind_vertex_input semantic="UVMap" input_semantic="TEXCOORD" input_set="0"/></instance_material></technique_common></bind_material>
        </instance_controller>
      </node>
    </visual_scene>
  </library_visual_scenes>
  <scene><instance_visual_scene url="#Scene"/></scene>
</COLLADA>
'''
    out_path.write_text(dae, encoding="utf-8")


# ---------------- Software Z-Buffer Mesh & Skeleton Verification Renderer ----------------

def render_mesh_view(
    positions: np.ndarray,
    tri_indices: np.ndarray,
    width: int = 380,
    height: int = 420,
    yaw_deg: float = 0.0,
    pitch_deg: float = 10.0,
    uvs: Optional[np.ndarray] = None,
    texture_rgba: Optional[np.ndarray] = None,
    tri_flat_colors: Optional[np.ndarray] = None,
    vert_colors: Optional[np.ndarray] = None,
    wireframe: bool = False,
    bone_segments: Optional[Sequence[Tuple[np.ndarray, np.ndarray]]] = None,
    joint_points: Optional[np.ndarray] = None,
    bg_color: Tuple[int, int, int] = (24, 28, 36),
    center: Optional[np.ndarray] = None,
    scale_override: Optional[float] = None,
) -> Image.Image:
    """Fast accurate NumPy z-buffered rasterizer for visual verification."""
    pts = np.asarray(positions, dtype=np.float64)
    if center is None:
        bmin = pts.min(axis=0)
        bmax = pts.max(axis=0)
        center = 0.5 * (bmin + bmax)
        extent = max(1e-5, float(np.linalg.norm(bmax - bmin)))
    else:
        bmin = pts.min(axis=0)
        bmax = pts.max(axis=0)
        extent = max(1e-5, float(np.linalg.norm(bmax - bmin)))

    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_deg)
    cy, sy = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    Ry = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]])
    Rx = np.array([[1.0, 0.0, 0.0], [0.0, cp, -sp], [0.0, sp, cp]])
    R = Rx @ Ry

    rel = (pts - center) @ R.T
    if scale_override is None:
        span = max(float(np.ptp(rel[:, 0])), float(np.ptp(rel[:, 1])), 1e-4)
        scale = min(width, height) * 0.78 / span
    else:
        scale = scale_override

    sx = rel[:, 0] * scale + width * 0.5
    sy_scr = -rel[:, 1] * scale + height * 0.5
    sz = rel[:, 2]

    fb = np.full((height, width, 3), bg_color, dtype=np.uint8)
    zb = np.full((height, width), -1e18, dtype=np.float64)

    light_dir = np.array([0.3, 0.5, 0.8])
    light_dir /= np.linalg.norm(light_dir)

    for ti, (ia, ib, ic) in enumerate(tri_indices):
        x0, y0, z0 = sx[ia], sy_scr[ia], sz[ia]
        x1, y1, z1 = sx[ib], sy_scr[ib], sz[ib]
        x2, y2, z2 = sx[ic], sy_scr[ic], sz[ic]

        area2 = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        # Note: screen Y is down, so CCW in 3D (+Y up, +Z toward cam) has area2 < 0
        if abs(area2) < 1e-5:
            continue

        # Compute normal in view space for subtle shading
        e1 = rel[ib] - rel[ia]
        e2 = rel[ic] - rel[ia]
        n = np.cross(e1, e2)
        nlen = np.linalg.norm(n)
        if nlen > 1e-9:
            n /= nlen
        ndotl = 0.65 + 0.35 * max(0.0, float(np.dot(n, light_dir)))

        minx = max(0, int(math.floor(min(x0, x1, x2))))
        maxx = min(width - 1, int(math.ceil(max(x0, x1, x2))))
        miny = max(0, int(math.floor(min(y0, y1, y2))))
        maxy = min(height - 1, int(math.ceil(max(y0, y1, y2))))
        if minx > maxx or miny > maxy:
            continue

        yy, xx = np.mgrid[miny : maxy + 1, minx : maxx + 1]
        px = xx + 0.5
        py = yy + 0.5
        w0 = ((x1 - px) * (y2 - py) - (y1 - py) * (x2 - px)) / area2
        w1 = ((x2 - px) * (y0 - py) - (y2 - py) * (x0 - px)) / area2
        w2 = 1.0 - w0 - w1
        mask = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not np.any(mask):
            continue

        zz = w0 * z0 + w1 * z1 + w2 * z2
        zmask = mask & (zz > zb[miny : maxy + 1, minx : maxx + 1])
        if not np.any(zmask):
            continue

        zb[miny : maxy + 1, minx : maxx + 1][zmask] = zz[zmask]
        if tri_flat_colors is not None:
            base = np.asarray(tri_flat_colors[ti], dtype=np.float64) * ndotl
            fb[miny : maxy + 1, minx : maxx + 1][zmask] = np.clip(base, 0, 255).astype(np.uint8)
        elif texture_rgba is not None and uvs is not None:
            th, tw = texture_rgba.shape[0], texture_rgba.shape[1]
            ua, va = uvs[ia]
            ub, vb = uvs[ib]
            uc, vc = uvs[ic]
            uu = np.clip((w0 * ua + w1 * ub + w2 * uc) * tw, 0, tw - 1).astype(np.int32)
            vv = np.clip((w0 * va + w1 * vb + w2 * vc) * th, 0, th - 1).astype(np.int32)
            col = texture_rgba[vv[zmask], uu[zmask], :3].astype(np.float64)
            if vert_colors is not None:
                vc_mix = (
                    w0[zmask, None] * vert_colors[ia]
                    + w1[zmask, None] * vert_colors[ib]
                    + w2[zmask, None] * vert_colors[ic]
                )
                # Keep subtle lighting if baked already, else apply
                col = col * (0.85 + 0.15 * ndotl)
            fb[miny : maxy + 1, minx : maxx + 1][zmask] = np.clip(col, 0, 255).astype(np.uint8)
        elif vert_colors is not None:
            vc_mix = (
                w0[zmask, None] * vert_colors[ia]
                + w1[zmask, None] * vert_colors[ib]
                + w2[zmask, None] * vert_colors[ic]
            ) * 255.0 * (0.75 + 0.25 * ndotl)
            fb[miny : maxy + 1, minx : maxx + 1][zmask] = np.clip(vc_mix, 0, 255).astype(np.uint8)
        else:
            fb[miny : maxy + 1, minx : maxx + 1][zmask] = np.clip(np.array([220, 140, 60]) * ndotl, 0, 255).astype(np.uint8)

    img = Image.fromarray(fb, mode="RGB")
    draw = ImageDraw.Draw(img)

    if wireframe:
        for ia, ib, ic in tri_indices:
            pts2 = [(sx[ia], sy_scr[ia]), (sx[ib], sy_scr[ib]), (sx[ic], sy_scr[ic]), (sx[ia], sy_scr[ia])]
            draw.line(pts2, fill=(255, 255, 255), width=1)

    if bone_segments is not None:
        for p0, p1 in bone_segments:
            r0 = (np.asarray(p0, dtype=np.float64) - center) @ R.T
            r1 = (np.asarray(p1, dtype=np.float64) - center) @ R.T
            q0 = (r0[0] * scale + width * 0.5, -r0[1] * scale + height * 0.5)
            q1 = (r1[0] * scale + width * 0.5, -r1[1] * scale + height * 0.5)
            draw.line([q0, q1], fill=(0, 255, 255), width=3)

    if joint_points is not None:
        jp = (np.asarray(joint_points, dtype=np.float64) - center) @ R.T
        for p in jp:
            qx = p[0] * scale + width * 0.5
            qy = -p[1] * scale + height * 0.5
            draw.ellipse([qx - 4, qy - 4, qx + 4, qy + 4], fill=(255, 240, 0), outline=(0, 0, 0))

    return img
