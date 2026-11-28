"""Stage 3: Export ALL 1,042 TGEO 3D object models and ALL 445 WGEO world chunks."""

from __future__ import annotations

import collections
import io
import json
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common_crash3 as c3


BUNDLE_ROOT = Path(__file__).resolve().parent.parent
OUT_BASE = BUNDLE_ROOT / "02_extracted_crash3_complete"


def mesh_buffers_from_tris(
    verts: List[Tuple[float, float, float]],
    tris: List[Dict[str, Any]],
    atlas_uvs: List[Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]],
    scale_factor: float = 0.001,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Builds unshared per-triangle vertex buffers (clean atlas UVs + face normals + vertex colors)."""
    n_t = len(tris)
    if n_t == 0:
        return (
            np.zeros((0, 3), dtype=np.float32),
            np.zeros((0, 3), dtype=np.float32),
            np.zeros((0, 2), dtype=np.float32),
            np.zeros((0, 3), dtype=np.float32),
            np.zeros((0, 3), dtype=np.uint32),
        )
    v_arr = np.asarray(verts, dtype=np.float64) * scale_factor
    pos = np.empty((n_t * 3, 3), dtype=np.float32)
    nrm = np.empty((n_t * 3, 3), dtype=np.float32)
    uv = np.empty((n_t * 3, 2), dtype=np.float32)
    col = np.empty((n_t * 3, 3), dtype=np.float32)
    idx = np.arange(n_t * 3, dtype=np.uint32).reshape((-1, 3))

    for ti, tri in enumerate(tris):
        va, vb, vc = tri["v"]
        pa, pb, pc = v_arr[va], v_arr[vb], v_arr[vc]
        e1 = pb - pa
        e2 = pc - pa
        fn = np.cross(e1, e2)
        ln = np.linalg.norm(fn)
        if ln > 1e-9:
            fn = fn / ln
        else:
            fn = np.array([0.0, 1.0, 0.0])

        o = ti * 3
        pos[o] = pa
        pos[o + 1] = pb
        pos[o + 2] = pc
        nrm[o] = fn
        nrm[o + 1] = fn
        nrm[o + 2] = fn

        ua, ub, uc = atlas_uvs[ti]
        uv[o] = ua
        uv[o + 1] = ub
        uv[o + 2] = uc

        ca, cb, cc = tri["c"]
        col[o] = (ca[0] / 255.0, ca[1] / 255.0, ca[2] / 255.0)
        col[o + 1] = (cb[0] / 255.0, cb[1] / 255.0, cb[2] / 255.0)
        col[o + 2] = (cc[0] / 255.0, cc[1] / 255.0, cc[2] / 255.0)

    return pos, nrm, uv, col, idx


def pil_to_png_bytes(img: Any) -> bytes:
    bio = io.BytesIO()
    img.save(bio, format="PNG")
    return bio.getvalue()


def main() -> None:
    index_data = json.loads((OUT_BASE / "02_nsf_chunks_and_entries_raw" / "all_entries_index.json").read_text(encoding="utf-8"))
    entries = index_data["entries"]

    # Build global TPAG map + per-level TPAG map
    global_tpags: Dict[int, bytes] = {}
    level_tpags: Dict[str, Dict[int, bytes]] = collections.defaultdict(dict)
    by_level_entries: Dict[str, Dict[int, Dict[str, Any]]] = collections.defaultdict(dict)
    unique_tgeos: Dict[int, Dict[str, Any]] = {}

    for rec in entries:
        eid = int(rec["eid"], 16)
        lvl = rec["nsf_id"]
        by_level_entries[lvl][eid] = rec
        if rec["etype_name"] == "TPAG":
            tb = (OUT_BASE / rec["rel_dir"] / "tpag_64kb.bin").read_bytes()
            global_tpags.setdefault(eid, tb)
            level_tpags[lvl][eid] = tb
        elif rec["etype_name"] == "TGEO" and eid not in unique_tgeos:
            unique_tgeos[eid] = rec

    # Map every unique TGEO to its vertex-count-matched GOOL SVTX(s)
    tgeo_to_svtx: Dict[int, Tuple[Dict[str, Any], List[Dict[str, Any]]]] = {}
    for lvl, lmap in by_level_entries.items():
        gools = [r for r in lmap.values() if r["etype_name"] == "GOOL" and r["icount"] >= 6]
        for gr in gools:
            it5 = (OUT_BASE / gr["rel_dir"] / "item_05.bin").read_bytes()
            for off in range(0, len(it5) - 7, 4):
                v1, v2 = struct.unpack_from("<II", it5, off)
                if v1 in lmap and v2 in lmap and lmap[v1]["etype_name"] == "TGEO" and lmap[v2]["etype_name"] == "SVTX":
                    tg_rec = lmap[v1]
                    sv_rec = lmap[v2]
                    tg_vc = struct.unpack_from("<I", (OUT_BASE / tg_rec["rel_dir"] / "item_00.bin").read_bytes(), 14 * 4)[0]
                    sv_vc = struct.unpack_from("<I", (OUT_BASE / sv_rec["rel_dir"] / "item_00.bin").read_bytes(), 0x10)[0]
                    if tg_vc == sv_vc:
                        if v1 not in tgeo_to_svtx:
                            tgeo_to_svtx[v1] = (tg_rec, [])
                        if sv_rec not in tgeo_to_svtx[v1][1]:
                            tgeo_to_svtx[v1][1].append(sv_rec)

    print(f"Mapped {len(tgeo_to_svtx)} / {len(unique_tgeos)} unique TGEOs to SVTXs.")

    # ---------------- 1. EXPORT ALL 1,042 TGEO MODELS ----------------
    models_dir = OUT_BASE / "04_models_3d_objects"
    glb_dir = models_dir / "glb"
    obj_dir = models_dir / "obj"
    glb_dir.mkdir(parents=True, exist_ok=True)
    obj_dir.mkdir(parents=True, exist_ok=True)

    tgeo_manifest = []
    for tg_eid, tg_rec in sorted(unique_tgeos.items(), key=lambda kv: kv[1]["ename"]):
        lvl = tg_rec["nsf_id"]
        ename = tg_rec["ename"]
        fn = c3.safe_filename(f"{ename}_{tg_eid:08x}")
        tg_edir = OUT_BASE / tg_rec["rel_dir"]
        tg_items = [(tg_edir / f"item_{i:02d}.bin").read_bytes() for i in range(tg_rec["icount"])]

        sv_list = tgeo_to_svtx.get(tg_eid, (tg_rec, []))[1]
        sv_rec = sv_list[0]
        sv_frame0 = (OUT_BASE / sv_rec["rel_dir"] / "item_00.bin").read_bytes()

        tpag_lookup = dict(global_tpags)
        tpag_lookup.update(level_tpags[lvl])

        decoded = c3.decode_tgeo_svtx(tg_items, sv_frame0, tpag_lookup)
        tris = decoded["tris"]
        atlas_sz = 512 if len(tris) > 360 else 256
        atlas_img, atlas_uvs = c3.bake_triangle_atlas(tris, decoded["tpag_eids"], tpag_lookup, atlas_size=atlas_sz, bake_vertex_color=True)
        pos, nrm, uv, col, idx = mesh_buffers_from_tris(decoded["verts"], tris, atlas_uvs, scale_factor=0.001)

        png_b = pil_to_png_bytes(atlas_img)
        glb_path = glb_dir / f"{fn}.glb"
        c3.write_glb(
            glb_path,
            meshes=[{"name": ename, "primitives": [{"positions": pos, "normals": nrm, "uvs": uv, "indices": idx, "material": 0}]}],
            nodes=[{"name": ename, "mesh": 0}],
            scenes_nodes=[0],
            images_png=[png_b],
        )

        # Write welded OBJ + MTL + PNG (without redundant vertex color since atlas already bakes PSX shading)
        o_sub = obj_dir / fn
        o_sub.mkdir(parents=True, exist_ok=True)
        (o_sub / f"{fn}.png").write_bytes(png_b)
        c3.write_obj_mtl(
            o_sub / f"{fn}.obj",
            pos,
            idx,
            uvs=uv,
            colors=None,
            tex_filename=f"{fn}.png",
            material_name=fn,
            weld_positions=True,
        )

        tgeo_manifest.append({
            "eid": f"0x{tg_eid:08x}",
            "ename": ename,
            "first_nsf": lvl,
            "svtx_ref": sv_rec["ename"],
            "svtx_variants": len(sv_list),
            "verts": len(decoded["verts"]),
            "tris": len(tris),
            "glb": f"glb/{fn}.glb",
            "obj": f"obj/{fn}/{fn}.obj",
        })

    (models_dir / "tgeo_models_manifest.json").write_text(json.dumps(tgeo_manifest, indent=2), encoding="utf-8")
    print(f"Exported {len(tgeo_manifest)} TGEO 3D models (.glb + .obj).")

    # ---------------- 2. EXPORT ALL 445 WGEO WORLD CHUNKS + COMBINED LEVELS ----------------
    wgeo_dir = OUT_BASE / "05_world_geometry_wgeo"
    wgeo_by_lvl_dir = wgeo_dir / "by_level"
    wgeo_comb_dir = wgeo_dir / "combined_levels_glb"
    wgeo_by_lvl_dir.mkdir(parents=True, exist_ok=True)
    wgeo_comb_dir.mkdir(parents=True, exist_ok=True)

    wgeo_by_level: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    for rec in entries:
        if rec["etype_name"] == "WGEO":
            wgeo_by_level[rec["nsf_id"]].append(rec)

    wgeo_manifest = []
    for lvl, wlist in sorted(wgeo_by_level.items()):
        tpag_lookup = dict(global_tpags)
        tpag_lookup.update(level_tpags[lvl])
        lvl_out = wgeo_by_lvl_dir / lvl
        lvl_out.mkdir(parents=True, exist_ok=True)

        comb_meshes = []
        comb_nodes = []
        comb_images = []
        comb_scene_nodes = []

        for wr in sorted(wlist, key=lambda r: r["ename"]):
            ename = wr["ename"]
            eid_hex = wr["eid"]
            fn = c3.safe_filename(f"{ename}_{eid_hex[2:]}")
            w_edir = OUT_BASE / wr["rel_dir"]
            w_items = [(w_edir / f"item_{i:02d}.bin").read_bytes() for i in range(wr["icount"])]
            wdec = c3.decode_wgeo(w_items)
            tris = wdec["tris"]
            atlas_sz = 1024 if len(tris) > 1200 else 512
            atlas_img, atlas_uvs = c3.bake_triangle_atlas(tris, wdec["tpag_eids"], tpag_lookup, atlas_size=atlas_sz, bake_vertex_color=True)
            pos, nrm, uv, col, idx = mesh_buffers_from_tris(wdec["verts"], tris, atlas_uvs, scale_factor=0.001)
            png_b = pil_to_png_bytes(atlas_img)

            c3.write_glb(
                lvl_out / f"{fn}.glb",
                meshes=[{"name": ename, "primitives": [{"positions": pos, "normals": nrm, "uvs": uv, "indices": idx, "material": 0}]}],
                nodes=[{"name": ename, "mesh": 0}],
                scenes_nodes=[0],
                images_png=[png_b],
            )

            mat_idx = len(comb_images)
            comb_images.append(png_b)
            mesh_idx = len(comb_meshes)
            comb_meshes.append({"name": ename, "primitives": [{"positions": pos, "normals": nrm, "uvs": uv, "indices": idx, "material": mat_idx}]})
            node_idx = len(comb_nodes)
            comb_nodes.append({"name": ename, "mesh": mesh_idx})
            comb_scene_nodes.append(node_idx)

            wgeo_manifest.append({
                "nsf_id": lvl,
                "eid": eid_hex,
                "ename": ename,
                "origin": wdec["origin"],
                "verts": len(wdec["verts"]),
                "tris": len(tris),
            })

        if comb_meshes:
            c3.write_glb(
                wgeo_comb_dir / f"{lvl}_world_combined.glb",
                meshes=comb_meshes,
                nodes=comb_nodes,
                scenes_nodes=comb_scene_nodes,
                images_png=comb_images,
            )

    (wgeo_dir / "wgeo_manifest.json").write_text(json.dumps(wgeo_manifest, indent=2), encoding="utf-8")
    print(f"Exported {len(wgeo_manifest)} WGEO world chunks across {len(wgeo_by_level)} levels.")


if __name__ == "__main__":
    main()
