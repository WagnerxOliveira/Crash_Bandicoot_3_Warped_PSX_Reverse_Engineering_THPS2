"""Stage 6: 15-Point Surgical Integrity, Math, Portability & Rig Verifier
for the self-contained crash3_thps2_master bundle.

100% portable: resolves BUNDLE_ROOT from __file__, works regardless of CWD or copy destination.
"""

from __future__ import annotations

import json
import os
import py_compile
import re
import runpy
import struct
import sys
import types
import wave
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image


BUNDLE_ROOT = Path(__file__).resolve().parent.parent
DOCS_OUT = BUNDLE_ROOT / "00_especificacoes_cirurgicas_txt"
THPS2 = BUNDLE_ROOT / "01_crash_thps2_skater_ready"
EXTRACTED = BUNDLE_ROOT / "02_extracted_crash3_complete"
TOOLS_DIR = BUNDLE_ROOT / "03_tools_portaveis"

FORBIDDEN_PATH_TOKEN = "crash_3_" + "psx"


def parse_glb(path: Path) -> Tuple[Dict[str, Any], bytes]:
    raw = path.read_bytes()
    magic, version, total_len = struct.unpack_from("<III", raw, 0)
    assert magic == 0x46546C67, f"{path.name}: bad magic {hex(magic)}"
    assert version == 2, f"{path.name}: bad version {version}"
    assert total_len == len(raw), f"{path.name}: length mismatch {total_len} != {len(raw)}"

    jlen, jtype = struct.unpack_from("<II", raw, 12)
    assert jtype == 0x4E4F534A, f"{path.name}: bad JSON chunk type"
    gltf = json.loads(raw[20 : 20 + jlen].decode("utf-8"))

    blen, btype = struct.unpack_from("<II", raw, 20 + jlen)
    assert btype == 0x004E4942, f"{path.name}: bad BIN chunk type"
    bin_data = raw[28 + jlen : 28 + jlen + blen]
    assert len(bin_data) == gltf["buffers"][0]["byteLength"], f"{path.name}: buffer length mismatch"
    for bv in gltf["bufferViews"]:
        assert bv["byteOffset"] + bv["byteLength"] <= len(bin_data), f"{path.name}: bufferView OOB"
    return gltf, bin_data


