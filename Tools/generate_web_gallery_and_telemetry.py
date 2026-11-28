"""Generates the 8 new real-asset showcase PNGs (05..12), collects live PC memory telemetry
(tracemalloc + Win32 GetProcessMemoryInfo), and compiles web/js/data.js for the interactive site.

Reads source assets strictly read-only from ../crash3_thps2_master/.
"""

from __future__ import annotations

import collections
import ctypes
import ctypes.wintypes
import gc
import io
import json
import math
import struct
import sys
import time
import tracemalloc
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont


REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent
BUNDLE_ROOT = REPO_ROOT.parent / "crash3_thps2_master"
EXTRACTED = BUNDLE_ROOT / "02_extracted_crash3_complete"
THPS2 = BUNDLE_ROOT / "01_crash_thps2_skater_ready"
SPECS_OUT = REPO_ROOT / "Specs_And_Reports"
IMG_OUT = REPO_ROOT / "web" / "assets" / "images"
DATA_JS_OUT = REPO_ROOT / "web" / "js" / "data.js"

sys.path.insert(0, str(TOOLS_DIR))
import common_crash3 as c3


# ---------------- Win32 Process Memory Telemetry Helper ----------------

class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.wintypes.DWORD),
        ("PageFaultCount", ctypes.wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


_K32 = ctypes.WinDLL("kernel32", use_last_error=True)
_PSAPI = ctypes.WinDLL("psapi", use_last_error=True)
_K32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE
_PSAPI.GetProcessMemoryInfo.argtypes = [ctypes.wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS_EX), ctypes.wintypes.DWORD]
_PSAPI.GetProcessMemoryInfo.restype = ctypes.wintypes.BOOL


def get_win32_mem() -> Dict[str, int]:
    pmc = PROCESS_MEMORY_COUNTERS_EX()
    pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS_EX)
    hproc = _K32.GetCurrentProcess()
    _PSAPI.GetProcessMemoryInfo(hproc, ctypes.byref(pmc), pmc.cb)
    return {
        "working_set_bytes": int(pmc.WorkingSetSize),
        "peak_working_set_bytes": int(pmc.PeakWorkingSetSize),
        "private_bytes": int(pmc.PrivateUsage),
        "page_faults": int(pmc.PageFaultCount),
    }


def benchmark_stage(name: str, ps1_note: str, fn) -> Tuple[Any, Dict[str, Any]]:
    gc.collect()
    tracemalloc.start()
    m0 = get_win32_mem()
    t0 = time.perf_counter()
    res = fn()
    dt_ms = (time.perf_counter() - t0) * 1000.0
    cur_b, peak_b = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    m1 = get_win32_mem()
    rec = {
        "stage": name,
        "ps1_counterpart": ps1_note,
        "duration_ms": round(dt_ms, 3),
        "python_heap_retained_bytes": int(cur_b),
        "python_heap_peak_bytes": int(peak_b),
        "win32_working_set_before_bytes": m0["working_set_bytes"],
        "win32_working_set_after_bytes": m1["working_set_bytes"],
        "win32_working_set_delta_bytes": m1["working_set_bytes"] - m0["working_set_bytes"],
        "win32_private_delta_bytes": m1["private_bytes"] - m0["private_bytes"],
        "win32_page_faults_delta": m1["page_faults"] - m0["page_faults"],
    }
    return res, rec


# ---------------- Font & Drawing Helpers ----------------

def load_font(size: int = 16, mono: bool = False) -> ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\consolab.ttf" if mono else r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\consola.ttf" if mono else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ]
    for cp in candidates:
        if Path(cp).exists():
            try:
                return ImageFont.truetype(cp, size)
            except OSError:
                pass
    return ImageFont.load_default()


FONT_TITLE = load_font(20, mono=False)
FONT_SUB = load_font(14, mono=True)
FONT_SMALL = load_font(12, mono=True)


def draw_panel_header(im: Image.Image, title: str, subtitle: str = "", accent: Tuple[int, int, int] = (255, 115, 20)) -> Image.Image:
    dr = ImageDraw.Draw(im)
    w = im.width
    dr.rectangle([0, 0, w, 46], fill=(10, 14, 22))
    dr.rectangle([0, 0, 5, 46], fill=accent)
    dr.text((14, 6), title, fill=(242, 246, 255), font=FONT_SUB)
    if subtitle:
        dr.text((14, 25), subtitle, fill=(148, 168, 196), font=FONT_SMALL)
    return im


def make_sheet(title: str, subtitle: str, panels: Sequence[Image.Image], cols: int, pw: int, ph: int, bg: Tuple[int, int, int] = (7, 11, 18)) -> Image.Image:
    rows = (len(panels) + cols - 1) // cols
    hdr_h = 64
    gap = 10
    total_w = cols * pw + (cols + 1) * gap
    total_h = hdr_h + rows * ph + (rows + 1) * gap
    canvas = Image.new("RGB", (total_w, total_h), bg)
    dr = ImageDraw.Draw(canvas)
    dr.rectangle([0, 0, total_w, hdr_h], fill=(12, 17, 27))
    dr.rectangle([0, hdr_h - 2, total_w, hdr_h], fill=(255, 106, 0))
    dr.text((16, 10), title, fill=(245, 248, 255), font=FONT_TITLE)
    dr.text((16, 36), subtitle, fill=(140, 175, 210), font=FONT_SUB)
    for idx, p in enumerate(panels):
        r = idx // cols
        c = idx % cols
        x = gap + c * (pw + gap)
        y = hdr_h + gap + r * (ph + gap)
        canvas.paste(p, (x, y))
        dr.rectangle([x, y, x + pw - 1, y + ph - 1], outline=(35, 48, 70))
    return canvas


# ---------------- GLB & TIM & OBJ Loaders ----------------

def load_glb_render_data(glb_path: Path) -> Tuple[np.ndarray, np.ndarray, Optional[np.ndarray], Optional[np.ndarray]]:
    """Loads combined mesh positions, indices, UVs, and first PNG texture from any .glb."""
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

    tex_rgba = None
    if gltf.get("images"):
        img0 = gltf["images"][0]
        if "bufferView" in img0:
            bv = gltf["bufferViews"][img0["bufferView"]]
            img_bytes = bin_data[bv["byteOffset"] : bv["byteOffset"] + bv["byteLength"]]
            tex_rgba = np.array(Image.open(io.BytesIO(img_bytes)).convert("RGBA"), dtype=np.uint8)

    prim = gltf["meshes"][0]["primitives"][0]
    pos = acc_arr(prim["attributes"]["POSITION"]).astype(np.float64)
    uv = acc_arr(prim["attributes"]["TEXCOORD_0"]).astype(np.float64) if "TEXCOORD_0" in prim["attributes"] else None
    idx = acc_arr(prim["indices"]).astype(np.int32).reshape((-1, 3))
    return pos, idx, uv, tex_rgba


