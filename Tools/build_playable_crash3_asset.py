"""Packs Crash Bandicoot's real PS1 SVTX 3D mesh, UV map, 4 canonical animation clips
(Idle Cr10V, Run CrR0V, Spin CrS1V, Jump CJU1V = 35 keyframes) and real PS1 atlas PNG
into compact browser-ready files (< 500 KB total) for the native WebGL 3D mini-game.

Reads strictly read-only from ../crash3_thps2_master/ (or --source).
Outputs:
  - web/assets/models/crash3_playable.bin
  - web/assets/models/crash3_atlas.png
"""

from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np


REPO_ROOT = Path(__file__).resolve().parent.parent

CLIPS: List[Tuple[str, str, float]] = [
    ("idle", "Cr10V", 10.0),
    ("run", "CrR0V", 18.0),
    ("spin", "CrS1V", 24.0),
    ("jump", "CJU1V", 14.0),
]


def load_glb(glb_path: Path) -> Tuple[List[np.ndarray], np.ndarray, np.ndarray, bytes]:
    raw = glb_path.read_bytes()
    jlen = struct.unpack_from("<I", raw, 12)[0]
    gltf = json.loads(raw[20 : 20 + jlen].decode("utf-8"))
    blen = struct.unpack_from("<I", raw, 20 + jlen)[0]
    bin_data = raw[28 + jlen : 28 + jlen + blen]

    def acc(acc_idx: int) -> np.ndarray:
        a = gltf["accessors"][acc_idx]
        bv = gltf["bufferViews"][a["bufferView"]]
        cmap = {5120: "<i1", 5121: "<u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
        nmap = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
        arr = np.frombuffer(
            bin_data,
            dtype=np.dtype(cmap[a["componentType"]]),
            count=a["count"] * nmap[a["type"]],
            offset=bv["byteOffset"] + a.get("byteOffset", 0),
        )
        return arr.reshape((a["count"], nmap[a["type"]])) if nmap[a["type"]] > 1 else arr

    prim = gltf["meshes"][0]["primitives"][0]
    p0 = acc(prim["attributes"]["POSITION"]).astype(np.float32)
    uv = acc(prim["attributes"]["TEXCOORD_0"]).astype(np.float32)
    indices = acc(prim["indices"]).astype(np.uint32)
    frames = [p0] + [p0 + acc(t["POSITION"]).astype(np.float32) for t in prim.get("targets", [])]
    img_bv = gltf["bufferViews"][gltf["images"][0]["bufferView"]]
    png_bytes = bin_data[img_bv["byteOffset"] : img_bv["byteOffset"] + img_bv["byteLength"]]
    return frames, uv, indices, png_bytes


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=REPO_ROOT.parent / "crash3_thps2_master")
    args = parser.parse_args()

    anim_dir = (
        args.source.resolve()
        / "01_crash_thps2_skater_ready/05_crash_all_original_animations_and_variants/cr10g_original_animations"
    )
    assert anim_dir.exists(), f"Missing Crash animation folder: {anim_dir}"

    ref_uv: np.ndarray | None = None
    ref_ix: np.ndarray | None = None
    ref_png: bytes | None = None
    all_frames: List[np.ndarray] = []
    clip_records: List[Tuple[int, int, float]] = []

    for cname, prefix, fps in CLIPS:
        matches = sorted(anim_dir.glob(f"{prefix}_*.glb"))
        assert matches, f"Missing GLB for {prefix} in {anim_dir}"
        frames, uv, ix, png_b = load_glb(matches[0])
        if ref_uv is None:
            ref_uv = uv
            ref_ix = ix
            ref_png = png_b
        else:
            assert ref_ix is not None
            assert frames[0].shape == all_frames[0].shape, f"{prefix} vertex count mismatch"
            assert np.allclose(uv, ref_uv, atol=1e-5), f"{prefix} UV mismatch"
            assert np.array_equal(ix, ref_ix), f"{prefix} index mismatch"
        start_idx = len(all_frames)
        all_frames.extend(frames)
        clip_records.append((start_idx, len(frames), fps))
        print(f"  CLIP {cname:4s} ({matches[0].name}): start={start_idx:2d}, count={len(frames):2d}, fps={fps:.1f}")

    assert ref_uv is not None and ref_ix is not None and ref_png is not None
    vcount = int(all_frames[0].shape[0])
    icount = int(ref_ix.shape[0])
    nframes = len(all_frames)
    nclips = len(clip_records)
    assert vcount <= 65535 and int(np.max(ref_ix)) < vcount

    # Check forward facing direction of Crash idle pose (nose/snout has max +Z or -Z near head Y=1.2..1.7)
    idle0 = all_frames[0]
    head_mask = idle0[:, 1] > 1.05
    head_z_min = float(np.min(idle0[head_mask, 2]))
    head_z_max = float(np.max(idle0[head_mask, 2]))
    print(f"  Head Z extent (idle frame 0): [{head_z_min:.3f}, {head_z_max:.3f}] (max_z = snout/+Z)")

    pos_scale = 1.0 / 4096.0
    pos_stack = np.stack(all_frames, axis=0)  # (nframes, vcount, 3)
    pos_q = np.clip(np.rint(pos_stack * 4096.0), -32767, 32767).astype("<i2")
    uv_q = np.clip(np.rint(ref_uv * 65535.0), 0, 65535).astype("<u2")
    ix_u16 = ref_ix.astype("<u2")

    out_dir = REPO_ROOT / "web/assets/models"
    out_dir.mkdir(parents=True, exist_ok=True)
    bin_path = out_dir / "crash3_playable.bin"
    png_path = out_dir / "crash3_atlas.png"

    buf = bytearray()
    # Header (24 bytes): magic 4s, version u16, vcount u16, icount u16, nframes u16, nclips u16, pad u16, pos_scale f32, reserved u32
    buf.extend(struct.pack("<4sHHHHHHfI", b"CR3M", 1, vcount, icount, nframes, nclips, 0, pos_scale, 0))
    for st, cnt, fps in clip_records:
        buf.extend(struct.pack("<HHf", st, cnt, fps))
    buf.extend(ix_u16.tobytes())
    buf.extend(uv_q.tobytes())
    buf.extend(pos_q.tobytes())

    bin_path.write_bytes(buf)
    png_path.write_bytes(ref_png)

    bin_sz = bin_path.stat().st_size
    png_sz = png_path.stat().st_size
    assert bin_sz < 500 * 1024 and png_sz < 500 * 1024
    print(f"  WROTE {bin_path.relative_to(REPO_ROOT)}: {bin_sz:,} B ({bin_sz/1024:.1f} KiB)")
    print(f"  WROTE {png_path.relative_to(REPO_ROOT)}: {png_sz:,} B ({png_sz/1024:.1f} KiB)")


if __name__ == "__main__":
    main()