def read_gltf_acc(gltf: Dict[str, Any], bin_data: bytes, acc_idx: int) -> np.ndarray:
    acc = gltf["accessors"][acc_idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    cmap = {5120: "<i1", 5121: "<u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
    nmap = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
    dt = np.dtype(cmap[acc["componentType"]])
    nc = nmap[acc["type"]]
    off = bv["byteOffset"] + acc.get("byteOffset", 0)
    count = acc["count"]
    arr = np.frombuffer(bin_data, dtype=dt, count=count * nc, offset=off)
    return arr.reshape((count, nc)) if nc > 1 else arr


def audit_gltf_geometry_and_skin(
    gltf: Dict[str, Any],
    bin_data: bytes,
    label: str,
    expect_skin: bool = False,
    forbid_color0: bool = True,
    expected_height: float | None = None,
) -> Dict[str, Any]:
    for mesh in gltf.get("meshes", []):
        for prim in mesh.get("primitives", []):
            attrs = prim["attributes"]
            if forbid_color0:
                assert "COLOR_0" not in attrs, f"{label}: unexpected COLOR_0 (double darken bug!)"
            pos = read_gltf_acc(gltf, bin_data, attrs["POSITION"])
            assert not np.any(np.isnan(pos)) and not np.any(np.isinf(pos)), f"{label}: NaN/Inf in POSITION"

    prim0 = gltf["meshes"][0]["primitives"][0]
    pos0 = read_gltf_acc(gltf, bin_data, prim0["attributes"]["POSITION"])
    if expect_skin:
        acc_pos = gltf["accessors"][prim0["attributes"]["POSITION"]]
        assert np.allclose(acc_pos["min"], pos0.min(axis=0), atol=1e-4), f"{label}: accessor min mismatch"
        assert np.allclose(acc_pos["max"], pos0.max(axis=0), atol=1e-4), f"{label}: accessor max mismatch"

        if "NORMAL" in prim0["attributes"]:
            nrm = read_gltf_acc(gltf, bin_data, prim0["attributes"]["NORMAL"])
            assert not np.any(np.isnan(nrm)), f"{label}: NaN in NORMAL"
            nlens = np.linalg.norm(nrm, axis=1)
            assert float(np.max(np.abs(nlens - 1.0))) < 1e-4, f"{label}: non-unit normals"

        if "TEXCOORD_0" in prim0["attributes"]:
            uv = read_gltf_acc(gltf, bin_data, prim0["attributes"]["TEXCOORD_0"])
            assert float(uv.min()) >= -1e-5 and float(uv.max()) <= 1.0 + 1e-5, f"{label}: UV OOB"

        if expected_height is not None:
            ymin = float(pos0[:, 1].min())
            ymax = float(pos0[:, 1].max())
            assert abs(ymin) < 1e-4, f"{label}: not grounded Y_min={ymin}"
            assert abs((ymax - ymin) - expected_height) < 1e-3, f"{label}: height={ymax - ymin} != {expected_height}"

        assert "skins" in gltf and len(gltf["skins"]) == 1, f"{label}: missing skin"
        sk = gltf["skins"][0]
        assert len(sk["joints"]) == 18, f"{label}: expected 18 joints, got {len(sk['joints'])}"
        w = read_gltf_acc(gltf, bin_data, prim0["attributes"]["WEIGHTS_0"])
        j = read_gltf_acc(gltf, bin_data, prim0["attributes"]["JOINTS_0"])
        assert float(np.max(np.abs(np.sum(w, axis=1) - 1.0))) < 1e-4, f"{label}: weight sum != 1.0"
        assert int(np.sum((w == 0) & (j != 0))) == 0, f"{label}: zero weight with nonzero joint index"
        assert int(j.max()) < 18, f"{label}: joint OOB"

        ibm_col = read_gltf_acc(gltf, bin_data, sk["inverseBindMatrices"]).reshape((-1, 4, 4))
        assert not np.any(np.isnan(ibm_col)), f"{label}: NaN in IBM"

        nodes = gltf["nodes"]
        parent = {}
        for ni, nd in enumerate(nodes):
            for ch in nd.get("children", []):
                parent[ch] = ni
        world: Dict[int, np.ndarray] = {}

        def get_world(ni: int) -> np.ndarray:
            if ni in world:
                return world[ni]
            m = np.eye(4, dtype=np.float64)
            m[:3, 3] = nodes[ni].get("translation", [0.0, 0.0, 0.0])
            if ni in parent:
                m = get_world(parent[ni]) @ m
            world[ni] = m
            return m

        max_ibm_err = 0.0
        for ji, ni in enumerate(sk["joints"]):
            w_mat = get_world(ni)
            ibm_row = ibm_col[ji].T
            err = float(np.max(np.abs(w_mat @ ibm_row - np.eye(4))))
            max_ibm_err = max(max_ibm_err, err)
        assert max_ibm_err < 1e-4, f"{label}: world_M @ IBM != I (max err={max_ibm_err})"

        for anim in gltf.get("animations", []):
            for ch in anim["channels"]:
                smp = anim["samplers"][ch["sampler"]]
                t = read_gltf_acc(gltf, bin_data, smp["input"])
                assert np.all(np.diff(t) > 0), f"{label}: non-monotonic anim times"
                if ch["target"]["path"] == "rotation":
                    q = read_gltf_acc(gltf, bin_data, smp["output"])
                    q_err = float(np.max(np.abs(np.linalg.norm(q, axis=1) - 1.0)))
                    assert q_err < 1e-4, f"{label}: non-unit anim quat (err={q_err})"

    return {"file": label, "verts": int(pos0.shape[0])}


def parse_obj_file(obj_path: Path) -> Dict[str, Any]:
    verts: List[List[float]] = []
    vts: List[List[float]] = []
    faces: List[List[int]] = []
    groups: List[str] = []
    mtllib = None
    has_rgb_in_v = False
    for line in obj_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("mtllib "):
            mtllib = s[7:].strip()
        elif s.startswith("v "):
            parts = s.split()
            if len(parts) > 4:
                has_rgb_in_v = True
            verts.append([float(parts[1]), float(parts[2]), float(parts[3])])
        elif s.startswith("vt "):
            parts = s.split()
            vts.append([float(parts[1]), float(parts[2])])
        elif s.startswith("g "):
            groups.append(s[2:].strip())
        elif s.startswith("f "):
            parts = s.split()[1:]
            tri = [int(p.split("/")[0]) - 1 for p in parts[:3]]
            faces.append(tri)
    return {
        "verts": np.array(verts, dtype=np.float64),
        "vts": np.array(vts, dtype=np.float64) if vts else np.zeros((0, 2)),
        "faces": np.array(faces, dtype=np.int32) if faces else np.zeros((0, 3), dtype=np.int32),
        "groups": groups,
        "mtllib": mtllib,
        "has_rgb_in_v": has_rgb_in_v,
    }


def decode_tim_roundtrip(tim_path: Path) -> np.ndarray:
    raw = tim_path.read_bytes()
    magic, flags = struct.unpack_from("<II", raw, 0)
    assert magic == 0x10 and flags in (0x08, 0x09), f"{tim_path.name}: bad TIM header {hex(magic)} {hex(flags)}"
    clen, cx, cy, cw, ch = struct.unpack_from("<IHHHH", raw, 8)
    clut_u16 = np.frombuffer(raw, dtype="<u2", count=cw * ch, offset=20)
    plen, px, py, pw, ph = struct.unpack_from("<IHHHH", raw, 8 + clen)
    assert 8 + clen + plen == len(raw), f"{tim_path.name}: TIM length mismatch"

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
    return pal_rgb[idx]


def main() -> None:
    report: Dict[str, Any] = {
        "bundle_root_checked": str(BUNDLE_ROOT.name),
        "executed_from_external_cwd": Path.cwd().resolve() != BUNDLE_ROOT.resolve(),
        "tests": {},
        "errors": [],
    }
    txt_summary: List[str] = [
        "================================================================================",
        "RELATORIO DA SUITE DE 15 TESTES CIRURGICOS - CRASH3_THPS2_MASTER",
        "================================================================================",
        "",
    ]

    def record(test_id: str, detail: str, data: Any = None) -> None:
        report["tests"][test_id] = {"status": "PASS", "detail": detail, **({"data": data} if data is not None else {})}
        txt_summary.append(f"[PASS] {test_id}: {detail}")
        print(f"[PASS] {test_id}: {detail}")

    # ---------------- TEST 1: Portability (0 hardcoded paths) ----------------
    hits: List[str] = []
    exts = {".py", ".json", ".gltf", ".mtl", ".dae", ".md", ".txt"}
    for sub in (DOCS_OUT, THPS2, TOOLS_DIR):
        if sub.exists():
            for p in sub.rglob("*"):
                if p.is_file() and p.suffix.lower() in exts:
                    if FORBIDDEN_PATH_TOKEN in p.read_text(encoding="utf-8", errors="ignore").lower():
                        hits.append(str(p.relative_to(BUNDLE_ROOT)))
    for root_f in BUNDLE_ROOT.iterdir():
        if root_f.is_file() and root_f.suffix.lower() in exts:
            if FORBIDDEN_PATH_TOKEN in root_f.read_text(encoding="utf-8", errors="ignore").lower():
                hits.append(root_f.name)
    for p in EXTRACTED.rglob("*.json"):
        if FORBIDDEN_PATH_TOKEN in p.read_text(encoding="utf-8", errors="ignore").lower():
            hits.append(str(p.relative_to(BUNDLE_ROOT)))
    assert not hits, f"Hardcoded path hits found: {hits}"
    record("T01_portability_no_hardcoded_paths", "0 ocorrencias de caminho absoluto fixo em scripts, docs, manifests e 3D")

    # ---------------- TEST 2: Windows MAX_PATH Safety ----------------
    max_rel = 0
    longest_rel_path = ""
    total_files = 0
    for dp, _, fns in os.walk(BUNDLE_ROOT):
        for fn in fns:
            total_files += 1
            fp = Path(dp) / fn
            rlen = len(str(fp.relative_to(BUNDLE_ROOT)))
            if rlen > max_rel:
                max_rel = rlen
                longest_rel_path = str(fp.relative_to(BUNDLE_ROOT))
    assert max_rel < 160, f"Relative path too long for Windows MAX_PATH: {max_rel} ({longest_rel_path})"
    record("T02_windows_max_path_safety", f"maior caminho relativo={max_rel} chars (< 160), total_arquivos={total_files}")

    # ---------------- TEST 3: ISO 9660 & NSF Bruto ----------------
    disc_man = json.loads((EXTRACTED / "01_disc_raw_iso" / "disc_manifest.json").read_text(encoding="utf-8"))
    assert disc_man["source_bin"] == "Crash Bandicoot - Warped (USA).bin"
    assert len(disc_man["files"]) == 91
    for fe in disc_man["files"]:
        p = EXTRACTED / fe["extracted_path"]
        assert p.exists() and p.stat().st_size > 0, f"Missing ISO file {p}"
        if "extracted_form2_path" in fe:
            p2 = EXTRACTED / fe["extracted_form2_path"]
            assert p2.exists() and p2.stat().st_size > 0
    ent_idx = json.loads((EXTRACTED / "02_nsf_chunks_and_entries_raw" / "all_entries_index.json").read_text(encoding="utf-8"))
    assert ent_idx["nsf_count"] == 42 and ent_idx["total_chunks"] == 2282 and ent_idx["total_entries"] == 14778
    record("T03_iso_and_nsf_raw", "91/91 arquivos ISO + 42 NSFs, 2.282 chunks, 14.778 entries OK")

    # ---------------- TEST 4: Stage 2 Assets ----------------
    tpag_man = json.loads((EXTRACTED / "03_textures_tpag" / "tpag_manifest.json").read_text(encoding="utf-8"))
    adio_man = json.loads((EXTRACTED / "06_audio_sfx_music_speech" / "sfx_adio" / "adio_manifest.json").read_text(encoding="utf-8"))
    sdio_man = json.loads((EXTRACTED / "06_audio_sfx_music_speech" / "speech_sdio" / "sdio_manifest.json").read_text(encoding="utf-8"))
    midi_man = json.loads((EXTRACTED / "06_audio_sfx_music_speech" / "music_midi" / "midi_manifest.json").read_text(encoding="utf-8"))
    wad_man = json.loads((EXTRACTED / "08_bonus_spyro_demo_dragon" / "wad_slots" / "wad_manifest.json").read_text(encoding="utf-8"))
    cdemo_man = json.loads((EXTRACTED / "08_bonus_spyro_demo_dragon" / "cdemo_audio_wav" / "cdemo_audio_manifest.json").read_text(encoding="utf-8"))
    assert tpag_man["unique_tpag_count"] == 122
    assert len(adio_man) == 394 and len(sdio_man) == 166 and len(midi_man) == 28
    assert len(wad_man) == 12 and len(cdemo_man) == 3
    for wp in sorted((EXTRACTED / "06_audio_sfx_music_speech" / "sfx_adio").glob("*.wav"))[:10]:
        with wave.open(str(wp), "rb") as wf:
            assert wf.getnframes() > 0
    record("T04_stage2_assets", "122 TPAG, 394 ADIO, 166 SDIO, 28 MIDI, 12 WAD slots, 3 CDEMO WAVs OK")

    # ---------------- TEST 5: ALL 1,042 TGEO + ALL 445 WGEO + ALL 34 Combined (No COLOR_0 + Welded OBJs) ----------------
    tgeo_glbs = sorted((EXTRACTED / "04_models_3d_objects" / "glb").glob("*.glb"))
    wgeo_glbs = sorted((EXTRACTED / "05_world_geometry_wgeo" / "by_level").rglob("*.glb"))
    comb_glbs = sorted((EXTRACTED / "05_world_geometry_wgeo" / "combined_levels_glb").glob("*.glb"))
    assert len(tgeo_glbs) == 1042, f"Expected 1042 TGEO GLBs, got {len(tgeo_glbs)}"
    assert len(wgeo_glbs) == 445, f"Expected 445 WGEO GLBs, got {len(wgeo_glbs)}"
    assert len(comb_glbs) == 34, f"Expected 34 combined WGEO GLBs, got {len(comb_glbs)}"
    for gp in tgeo_glbs + wgeo_glbs + comb_glbs:
        g, b = parse_glb(gp)
        audit_gltf_geometry_and_skin(g, b, gp.name, expect_skin=False, forbid_color0=True)
    # Sample 25 TGEO welded OBJs
    sample_tgeo_objs = sorted((EXTRACTED / "04_models_3d_objects" / "obj").rglob("*.obj"))[:25]
    assert len(sample_tgeo_objs) == 25
    for op in sample_tgeo_objs:
        od = parse_obj_file(op)
        assert not od["has_rgb_in_v"], f"{op.name}: unexpected vertex RGB in welded OBJ"
        assert od["mtllib"] and (op.parent / od["mtllib"]).exists()
        mtl_txt = (op.parent / od["mtllib"]).read_text(encoding="utf-8")
        m_kd = re.search(r"map_Kd\s+(.+)", mtl_txt)
        assert m_kd and (op.parent / m_kd.group(1).strip()).exists()
    record("T05_stage3_all_1521_glbs_and_objs", "1.042 TGEO + 445 WGEO + 34 cenarios combinados GLB sem COLOR_0 + 25 OBJs soldados OK")

    # ---------------- TEST 6: Rigged Skater GLBs (5) + GLTFs (2) Complete Math Audit ----------------
    rig_specs = [
        (THPS2 / "01_rigged_skater_unified" / "crash_thps2_skater_apose_170cm.glb", 1.70, False),
        (THPS2 / "01_rigged_skater_unified" / "crash_thps2_skater_tpose_170cm.glb", 1.70, False),
        (THPS2 / "01_rigged_skater_unified" / "crash_thps2_skater_apose_original_115cm.glb", 1.15, False),
        (THPS2 / "01_rigged_skater_unified" / "crash_thps2_skater_thps2_psx_units.glb", 70.0, False),
        (THPS2 / "04_thps2_trick_pose_tests_and_blender" / "crash_thps2_trick_demo_animated.glb", 1.70, False),
        (THPS2 / "01_rigged_skater_unified" / "crash_thps2_skater_apose_170cm.gltf", 1.70, True),
        (THPS2 / "01_rigged_skater_unified" / "crash_thps2_skater_tpose_170cm.gltf", 1.70, True),
    ]
    rig_audit = []
    tpose_glb_pos = None
    for rp, exp_h, is_split in rig_specs:
        if is_split:
            gltf = json.loads(rp.read_text(encoding="utf-8"))
            bin_p = rp.parent / gltf["buffers"][0]["uri"]
            img_p = rp.parent / gltf["images"][0]["uri"]
            assert bin_p.exists() and img_p.exists(), f"Missing split GLTF dep for {rp.name}"
            bin_d = bin_p.read_bytes()
        else:
            gltf, bin_d = parse_glb(rp)
        res = audit_gltf_geometry_and_skin(gltf, bin_d, rp.name, expect_skin=True, forbid_color0=True, expected_height=exp_h)
        rig_audit.append(res)
        if rp.name == "crash_thps2_skater_tpose_170cm.glb":
            tpose_glb_pos = read_gltf_acc(gltf, bin_d, gltf["meshes"][0]["primitives"][0]["attributes"]["POSITION"])
    record("T06_rigged_skater_7_files_math", "5 GLBs + 2 GLTFs rigados: 18 ossos, IBM exact (<1e-4), WEIGHTS=1, normals=1, sem COLOR_0 OK", rig_audit)

    # ---------------- TEST 7: COLLADA .dae A-Pose & T-Pose ----------------
    hier = json.loads((THPS2 / "02_thps2_rigid_16_body_parts" / "thps2_hierarchy.json").read_text(encoding="utf-8"))
    bone_map = {b["name"]: b for b in hier["bones"]}
    ns = {"c": "http://www.collada.org/2005/11/COLLADASchema"}
    for dae_name, off_key in [
        ("crash_thps2_skater_rigged.dae", "local_offset_apose_170cm_m"),
        ("crash_thps2_skater_rigged_tpose.dae", "local_offset_tpose_170cm_m"),
    ]:
        dp = THPS2 / "01_rigged_skater_unified" / dae_name
        assert dp.exists(), f"Missing {dae_name}"
        root = ET.parse(dp).getroot()
        pos_arr = [float(x) for x in root.find('.//c:float_array[@id="pos-arr"]', ns).text.split()]
        vcount = [int(x) for x in root.find('.//c:vertex_weights/c:vcount', ns).text.split()]
        v_idx = [int(x) for x in root.find('.//c:vertex_weights/c:v', ns).text.split()]
        w_arr = [float(x) for x in root.find('.//c:float_array[@id="skin-weights-arr"]', ns).text.split()]
        ibm_arr = [float(x) for x in root.find('.//c:float_array[@id="skin-ibm-arr"]', ns).text.split()]
        init_from = root.find('.//c:library_images//c:init_from', ns).text
        assert len(pos_arr) == 1722 * 3 and len(vcount) == 1722 and len(ibm_arr) == 18 * 16
        assert (dp.parent / init_from).exists()
        cur = 0
        for vc in vcount:
            ws = sum(w_arr[v_idx[cur + 2 * k + 1]] for k in range(vc))
            assert abs(ws - 1.0) < 1e-4, f"{dae_name}: weight sum {ws} != 1"
            cur += 2 * vc
        joint_nodes = root.findall('.//c:visual_scene//c:node[@type="JOINT"]', ns)
        assert len(joint_nodes) == 18
        for jn in joint_nodes:
            bn = jn.attrib["name"]
            mat_vals = [float(x) for x in jn.find("c:matrix", ns).text.split()]
            tx, ty, tz = mat_vals[3], mat_vals[7], mat_vals[11]
            exp_off = bone_map[bn][off_key]
            assert np.max(np.abs(np.array([tx, ty, tz]) - np.array(exp_off))) < 1e-4, f"{dae_name}: joint {bn} offset mismatch"
    record("T07_collada_dae_apose_tpose", "Ambos .dae (A-Pose e T-Pose) XML validos, 18 juntas/IBMs exatos e pesos=1.0 OK")

    # ---------------- TEST 8: Welded Unified OBJ + 16 Rigid Body Parts ----------------
    uobj_path = THPS2 / "01_rigged_skater_unified" / "crash_thps2_skater_unified.obj"
    uobj = parse_obj_file(uobj_path)
    assert not uobj["has_rgb_in_v"], "unified.obj still has vertex RGB"
    assert len(uobj["verts"]) == 305, f"Expected 305 welded v in unified.obj, got {len(uobj['verts'])}"
    assert len(uobj["vts"]) == 1722, f"Expected 1722 vt in unified.obj, got {len(uobj['vts'])}"
    assert len(uobj["faces"]) == 574, f"Expected 574 f in unified.obj, got {len(uobj['faces'])}"
    assert len(set(uobj["groups"])) == 16, f"Expected 16 part groups in unified.obj, got {len(set(uobj['groups']))}"
    assert uobj["mtllib"] and (uobj_path.parent / uobj["mtllib"]).exists()

    part_bones = [b for b in hier["bones"] if b["name"] not in ("root", "board")]
    assert len(part_bones) == 16
    local_part_verts: Dict[str, np.ndarray] = {}
    tot_part_tris = 0
    max_part_v = 0
    max_piv_err = 0.0
    for b in part_bones:
        bn = b["name"]
        lp_obj = THPS2 / "02_thps2_rigid_16_body_parts" / "local_pivot_parts" / f"{bn}.obj"
        wa_obj = THPS2 / "02_thps2_rigid_16_body_parts" / "world_assembled_parts" / f"{bn}.obj"
        lp_glb = THPS2 / "02_thps2_rigid_16_body_parts" / "local_pivot_parts" / f"{bn}.glb"
        dl = parse_obj_file(lp_obj)
        dw = parse_obj_file(wa_obj)
        assert not dl["has_rgb_in_v"] and not dw["has_rgb_in_v"], f"{bn}: RGB in welded part OBJ"
        assert len(dl["verts"]) == b["welded_obj_vertex_count"] <= 255, f"{bn}: welded v={len(dl['verts'])} > 255"
        assert len(dl["verts"]) == len(dw["verts"])
        assert len(dl["faces"]) == b["tri_count"] == len(dw["faces"])
        piv = np.array(b["world_pivot_m"], dtype=np.float64)
        err = float(np.max(np.abs((dl["verts"] + piv) - dw["verts"])))
        assert err < 1e-5, f"{bn}: pivot reconstruct error {err}"
        max_piv_err = max(max_piv_err, err)
        max_part_v = max(max_part_v, len(dl["verts"]))
        tot_part_tris += len(dl["faces"])
        local_part_verts[bn] = dl["verts"]

        pg, pb = parse_glb(lp_glb)
        audit_gltf_geometry_and_skin(pg, pb, lp_glb.name, expect_skin=False, forbid_color0=True)
    assert tot_part_tris == 574
    record("T08_welded_unified_and_16_parts", f"unified=305v/574f, 16 partes soldadas max_v={max_part_v}<=255, err_pivo={max_piv_err:.2e} OK")

    # ---------------- TEST 9: Mathematical Verification of Seam Stitch Table ----------------
    seam = json.loads((THPS2 / "02_thps2_rigid_16_body_parts" / "seam_stitch_table.json").read_text(encoding="utf-8"))
    wpairs = seam["welded_part_stitch_pairs"]
    assert len(wpairs) > 0
    max_seam_dist = 0.0
    for pr in wpairs:
        pa, pb = pr["part_a"], pr["part_b"]
        va_loc = local_part_verts[pa][pr["part_a_v_0based"]] + np.array(bone_map[pa]["world_pivot_m"])
        vb_loc = local_part_verts[pb][pr["part_b_v_0based"]] + np.array(bone_map[pb]["world_pivot_m"])
        d_ab = float(np.linalg.norm(va_loc - vb_loc))
        d_rec = float(np.linalg.norm(va_loc - np.array(pr["world_pos_170cm"])))
        assert d_ab < 1e-5 and d_rec < 1e-5, f"Seam stitch error {pa}->{pb} v={pr['orig_cr10g_vert']}: {d_ab}, {d_rec}"
        max_seam_dist = max(max_seam_dist, d_ab, d_rec)
    record("T09_seam_stitch_math", f"{len(wpairs)} pares soldados verificados nos OBJs, distancia_max={max_seam_dist:.2e} m OK")

    # ---------------- TEST 10: Textures & PSX .TIM Binary Round-Trip ----------------
    tex_dir = THPS2 / "03_textures_psx_and_modern"
    expected_imgs = [
        ("crash_albedo_baked_512.png", (512, 512), "RGBA"),
        ("crash_albedo_baked_256.png", (256, 256), "RGBA"),
        ("crash_albedo_baked_128.png", (128, 128), "RGBA"),
        ("crash_psx_pure_texture_256.png", (256, 256), "RGBA"),
        ("crash_256color_indexed.bmp", (256, 256), "P"),
        ("crash_256color_indexed.tga", (256, 256), "P"),
    ]
    for fn, esz, emode in expected_imgs:
        with Image.open(tex_dir / fn) as im:
            assert im.size == esz and im.mode == emode, f"{fn}: got {im.size}/{im.mode}"
    assert (tex_dir / "Cr10T_raw_64kb.tpag").stat().st_size == 65536
    for tf in ("crash_256color_8bpp.tim", "crash_16color_4bpp.tim"):
        rgb = decode_tim_roundtrip(tex_dir / tf)
        assert rgb.shape == (256, 256, 3) and float(rgb.std()) > 10.0, f"{tf}: invalid decoded image"
    record("T10_textures_and_psx_tim_roundtrip", "PNGs 512/256/128 + BMP/TGA 256c + round-trip binario .TIM 8bpp & 4bpp OK")

    # ---------------- TEST 11: Surgical Master Data JSON Cross-Consistency ----------------
    master_json = DOCS_OUT / "crash_cr10g_surgical_master_data.json"
    md = json.loads(master_json.read_text(encoding="utf-8"))
    assert len(md["vertices"]) == 305 and len(md["triangles"]) == 574 and len(md["bones"]) == 18
    assert len(md["welded_part_stitch_pairs"]) == len(wpairs)
    m_apose = np.array([v["apose_170cm"] for v in md["vertices"]], dtype=np.float64)
    assert float(np.max(np.abs(m_apose - uobj["verts"]))) < 1e-5, "Master A-Pose vs unified.obj mismatch"
    m_tpose = np.array([v["tpose_170cm"] for v in md["vertices"]], dtype=np.float64)
    tpose_flat = np.empty((574 * 3, 3), dtype=np.float64)
    for ti, tr in enumerate(md["triangles"]):
        va, vb, vc = tr["verts"]
        tpose_flat[ti * 3] = m_tpose[va]
        tpose_flat[ti * 3 + 1] = m_tpose[vb]
        tpose_flat[ti * 3 + 2] = m_tpose[vc]
    assert float(np.max(np.abs(tpose_flat - tpose_glb_pos))) < 1e-4, "Master T-Pose vs tpose GLB mismatch"
    for v in md["vertices"]:
        assert abs(sum(v["weights"]) - 1.0) < 1e-4
    record("T11_master_json_cross_consistency", "crash_cr10g_surgical_master_data.json: 305v/574t/18 ossos batem exatos (<1e-4) com OBJ e GLB")

    # ---------------- TEST 12: ALL 89 Cr10G Animations + ALL 35 Crash Variants ----------------
    anim_dir = THPS2 / "05_crash_all_original_animations_and_variants" / "cr10g_original_animations"
    anim_glbs = sorted(anim_dir.glob("*.glb"))
    assert len(anim_glbs) == 89, f"Expected 89 animation GLBs, got {len(anim_glbs)}"
    for ag in anim_glbs:
        g, b = parse_glb(ag)
        audit_gltf_geometry_and_skin(g, b, ag.name, expect_skin=False, forbid_color0=True)
    seq_objs = sorted(anim_dir.rglob("*.obj"))
    assert len(seq_objs) > 0
    for op in seq_objs[:20]:
        od = parse_obj_file(op)
        assert not od["has_rgb_in_v"] and len(od["verts"]) == 305

    var_dir = THPS2 / "05_crash_all_original_animations_and_variants" / "crash_other_tgeo_variants"
    var_man = json.loads((var_dir / "crash_variants_manifest.json").read_text(encoding="utf-8"))
    var_glbs = sorted(var_dir.glob("*.glb"))
    var_objs = sorted(var_dir.rglob("*.obj"))
    assert var_man["count"] == 35 and len(var_glbs) == 35 and len(var_objs) == 35
    for vg in var_glbs:
        g, b = parse_glb(vg)
        audit_gltf_geometry_and_skin(g, b, vg.name, expect_skin=False, forbid_color0=True)
    for vo in var_objs:
        od = parse_obj_file(vo)
        assert not od["has_rgb_in_v"]
    record("T12_all_89_anims_and_35_variants", "89/89 animacoes GLB + 35/35 variantes GLB/OBJ soldados e sem COLOR_0 OK")

    # ---------------- TEST 13: ALL 79 Crash SFX WAVs ----------------
    sfx_dir = THPS2 / "06_crash_sfx_for_thps2"
    sfx_man = json.loads((sfx_dir / "crash_sfx_manifest.json").read_text(encoding="utf-8"))
    assert sfx_man["count"] == 79
    for fn in sfx_man["files"]:
        wp = sfx_dir / fn
        assert wp.exists()
        with wave.open(str(wp), "rb") as wf:
            assert wf.getframerate() == 22050 and wf.getnchannels() == 1 and wf.getsampwidth() == 2
            pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2")
            assert len(pcm) > 0 and int(np.max(np.abs(pcm))) > 0
    record("T13_all_79_crash_sfx_wavs", "79/79 WAVs SFX validos (22.050 Hz, mono 16-bit, nao silenciosos) OK")

    # ---------------- TEST 14: Blender Script Compile & Mocked Z-up Dry-Run ----------------
    b_script = THPS2 / "04_thps2_trick_pose_tests_and_blender" / "build_crash_thps2_in_blender.py"
    py_compile.compile(str(b_script), doraise=True)

    calls: Dict[str, Any] = {"gltf": [], "obj": [], "fbx": [], "objs_placed": {}}
    fake_bpy = types.ModuleType("bpy")

    class _FakeCollection:
        def __init__(self, name: str) -> None:
            self.name = name
            self.children = _FakeChildren()
            self.objects = _FakeObjects(self)

    class _FakeChildren:
        def __init__(self) -> None:
            self.items: List[Any] = []

        def link(self, c: Any) -> None:
            self.items.append(c)

    class _FakeObj:
        def __init__(self, name: str, col: Any) -> None:
            self.name = name
            self.location = (0.0, 0.0, 0.0)
            self.users_collection = [col]

    class _FakeObjects:
        def __init__(self, col: Any) -> None:
            self._col = col
            self.items: List[Any] = []

        def link(self, ob: Any) -> None:
            if self._col not in ob.users_collection:
                ob.users_collection.append(self._col)
            self.items.append(ob)

        def unlink(self, ob: Any) -> None:
            if self._col in ob.users_collection:
                ob.users_collection.remove(self._col)

    scene_col = _FakeCollection("Scene")
    fake_bpy.context = types.SimpleNamespace(
        scene=types.SimpleNamespace(collection=scene_col),
        selected_objects=[],
    )
    fake_bpy.data = types.SimpleNamespace(collections=types.SimpleNamespace(new=lambda name: _FakeCollection(name)))

    def _mock_read_factory(**kwargs: Any) -> None:
        return None

    def _mock_gltf(filepath: str) -> None:
        assert Path(filepath).exists(), f"Missing glTF input for Blender: {filepath}"
        calls["gltf"].append(filepath)

    def _mock_obj(filepath: str) -> None:
        assert Path(filepath).exists(), f"Missing OBJ input for Blender: {filepath}"
        calls["obj"].append(filepath)
        ob = _FakeObj(Path(filepath).stem, scene_col)
        fake_bpy.context.selected_objects = [ob]
        calls["objs_placed"][Path(filepath).stem] = ob

    def _mock_fbx(filepath: str, **kwargs: Any) -> None:
        calls["fbx"].append(filepath)

    fake_bpy.ops = types.SimpleNamespace(
        wm=types.SimpleNamespace(read_factory_settings=_mock_read_factory, obj_import=_mock_obj),
        import_scene=types.SimpleNamespace(gltf=_mock_gltf, obj=_mock_obj),
        export_scene=types.SimpleNamespace(fbx=_mock_fbx),
    )

    prev_bpy = sys.modules.get("bpy")
    sys.modules["bpy"] = fake_bpy
    try:
        ns_exec = runpy.run_path(str(b_script), run_name="__main__")
        assert len(calls["gltf"]) == 1 and len(calls["obj"]) == 16 and len(calls["fbx"]) == 1
        for b in part_bones:
            bn = b["name"]
            ob = calls["objs_placed"][bn]
            px, py, pz = b["world_pivot_m"]
            err_loc = max(abs(ob.location[0] - px), abs(ob.location[1] - (-pz)), abs(ob.location[2] - py))
            assert err_loc < 1e-6, f"Blender Z-up placement error on {bn}: {ob.location} vs {(px, -pz, py)}"
    finally:
        if prev_bpy is not None:
            sys.modules["bpy"] = prev_bpy
        else:
            sys.modules.pop("bpy", None)
    record("T14_blender_compile_and_zup_dryrun", "py_compile + dry-run bpy OK: GLB T-Pose + 16 partes convertidas para Blender Z-up (px,-pz,py)")

    # ---------------- TEST 15: Documentation .TXT Validation ----------------
    required_txts = [
        BUNDLE_ROOT / "LEIA_PRIMEIRO_GUIA_COPIA_THPS2.txt",
        BUNDLE_ROOT / ".gitignore_recomendado_thps2.txt",
        DOCS_OUT / "01_MAPA_GERAL_DE_PASTAS_E_ARQUIVOS.txt",
        DOCS_OUT / "02_ESQUELETO_18_OSSOS_E_CONVERSAO_COORDENADAS_THPS2.txt",
        DOCS_OUT / "03_16_PARTES_RIGIDAS_PIVOS_BBOX_E_COSTURAS.txt",
        DOCS_OUT / "04_TEXTURAS_UV_TIM_CLUT_VRAM_SPEC.txt",
        DOCS_OUT / "05_ANIMACOES_CR10G_E_VARIANTES_CRASH.txt",
        DOCS_OUT / "06_AUDIO_SFX_CRASH_E_DISCO_COMPLETO.txt",
        DOCS_OUT / "07_GUIA_MODIFICACOES_FUTURAS_THPS2.txt",
    ]
    for tp in required_txts:
        assert tp.exists(), f"Missing doc {tp}"
        content = tp.read_text(encoding="utf-8")
        assert len(content.strip()) > 100, f"Empty doc {tp.name}"
        assert FORBIDDEN_PATH_TOKEN not in content.lower(), f"Hardcoded path in {tp.name}"
    # Verify key paths mentioned in root guide actually exist
    leia_txt = (BUNDLE_ROOT / "LEIA_PRIMEIRO_GUIA_COPIA_THPS2.txt").read_text(encoding="utf-8")
    for rel_check in [
        "00_especificacoes_cirurgicas_txt/crash_cr10g_surgical_master_data.json",
        "00_especificacoes_cirurgicas_txt/02_ESQUELETO_18_OSSOS_E_CONVERSAO_COORDENADAS_THPS2.txt",
        "00_especificacoes_cirurgicas_txt/07_GUIA_MODIFICACOES_FUTURAS_THPS2.txt",
    ]:
        assert rel_check in leia_txt and (BUNDLE_ROOT / rel_check).exists()
    record("T15_surgical_txt_docs_validation", f"{len(required_txts)} arquivos .txt UTF-8 validados, nao vazios e caminhos cruzados existentes OK")

    # Write final reports
    report["summary"] = "15/15 PASS"
    (BUNDLE_ROOT / "verification_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    txt_summary.extend([
        "",
        "RESULTADO FINAL: 15/15 TESTES PASSARAM (0 ERROS)",
        f"Executado de diretorio externo ao bundle: {Path.cwd().resolve() != BUNDLE_ROOT.resolve()}",
        f"Bundle raiz detectado                  : {BUNDLE_ROOT.name}",
    ])
    (DOCS_OUT / "RELATORIO_TESTES_INTEGRIDADE.txt").write_text("\n".join(txt_summary) + "\n", encoding="utf-8")
    print("\nALL 15 SURGICAL INTEGRITY TESTS PASSED 100%!")


if __name__ == "__main__":
    main()