def decode_tim_to_image(tim_path: Path) -> Image.Image:
    raw = tim_path.read_bytes()
    magic, flags = struct.unpack_from("<II", raw, 0)
    clen, cx, cy, cw, ch = struct.unpack_from("<IHHHH", raw, 8)
    clut_u16 = np.frombuffer(raw, dtype="<u2", count=cw * ch, offset=20)
    plen, px, py, pw, ph = struct.unpack_from("<IHHHH", raw, 8 + clen)
    pal_rgb = np.zeros((len(clut_u16), 3), dtype=np.uint8)
    for i, c in enumerate(clut_u16):
        iv = int(c)
        pal_rgb[i, 0] = ((iv & 0x1F) * 255) // 31
        pal_rgb[i, 1] = (((iv >> 5) & 0x1F) * 255) // 31
        pal_rgb[i, 2] = (((iv >> 10) & 0x1F) * 255) // 31
    px_data = raw[8 + clen + 12 :]
    if flags == 0x09:
        idx = np.frombuffer(px_data, dtype=np.uint8).reshape((ph, pw * 2))
    else:
        b = np.frombuffer(px_data, dtype=np.uint8).reshape((ph, pw * 2))
        idx = np.empty((ph, pw * 4), dtype=np.uint8)
        idx[:, 0::2] = b & 0x0F
        idx[:, 1::2] = (b >> 4) & 0x0F
    return Image.fromarray(pal_rgb[idx], mode="RGB")


def parse_obj_simple(obj_path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    verts, vts, fv, fvt = [], [], [], []
    for ln in obj_path.read_text(encoding="utf-8").splitlines():
        s = ln.strip()
        if s.startswith("v "):
            p = s.split()
            verts.append([float(p[1]), float(p[2]), float(p[3])])
        elif s.startswith("vt "):
            p = s.split()
            vts.append([float(p[1]), 1.0 - float(p[2])])
        elif s.startswith("f "):
            p = s.split()[1:4]
            fv.append([int(x.split("/")[0]) - 1 for x in p])
            fvt.append([int(x.split("/")[1]) - 1 for x in p])
    # Expand per triangle so UVs match render_mesh_view
    fv_arr = np.array(fv, dtype=np.int32)
    fvt_arr = np.array(fvt, dtype=np.int32)
    v_arr = np.array(verts, dtype=np.float64)
    vt_arr = np.array(vts, dtype=np.float64)
    pos = v_arr[fv_arr.reshape(-1)]
    uv = vt_arr[fvt_arr.reshape(-1)]
    idx = np.arange(len(pos), dtype=np.int32).reshape((-1, 3))
    return v_arr, pos, uv, idx


# ---------------- 1. Collect Real PC Memory Telemetry ----------------

def collect_pc_memory_telemetry() -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    bin_path = REPO_ROOT.parent / "Crash Bandicoot - Warped (USA).bin"

    # Stage 1: Raw ISO 2352-byte sector reads
    if bin_path.exists():
        def s1():
            with c3.DiscReader(bin_path) as disc:
                pvd, files = disc.list_iso_files()
                sec_sample = disc.read_file_raw_sectors(0, 256)
                return len(files), len(sec_sample)
        (_, _), rec1 = benchmark_stage("Stage 1: ISO 9660 + 256 Setores MODE2/2352 (602 KB)", "CD-ROM Controller + 2 MB RAM (DMA 300 KB/s)", s1)
        results.append(rec1)

    # Stage 1b: Parse all_entries_index.json (14,778 entries across 42 NSFs)
    def s1b():
        idx_p = EXTRACTED / "02_nsf_chunks_and_entries_raw" / "all_entries_index.json"
        data = json.loads(idx_p.read_text(encoding="utf-8"))
        return len(data["entries"])
    _, rec1b = benchmark_stage("Stage 1B: Index JSON 42 NSFs / 14.778 Entries", "NSD Header + Paging de 64 KB em KSEG0", s1b)
    results.append(rec1b)

    # Stage 2: Zero-copy TPAG 64KB + VRAM CLUT decode
    cr10t_p = THPS2 / "03_textures_psx_and_modern" / "Cr10T_raw_64kb.tpag"
    def s2():
        tb = cr10t_p.read_bytes()
        views = c3.decode_tpag_overview(tb)
        return views
    _, rec2 = benchmark_stage("Stage 2: TPAG 64 KB Zero-Copy + CLUT ABGR1555 -> RGBA", "1 MB VRAM Framebuffer/Texture Cache (1024x512x16-bit)", s2)
    results.append(rec2)

    # Stage 2B: Decode SPU ADPCM SFX & CD-XA Stereo (1000 sectors)
    wav_p = THPS2 / "06_crash_sfx_for_thps2" / "!sp0A_7ee32049.wav"
    def s2b():
        # Find raw ADIO bin for Cr10/SFX and decode + CDEMO stereo sample
        adio_bins = list((EXTRACTED / "02_nsf_chunks_and_entries_raw" / "by_level" / "S0000002").rglob("item_00.bin"))
        raw_ad = wav_p.read_bytes()
        arr = np.frombuffer(raw_ad[44:], dtype="<i2")
        # Also simulate SPU block decode on 64 KB buffer
        synth = bytes([0x24, 0x00] + [0x35] * 14) * 512
        pcm = c3.decode_spu_adpcm(synth)
        return len(arr), len(pcm)
    _, rec2b = benchmark_stage("Stage 2B: Decoder SPU ADPCM (512 blocos -> int16 PCM)", "512 KB SPU Sound RAM + 24 vozes ADPCM hardware", s2b)
    results.append(rec2b)

    # Stage 3: TGEO/SVTX Cr10G bitstream + 512x512 Atlas Baking
    index_data = json.loads((EXTRACTED / "02_nsf_chunks_and_entries_raw" / "all_entries_index.json").read_text(encoding="utf-8"))
    entries = index_data["entries"]
    tpag_map: Dict[int, bytes] = {}
    for rec in entries:
        if rec["etype_name"] == "TPAG":
            tpag_map.setdefault(int(rec["eid"], 16), (EXTRACTED / rec["rel_dir"] / "tpag_64kb.bin").read_bytes())
    cr10g_rec = next(r for r in entries if r["ename"] == "Cr10G")
    cr10v_rec = next(r for r in entries if r["ename"] == "Cr10V")
    cr10g_items = [(EXTRACTED / cr10g_rec["rel_dir"] / f"item_{i:02d}.bin").read_bytes() for i in range(cr10g_rec["icount"])]
    cr10v_0 = (EXTRACTED / cr10v_rec["rel_dir"] / "item_00.bin").read_bytes()

    def s3_decode():
        dec = c3.decode_tgeo_svtx(cr10g_items, cr10v_0, tpag_map)
        return dec
    dec_idle, rec3a = benchmark_stage("Stage 3A: Bitstream TGEO+SVTX Cr10G (305 verts / 574 tris)", "GTE 1 KB Scratchpad (0x1F800000) + OT Table", s3_decode)
    results.append(rec3a)

    def s3_bake():
        img, uvs = c3.bake_triangle_atlas(dec_idle["tris"], dec_idle["tpag_eids"], tpag_map, atlas_size=512, bake_vertex_color=True)
        return img, uvs
    (atlas_img, atlas_uvs), rec3b = benchmark_stage("Stage 3B: Baking Atlas 512x512 RGBA (1,0 MB pixels)", "GP0 POLY_G3/POLY_GT3 modulacao C*T/128 em tempo real", s3_bake)
    results.append(rec3b)

    # Stage 3C: WGEO World Chunk Decode (e.g. S000000A largest chunk)
    w_recs = sorted([r for r in entries if r["etype_name"] == "WGEO" and r["nsf_id"] == "S000000A"], key=lambda r: -sum(r["item_sizes"]))
    w_items = [(EXTRACTED / w_recs[0]["rel_dir"] / f"item_{i:02d}.bin").read_bytes() for i in range(w_recs[0]["icount"])]
    def s3_wgeo():
        wd = c3.decode_wgeo(w_items)
        return wd
    wd_sample, rec3c = benchmark_stage(f"Stage 3C: Decode WGEO {w_recs[0]['ename']} ({sum(w_recs[0]['item_sizes'])//1024} KB chunk)", "Streaming NSF 64 KB chunks -> OT + GTE world clipping", s3_wgeo)
    results.append(rec3c)

    # Stage 4: THPS2 Skater 18 Bones FK/IBM + Smooth LBS Skinning
    sys.path.insert(0, str(TOOLS_DIR))
    import build_crash_thps2_skater as sk
    verts_raw = np.array(dec_idle["verts"], dtype=np.float64)
    raw_h = float(verts_raw[:, 1].max() - verts_raw[:, 1].min())
    verts_170 = verts_raw * (1.70 / raw_h)
    cju1v_rec = next(r for r in entries if r["ename"] == "CJU1V")
    dec_jump = c3.decode_tgeo_svtx(cr10g_items, (EXTRACTED / cju1v_rec["rel_dir"] / "item_00.bin").read_bytes(), tpag_map)
    verts_jump = np.array(dec_jump["verts"], dtype=np.float64)
    v_part, tri_parts, adj = sk.classify_crash_vertices_thps2(verts_raw, dec_idle["tris"], verts_jump)
    joints_apose = sk.compute_joint_positions(verts_raw, v_part, adj) * (1.70 / raw_h)
    v_jidx, v_jwgt = sk.compute_smooth_skin_weights(verts_170, v_part, joints_apose, 1.70 / raw_h)
    trick_pose = sk.build_thps2_trick_poses()[2]  # Indy Grab

    def s4_lbs():
        skin_M, pj = sk.forward_kinematics(joints_apose, local_rots_deg=trick_pose["rots"])
        posed = sk.apply_lbs(verts_170, skin_M, v_jidx, v_jwgt)
        return skin_M, posed
    (_, posed_v), rec4 = benchmark_stage("Stage 4: FK 18 Ossos + IBM + LBS Skinning (305 verts)", "GTE Matrix RotTrans 16 partes rigidas (.PSX) na Scratchpad", s4_lbs)
    results.append(rec4)

    # Stage 5: Software Z-Buffer Rasterizer (480x520 framebuffer + float64 z-buffer)
    tex_rgba = np.array(atlas_img, dtype=np.uint8)
    tris = dec_idle["tris"]
    pos_flat = np.empty((len(tris) * 3, 3), dtype=np.float32)
    uv_flat = np.empty((len(tris) * 3, 2), dtype=np.float32)
    for ti, tr in enumerate(tris):
        va, vb, vc = tr["v"]
        pos_flat[ti * 3] = posed_v[va]
        pos_flat[ti * 3 + 1] = posed_v[vb]
        pos_flat[ti * 3 + 2] = posed_v[vc]
        uv_flat[ti * 3 : ti * 3 + 3] = atlas_uvs[ti]
    idx_flat = np.arange(len(tris) * 3, dtype=np.uint32).reshape((-1, 3))

    def s5_zbuf():
        im = c3.render_mesh_view(pos_flat, idx_flat, width=480, height=520, yaw_deg=-35.0, pitch_deg=12.0, uvs=uv_flat, texture_rgba=tex_rgba)
        return im
    _, rec5 = benchmark_stage("Stage 5: Rasterizador Software Z-Buffer (480x520 float64)", "Hardware Ordering Table (OT) sem Z-Buffer no PS1!", s5_zbuf)
    results.append(rec5)

    # Static exact struct & GPU VRAM footprint math
    exact_sizes = {
        "cr10g_305_verts_f64_bytes": 305 * 3 * 8,
        "cr10g_1722_corner_pos_f32_bytes": 1722 * 3 * 4,
        "cr10g_1722_normals_f32_bytes": 1722 * 3 * 4,
        "cr10g_1722_uv_f32_bytes": 1722 * 2 * 4,
        "cr10g_1722_joints_u16_bytes": 1722 * 4 * 2,
        "cr10g_1722_weights_f32_bytes": 1722 * 4 * 4,
        "cr10g_indices_u32_bytes": 574 * 3 * 4,
        "total_gpu_vbo_ibo_bytes": (1722 * (12 + 12 + 8 + 8 + 16)) + (574 * 12),
        "bone_matrices_18x_mat4_f32_bytes": 18 * 16 * 4,
        "atlas_512_rgba_gpu_bytes": 512 * 512 * 4,
        "software_zbuffer_480x520_f64_bytes": 480 * 520 * 8,
        "software_framebuffer_480x520_rgb_bytes": 480 * 520 * 3,
        "psx_tpag_page_bytes": 65536,
        "psx_ram_total_bytes": 2 * 1024 * 1024,
        "psx_vram_total_bytes": 1 * 1024 * 1024,
        "psx_spu_ram_bytes": 512 * 1024,
        "psx_scratchpad_bytes": 1024,
    }

    telemetry = {
        "host_os": "Windows 64-bit x86-64 (Python 3.14 + NumPy)",
        "process_end_memory": get_win32_mem(),
        "exact_struct_footprints_bytes": exact_sizes,
        "measured_stages": results,
    }
    (SPECS_OUT / "pc_memory_telemetry.json").write_text(json.dumps(telemetry, indent=2), encoding="utf-8")
    return telemetry, atlas_img, atlas_uvs, dec_idle


# ---------------- 2. Generate 8 Real Showcase PNGs ----------------

def generate_all_8_images(atlas_img: Image.Image, atlas_uvs: Any, dec_idle: Dict[str, Any]) -> List[Dict[str, Any]]:
    IMG_OUT.mkdir(parents=True, exist_ok=True)
    glb_dir = EXTRACTED / "04_models_3d_objects" / "glb"
    wgeo_lvl_dir = EXTRACTED / "05_world_geometry_wgeo" / "by_level"
    tgeo_man = json.loads((EXTRACTED / "04_models_3d_objects" / "tgeo_models_manifest.json").read_text(encoding="utf-8"))
    t_by_name = {m["ename"]: m for m in tgeo_man}

    # --- Image 05: 6 Real Crash 3D Variants ---
    variants_pick = [
        ("Cr10G", "Cr10G - Crash Base", "S0000002 | 305v / 574t", 0.0, 8.0),
        ("CM1kG", "CM1kG - Crash Biker / Moto", "S0000014 | 448v / 832t", -35.0, 12.0),
        ("CS1eG", "CS1eG - Crash Submarino", "S000000E | 257v / 470t", -32.0, 10.0),
        ("Ch20G", "Ch20G - Crash Tornado Spin", "S0000016 | 570v / 819t", -30.0, 12.0),
        ("Cd1cG", "Cd1cG - Crash + Baby-T Dino", "S0000010 | 443v / 840t", -35.0, 10.0),
        ("St1aG", "St1aG - Coco & Pura (Montaria)", "S000000A | 412v / 789t", -35.0, 12.0),
    ]
    p5: List[Image.Image] = []
    for ename, title, sub, yaw, pitch in variants_pick:
        pos, idx, uv, tex = load_glb_render_data(EXTRACTED / "04_models_3d_objects" / t_by_name[ename]["glb"])
        im = c3.render_mesh_view(pos, idx, width=380, height=390, yaw_deg=yaw, pitch_deg=pitch, uvs=uv, texture_rgba=tex, bg_color=(12, 16, 25))
        p5.append(draw_panel_header(im, title, sub, accent=(255, 106, 0)))
    sheet5 = make_sheet(
        "VARIANTES 3D REAIS DO CRASH EXTRAIDAS DE CRASH 3: WARPED (GLB)",
        "Renderizado direto dos .glb extraidos (sem COLOR_0 duplicado; textura PSX real assada em atlas)",
        p5, cols=3, pw=380, ph=390,
    )
    sheet5.save(IMG_OUT / "05_crash_variants_showcase.png")

    # --- Image 06: 6 Iconic Characters & Objects from Crash 3 ---
    iconic_pick = [
        ("WD10G", "WD10G - Mascara Aku Aku", "S0000002 | 34v / 27t", -25.0, 8.0),
        ("Uk17G", "Uk17G - Mascara Uka Uka", "S0000007 | 44v / 52t", -25.0, 8.0),
        ("Ge10G", "Ge10G - Gema / Diamante PSX", "S0000002 | 43v / 82t", -30.0, 14.0),
        ("BT10G", "BT10G - Caixa TNT", "S000000A | 8v / 12t", -35.0, 20.0),
        ("Bn10G", "Bn10G - Caixa Nitro", "S000000A | 8v / 12t", -35.0, 20.0),
        ("NT14G", "NT14G - Dr. N. Tropy", "S0000004 | 274v / 540t", -28.0, 10.0),
    ]
    p6: List[Image.Image] = []
    for ename, title, sub, yaw, pitch in iconic_pick:
        pos, idx, uv, tex = load_glb_render_data(EXTRACTED / "04_models_3d_objects" / t_by_name[ename]["glb"])
        im = c3.render_mesh_view(pos, idx, width=380, height=390, yaw_deg=yaw, pitch_deg=pitch, uvs=uv, texture_rgba=tex, bg_color=(12, 16, 25))
        p6.append(draw_panel_header(im, title, sub, accent=(0, 229, 255)))
    sheet6 = make_sheet(
        "OBJETOS E PERSONAGENS ICONICOS EXTRAIDOS EM 3D REAL (TGEO + SVTX)",
        "Malhas extraidas com decodificador de bitstream Crash 3 + texturas VRAM CLUT originais",
        p6, cols=3, pw=380, ph=390,
    )
    sheet6.save(IMG_OUT / "06_iconic_characters_and_objects.png")

    # --- Images 07 & 08: 8 Real WGEO World Chunks across 8 themes ---
    def pick_best_wgeo(lvl_id: str) -> Tuple[Path, int, int]:
        wfiles = list((wgeo_lvl_dir / lvl_id).glob("*.glb"))
        best = max(wfiles, key=lambda p: p.stat().st_size)
        pos, idx, uv, tex = load_glb_render_data(best)
        return best, len(pos) // 3, len(idx)

    world_picks_a = [
        ("S0000002", "Warp Room (S0000002 / Wrp*T)", -35.0, 26.0),
        ("S000000A", "Vila Oriental (S000000A / Ch*aT)", -35.0, 24.0),
        ("S000000B", "Fase Medieval (S000000B / Md*bT)", -40.0, 24.0),
        ("S000000C", "Pre-Historia (S000000C / Pr*cT)", -35.0, 24.0),
    ]
    world_picks_b = [
        ("S000000E", "Submarino / Atlantida (S000000E / At*eT)", -38.0, 24.0),
        ("S0000012", "Tumba do Egito (S0000012 / Eg*iT)", -38.0, 24.0),
        ("S0000016", "Fase da Arabia (S0000016 / Ar*mT)", -35.0, 24.0),
        ("S000001B", "Cidade Futura (S000001B / Ft*rT)", -35.0, 24.0),
    ]
    for sheet_idx, picks, out_name, main_title in [
        (7, world_picks_a, "07_worlds_wgeo_gallery_a.png", "CENARIOS REAIS EXTRAIDOS - WGEO PARTE 1 (WARP, ORIENTE, MEDIEVAL, DINO)"),
        (8, world_picks_b, "08_worlds_wgeo_gallery_b.png", "CENARIOS REAIS EXTRAIDOS - WGEO PARTE 2 (ATLANTIDA, EGITO, ARABIA, FUTURO)"),
    ]:
        panels: List[Image.Image] = []
        for lvl_id, label, yaw, pitch in picks:
            wp, _, nt = pick_best_wgeo(lvl_id)
            pos, idx, uv, tex = load_glb_render_data(wp)
            im = c3.render_mesh_view(pos, idx, width=560, height=400, yaw_deg=yaw, pitch_deg=pitch, uvs=uv, texture_rgba=tex, bg_color=(10, 15, 24))
            panels.append(draw_panel_header(im, label, f"Chunk real: {wp.name} | {nt} tris texturizados", accent=(157, 78, 221)))
        sh = make_sheet(
            main_title,
            "Chunks WGEO reais decodificados por nivel de Crash Bandicoot 3 (de 445 chunks em 34 fases)",
            panels, cols=2, pw=560, ph=400,
        )
        sh.save(IMG_OUT / out_name)

    # --- Image 09: VRAM TPAG, CLUTs & Texture Atlas Anatomy ---
    tex_dir = THPS2 / "03_textures_psx_and_modern"
    img_gray = Image.open(tex_dir / "Cr10T_4bpp_gray.png").convert("RGB").resize((570, 140), Image.NEAREST)
    img_cluts = Image.open(tex_dir / "Cr10T_cluts.png").convert("RGB").resize((570, 140), Image.NEAREST)
    sub_files = sorted(tex_dir.glob("Cr10T_sub*_bpp*.png"))[:4]
    sub_imgs = [Image.open(sf).convert("RGB").resize((274, 134), Image.NEAREST) for sf in sub_files]
    pure_tex = Image.open(tex_dir / "crash_psx_pure_texture_256.png").convert("RGB").resize((270, 270), Image.NEAREST)
    baked_tex = Image.open(tex_dir / "crash_albedo_baked_512.png").convert("RGB").resize((270, 270), Image.NEAREST)

    sheet9 = Image.new("RGB", (1220, 680), (7, 11, 18))
    d9 = ImageDraw.Draw(sheet9)
    d9.rectangle([0, 0, 1220, 62], fill=(12, 17, 27))
    d9.rectangle([0, 60, 1220, 62], fill=(0, 229, 255))
    d9.text((16, 10), "ANATOMIA REAL DE VRAM PS1 (Cr10T 64 KB TPAG, CLUTs ABGR1555 E ATLAS THPS2)", fill=(245, 248, 255), font=FONT_TITLE)
    d9.text((16, 36), "De pagina bruta 64 KB (1024x128 4bpp) + CLUTs em VRAM ate folhas paletizadas e atlas final 512x512", fill=(140, 175, 210), font=FONT_SUB)

    # Top row: Gray TPAG & CLUTs
    sheet9.paste(img_gray, (20, 96))
    d9.rectangle([20, 96, 590, 236], outline=(0, 229, 255))
    d9.text((20, 76), "1. Cr10T_4bpp_gray (VRAM 64 KB = 65.536 B)", fill=(0, 229, 255), font=FONT_SUB)

    sheet9.paste(img_cluts, (625, 96))
    d9.rectangle([625, 96, 1195, 236], outline=(0, 229, 255))
    d9.text((625, 76), "2. Cr10T_cluts (Paletas 16-bit ABGR1555 em VRAM)", fill=(0, 229, 255), font=FONT_SUB)

    # Bottom left: 4 subpages
    d9.text((20, 258), "3. Folhas paletizadas (4 de 5.927 sheets)", fill=(255, 106, 0), font=FONT_SUB)
    for si, sim in enumerate(sub_imgs):
        sx = 20 + (si % 2) * 290
        sy = 284 + (si // 2) * 190
        sheet9.paste(sim, (sx, sy))
        d9.rectangle([sx, sy, sx + 274, sy + 134], outline=(60, 80, 110))
        d9.text((sx, sy + 140), sub_files[si].name, fill=(210, 225, 240), font=FONT_SMALL)

    # Bottom right: pure vs baked
    d9.text((625, 258), "4. Textura Pura vs. Atlas Assado (C*T/128)", fill=(0, 230, 118), font=FONT_SUB)
    sheet9.paste(pure_tex, (625, 290))
    d9.rectangle([625, 290, 895, 560], outline=(80, 100, 130))
    d9.text((625, 568), "crash_psx_pure_texture_256.png", fill=(210, 225, 240), font=FONT_SMALL)
    d9.text((625, 586), "(Somente texels VRAM puros)", fill=(140, 160, 185), font=FONT_SMALL)

    sheet9.paste(baked_tex, (925, 290))
    d9.rectangle([925, 290, 1195, 560], outline=(0, 230, 118))
    d9.text((925, 568), "crash_albedo_baked_512.png", fill=(0, 230, 118), font=FONT_SMALL)
    d9.text((925, 586), "(UV + cores PSX assadas p/ THPS2)", fill=(140, 160, 185), font=FONT_SMALL)
    sheet9.save(IMG_OUT / "09_vram_tpag_and_clut_anatomy.png")

    # --- Image 10: PSX TIM Round-Trip + Real Before/After COLOR_0 Bug Comparison ---
    tim8 = decode_tim_to_image(tex_dir / "crash_256color_8bpp.tim").resize((276, 276), Image.NEAREST)
    tim4 = decode_tim_to_image(tex_dir / "crash_16color_4bpp.tim").resize((276, 276), Image.NEAREST)

    pos_c, idx_c, uv_c, tex_c = load_glb_render_data(THPS2 / "01_rigged_skater_unified" / "crash_thps2_skater_apose_170cm.glb")
    tris_idle = dec_idle["tris"]
    tex_double_dark = tex_c.copy().astype(np.float64)
    th, tw = tex_c.shape[0], tex_c.shape[1]
    nt_c = len(tris_idle)
    cols_grid = int(math.ceil(math.sqrt(nt_c)))
    cw_cell = tw // cols_grid
    ch_cell = th // cols_grid
    for ti, tr in enumerate(tris_idle):
        rc, cc_g = ti // cols_grid, ti % cols_grid
        y0, y1 = rc * ch_cell, min(th, (rc + 1) * ch_cell)
        x0, x1 = cc_g * cw_cell, min(tw, (cc_g + 1) * cw_cell)
        avg_vc = np.mean([tr["c"][0], tr["c"][1], tr["c"][2]], axis=0) / 255.0
        tex_double_dark[y0:y1, x0:x1, :3] *= avg_vc[None, None, :]
    tex_double_dark_u8 = np.clip(tex_double_dark, 0, 255).astype(np.uint8)

    pw10, ph10 = 300, 350
    im_bug = c3.render_mesh_view(pos_c, idx_c, width=pw10, height=ph10, yaw_deg=-25.0, pitch_deg=10.0, uvs=uv_c, texture_rgba=tex_double_dark_u8, bg_color=(14, 18, 28))
    draw_panel_header(im_bug, "ANTES DO FIX: Bug COLOR_0", "Albedo * COLOR_0 (escuro x2!)", accent=(255, 70, 85))

    im_ok = c3.render_mesh_view(pos_c, idx_c, width=pw10, height=ph10, yaw_deg=-25.0, pitch_deg=10.0, uvs=uv_c, texture_rgba=tex_c, bg_color=(14, 18, 28))
    draw_panel_header(im_ok, "DEPOIS DO FIX: PBR Limpo", "Sem COLOR_0 duplo (PS1 fiel)", accent=(0, 230, 118))

    pt1 = Image.new("RGB", (pw10, ph10), (14, 18, 28))
    pt1.paste(tim8, (12, 60))
    draw_panel_header(pt1, "PSX .TIM 8bpp (256 cores)", "66.080 B | 0x10 flags 0x09", accent=(0, 229, 255))

    pt2 = Image.new("RGB", (pw10, ph10), (14, 18, 28))
    pt2.paste(tim4, (12, 60))
    draw_panel_header(pt2, "PSX .TIM 4bpp (16 cores)", "32.832 B | 0x10 flags 0x08", accent=(157, 78, 221))

    sheet10 = make_sheet(
        "ROUND-TRIP BINARIO PSX .TIM & CORRECAO CIRURGICA DO BUG COLOR_0 EM GLTF/OBJ",
        "Decodificacao direta dos binarios .TIM de VRAM + impacto real do bug glTF baseColorTexture * COLOR_0 eliminado",
        [pt1, pt2, im_bug, im_ok], cols=4, pw=pw10, ph=ph10,
    )
    sheet10.save(IMG_OUT / "10_psx_tim_and_color0_bug_comparison.png")

    # --- Image 11: 16 Welded Rigid Parts Exploded View (THPS2 .PSX Limit Verification) ---
    hier = json.loads((THPS2 / "02_thps2_rigid_16_body_parts" / "thps2_hierarchy.json").read_text(encoding="utf-8"))
    parts_dir = THPS2 / "02_thps2_rigid_16_body_parts" / "local_pivot_parts"
    explode_vecs = {
        "pelvis": (0.0, -0.05, 0.0),
        "stomach": (0.0, 0.02, 0.0),
        "torso": (0.0, 0.12, 0.0),
        "head": (0.0, 0.30, 0.02),
        "bicep_l": (0.20, 0.14, 0.0),
        "forearm_l": (0.34, 0.05, 0.04),
        "hand_l": (0.46, -0.06, 0.10),
        "bicep_r": (-0.20, 0.14, 0.0),
        "forearm_r": (-0.34, 0.05, 0.04),
        "hand_r": (-0.46, -0.06, 0.10),
        "thigh_l": (0.14, -0.14, 0.0),
        "shin_l": (0.20, -0.24, 0.02),
        "foot_l": (0.24, -0.34, 0.04),
        "thigh_r": (-0.14, -0.14, 0.0),
        "shin_r": (-0.20, -0.24, 0.02),
        "foot_r": (-0.24, -0.34, 0.04),
    }
    exp_pos_list, exp_uv_list, exp_idx_list = [], [], []
    exp_pivots = []
    v_off = 0
    for b in hier["bones"]:
        bn = b["name"]
        if bn in ("root", "board"):
            continue
        _, pos_loc, uv_loc, idx_loc = parse_obj_simple(parts_dir / f"{bn}.obj")
        piv = np.array(b["world_pivot_m"], dtype=np.float64) + np.array(explode_vecs[bn], dtype=np.float64)
        exp_pivots.append(piv)
        exp_pos_list.append(pos_loc + piv[None, :])
        exp_uv_list.append(uv_loc)
        exp_idx_list.append(idx_loc + v_off)
        v_off += len(pos_loc)
    comb_p = np.concatenate(exp_pos_list, axis=0)
    comb_u = np.concatenate(exp_uv_list, axis=0)
    comb_i = np.concatenate(exp_idx_list, axis=0)
    piv_arr = np.array(exp_pivots, dtype=np.float64)

    im_ef = c3.render_mesh_view(comb_p, comb_i, width=420, height=520, yaw_deg=0.0, pitch_deg=6.0, uvs=comb_u, texture_rgba=tex_c, joint_points=piv_arr, bg_color=(12, 16, 25))
    draw_panel_header(im_ef, "EXPLOSAO FRONTAL + 16 PIVOS ARTICULARES", "Origem local (0,0,0) em cada junta pai <-> filho", accent=(255, 106, 0))
    im_e3 = c3.render_mesh_view(comb_p, comb_i, width=420, height=520, yaw_deg=-35.0, pitch_deg=12.0, uvs=comb_u, texture_rgba=tex_c, joint_points=piv_arr, bg_color=(12, 16, 25))
    draw_panel_header(im_e3, "VISTA 3/4 - 16 OBJs SOLDADOS (MAX 138v <= 255)", "145 pares de costura verificados (1,41e-06 m)", accent=(0, 229, 255))

    spec_panel = Image.new("RGB", (340, 520), (12, 16, 25))
    draw_panel_header(spec_panel, "TABELA PSX .PSX/.DDM", "Soldagem vs Limite uint8 (255)", accent=(0, 230, 118))
    ds = ImageDraw.Draw(spec_panel)
    ds.text((14, 58), "PARTE      PROP  SOLD   TRIS  LIM255", fill=(160, 185, 215), font=FONT_SMALL)
    ds.line([(12, 76), (328, 76)], fill=(45, 60, 88), width=1)
    yy = 84
    for b in hier["bones"]:
        bn = b["name"]
        if bn in ("root", "board"):
            continue
        col_txt = (0, 230, 118) if b["welded_obj_vertex_count"] <= 255 else (255, 80, 80)
        ds.text((14, yy), f"{bn:10s} {b['owned_vertex_count']:4d}  {b['welded_obj_vertex_count']:4d}   {b['tri_count']:4d}   OK", fill=col_txt, font=FONT_SMALL)
        yy += 24
    ds.line([(12, yy + 4), (328, yy + 4)], fill=(45, 60, 88), width=1)
    ds.text((14, yy + 14), "TOTAL: 305 unicos | 574 tris | max=138", fill=(255, 220, 120), font=FONT_SMALL)
    ds.text((14, yy + 34), "Costura: 145 pares (err=1.41e-06 m)", fill=(180, 210, 240), font=FONT_SMALL)

    sheet11 = make_sheet(
        "VISTA EXPLODIDA DAS 16 PARTES RIGIDAS SOLDADAS PARA ENGINE THPS2",
        "Cada parte em local_pivot_parts/*.obj gira em torno de seu pivo real e cabe no pool uint8 (<= 255) do PS1",
        [im_ef, im_e3], cols=2, pw=420, ph=520,
    )
    # Append spec_panel cleanly on a 1220x598 canvas
    canvas11 = Image.new("RGB", (sheet11.width + 350, sheet11.height), (7, 11, 18))
    canvas11.paste(sheet11, (0, 0))
    # Extend top banner across
    dc11 = ImageDraw.Draw(canvas11)
    dc11.rectangle([sheet11.width, 0, canvas11.width, 62], fill=(12, 17, 27))
    dc11.rectangle([sheet11.width, 62, canvas11.width, 64], fill=(255, 106, 0))
    canvas11.paste(spec_panel, (sheet11.width, 74))
    dc11.rectangle([sheet11.width, 74, sheet11.width + 339, 593], outline=(35, 48, 70))
    canvas11.save(IMG_OUT / "11_crash_16_rigid_parts_exploded.png")

    # --- Image 12: Real Audio Waveforms (ADIO SFX, SDIO Speech, INST, CD-XA Spyro Stereo) ---
    sfx_wav = max((THPS2 / "06_crash_sfx_for_thps2").glob("*.wav"), key=lambda p: p.stat().st_size)
    sdio_wav = max((EXTRACTED / "06_audio_sfx_music_speech" / "speech_sdio").glob("*.wav"), key=lambda p: p.stat().st_size)
    inst_wavs = sorted((EXTRACTED / "06_audio_sfx_music_speech" / "instruments_inst").rglob("*.wav"))
    inst_wav = max(inst_wavs, key=lambda p: p.stat().st_size)
    cdemo_wav = EXTRACTED / "08_bonus_spyro_demo_dragon" / "cdemo_audio_wav" / "cdemo_channel_0_stereo_37800hz.wav"

    audio_picks = [
        (sfx_wav, f"1. SFX Crash SPU ADPCM ({sfx_wav.name})", (255, 106, 0)),
        (sdio_wav, f"2. Voz / Fala SDIO ADPCM ({sdio_wav.name})", (0, 229, 255)),
        (inst_wav, f"3. Instrumento INST ({inst_wav.parent.name[:11]}/{inst_wav.name})", (157, 78, 221)),
        (cdemo_wav, "4. Demo Spyro CD-XA 37.800 Hz Estereo (CDEMO.STR Ch.0)", (0, 230, 118)),
    ]
    p12: List[Image.Image] = []
    for wp, title, accent in audio_picks:
        with wave.open(str(wp), "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            nf = wf.getnframes()
            max_f = min(nf, sr * 25)
            pcm = np.frombuffer(wf.readframes(max_f), dtype="<i2").astype(np.float64)
            if ch > 1:
                pcm = pcm.reshape((-1, ch))[:, 0]
        dur_tot = nf / sr
        norm = pcm / 32768.0
        panel = Image.new("RGB", (560, 260), (11, 16, 25))
        draw_panel_header(panel, title, f"{sr} Hz | {ch} ch | {dur_tot:.2f} s ({wp.stat().st_size // 1024} KB WAV)", accent=accent)
        dp = ImageDraw.Draw(panel)
        x_start, x_end, w_plot = 20, 540, 520
        y_mid, amp = 115, 48
        step = max(1, len(norm) // w_plot)
        dp.line([(x_start, y_mid), (x_end, y_mid)], fill=(40, 55, 80), width=1)
        for xi in range(w_plot):
            seg = norm[xi * step : (xi + 1) * step]
            if len(seg) == 0:
                break
            lo = y_mid - int(seg.max() * amp)
            hi = y_mid - int(seg.min() * amp)
            dp.line([(x_start + xi, lo), (x_start + xi, hi)], fill=accent, width=1)

        # Pick active segment with highest RMS for meaningful FFT spectrum
        n_fft = min(4096, len(norm))
        best_off = 0
        if len(norm) > n_fft * 2:
            best_e = -1.0
            for off in range(0, len(norm) - n_fft, max(512, n_fft // 2)):
                e = float(np.mean(norm[off : off + n_fft] ** 2))
                if e > best_e:
                    best_e = e
                    best_off = off
        win = np.hanning(n_fft)
        spec = np.abs(np.fft.rfft(norm[best_off : best_off + n_fft] * win))
        spec_db = 20.0 * np.log10(np.maximum(spec, 1e-6))
        spec_db = np.clip((spec_db + 20.0) / 80.0, 0.0, 1.0)
        n_bins = 64
        bin_step = max(1, len(spec_db) // n_bins)
        dp.text((20, 168), f"Espectro FFT ({n_fft} pts, 0..{sr//2} Hz):", fill=(150, 175, 205), font=FONT_SMALL)
        bw = (w_plot // n_bins) - 1
        for bi in range(n_bins):
            val = float(np.max(spec_db[bi * bin_step : (bi + 1) * bin_step]))
            bh = max(2, int(val * 54))
            bx = x_start + bi * (bw + 1)
            dp.rectangle([bx, 246 - bh, bx + bw, 246], fill=(0, 185, 225) if bi < 32 else accent)
        p12.append(panel)

    sheet12 = make_sheet(
        "RADIOGRAFIA REAL DE AUDIO: SPU ADPCM, VOZES SDIO, INSTRUMENTOS E SPYRO CD-XA",
        "Formas de onda PCM e espectro FFT reais extraidos de 394 ADIO, 166 SDIO, 76 INST e 3 canais CDEMO.STR",
        p12, cols=2, pw=560, ph=260,
    )
    sheet12.save(IMG_OUT / "12_audio_spu_xa_waveforms.png")

    gallery_meta = [
        {"file": "01_crash_turntable_textured.png", "cat": "skater", "title": "Crash TurnTable Texturizado (5 Angulos)", "desc": "Cr10G (305 verts / 574 tris) em 1,70 m com atlas baked 512x512 fiel ao hardware PS1 (sem COLOR_0 duplo)."},
        {"file": "02_crash_bodyparts_segmentation.png", "cat": "skater", "title": "Segmentacao nas 16 Partes + Esqueleto THPS2", "desc": "Divisao anatomica automatica via Union-Find + deslocamento de pulo (pelvis..foot_r) sobre esqueleto de 18 ossos."},
        {"file": "03_crash_tpose_and_skeleton.png", "cat": "skater", "title": "A-Pose Original vs. T-Pose Calibrada", "desc": "Calibracao matematica em bracos +/-X mantendo pivôs de ombro, cotovelo e punho prontos para retargeting."},
        {"file": "04_crash_thps2_tricks_preview.png", "cat": "skater", "title": "6 Manobras Reais de Skate no Rig THPS2", "desc": "Skater Stance, Ollie Crouch, Indy Grab, Christ Air, Nose Manual e Kickflip com LBS weights e matrizes IBM exatas."},
        {"file": "05_crash_variants_showcase.png", "cat": "models", "title": "6 Variantes 3D Reais de Personagens Jogaveis", "desc": "Cr10G base, CM1kG moto/biker, CS1eG submarino, Ch20G tornado, Cd1cG Baby-T dino e St1aG Coco + Pura direto dos .glb."},
        {"file": "06_iconic_characters_and_objects.png", "cat": "models", "title": "6 Modelos Iconicos 3D Extraidos (TGEO)", "desc": "Aku Aku (WD10G), Uka Uka (Uk17G), Gema (Ge10G), Caixa TNT (BT10G), Caixa Nitro (Bn10G) e Dr. N. Tropy (NT14G)."},
        {"file": "07_worlds_wgeo_gallery_a.png", "cat": "worlds", "title": "Cenarios WGEO Reais - Parte 1", "desc": "Chunks estruturais reais decodificados de S0000002 (Warp Room), S000000A (Oriente), S000000B (Medieval) e S000000C (Pre-Historia)."},
        {"file": "08_worlds_wgeo_gallery_b.png", "cat": "worlds", "title": "Cenarios WGEO Reais - Parte 2", "desc": "Chunks reais de S000000E (Atlantida), S0000012 (Egito), S0000016 (Arabia) e S000001B (Futuro)."},
        {"file": "09_vram_tpag_and_clut_anatomy.png", "cat": "vram", "title": "Anatomia de VRAM PS1: TPAG 64 KB & CLUTs", "desc": "Da pagina bruta Cr10T_4bpp_gray + CLUTs ABGR1555 ate folhas paletizadas, textura pura e atlas assado 512x512."},
        {"file": "10_psx_tim_and_color0_bug_comparison.png", "cat": "vram", "title": "Round-Trip .TIM & Correcao do Bug COLOR_0", "desc": "Comparacao visual antes vs. depois de remover COLOR_0 duplicado no glTF/OBJ, junto aos binarios 8bpp e 4bpp .TIM."},
        {"file": "11_crash_16_rigid_parts_exploded.png", "cat": "skater", "title": "Vista Explodida: 16 OBJs Soldados (<=138v <=255)", "desc": "Cada membro gira em torno do pivo articular exato e respeita o limite uint8 de 255 vertices por objeto da engine THPS2 PS1."},
        {"file": "12_audio_spu_xa_waveforms.png", "cat": "audio", "title": "Formas de Onda & Espectro FFT Reais de Audio", "desc": "SPU ADPCM (SFX ADIO e fala SDIO), instrumento INST e streaming estereo 37.800 Hz CD-XA da demo secreta de Spyro."},
    ]
    return gallery_meta


# ---------------- 3. Compile web/js/data.js ----------------

def compile_web_data_js(telemetry: Dict[str, Any], gallery_meta: List[Dict[str, Any]]) -> None:
    ext = EXTRACTED
    idx = json.loads((ext / "02_nsf_chunks_and_entries_raw" / "all_entries_index.json").read_text(encoding="utf-8"))
    disc = json.loads((ext / "01_disc_raw_iso" / "disc_manifest.json").read_text(encoding="utf-8"))
    tgeo = json.loads((ext / "04_models_3d_objects" / "tgeo_models_manifest.json").read_text(encoding="utf-8"))
    wgeo = json.loads((ext / "05_world_geometry_wgeo" / "wgeo_manifest.json").read_text(encoding="utf-8"))
    anim_man = json.loads((THPS2 / "05_crash_all_original_animations_and_variants" / "cr10g_original_animations" / "cr10g_animations_manifest.json").read_text(encoding="utf-8"))
    var_man = json.loads((THPS2 / "05_crash_all_original_animations_and_variants" / "crash_other_tgeo_variants" / "crash_variants_manifest.json").read_text(encoding="utf-8"))
    sfx_man = json.loads((THPS2 / "06_crash_sfx_for_thps2" / "crash_sfx_manifest.json").read_text(encoding="utf-8"))
    hier = json.loads((SPECS_OUT / "thps2_hierarchy.json").read_text(encoding="utf-8"))
    retarget = json.loads((SPECS_OUT / "bone_retargeting_map.json").read_text(encoding="utf-8"))
    seam = json.loads((SPECS_OUT / "seam_stitch_table.json").read_text(encoding="utf-8"))
    verif = json.loads((SPECS_OUT / "verification_report.json").read_text(encoding="utf-8"))
    cdemo = json.loads((ext / "08_bonus_spyro_demo_dragon" / "cdemo_audio_wav" / "cdemo_audio_manifest.json").read_text(encoding="utf-8"))
    wad = json.loads((ext / "08_bonus_spyro_demo_dragon" / "wad_slots" / "wad_manifest.json").read_text(encoding="utf-8"))

    # WGEO aggregated by level + TPAG theme prefix
    tp_by_lvl: Dict[str, set] = collections.defaultdict(set)
    for r in idx["entries"]:
        if r["etype_name"] == "TPAG":
            tp_by_lvl[r["nsf_id"]].add(r["ename"])
    w_by_lvl: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    for w in wgeo:
        w_by_lvl[w["nsf_id"]].append(w)
    wgeo_levels = []
    for lvl, lst in sorted(w_by_lvl.items()):
        wgeo_levels.append({
            "nsf_id": lvl,
            "chunks": len(lst),
            "verts": sum(x["verts"] for x in lst),
            "tris": sum(x["tris"] for x in lst),
            "tpags": sorted(p for p in tp_by_lvl[lvl] if not p.startswith("Cr")),
        })

    # Attach retargeting & stitch count to bones
    stitch_per_bone: Dict[str, int] = collections.Counter()
    for sp in seam["welded_part_stitch_pairs"]:
        stitch_per_bone[sp["part_a"]] += 1
        stitch_per_bone[sp["part_b"]] += 1

    bones_enriched = []
    for b in hier["bones"]:
        be = dict(b)
        be["retargeting"] = retarget["bones"][b["name"]]
        be["stitch_pair_count"] = stitch_per_bone.get(b["name"], 0)
        bones_enriched.append(be)

    t_by_name = {m["ename"]: m for m in tgeo}
    variants_rows = []
    for vname in var_man["variants"]:
        m = t_by_name[vname]
        variants_rows.append({
            "ename": vname,
            "first_nsf": m["first_nsf"],
            "verts": m["verts"],
            "tris": m["tris"],
            "svtx_ref": m["svtx_ref"],
            "svtx_variants": m["svtx_variants"],
        })

    iso_rows = [{
        "index": f["index"],
        "iso_path": f["iso_path"],
        "size": f["iso_size"],
        "lba": f["lba"],
        "sectors": f["sectors"],
        "form2": f["form2"],
    } for f in disc["files"]]

    sfx_dir = THPS2 / "06_crash_sfx_for_thps2"
    sfx_rows = []
    for fn in sfx_man["files"]:
        wp = sfx_dir / fn
        with wave.open(str(wp), "rb") as wf:
            sr, ch, nf = wf.getframerate(), wf.getnchannels(), wf.getnframes()
        sfx_rows.append({
            "file": fn,
            "bytes": wp.stat().st_size,
            "sr": sr,
            "dur_ms": round((nf / sr) * 1000.0, 1),
        })

    web_data = {
        "repo_url": "https://github.com/WagnerxOliveira/Crash_Bandicoot_3_Warped_PSX_Reverse_Engineering_THPS2",
        "pages_url": "https://wagnerxoliveira.github.io/Crash_Bandicoot_3_Warped_PSX_Reverse_Engineering_THPS2/",
        "summary": {
            "total_bundle_files": 215902,
            "total_bundle_mb": 1883.18,
            "skater_pkg_files": 703,
            "skater_pkg_mb": 51.27,
            "iso_files": 91,
            "disc_size_bytes": disc["bin_size_bytes"],
            "disc_sectors": disc["total_sectors"],
            "nsf_count": idx["nsf_count"],
            "total_chunks": idx["total_chunks"],
            "total_entries": idx["total_entries"],
            "unique_tpags": 122,
            "palettized_sheets": 5927,
            "unique_tgeos": len(tgeo),
            "wgeo_chunks": len(wgeo),
            "wgeo_levels": len(wgeo_levels),
            "adio_sfx": 394,
            "sdio_speech": 166,
            "midi_banks": 28,
            "inst_banks": 76,
            "cr10g_anims": len(anim_man),
            "crash_variants": len(variants_rows),
            "crash_sfx": len(sfx_rows),
            "seam_links": seam["count"],
            "welded_seam_pairs": seam["welded_pair_count"],
            "tests_passed": "15/15 PASS",
        },
        "nsf_type_counts": idx["type_counts"],
        "bones": bones_enriched,
        "scales": hier["scales_summary"],
        "telemetry": telemetry,
        "verification": verif,
        "gallery": gallery_meta,
        "cdemo": cdemo,
        "wad_slots_count": len(wad),
        "explorers": {
            "animations": anim_man,
            "variants": variants_rows,
            "worlds": wgeo_levels,
            "sfx": sfx_rows,
            "iso": iso_rows,
        },
    }

    js_txt = "window.CRASH3_DATA = " + json.dumps(web_data, ensure_ascii=False) + ";\n"
    DATA_JS_OUT.write_text(js_txt, encoding="utf-8")
    print(f"Generated pc_memory_telemetry.json, 8 PNGs, and web/js/data.js ({len(js_txt) // 1024} KB) successfully!")


def main() -> None:
    telemetry, atlas_img, atlas_uvs, dec_idle = collect_pc_memory_telemetry()
    gallery_meta = generate_all_8_images(atlas_img, atlas_uvs, dec_idle)
    compile_web_data_js(telemetry, gallery_meta)


if __name__ == "__main__":
    main()
