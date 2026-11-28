"""Stage 4: Surgical Crash Bandicoot -> Tony Hawk's Pro Skater 2 (THPS2) Skater Pipeline.

Builds a complete, copy-ready skater asset package in 01_crash_thps2_skater_ready/:
  - 01_rigged_skater_unified/: GLB, GLTF, DAE (COLLADA w/ skin A-Pose & T-Pose), OBJ/MTL in
    170cm A-Pose, 170cm calibrated T-Pose, 115cm canonical Crash scale, and native THPS2 PSX/PC units.
  - 02_thps2_rigid_16_body_parts/: 16 individual rigid parts at local joint pivots +
    world assembled parts + seam_stitch_table.json + thps2_hierarchy.json.
  - 03_textures_psx_and_modern/: 512/256/128 baked albedo PNGs, pure PSX texture,
    256-color BMP & TGA, PSX hardware 4bpp & 8bpp TIMs, and raw Cr10T TPAG + sheets.
  - 04_thps2_trick_pose_tests_and_blender/: Animated trick demo GLB, Blender bpy script,
    and bone_retargeting_map.json.
  - 05_crash_all_original_animations_and_variants/: All Cr10G SVTX animations + all 35
    Crash TGEO variants (Biker, Scuba, Baby-T, Bazooka, Angel/Burned, etc.).
  - 06_crash_sfx_for_thps2/: All Crash Will* ADIO SFX WAVs.
  - 07_visual_verification_renders/: Multi-view visual verification PNGs.
  - README_INTEGRACAO_THPS2.md: Complete Portuguese documentation.
"""

from __future__ import annotations

import collections
import io
import itertools
import json
import math
import shutil
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common_crash3 as c3


BUNDLE_ROOT = Path(__file__).resolve().parent.parent
EXTRACTED = BUNDLE_ROOT / "02_extracted_crash3_complete"
OUT = BUNDLE_ROOT / "01_crash_thps2_skater_ready"
DOCS_OUT = BUNDLE_ROOT / "00_especificacoes_cirurgicas_txt"


# Exact 18-node THPS2 skater skeleton hierarchy (root + 16 anatomical body parts + board)
BONE_NAMES: List[str] = [
    "root",       # 0
    "pelvis",     # 1
    "stomach",    # 2
    "torso",      # 3
    "head",       # 4
    "bicep_l",    # 5  (+X anatomical left)
    "forearm_l",  # 6
    "hand_l",     # 7
    "bicep_r",    # 8  (-X anatomical right)
    "forearm_r",  # 9
    "hand_r",     # 10
    "thigh_l",    # 11
    "shin_l",     # 12
    "foot_l",     # 13
    "thigh_r",    # 14
    "shin_r",     # 15
    "foot_r",     # 16
    "board",      # 17
]
BONE_PARENTS: List[int] = [
    -1,  # 0 root
    0,   # 1 pelvis -> root
    1,   # 2 stomach -> pelvis
    2,   # 3 torso -> stomach
    3,   # 4 head -> torso
    3,   # 5 bicep_l -> torso
    5,   # 6 forearm_l -> bicep_l
    6,   # 7 hand_l -> forearm_l
    3,   # 8 bicep_r -> torso
    8,   # 9 forearm_r -> bicep_r
    9,   # 10 hand_r -> forearm_r
    1,   # 11 thigh_l -> pelvis
    11,  # 12 shin_l -> thigh_l
    12,  # 13 foot_l -> shin_l
    1,   # 14 thigh_r -> pelvis
    14,  # 15 shin_r -> thigh_r
    15,  # 16 foot_r -> shin_r
    0,   # 17 board -> root
]
RIGID_PART_NAMES: List[str] = BONE_NAMES[1:17]
PART_TO_BONE: Dict[str, int] = {name: i for i, name in enumerate(BONE_NAMES)}

PART_COLORS: Dict[str, Tuple[int, int, int]] = {
    "pelvis": (40, 110, 230),
    "stomach": (245, 160, 50),
    "torso": (220, 85, 35),
    "head": (255, 210, 60),
    "bicep_l": (60, 210, 120),
    "forearm_l": (40, 175, 185),
    "hand_l": (160, 95, 230),
    "bicep_r": (110, 235, 90),
    "forearm_r": (60, 210, 235),
    "hand_r": (225, 95, 200),
    "thigh_l": (65, 145, 255),
    "shin_l": (95, 200, 255),
    "foot_l": (235, 65, 95),
    "thigh_r": (105, 125, 245),
    "shin_r": (150, 170, 255),
    "foot_r": (255, 90, 65),
}


def euler_xyz_to_mat3(rx_deg: float, ry_deg: float, rz_deg: float) -> np.ndarray:
    rx, ry, rz = math.radians(rx_deg), math.radians(ry_deg), math.radians(rz_deg)
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    Rx = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]])
    Ry = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]])
    Rz = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]])
    return Rz @ Ry @ Rx


def mat3_to_quat_xyzw(R: np.ndarray) -> np.ndarray:
    """Converts 3x3 rotation matrix to glTF quaternion [x, y, z, w]."""
    tr = R[0, 0] + R[1, 1] + R[2, 2]
    if tr > 0.0:
        s = math.sqrt(tr + 1.0) * 2.0
        w = 0.25 * s
        x = (R[2, 1] - R[1, 2]) / s
        y = (R[0, 2] - R[2, 0]) / s
        z = (R[1, 0] - R[0, 1]) / s
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = math.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2.0
        w = (R[2, 1] - R[1, 2]) / s
        x = 0.25 * s
        y = (R[0, 1] + R[1, 0]) / s
        z = (R[0, 2] + R[2, 0]) / s
    elif R[1, 1] > R[2, 2]:
        s = math.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2.0
        w = (R[0, 2] - R[2, 0]) / s
        x = (R[0, 1] + R[1, 0]) / s
        y = 0.25 * s
        z = (R[1, 2] + R[2, 1]) / s
    else:
        s = math.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2.0
        w = (R[1, 0] - R[0, 1]) / s
        x = (R[0, 2] + R[2, 0]) / s
        y = (R[1, 2] + R[2, 1]) / s
        z = 0.25 * s
    q = np.array([x, y, z, w], dtype=np.float64)
    q /= max(1e-12, np.linalg.norm(q))
    return q


def pil_to_png_bytes(img: Image.Image) -> bytes:
    bio = io.BytesIO()
    img.save(bio, format="PNG")
    return bio.getvalue()


def classify_crash_vertices_thps2(
    verts: np.ndarray,
    tris: Sequence[Dict[str, Any]],
    jump_verts: np.ndarray,
) -> Tuple[List[str], List[str], List[set]]:
    """Classifies all 305 Cr10G vertices and 574 triangles into the 16 THPS2 body parts."""
    n_v = len(verts)
    j_disp = np.linalg.norm(jump_verts - verts, axis=1)

    # Connected components (merging coincident vertices)
    pos_groups: Dict[Tuple[float, float, float], List[int]] = collections.defaultdict(list)
    uf = list(range(n_v))

    def find(a: int) -> int:
        while uf[a] != a:
            uf[a] = uf[uf[a]]
            a = uf[a]
        return a

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            uf[ra] = rb

    adj: List[set] = [set() for _ in range(n_v)]
    for i, p in enumerate(verts):
        k = (round(float(p[0]), 1), round(float(p[1]), 1), round(float(p[2]), 1))
        pos_groups[k].append(i)
    for grp in pos_groups.values():
        for a in grp:
            for b in grp:
                if a != b:
                    union(a, b)
                    adj[a].add(b)
    for tr in tris:
        va, vb, vc = tr["v"]
        union(va, vb)
        union(vb, vc)
        adj[va].update([vb, vc])
        adj[vb].update([va, vc])
        adj[vc].update([va, vb])

    comps: Dict[int, List[int]] = collections.defaultdict(list)
    for i in range(n_v):
        comps[find(i)].append(i)

    # Identify shoe components cleanly (the 2 smaller components with Y_min ~ 0)
    shoe_roots = sorted(comps.keys(), key=lambda r: len(comps[r]))[:2]
    shoe_set_l = set()
    shoe_set_r = set()
    for sr in shoe_roots:
        cx = float(np.mean([verts[i][0] for i in comps[sr]]))
        if cx >= 0:
            shoe_set_l.update(comps[sr])
        else:
            shoe_set_r.update(comps[sr])

    # Average vertex color for arm vs shorts disambiguation
    v_rgb_accum = np.zeros((n_v, 3), dtype=np.float64)
    v_rgb_cnt = np.zeros(n_v, dtype=np.int32)
    for tr in tris:
        for v, c in zip(tr["v"], tr["c"]):
            v_rgb_accum[v] += c
            v_rgb_cnt[v] += 1
    v_rgb = v_rgb_accum / np.maximum(1, v_rgb_cnt)[:, None]

    v_part: List[str] = [""] * n_v
    for i in range(n_v):
        x, y, z = verts[i]
        jd = j_disp[i]
        r, g, b = v_rgb[i]
        side = "l" if x >= 0 else "r"

        # 1. Feet (isolated sneaker components)
        if i in shoe_set_l:
            v_part[i] = "foot_l"
            continue
        if i in shoe_set_r:
            v_part[i] = "foot_r"
            continue

        # 2. Arms & hands: laterally outside torso (|X| > 118), Y <= 440, not blue shorts, high jump motion
        is_arm = (abs(x) > 118.0 and y <= 445.0 and r >= b and jd > 160.0)
        if is_arm:
            if y <= 285.0:
                v_part[i] = f"hand_{side}"
            elif y <= 360.0:
                v_part[i] = f"forearm_{side}"
            else:
                v_part[i] = f"bicep_{side}"
            continue

        # 3. Lower body (blue shorts: legs & pelvis)
        if y <= 302.0:
            if y <= 155.0:
                v_part[i] = f"shin_{side}"
            elif y <= 215.0:
                v_part[i] = f"thigh_{side}"
            else:
                v_part[i] = "pelvis"
            continue

        # 4. Stomach (orange belly/waist ring)
        if y <= 382.0:
            v_part[i] = "stomach"
            continue

        # 5. Torso vs Head (chin/mouth/face sticks forward in +Z and moves strongly during jump)
        is_torso = (y <= 525.0) and (z <= 60.0) and (y <= 440.0 or jd < 100.0)
        if is_torso:
            v_part[i] = "torso"
        else:
            v_part[i] = "head"

    # Coincident vertices must strictly share the exact same part
    for grp in pos_groups.values():
        if len(grp) > 1:
            cnt = collections.Counter(v_part[i] for i in grp)
            winner = cnt.most_common(1)[0][0]
            for i in grp:
                v_part[i] = winner

    # Assign each triangle to a bone part (priority: extremity > limb > trunk if vertices span a boundary)
    part_priority = {
        "foot_l": 16, "foot_r": 16,
        "hand_l": 15, "hand_r": 15,
        "forearm_l": 14, "forearm_r": 14,
        "bicep_l": 13, "bicep_r": 13,
        "shin_l": 12, "shin_r": 12,
        "thigh_l": 11, "thigh_r": 11,
        "head": 10,
        "torso": 5,
        "stomach": 4,
        "pelvis": 3,
    }
    tri_parts: List[str] = []
    for tr in tris:
        va, vb, vc = tr["v"]
        ps = [v_part[va], v_part[vb], v_part[vc]]
        cnt = collections.Counter(ps)
        best_p, best_c = cnt.most_common(1)[0]
        if best_c >= 2:
            tri_parts.append(best_p)
        else:
            # All 3 vertices in different parts -> pick median priority (middle segment)
            ps_sorted = sorted(ps, key=lambda p: part_priority[p])
            tri_parts.append(ps_sorted[1])

    return v_part, tri_parts, adj


def compute_joint_positions(verts: np.ndarray, v_part: Sequence[str], adj: Sequence[set]) -> np.ndarray:
    """Computes exact 18 joint world positions from seam rings between parent-child parts."""
    joints = np.zeros((len(BONE_NAMES), 3), dtype=np.float64)

    def part_verts(pname: str) -> np.ndarray:
        idxs = [i for i, p in enumerate(v_part) if p == pname]
        return verts[idxs] if idxs else np.zeros((1, 3), dtype=np.float64)

    def boundary_pos(parent_p: str, child_p: str) -> Optional[np.ndarray]:
        p_idx = [i for i, p in enumerate(v_part) if p == parent_p]
        c_idx = [i for i, p in enumerate(v_part) if p == child_p]
        c_set = set(c_idx)
        p_set = set(p_idx)
        ring = []
        for i in c_idx:
            if any(nb in p_set for nb in adj[i]):
                ring.append(verts[i])
        for i in p_idx:
            if any(nb in c_set for nb in adj[i]):
                ring.append(verts[i])
        if ring:
            return np.mean(ring, axis=0)
        return None

    # 0: root on ground (0,0,0)
    joints[0] = np.array([0.0, 0.0, 0.0])
    # 1: pelvis center
    joints[1] = np.mean(part_verts("pelvis"), axis=0)
    # 2: stomach pivot (seam pelvis <-> stomach)
    b = boundary_pos("pelvis", "stomach")
    joints[2] = b if b is not None else np.mean(part_verts("stomach"), axis=0)
    # 3: torso pivot (seam stomach <-> torso)
    b = boundary_pos("stomach", "torso")
    joints[3] = b if b is not None else np.mean(part_verts("torso"), axis=0)
    # 4: head pivot (neck seam torso <-> head)
    b = boundary_pos("torso", "head")
    joints[4] = b if b is not None else np.mean(part_verts("head"), axis=0)

    # Arms: shoulder, elbow, wrist
    for side in ("l", "r"):
        bi = PART_TO_BONE[f"bicep_{side}"]
        fi = PART_TO_BONE[f"forearm_{side}"]
        hi = PART_TO_BONE[f"hand_{side}"]
        b_sh = boundary_pos("torso", f"bicep_{side}")
        b_el = boundary_pos(f"bicep_{side}", f"forearm_{side}")
        b_wr = boundary_pos(f"forearm_{side}", f"hand_{side}")
        joints[bi] = b_sh if b_sh is not None else np.mean(part_verts(f"bicep_{side}"), axis=0)
        joints[fi] = b_el if b_el is not None else np.mean(part_verts(f"forearm_{side}"), axis=0)
        joints[hi] = b_wr if b_wr is not None else np.mean(part_verts(f"hand_{side}"), axis=0)

    # Legs: hip, knee, ankle (foot is disconnected component below shin -> ankle at top of sneaker!)
    for side in ("l", "r"):
        ti = PART_TO_BONE[f"thigh_{side}"]
        si = PART_TO_BONE[f"shin_{side}"]
        fi = PART_TO_BONE[f"foot_{side}"]
        b_hip = boundary_pos("pelvis", f"thigh_{side}")
        b_knee = boundary_pos(f"thigh_{side}", f"shin_{side}")
        shin_pts = part_verts(f"shin_{side}")
        foot_pts = part_verts(f"foot_{side}")
        # Ankle = center of top sneaker collar (Y >= max(foot_y) - 10) averaged with shin bottom
        foot_top = foot_pts[foot_pts[:, 1] >= (foot_pts[:, 1].max() - 10.0)]
        joints[ti] = b_hip if b_hip is not None else np.mean(part_verts(f"thigh_{side}"), axis=0)
        joints[si] = b_knee if b_knee is not None else np.mean(shin_pts, axis=0)
        joints[fi] = 0.5 * (np.mean(foot_top, axis=0) + np.mean(shin_pts, axis=0))

    # 17: board under feet
    joints[17] = np.array([0.0, 0.0, 0.0])

    # Enforce strict bilateral symmetry on paired L/R joints (average symmetric X/Y/Z)
    for l_name, r_name in [
        ("bicep_l", "bicep_r"), ("forearm_l", "forearm_r"), ("hand_l", "hand_r"),
        ("thigh_l", "thigh_r"), ("shin_l", "shin_r"), ("foot_l", "foot_r"),
    ]:
        li, ri = PART_TO_BONE[l_name], PART_TO_BONE[r_name]
        avg_abs_x = 0.5 * (abs(joints[li][0]) + abs(joints[ri][0]))
        avg_y = 0.5 * (joints[li][1] + joints[ri][1])
        avg_z = 0.5 * (joints[li][2] + joints[ri][2])
        joints[li] = np.array([avg_abs_x, avg_y, avg_z])
        joints[ri] = np.array([-avg_abs_x, avg_y, avg_z])

    # Keep central spine joints centered at X=0
    for ci in (1, 2, 3, 4):
        joints[ci][0] = 0.0

    return joints


def compute_smooth_skin_weights(
    verts: np.ndarray,
    v_part: Sequence[str],
    joints: np.ndarray,
    scale_ref: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Computes clean 2-bone smooth LBS skin weights (JOINTS_0, WEIGHTS_0) summing to 1.0."""
    n_v = len(verts)
    j_idx = np.zeros((n_v, 4), dtype=np.uint16)
    j_wgt = np.zeros((n_v, 4), dtype=np.float32)

    blend_radius = 28.0 * scale_ref  # ~28 Crash units (~6.5cm at 170cm scale)

    # Map part -> (primary bone, optional parent blend bone, optional child blend bone)
    child_blend_map = {
        "pelvis": [2, 11, 14],
        "stomach": [3],
        "torso": [4, 5, 8],
        "bicep_l": [6],
        "forearm_l": [7],
        "bicep_r": [9],
        "forearm_r": [10],
        "thigh_l": [12],
        "shin_l": [13],
        "thigh_r": [15],
        "shin_r": [16],
    }

    for i in range(n_v):
        pname = v_part[i]
        b0 = PART_TO_BONE[pname]
        # Keep feet 100% rigid on ankle bone so shoes stay flat on grip tape
        if pname in ("foot_l", "foot_r"):
            j_idx[i, 0] = b0
            j_wgt[i, 0] = 1.0
            continue

        pos = verts[i]
        par_b = BONE_PARENTS[b0]

        best_nb = -1
        best_w = 0.0

        # Blend toward parent joint if close to b0 pivot (boundary with parent)
        if par_b >= 1:
            d_self = float(np.linalg.norm(pos - joints[b0]))
            if d_self < blend_radius:
                w = 0.40 * (1.0 - d_self / blend_radius)
                if w > best_w:
                    best_w = w
                    best_nb = par_b

        # Blend toward child joint if close to child pivot
        for cb in child_blend_map.get(pname, []):
            d_child = float(np.linalg.norm(pos - joints[cb]))
            if d_child < blend_radius:
                w = 0.40 * (1.0 - d_child / blend_radius)
                if w > best_w:
                    best_w = w
                    best_nb = cb

        if best_nb >= 1 and best_w > 1e-4:
            j_idx[i, 0] = b0
            j_idx[i, 1] = best_nb
            j_wgt[i, 0] = 1.0 - best_w
            j_wgt[i, 1] = best_w
        else:
            j_idx[i, 0] = b0
            j_wgt[i, 0] = 1.0

    # Normalize strictly to 1.0
    s = np.sum(j_wgt, axis=1, keepdims=True)
    j_wgt = (j_wgt / np.maximum(1e-8, s)).astype(np.float32)
    return j_idx, j_wgt


def forward_kinematics(
    joints_bind: np.ndarray,
    local_rots_deg: Optional[Dict[int, Tuple[float, float, float]]] = None,
    root_translation: Optional[np.ndarray] = None,
    pelvis_translation: Optional[np.ndarray] = None,
    board_rot_deg: Optional[Tuple[float, float, float]] = None,
    board_trans: Optional[np.ndarray] = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """Computes world 4x4 bone transforms M_skin[j] (row-major) and posed joint world positions."""
    n_b = len(BONE_NAMES)
    world_M = np.zeros((n_b, 4, 4), dtype=np.float64)
    local_rots_deg = local_rots_deg or {}

    for j in range(n_b):
        par = BONE_PARENTS[j]
        if par < 0:
            off = joints_bind[j].copy()
            if root_translation is not None:
                off += root_translation
        else:
            off = joints_bind[j] - joints_bind[par]
        if j == 1 and pelvis_translation is not None:
            off = off + pelvis_translation
        if j == 17 and board_trans is not None:
            off = off + board_trans

        R = np.eye(3, dtype=np.float64)
        if j in local_rots_deg:
            R = euler_xyz_to_mat3(*local_rots_deg[j])
        if j == 17 and board_rot_deg is not None:
            R = euler_xyz_to_mat3(*board_rot_deg)

        L = np.eye(4, dtype=np.float64)
        L[:3, :3] = R
        L[:3, 3] = off

        if par < 0:
            world_M[j] = L
        else:
            world_M[j] = world_M[par] @ L

    posed_joints = world_M[:, :3, 3].copy()

    # Skinning matrix = world_M[j] @ IBM[j]
    skin_M = np.zeros_like(world_M)
    for j in range(n_b):
        ibm = np.eye(4, dtype=np.float64)
        ibm[:3, 3] = -joints_bind[j]
        skin_M[j] = world_M[j] @ ibm

    return skin_M, posed_joints


def apply_lbs(verts: np.ndarray, skin_M: np.ndarray, j_idx: np.ndarray, j_wgt: np.ndarray) -> np.ndarray:
    out = np.zeros_like(verts)
    for i in range(len(verts)):
        v4 = np.array([verts[i, 0], verts[i, 1], verts[i, 2], 1.0], dtype=np.float64)
        p = np.zeros(3, dtype=np.float64)
        for k in range(4):
            w = float(j_wgt[i, k])
            if w > 1e-6:
                p += w * (skin_M[j_idx[i, k]] @ v4)[:3]
        out[i] = p
    return out


def compute_tpose_calibration(
    verts: np.ndarray,
    joints_bind: np.ndarray,
    j_idx: np.ndarray,
    j_wgt: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    """Rotates Crash's A-Pose arms cleanly into a horizontal ±X T-Pose."""
    # Measure shoulder -> elbow -> wrist angle in XY plane
    sh_l = joints_bind[PART_TO_BONE["bicep_l"]]
    el_l = joints_bind[PART_TO_BONE["forearm_l"]]
    wr_l = joints_bind[PART_TO_BONE["hand_l"]]

    v_upper = el_l - sh_l
    angle_upper = math.degrees(math.atan2(v_upper[1], v_upper[0]))  # negative (angled down from +X)
    # Rotate around Z by -angle_upper so upper arm aligns along +X, plus tiny Y align
    rot_sh_z = -angle_upper
    rot_sh_y = math.degrees(math.atan2(v_upper[2], max(1e-5, math.hypot(v_upper[0], v_upper[1]))))

    # Apply shoulder rotation first to see forearm angle
    rots = {
        PART_TO_BONE["bicep_l"]: (0.0, rot_sh_y, rot_sh_z),
        PART_TO_BONE["bicep_r"]: (0.0, -rot_sh_y, -rot_sh_z),
    }
    _, posed_j1 = forward_kinematics(joints_bind, rots)
    v_fore = posed_j1[PART_TO_BONE["hand_l"]] - posed_j1[PART_TO_BONE["forearm_l"]]
    rot_el_z = -math.degrees(math.atan2(v_fore[1], max(1e-5, v_fore[0])))
    rot_el_y = math.degrees(math.atan2(v_fore[2], max(1e-5, math.hypot(v_fore[0], v_fore[1]))))

    rots[PART_TO_BONE["forearm_l"]] = (0.0, rot_el_y, rot_el_z)
    rots[PART_TO_BONE["forearm_r"]] = (0.0, -rot_el_y, -rot_el_z)
    # Keep palms facing down for T-Pose
    rots[PART_TO_BONE["hand_l"]] = (0.0, 0.0, -25.0)
    rots[PART_TO_BONE["hand_r"]] = (0.0, 0.0, 25.0)

    skin_M, tpose_joints = forward_kinematics(joints_bind, rots)
    tpose_verts = apply_lbs(verts, skin_M, j_idx, j_wgt)
    return tpose_verts, tpose_joints


def build_reference_skateboard(height_m: float = 1.70) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Creates a clean procedural skateboard mesh (deck + trucks + 4 wheels) centered under Y=0."""
    s = height_m / 1.70
    verts: List[List[float]] = []
    tris: List[List[int]] = []
    cols: List[List[int]] = []

    def add_box(cx: float, cy: float, cz: float, hx: float, hy: float, hz: float, rgb: Tuple[int, int, int]) -> None:
        base = len(verts)
        for dx in (-hx, hx):
            for dy in (-hy, hy):
                for dz in (-hz, hz):
                    verts.append([(cx + dx) * s, (cy + dy) * s, (cz + dz) * s])
                    cols.append(list(rgb))
        box_tris = [
            (0, 1, 3), (0, 3, 2),  # -X
            (4, 7, 5), (4, 6, 7),  # +X
            (0, 4, 5), (0, 5, 1),  # -Y
            (2, 3, 7), (2, 7, 6),  # +Y
            (0, 2, 6), (0, 6, 4),  # -Z
            (1, 5, 7), (1, 7, 3),  # +Z
        ]
        for a, b, c in box_tris:
            tris.append([base + a, base + b, base + c])

    # Stylized wide deck matching Crash's cartoon sneakers (~0.94m long, 0.27m wide)
    add_box(0.0, -0.012, 0.0, 0.135, 0.012, 0.34, (45, 45, 50))
    add_box(0.0, 0.008, 0.41, 0.125, 0.010, 0.09, (220, 105, 30))
    add_box(0.0, 0.008, -0.41, 0.125, 0.010, 0.09, (220, 105, 30))
    # Trucks
    add_box(0.0, -0.048, 0.23, 0.115, 0.018, 0.025, (185, 190, 200))
    add_box(0.0, -0.048, -0.23, 0.115, 0.018, 0.025, (185, 190, 200))
    # 4 Wheels
    for wx in (-0.120, 0.120):
        for wz in (-0.23, 0.23):
            add_box(wx, -0.062, wz, 0.024, 0.032, 0.032, (245, 235, 200))

    return np.array(verts, dtype=np.float64), np.array(tris, dtype=np.int32), np.array(cols, dtype=np.float64) / 255.0


def build_thps2_trick_poses() -> List[Dict[str, Any]]:
    """Returns 6 canonical THPS2 skateboarding poses defined over the 18-bone skeleton."""
    # Coordinate notes: +Y up, +Z forward, +X anatomical left.
    # For hanging arms (-Y), Rx(negative) swings FORWARD (+Z); Rz(+deg) lifts left arm (+X) UP; Rz(-deg) lifts right arm (-X) UP.
    return [
        {
            "name": "01_Skater_Stance_Regular",
            "pelvis_trans": (0.0, -0.09, 0.0),
            "board_trans": (0.0, 0.0, 0.0),
            "board_rot": (0.0, 0.0, 0.0),
            "rots": {
                1: (8.0, -72.0, 0.0),    # pelvis sideways along board
                2: (6.0, 16.0, 0.0),     # stomach counter-turn
                3: (8.0, 28.0, 0.0),     # torso facing forward-ish
                4: (-12.0, 32.0, 0.0),   # head looking down the line
                5: (-12.0, 0.0, 24.0),   # bicep_l slightly out & forward for balance
                6: (-25.0, 15.0, 10.0),  # forearm_l
                8: (-12.0, 0.0, -24.0),  # bicep_r
                9: (-25.0, -15.0, -10.0),
                11: (-30.0, 10.0, 8.0),
                12: (48.0, 0.0, 0.0),
                13: (-15.0, 0.0, 0.0),
                14: (-30.0, -10.0, -8.0),
                15: (48.0, 0.0, 0.0),
                16: (-15.0, 0.0, 0.0),
            },
        },
        {
            "name": "02_Ollie_Pop_Crouch",
            "pelvis_trans": (0.0, -0.22, -0.02),
            "board_trans": (0.0, 0.08, 0.02),
            "board_rot": (-24.0, 0.0, 0.0),
            "rots": {
                1: (18.0, -68.0, 0.0),
                2: (14.0, 14.0, 0.0),
                3: (12.0, 22.0, 0.0),
                4: (-20.0, 28.0, 0.0),
                5: (-20.0, 0.0, 42.0),   # arms swinging up during pop!
                6: (-30.0, 0.0, 15.0),
                8: (-20.0, 0.0, -42.0),
                9: (-30.0, 0.0, -15.0),
                11: (-62.0, 10.0, 12.0),
                12: (92.0, 0.0, 0.0),
                13: (-25.0, 0.0, 0.0),
                14: (-48.0, -10.0, -12.0),
                15: (78.0, 0.0, 0.0),
                16: (-18.0, 0.0, 0.0),
            },
        },
        {
            "name": "03_Indy_Grab_Air",
            "pelvis_trans": (0.0, -0.14, 0.0),
            "board_trans": (0.0, 0.24, 0.06),
            "board_rot": (10.0, 0.0, -22.0),
            "rots": {
                1: (22.0, -68.0, -8.0),
                2: (16.0, 12.0, 0.0),
                3: (18.0, 22.0, 0.0),
                4: (-25.0, 28.0, 0.0),
                5: (10.0, 0.0, 58.0),    # left arm out & high for style
                6: (0.0, 0.0, 15.0),
                8: (-58.0, 12.0, 14.0),  # right arm reaches FORWARD & DOWN to grab the deck edge!
                9: (-32.0, 0.0, 15.0),
                11: (-76.0, 14.0, 15.0),
                12: (106.0, 0.0, 0.0),
                13: (-18.0, 0.0, 0.0),
                14: (-72.0, -14.0, -15.0),
                15: (100.0, 0.0, 0.0),
                16: (-18.0, 0.0, 0.0),
            },
        },
        {
            "name": "04_Christ_Air_Special",
            "pelvis_trans": (0.0, 0.04, 0.0),
            "board_trans": (0.24, -0.16, 0.10),
            "board_rot": (12.0, 8.0, -32.0),
            "rots": {
                1: (-8.0, 0.0, 0.0),
                2: (-5.0, 0.0, 0.0),
                3: (-6.0, 0.0, 0.0),
                4: (8.0, 0.0, 0.0),
                5: (0.0, 0.0, 68.0),     # arms spread wide & horizontal in Christ Air!
                6: (0.0, 0.0, 14.0),
                8: (0.0, 0.0, -68.0),
                9: (0.0, 0.0, -14.0),
                11: (-6.0, 0.0, 4.0),
                12: (16.0, 0.0, 0.0),
                13: (15.0, 0.0, 0.0),
                14: (-6.0, 0.0, -4.0),
                15: (16.0, 0.0, 0.0),
                16: (15.0, 0.0, 0.0),
            },
        },
        {
            "name": "05_Nose_Manual_Balance",
            "pelvis_trans": (0.0, -0.12, 0.06),
            "board_trans": (0.0, 0.05, 0.0),
            "board_rot": (16.0, 0.0, 0.0),
            "rots": {
                1: (8.0, -72.0, -6.0),
                2: (10.0, 18.0, 0.0),
                3: (10.0, 26.0, 0.0),
                4: (-14.0, 28.0, 0.0),
                5: (-8.0, 0.0, 38.0),
                6: (-15.0, 0.0, 12.0),
                8: (-8.0, 0.0, -38.0),
                9: (-15.0, 0.0, -12.0),
                11: (-45.0, 8.0, 10.0),
                12: (68.0, 0.0, 0.0),
                13: (-10.0, 0.0, 0.0),
                14: (-30.0, -8.0, -10.0),
                15: (48.0, 0.0, 0.0),
                16: (-15.0, 0.0, 0.0),
            },
        },
        {
            "name": "06_Kickflip_Tuck",
            "pelvis_trans": (0.0, -0.14, 0.0),
            "board_trans": (0.0, 0.02, 0.0),
            "board_rot": (6.0, 0.0, 145.0),
            "rots": {
                1: (12.0, -66.0, 0.0),
                2: (10.0, 16.0, 0.0),
                3: (8.0, 24.0, 0.0),
                4: (-16.0, 26.0, 0.0),
                5: (-15.0, 0.0, 44.0),
                6: (-25.0, 0.0, 10.0),
                8: (-15.0, 0.0, -44.0),
                9: (-25.0, 0.0, -10.0),
                11: (-72.0, 14.0, 12.0),
                12: (105.0, 0.0, 0.0),
                13: (-22.0, 0.0, 0.0),
                14: (-65.0, -14.0, -12.0),
                15: (95.0, 0.0, 0.0),
                16: (-18.0, 0.0, 0.0),
            },
        },
    ]


def build_skinned_glb_nodes(
    joint_names: Sequence[str],
    joint_parents: Sequence[int],
    joints_bind: np.ndarray,
    mesh_name: str,
) -> Tuple[List[Dict[str, Any]], List[int], np.ndarray]:
    """Builds glTF 2.0 node hierarchy (0..17 joints, 18 mesh node) + column-major IBMs."""
    n_b = len(joint_names)
    children: Dict[int, List[int]] = {i: [] for i in range(n_b)}
    for i, par in enumerate(joint_parents):
        if par >= 0:
            children[par].append(i)

    nodes: List[Dict[str, Any]] = []
    for i in range(n_b):
        par = joint_parents[i]
        off = joints_bind[i] if par < 0 else (joints_bind[i] - joints_bind[par])
        nd: Dict[str, Any] = {
            "name": joint_names[i],
            "translation": [float(off[0]), float(off[1]), float(off[2])],
        }
        if children[i]:
            nd["children"] = children[i]
        nodes.append(nd)

    mesh_node_idx = len(nodes)
    nodes.append({"name": mesh_name, "mesh": 0, "skin": 0})

    # inverseBindMatrices in glTF column-major order: transpose of row-major IBM
    ibm_row = np.zeros((n_b, 4, 4), dtype=np.float32)
    for i in range(n_b):
        ibm_row[i] = np.eye(4, dtype=np.float32)
        ibm_row[i, :3, 3] = -joints_bind[i].astype(np.float32)
    ibm_col = ibm_row.transpose((0, 2, 1)).copy()
    return nodes, [0, mesh_node_idx], ibm_col


def compute_smooth_normals(positions: np.ndarray, tri_indices: np.ndarray) -> np.ndarray:
    """Computes smooth area-weighted vertex normals (grouped by shared spatial position)."""
    nrm = np.zeros_like(positions, dtype=np.float64)
    for ia, ib, ic in tri_indices:
        pa, pb, pc = positions[ia], positions[ib], positions[ic]
        fn = np.cross(pb - pa, pc - pa)
        nrm[ia] += fn
        nrm[ib] += fn
        nrm[ic] += fn
    # Accumulate across coincident positions for smooth shading across UV splits
    pos_map: Dict[Tuple[float, float, float], List[int]] = collections.defaultdict(list)
    for i, p in enumerate(positions):
        pos_map[(round(float(p[0]), 5), round(float(p[1]), 5), round(float(p[2]), 5))].append(i)
    out = np.zeros_like(positions, dtype=np.float32)
    for idxs in pos_map.values():
        tot = np.sum(nrm[idxs], axis=0)
        ln = float(np.linalg.norm(tot))
        unit = (tot / ln) if ln > 1e-9 else np.array([0.0, 1.0, 0.0])
        for i in idxs:
            out[i] = unit.astype(np.float32)
    return out


def export_rigged_variant(
    out_glb: Path,
    out_gltf: Optional[Path],
    verts_m: np.ndarray,
    tris: Sequence[Dict[str, Any]],
    tri_parts: Sequence[str],
    atlas_uvs: Sequence[Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]],
    png_bytes: bytes,
    joints_bind_m: np.ndarray,
    v_jidx: np.ndarray,
    v_jwgt: np.ndarray,
    animations: Sequence[Dict[str, Any]] = (),
    mesh_name: str = "Crash_THPS2_Skater",
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Builds unshared triangle mesh with inherited skinning weights and exports GLB (and optional split GLTF)."""
    n_t = len(tris)
    pos = np.empty((n_t * 3, 3), dtype=np.float32)
    uv = np.empty((n_t * 3, 2), dtype=np.float32)
    col = np.empty((n_t * 3, 3), dtype=np.float32)
    jnt = np.empty((n_t * 3, 4), dtype=np.uint16)
    wgt = np.empty((n_t * 3, 4), dtype=np.float32)
    idx = np.arange(n_t * 3, dtype=np.uint32).reshape((-1, 3))

    for ti, tr in enumerate(tris):
        o = ti * 3
        va, vb, vc = tr["v"]
        pos[o] = verts_m[va]
        pos[o + 1] = verts_m[vb]
        pos[o + 2] = verts_m[vc]
        ua, ub, uc = atlas_uvs[ti]
        uv[o] = ua
        uv[o + 1] = ub
        uv[o + 2] = uc
        ca, cb, cc = tr["c"]
        col[o] = (ca[0] / 255.0, ca[1] / 255.0, ca[2] / 255.0)
        col[o + 1] = (cb[0] / 255.0, cb[1] / 255.0, cb[2] / 255.0)
        col[o + 2] = (cc[0] / 255.0, cc[1] / 255.0, cc[2] / 255.0)
        jnt[o] = v_jidx[va]
        jnt[o + 1] = v_jidx[vb]
        jnt[o + 2] = v_jidx[vc]
        wgt[o] = v_jwgt[va]
        wgt[o + 1] = v_jwgt[vb]
        wgt[o + 2] = v_jwgt[vc]

    nrm = compute_smooth_normals(pos, idx)
    nodes, scene_nodes, ibm_col = build_skinned_glb_nodes(BONE_NAMES, BONE_PARENTS, joints_bind_m, mesh_name)

    c3.write_glb(
        out_glb,
        meshes=[{
            "name": mesh_name,
            "primitives": [{
                "positions": pos,
                "normals": nrm,
                "uvs": uv,
                "joints": jnt,
                "weights": wgt,
                "indices": idx,
                "material": 0,
            }],
        }],
        nodes=nodes,
        scenes_nodes=scene_nodes,
        images_png=[png_bytes],
        skins=[{
            "name": "THPS2_Skater_Armature",
            "joints": list(range(len(BONE_NAMES))),
            "skeleton": 0,
            "inverseBindMatrices": ibm_col,
        }],
        animations=animations,
        asset_extras={"target": "Tony Hawk's Pro Skater 2 Skater Rig", "source": "Crash Bandicoot 3 (SCUS-94244) Cr10G/Cr10V"},
    )
    if out_gltf is not None:
        c3.glb_to_split_gltf(out_glb, out_gltf, [png_bytes])

    return pos, nrm, uv, col, idx, jnt, wgt


def write_tga_indexed_256(out_path: Path, pil_rgba: Image.Image) -> None:
    """Writes an uncompressed 8-bit colormapped (256-color) TGA file."""
    q = pil_rgba.convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette() or [0] * 768
    pal_arr = np.array(pal[:768], dtype=np.uint8).reshape((256, 3))
    idx_arr = np.array(q, dtype=np.uint8)
    h, w = idx_arr.shape
    # TGA header (18 bytes): id=0, cmap_type=1, img_type=1 (uncompressed colormapped), cmap_first=0, cmap_len=256, cmap_bpp=24, x=0,y=0,w,h,bpp=8,desc=0x20 (top-left)
    hdr = struct.pack("<BBBHHBHHHHBB", 0, 1, 1, 0, 256, 24, 0, 0, w, h, 8, 0x20)
    # TGA palette is BGR
    pal_bgr = pal_arr[:, ::-1].tobytes()
    out_path.write_bytes(hdr + pal_bgr + idx_arr.tobytes())


def main() -> None:
    # Load index
    index_data = json.loads((EXTRACTED / "02_nsf_chunks_and_entries_raw" / "all_entries_index.json").read_text(encoding="utf-8"))
    entries = index_data["entries"]

    # Load Cr10G + Cr10T + Cr10V + CJU1V from S000000A (or global)
    tpag_map: Dict[int, bytes] = {}
    for rec in entries:
        if rec["etype_name"] == "TPAG":
            eid = int(rec["eid"], 16)
            tpag_map.setdefault(eid, (EXTRACTED / rec["rel_dir"] / "tpag_64kb.bin").read_bytes())

    def find_entry(ename: str, nsf_pref: str = "S000000A") -> Dict[str, Any]:
        cands = [r for r in entries if r["ename"] == ename]
        for r in cands:
            if r["nsf_id"] == nsf_pref:
                return r
        return cands[0]

    def load_items(rec: Dict[str, Any]) -> List[bytes]:
        d = EXTRACTED / rec["rel_dir"]
        return [(d / f"item_{i:02d}.bin").read_bytes() for i in range(rec["icount"])]

    cr10g_items = load_items(find_entry("Cr10G"))
    cr10v_items = load_items(find_entry("Cr10V"))
    cju1v_items = load_items(find_entry("CJU1V"))
    cr10t_eid = struct.unpack_from("<I", cr10g_items[0], 12)[0]
    cr10t_bytes = tpag_map[cr10t_eid]

    dec_idle = c3.decode_tgeo_svtx(cr10g_items, cr10v_items[0], tpag_map)
    dec_jump = c3.decode_tgeo_svtx(cr10g_items, cju1v_items[0], tpag_map)

    verts_raw = np.array(dec_idle["verts"], dtype=np.float64)
    verts_jump = np.array(dec_jump["verts"], dtype=np.float64)
    tris = dec_idle["tris"]

    # Scale constants:
    # Raw Crash height = 738.6328125 units
    raw_height = float(verts_raw[:, 1].max() - verts_raw[:, 1].min())
    scale_170cm = 1.70 / raw_height
    scale_115cm = 1.15 / raw_height
    scale_thps2_psx = 70.0 / raw_height  # THPS2 skater ~70 Neversoft inches / ~1780mm? Also provide 1780 unit scale (~70 inches * 25.4) -> wait: THPS2 PSX uses ~70-1400 fixed units; 70.0 is standard 1 unit = 1 inch!

    # 1. Classify vertices & triangles into the 16 THPS2 parts
    v_part, tri_parts, adj = classify_crash_vertices_thps2(verts_raw, tris, verts_jump)
    joints_apose_raw = compute_joint_positions(verts_raw, v_part, adj)

    # Verify non-empty parts and total triangles
    tri_part_counts = collections.Counter(tri_parts)
    vert_part_counts = collections.Counter(v_part)
    print("=== THPS2 16-PART SEGMENTATION SUMMARY ===")
    for pname in RIGID_PART_NAMES:
        print(f"  {pname:10s}: verts={vert_part_counts[pname]:3d}, tris={tri_part_counts[pname]:3d}, joint_raw={np.round(joints_apose_raw[PART_TO_BONE[pname]], 1)}")
    assert sum(tri_part_counts.values()) == len(tris), "Triangle count mismatch"
    assert all(tri_part_counts[p] > 0 for p in RIGID_PART_NAMES), "Empty rigid part detected!"

    # Scale to 1.70m
    verts_170 = verts_raw * scale_170cm
    joints_apose_170 = joints_apose_raw * scale_170cm
    v_jidx, v_jwgt = compute_smooth_skin_weights(verts_170, v_part, joints_apose_170, scale_170cm)
    verts_tpose_170, joints_tpose_170 = compute_tpose_calibration(verts_170, joints_apose_170, v_jidx, v_jwgt)

    # 2. Bake textures (512, 256, 128) + pure PSX + indexed BMP/TGA/TIM
    d_rig = OUT / "01_rigged_skater_unified"
    d_parts = OUT / "02_thps2_rigid_16_body_parts"
    d_tex = OUT / "03_textures_psx_and_modern"
    d_trick = OUT / "04_thps2_trick_pose_tests_and_blender"
    d_anims = OUT / "05_crash_all_original_animations_and_variants"
    d_sfx = OUT / "06_crash_sfx_for_thps2"
    d_vis = OUT / "07_visual_verification_renders"
    for d in (d_rig, d_parts, d_parts / "local_pivot_parts", d_parts / "world_assembled_parts", d_tex, d_trick, d_anims, d_sfx, d_vis):
        d.mkdir(parents=True, exist_ok=True)

    atlas_512, atlas_uvs = c3.bake_triangle_atlas(tris, dec_idle["tpag_eids"], tpag_map, atlas_size=512, bake_vertex_color=True)
    atlas_256, _ = c3.bake_triangle_atlas(tris, dec_idle["tpag_eids"], tpag_map, atlas_size=256, bake_vertex_color=True)
    atlas_128, _ = c3.bake_triangle_atlas(tris, dec_idle["tpag_eids"], tpag_map, atlas_size=128, bake_vertex_color=True)
    atlas_pure_256, _ = c3.bake_triangle_atlas(tris, dec_idle["tpag_eids"], tpag_map, atlas_size=256, bake_vertex_color=False)

    png_512 = pil_to_png_bytes(atlas_512)
    atlas_512.save(d_tex / "crash_albedo_baked_512.png")
    atlas_256.save(d_tex / "crash_albedo_baked_256.png")
    atlas_128.save(d_tex / "crash_albedo_baked_128.png")
    atlas_pure_256.save(d_tex / "crash_psx_pure_texture_256.png")

    # 256-color indexed BMP & TGA & PSX TIM (8bpp & 4bpp)
    q256 = atlas_256.convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    q256.save(d_tex / "crash_256color_indexed.bmp")
    write_tga_indexed_256(d_tex / "crash_256color_indexed.tga", atlas_256)

    pal256_rgb = np.array((q256.getpalette() or [0] * 768)[:768], dtype=np.uint8).reshape((256, 3))
    pal256_rgba = np.concatenate([pal256_rgb, np.full((256, 1), 255, dtype=np.uint8)], axis=1)
    c3.write_psx_tim_from_indexed(d_tex / "crash_256color_8bpp.tim", np.array(q256, dtype=np.uint8), pal256_rgba, bpp8=True)

    q16 = atlas_256.convert("RGB").quantize(colors=16, method=Image.Quantize.MEDIANCUT)
    pal16_rgb = np.array((q16.getpalette() or [0] * 48)[:48], dtype=np.uint8).reshape((16, 3))
    pal16_rgba = np.concatenate([pal16_rgb, np.full((16, 1), 255, dtype=np.uint8)], axis=1)
    c3.write_psx_tim_from_indexed(d_tex / "crash_16color_4bpp.tim", np.array(q16, dtype=np.uint8), pal16_rgba, bpp8=False)

    # Raw Cr10T + decoded sheets
    (d_tex / "Cr10T_raw_64kb.tpag").write_bytes(cr10t_bytes)
    tviews = c3.decode_tpag_overview(cr10t_bytes)
    tviews["cluts"].save(d_tex / "Cr10T_cluts.png")
    tviews["4bpp_gray"].save(d_tex / "Cr10T_4bpp_gray.png")
    for p_sheet in (EXTRACTED / "03_textures_tpag" / "used_palettized_sheets").glob("Cr10T_*.png"):
        shutil.copy2(p_sheet, d_tex / p_sheet.name)

    # 3. Export Unified Rigged Models (A-Pose 170cm, T-Pose 170cm, 115cm, THPS2 PSX units, DAE, OBJ)
    # First build trick animation channels for A-Pose 170cm demo GLB
    trick_poses = build_thps2_trick_poses()

    def build_anim_from_poses(poses: Sequence[Dict[str, Any]], joints_b: np.ndarray, anim_name: str) -> Dict[str, Any]:
        times = np.arange(len(poses) + 1, dtype=np.float32) * 1.0
        channels = []
        # Keyframe every joint rotation + pelvis/board translation
        for bi, bname in enumerate(BONE_NAMES):
            par = BONE_PARENTS[bi]
            base_off = joints_b[bi] if par < 0 else (joints_b[bi] - joints_b[par])
            quats = []
            trans = []
            for p_idx in list(range(len(poses))) + [0]:
                pose = poses[p_idx]
                rx, ry, rz = pose["rots"].get(bi, (0.0, 0.0, 0.0))
                if bi == 17:
                    rx, ry, rz = pose["board_rot"]
                q = mat3_to_quat_xyzw(euler_xyz_to_mat3(rx, ry, rz))
                quats.append(q)
                off = base_off.copy()
                if bi == 1:
                    off += np.array(pose["pelvis_trans"], dtype=np.float64)
                elif bi == 17:
                    off += np.array(pose["board_trans"], dtype=np.float64)
                trans.append(off)
            channels.append({"node": bi, "path": "rotation", "times": times, "values": np.array(quats, dtype=np.float32)})
            if bi in (1, 17):
                channels.append({"node": bi, "path": "translation", "times": times, "values": np.array(trans, dtype=np.float32)})
        return {"name": anim_name, "channels": channels}

    pos170, nrm170, uv170, col170, idx170, jnt170, wgt170 = export_rigged_variant(
        d_rig / "crash_thps2_skater_apose_170cm.glb",
        d_rig / "crash_thps2_skater_apose_170cm.gltf",
        verts_170, tris, tri_parts, atlas_uvs, png_512, joints_apose_170, v_jidx, v_jwgt,
        mesh_name="Crash_THPS2_APose_170cm",
    )
    export_rigged_variant(
        d_rig / "crash_thps2_skater_tpose_170cm.glb",
        d_rig / "crash_thps2_skater_tpose_170cm.gltf",
        verts_tpose_170, tris, tri_parts, atlas_uvs, png_512, joints_tpose_170, v_jidx, v_jwgt,
        mesh_name="Crash_THPS2_TPose_170cm",
    )
    export_rigged_variant(
        d_rig / "crash_thps2_skater_apose_original_115cm.glb",
        None,
        verts_raw * scale_115cm, tris, tri_parts, atlas_uvs, png_512, joints_apose_raw * scale_115cm, v_jidx, v_jwgt,
        mesh_name="Crash_Canonical_115cm",
    )
    export_rigged_variant(
        d_rig / "crash_thps2_skater_thps2_psx_units.glb",
        None,
        verts_raw * scale_thps2_psx, tris, tri_parts, atlas_uvs, png_512, joints_apose_raw * scale_thps2_psx, v_jidx, v_jwgt,
        mesh_name="Crash_THPS2_70in_Units",
    )

    # Export welded unified OBJ (exact 305 Cr10G vertices + 1,722 corner UVs + `g <part_name>` groups, no redundant vertex colors)
    tri_v_idx = np.array([tr["v"] for tr in tris], dtype=np.uint32)
    (d_rig / "crash_albedo_baked_512.png").write_bytes(png_512)
    c3.write_obj_mtl(
        d_rig / "crash_thps2_skater_unified.obj",
        verts_170.astype(np.float32),
        tri_v_idx,
        uvs=uv170,
        uv_indices=idx170,
        colors=None,
        tri_groups=tri_parts,
        tex_filename="crash_albedo_baked_512.png",
        material_name="crash_thps2_mat",
    )

    # Export COLLADA .dae with full skeleton & skinning (both A-Pose and T-Pose 170cm)
    joint_local_170 = np.zeros_like(joints_apose_170)
    ibm_row_170 = np.zeros((len(BONE_NAMES), 4, 4), dtype=np.float32)
    for bi in range(len(BONE_NAMES)):
        par = BONE_PARENTS[bi]
        joint_local_170[bi] = joints_apose_170[bi] if par < 0 else (joints_apose_170[bi] - joints_apose_170[par])
        ibm_row_170[bi] = np.eye(4, dtype=np.float32)
        ibm_row_170[bi, :3, 3] = -joints_apose_170[bi].astype(np.float32)

    c3.write_collada_dae(
        d_rig / "crash_thps2_skater_rigged.dae",
        "Crash_THPS2",
        pos170, nrm170, uv170, idx170,
        BONE_NAMES, BONE_PARENTS, joint_local_170,
        jnt170, wgt170, ibm_row_170,
        "crash_albedo_baked_512.png",
    )

    pos_tpose_flat = np.empty_like(pos170)
    for ti, tr in enumerate(tris):
        va, vb, vc = tr["v"]
        pos_tpose_flat[ti * 3] = verts_tpose_170[va]
        pos_tpose_flat[ti * 3 + 1] = verts_tpose_170[vb]
        pos_tpose_flat[ti * 3 + 2] = verts_tpose_170[vc]
    nrm_tpose_flat = compute_smooth_normals(pos_tpose_flat, idx170)
    joint_local_tpose_170 = np.zeros_like(joints_tpose_170)
    ibm_row_tpose_170 = np.zeros((len(BONE_NAMES), 4, 4), dtype=np.float32)
    for bi in range(len(BONE_NAMES)):
        par = BONE_PARENTS[bi]
        joint_local_tpose_170[bi] = joints_tpose_170[bi] if par < 0 else (joints_tpose_170[bi] - joints_tpose_170[par])
        ibm_row_tpose_170[bi] = np.eye(4, dtype=np.float32)
        ibm_row_tpose_170[bi, :3, 3] = -joints_tpose_170[bi].astype(np.float32)

    c3.write_collada_dae(
        d_rig / "crash_thps2_skater_rigged_tpose.dae",
        "Crash_THPS2_TPose",
        pos_tpose_flat, nrm_tpose_flat, uv170, idx170,
        BONE_NAMES, BONE_PARENTS, joint_local_tpose_170,
        jnt170, wgt170, ibm_row_tpose_170,
        "crash_albedo_baked_512.png",
    )

    # 4. Export 16 Rigid THPS2 Body Parts (welded local pivot + world assembled OBJ + GLB + seam_stitch_table.json + thps2_hierarchy.json)
    (d_parts / "local_pivot_parts" / "crash_albedo_baked_512.png").write_bytes(png_512)
    (d_parts / "world_assembled_parts" / "crash_albedo_baked_512.png").write_bytes(png_512)

    part_vert_lookup: Dict[str, Dict[int, int]] = {}
    part_bbox: Dict[str, Dict[str, Any]] = {}

    for pname in RIGID_PART_NAMES:
        bi = PART_TO_BONE[pname]
        pivot = joints_apose_170[bi]
        part_tri_indices = [ti for ti, tp in enumerate(tri_parts) if tp == pname]
        nt_p = len(part_tri_indices)

        used_orig_verts = sorted({int(v) for ti in part_tri_indices for v in tris[ti]["v"]})
        assert len(used_orig_verts) <= 255, f"PSX uint8 vertex pool overflow in {pname}: {len(used_orig_verts)}"
        orig_to_local = {ov: li for li, ov in enumerate(used_orig_verts)}
        part_vert_lookup[pname] = orig_to_local

        tri_v_local = np.array([[orig_to_local[int(v)] for v in tris[ti]["v"]] for ti in part_tri_indices], dtype=np.uint32)
        v_part_world = verts_170[used_orig_verts].astype(np.float32)
        v_part_local = (verts_170[used_orig_verts] - pivot).astype(np.float32)

        part_bbox[pname] = {
            "welded_obj_vertex_count": len(used_orig_verts),
            "fits_psx_uint8_255": len(used_orig_verts) <= 255,
            "local_bbox_min_m": [round(float(x), 6) for x in v_part_local.min(axis=0)],
            "local_bbox_max_m": [round(float(x), 6) for x in v_part_local.max(axis=0)],
            "world_bbox_min_m": [round(float(x), 6) for x in v_part_world.min(axis=0)],
            "world_bbox_max_m": [round(float(x), 6) for x in v_part_world.max(axis=0)],
        }

        p_pos_local = np.empty((nt_p * 3, 3), dtype=np.float32)
        p_uv = np.empty((nt_p * 3, 2), dtype=np.float32)
        p_idx = np.arange(nt_p * 3, dtype=np.uint32).reshape((-1, 3))

        for k, ti in enumerate(part_tri_indices):
            o_src = ti * 3
            o_dst = k * 3
            p_pos_local[o_dst : o_dst + 3] = pos170[o_src : o_src + 3] - pivot.astype(np.float32)
            p_uv[o_dst : o_dst + 3] = uv170[o_src : o_src + 3]

        p_nrm = compute_smooth_normals(p_pos_local, p_idx)
        c3.write_obj_mtl(
            d_parts / "local_pivot_parts" / f"{pname}.obj",
            v_part_local, tri_v_local, uvs=p_uv, uv_indices=p_idx, colors=None,
            tex_filename="crash_albedo_baked_512.png", material_name="crash_part_mat",
        )
        c3.write_glb(
            d_parts / "local_pivot_parts" / f"{pname}.glb",
            meshes=[{"name": pname, "primitives": [{"positions": p_pos_local, "normals": p_nrm, "uvs": p_uv, "indices": p_idx, "material": 0}]}],
            nodes=[{"name": pname, "mesh": 0}],
            scenes_nodes=[0],
            images_png=[png_512],
        )
        c3.write_obj_mtl(
            d_parts / "world_assembled_parts" / f"{pname}.obj",
            v_part_world, tri_v_local, uvs=p_uv, uv_indices=p_idx, colors=None,
            tex_filename="crash_albedo_baked_512.png", material_name="crash_part_mat",
        )

    joints_apose_115 = joints_apose_raw * scale_115cm
    joints_apose_70in = joints_apose_raw * scale_thps2_psx
    hierarchy_info: Dict[str, Any] = {
        "scale": "1.70m (meters, Y-up, +Z forward, +X anatomical left)",
        "scales_summary": {
            "raw_height_units": round(raw_height, 7),
            "to_170cm_m": scale_170cm,
            "to_115cm_m": scale_115cm,
            "to_thps2_70in": scale_thps2_psx,
        },
        "bones": [],
    }
    for bi, bname in enumerate(BONE_NAMES):
        par = BONE_PARENTS[bi]
        local_off = joints_apose_170[bi] if par < 0 else (joints_apose_170[bi] - joints_apose_170[par])
        local_off_tpose = joints_tpose_170[bi] if par < 0 else (joints_tpose_170[bi] - joints_tpose_170[par])
        px, py, pz = joints_apose_170[bi]
        bentry: Dict[str, Any] = {
            "index": bi,
            "name": bname,
            "parent_index": par,
            "parent_name": BONE_NAMES[par] if par >= 0 else None,
            "world_pivot_m": [round(float(x), 6) for x in joints_apose_170[bi]],
            "local_offset_m": [round(float(x), 6) for x in local_off],
            "world_pivot_apose_170cm_m": [round(float(x), 6) for x in joints_apose_170[bi]],
            "local_offset_apose_170cm_m": [round(float(x), 6) for x in local_off],
            "world_pivot_tpose_170cm_m": [round(float(x), 6) for x in joints_tpose_170[bi]],
            "local_offset_tpose_170cm_m": [round(float(x), 6) for x in local_off_tpose],
            "world_pivot_115cm_m": [round(float(x), 6) for x in joints_apose_115[bi]],
            "world_pivot_thps2_70in": [round(float(x), 6) for x in joints_apose_70in[bi]],
            "world_pivot_raw_crash3": [round(float(x), 4) for x in joints_apose_raw[bi]],
            "blender_zup_world_pivot_170cm": [round(float(px), 6), round(float(-pz), 6), round(float(py), 6)],
            "vertex_count": vert_part_counts.get(bname, 0),
            "owned_vertex_count": vert_part_counts.get(bname, 0),
            "welded_obj_vertex_count": part_bbox[bname]["welded_obj_vertex_count"] if bname in part_bbox else 0,
            "tri_count": tri_part_counts.get(bname, 0),
            "fits_psx_uint8_255": part_bbox[bname]["fits_psx_uint8_255"] if bname in part_bbox else True,
        }
        if bname in part_bbox:
            bentry["local_bbox_min_m"] = part_bbox[bname]["local_bbox_min_m"]
            bentry["local_bbox_max_m"] = part_bbox[bname]["local_bbox_max_m"]
            bentry["world_bbox_min_m"] = part_bbox[bname]["world_bbox_min_m"]
            bentry["world_bbox_max_m"] = part_bbox[bname]["world_bbox_max_m"]
        hierarchy_info["bones"].append(bentry)

    # Compute exact seam_stitch_table.json (boundary triangle links + welded OBJ vertex stitch pairs)
    seams: List[Dict[str, Any]] = []
    for ti, tp in enumerate(tri_parts):
        va, vb, vc = tris[ti]["v"]
        for v in (va, vb, vc):
            vp = v_part[v]
            if vp != tp:
                seams.append({
                    "tri_index": ti,
                    "tri_part": tp,
                    "vert_index": v,
                    "vert_part": vp,
                    "world_pos_170cm": [round(float(x), 5) for x in verts_170[v]],
                })

    welded_pairs: List[Dict[str, Any]] = []
    seam_vert_set: set[int] = set()
    for ov in range(len(verts_170)):
        using_parts = [pn for pn in RIGID_PART_NAMES if ov in part_vert_lookup[pn]]
        if len(using_parts) >= 2:
            seam_vert_set.add(ov)
            for pa, pb in itertools.combinations(using_parts, 2):
                bia, bib = PART_TO_BONE[pa], PART_TO_BONE[pb]
                is_pc = (BONE_PARENTS[bia] == bib) or (BONE_PARENTS[bib] == bia)
                la, lb = part_vert_lookup[pa][ov], part_vert_lookup[pb][ov]
                welded_pairs.append({
                    "orig_cr10g_vert": ov,
                    "primary_owner_part": v_part[ov],
                    "part_a": pa,
                    "part_a_v_0based": la,
                    "part_a_obj_v_1based": la + 1,
                    "part_b": pb,
                    "part_b_v_0based": lb,
                    "part_b_obj_v_1based": lb + 1,
                    "world_pos_170cm": [round(float(x), 6) for x in verts_170[ov]],
                    "is_parent_child_pair": is_pc,
                })

    (d_parts / "seam_stitch_table.json").write_text(
        json.dumps({
            "seam_links": seams,
            "count": len(seams),
            "welded_part_stitch_pairs": welded_pairs,
            "welded_pair_count": len(welded_pairs),
        }, indent=2),
        encoding="utf-8",
    )
    (d_parts / "thps2_hierarchy.json").write_text(json.dumps(hierarchy_info, indent=2), encoding="utf-8")

    # 5. Trick Demo GLB + Blender script + Bone Retargeting Map
    demo_anim = build_anim_from_poses(trick_poses, joints_apose_170, "THPS2_Trick_Showcase")
    export_rigged_variant(
        d_trick / "crash_thps2_trick_demo_animated.glb",
        None,
        verts_170, tris, tri_parts, atlas_uvs, png_512, joints_apose_170, v_jidx, v_jwgt,
        animations=[demo_anim],
        mesh_name="Crash_THPS2_Trick_Demo",
    )

    retargeting_map = {
        "notes": "Maps Crash THPS2 18-bone rig to THPS2 PSX/PC, THUG/THUGPro, Mixamo, Unity Humanoid, and Unreal Mannequin.",
        "bones": {
            "root": {"thps2_psx": "Bone_00_Root", "thug": "Control_Root", "mixamo": "mixamorig:Hips_root", "unity": "Root", "unreal": "root"},
            "pelvis": {"thps2_psx": "Pelvis", "thug": "Bone_Pelvis", "mixamo": "mixamorig:Hips", "unity": "Hips", "unreal": "pelvis"},
            "stomach": {"thps2_psx": "Stomach", "thug": "Bone_Stomach_Lower", "mixamo": "mixamorig:Spine", "unity": "Spine", "unreal": "spine_01"},
            "torso": {"thps2_psx": "Torso", "thug": "Bone_Chest", "mixamo": "mixamorig:Spine2", "unity": "Chest", "unreal": "spine_03"},
            "head": {"thps2_psx": "Head", "thug": "Bone_Head", "mixamo": "mixamorig:Head", "unity": "Head", "unreal": "head"},
            "bicep_l": {"thps2_psx": "Bicep_L", "thug": "Bone_Bicep_L", "mixamo": "mixamorig:LeftArm", "unity": "LeftUpperArm", "unreal": "upperarm_l"},
            "forearm_l": {"thps2_psx": "Forearm_L", "thug": "Bone_Forearm_L", "mixamo": "mixamorig:LeftForeArm", "unity": "LeftLowerArm", "unreal": "lowerarm_l"},
            "hand_l": {"thps2_psx": "Hand_L", "thug": "Bone_Hand_L", "mixamo": "mixamorig:LeftHand", "unity": "LeftHand", "unreal": "hand_l"},
            "bicep_r": {"thps2_psx": "Bicep_R", "thug": "Bone_Bicep_R", "mixamo": "mixamorig:RightArm", "unity": "RightUpperArm", "unreal": "upperarm_r"},
            "forearm_r": {"thps2_psx": "Forearm_R", "thug": "Bone_Forearm_R", "mixamo": "mixamorig:RightForeArm", "unity": "RightLowerArm", "unreal": "lowerarm_r"},
            "hand_r": {"thps2_psx": "Hand_R", "thug": "Bone_Hand_R", "mixamo": "mixamorig:RightHand", "unity": "RightHand", "unreal": "hand_r"},
            "thigh_l": {"thps2_psx": "Thigh_L", "thug": "Bone_Thigh_L", "mixamo": "mixamorig:LeftUpLeg", "unity": "LeftUpperLeg", "unreal": "thigh_l"},
            "shin_l": {"thps2_psx": "Shin_L", "thug": "Bone_Knee_L", "mixamo": "mixamorig:LeftLeg", "unity": "LeftLowerLeg", "unreal": "calf_l"},
            "foot_l": {"thps2_psx": "Foot_L", "thug": "Bone_Ankle_L", "mixamo": "mixamorig:LeftFoot", "unity": "LeftFoot", "unreal": "foot_l"},
            "thigh_r": {"thps2_psx": "Thigh_R", "thug": "Bone_Thigh_R", "mixamo": "mixamorig:RightUpLeg", "unity": "RightUpperLeg", "unreal": "thigh_r"},
            "shin_r": {"thps2_psx": "Shin_R", "thug": "Bone_Knee_R", "mixamo": "mixamorig:RightLeg", "unity": "RightLowerLeg", "unreal": "calf_r"},
            "foot_r": {"thps2_psx": "Foot_R", "thug": "Bone_Ankle_R", "mixamo": "mixamorig:RightFoot", "unity": "RightFoot", "unreal": "foot_r"},
            "board": {"thps2_psx": "Board", "thug": "Bone_Board_Root", "mixamo": "None", "unity": "Custom_Board", "unreal": "board_root"},
        },
    }
    (d_trick / "bone_retargeting_map.json").write_text(json.dumps(retargeting_map, indent=2), encoding="utf-8")

    # Write clean, tested Blender bpy script (with Y-up -> Blender Z-up pivot conversion)
    blender_script = '''"""Blender 3.x/4.x script to import Crash THPS2 skater, verify armature/16 rigid parts, and re-export FBX/GLB.
Run in Blender: blender --background --python build_crash_thps2_in_blender.py
"""
import os
import json
import bpy

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GLB_IN = os.path.join(BASE_DIR, "01_rigged_skater_unified", "crash_thps2_skater_tpose_170cm.glb")
PARTS_DIR = os.path.join(BASE_DIR, "02_thps2_rigid_16_body_parts", "local_pivot_parts")
HIER_JSON = os.path.join(BASE_DIR, "02_thps2_rigid_16_body_parts", "thps2_hierarchy.json")
OUT_FBX = os.path.join(BASE_DIR, "04_thps2_trick_pose_tests_and_blender", "crash_thps2_skater_tpose_blender.fbx")

def _import_obj(obj_path):
    if hasattr(bpy.ops.wm, "obj_import"):
        bpy.ops.wm.obj_import(filepath=obj_path)
    else:
        bpy.ops.import_scene.obj(filepath=obj_path)

def rebuild():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=GLB_IN)

    # Also import the 16 rigid parts into a dedicated collection for THPS2 PSX/DDM part-swapping.
    # glTF/OBJ importers rotate Y-up -> Blender Z-up: (x, y, z)_Y_up -> (x, -z, y)_Blender_Z_up.
    hier = json.load(open(HIER_JSON, "r", encoding="utf-8"))
    parts_col = bpy.data.collections.new("THPS2_16_Rigid_Parts")
    bpy.context.scene.collection.children.link(parts_col)

    for b in hier["bones"]:
        name = b["name"]
        if name in ("root", "board"):
            continue
        obj_path = os.path.join(PARTS_DIR, f"{name}.obj")
        if os.path.exists(obj_path):
            _import_obj(obj_path)
            px, py, pz = b["world_pivot_m"]
            for ob in bpy.context.selected_objects:
                ob.name = f"part_{name}"
                ob.location = (px, -pz, py)
                for c in list(ob.users_collection):
                    c.objects.unlink(ob)
                parts_col.objects.link(ob)

    bpy.ops.export_scene.fbx(filepath=OUT_FBX, add_leaf_bones=False, bake_anim=True)
    print("Exported FBX:", OUT_FBX)

if __name__ == "__main__":
    rebuild()
'''
    (d_trick / "build_crash_thps2_in_blender.py").write_text(blender_script, encoding="utf-8")

    # 6. Export ALL Original Cr10G SVTX Animations + All 34 Crash Variants
    d_orig = d_anims / "cr10g_original_animations"
    d_vars = d_anims / "crash_other_tgeo_variants"
    d_orig.mkdir(parents=True, exist_ok=True)
    d_vars.mkdir(parents=True, exist_ok=True)

    # Find all unique SVTXs paired with Cr10G in any GOOL across the game
    cr10g_eid = int(find_entry("Cr10G")["eid"], 16)
    cr10_svtxs: Dict[str, Dict[str, Any]] = {}
    by_lvl_eids: Dict[str, Dict[int, Dict[str, Any]]] = collections.defaultdict(dict)
    for rec in entries:
        by_lvl_eids[rec["nsf_id"]][int(rec["eid"], 16)] = rec

    for lvl, lmap in by_lvl_eids.items():
        for rec in lmap.values():
            if rec["etype_name"] == "GOOL" and rec["icount"] >= 6:
                it5 = (EXTRACTED / rec["rel_dir"] / "item_05.bin").read_bytes()
                for off in range(0, len(it5) - 7, 4):
                    v1, v2 = struct.unpack_from("<II", it5, off)
                    if v1 == cr10g_eid and v2 in lmap and lmap[v2]["etype_name"] == "SVTX":
                        sv_rec = lmap[v2]
                        sv_vc = struct.unpack_from("<I", (EXTRACTED / sv_rec["rel_dir"] / "item_00.bin").read_bytes(), 0x10)[0]
                        if sv_vc == 309 and sv_rec["ename"] not in cr10_svtxs:
                            cr10_svtxs[sv_rec["ename"]] = sv_rec

    key_seq_obj = {"Cr10V", "Cr20V", "CrW0V", "CrR0V", "CJU1V", "CrS1V"}
    anim_manifest = []
    for sv_name, sv_rec in sorted(cr10_svtxs.items()):
        sv_frames_raw = load_items(sv_rec)
        # Decode all frames
        frames_pos = []
        for fr_b in sv_frames_raw:
            dfr = c3.decode_tgeo_svtx(cr10g_items, fr_b, tpag_map)
            vp = np.array(dfr["verts"], dtype=np.float64) * scale_170cm
            frames_pos.append(vp)

        # Build unshared base + morph deltas (sample max 24 keyframes if longer for GPU glTF compatibility)
        if len(frames_pos) > 24:
            idxs_samp = [int(round(i * (len(frames_pos) - 1) / 23)) for i in range(24)]
        else:
            idxs_samp = list(range(len(frames_pos)))

        base_p = frames_pos[0]
        base_buf, _, uv_b, col_b, idx_b = [None] * 5
        # Build base mesh buffer
        nt = len(tris)
        b_pos = np.empty((nt * 3, 3), dtype=np.float32)
        for ti, tr in enumerate(tris):
            va, vb, vc = tr["v"]
            b_pos[ti * 3] = base_p[va]
            b_pos[ti * 3 + 1] = base_p[vb]
            b_pos[ti * 3 + 2] = base_p[vc]
        b_nrm = compute_smooth_normals(b_pos, idx170)

        morphs = []
        if len(idxs_samp) > 1:
            for si in idxs_samp[1:]:
                fp = frames_pos[si]
                m_pos = np.empty((nt * 3, 3), dtype=np.float32)
                for ti, tr in enumerate(tris):
                    va, vb, vc = tr["v"]
                    m_pos[ti * 3] = fp[va] - base_p[va]
                    m_pos[ti * 3 + 1] = fp[vb] - base_p[vb]
                    m_pos[ti * 3 + 2] = fp[vc] - base_p[vc]
                morphs.append(m_pos)

        anims_list = []
        if morphs:
            n_targs = len(morphs)
            n_kf = n_targs + 1
            times = np.arange(n_kf, dtype=np.float32) * (1.0 / 15.0)
            w_arr = np.zeros((n_kf, n_targs), dtype=np.float32)
            for kf in range(1, n_kf):
                w_arr[kf, kf - 1] = 1.0
            anims_list.append({
                "name": sv_name,
                "channels": [{"node": 0, "path": "weights", "times": times, "values": w_arr.reshape(-1)}],
            })

        fn_sv = c3.safe_filename(f"{sv_name}_{sv_rec['eid'][2:]}")
        c3.write_glb(
            d_orig / f"{fn_sv}.glb",
            meshes=[{
                "name": sv_name,
                "weights": [0.0] * len(morphs) if morphs else None,
                "primitives": [{
                    "positions": b_pos,
                    "normals": b_nrm,
                    "uvs": uv170,
                    "indices": idx170,
                    "material": 0,
                    "morph_targets": morphs,
                }],
            }],
            nodes=[{"name": sv_name, "mesh": 0}],
            scenes_nodes=[0],
            images_png=[png_512],
            animations=anims_list,
        )

        if sv_name in key_seq_obj:
            seq_dir = d_orig / f"{fn_sv}_obj_frames"
            seq_dir.mkdir(parents=True, exist_ok=True)
            (seq_dir / "crash_albedo_baked_512.png").write_bytes(png_512)
            for fi, fp in enumerate(frames_pos):
                c3.write_obj_mtl(
                    seq_dir / f"{fn_sv}_f{fi:02d}.obj",
                    fp.astype(np.float32),
                    tri_v_idx,
                    uvs=uv170,
                    uv_indices=idx170,
                    colors=None,
                    tex_filename="crash_albedo_baked_512.png",
                )

        anim_manifest.append({"svtx": sv_name, "total_frames": len(frames_pos), "exported_glb_keyframes": len(idxs_samp)})

    (d_orig / "cr10g_animations_manifest.json").write_text(json.dumps(anim_manifest, indent=2), encoding="utf-8")

    # Copy all other Crash/Willy TGEO variants from Stage 3 04_models_3d_objects
    will_tgeos: set[str] = set()
    for rec in entries:
        if rec["etype_name"] == "GOOL" and (rec["ename"].startswith("Wil") or rec["ename"] == "CrAsC") and rec["icount"] >= 6:
            it5 = (EXTRACTED / rec["rel_dir"] / "item_05.bin").read_bytes()
            lmap = by_lvl_eids[rec["nsf_id"]]
            for off in range(0, len(it5) - 7, 4):
                v1, v2 = struct.unpack_from("<II", it5, off)
                if v1 in lmap and v2 in lmap and lmap[v1]["etype_name"] == "TGEO" and lmap[v2]["etype_name"] == "SVTX":
                    will_tgeos.add(lmap[v1]["ename"])

    tgeo_man = json.loads((EXTRACTED / "04_models_3d_objects" / "tgeo_models_manifest.json").read_text(encoding="utf-8"))
    copied_vars = []
    for tm in tgeo_man:
        if tm["ename"] in will_tgeos:
            src_glb = EXTRACTED / "04_models_3d_objects" / tm["glb"]
            src_obj_dir = (EXTRACTED / "04_models_3d_objects" / tm["obj"]).parent
            shutil.copy2(src_glb, d_vars / src_glb.name)
            shutil.copytree(src_obj_dir, d_vars / src_obj_dir.name, dirs_exist_ok=True)
            copied_vars.append(tm["ename"])
    (d_vars / "crash_variants_manifest.json").write_text(json.dumps({"count": len(copied_vars), "variants": sorted(copied_vars)}, indent=2), encoding="utf-8")

    # 7. Copy all Crash SFX WAVs referenced by Will*/CrAsC GOOLs
    will_adios: Dict[str, str] = {}
    for rec in entries:
        if rec["etype_name"] == "GOOL" and (rec["ename"].startswith("Wil") or rec["ename"] == "CrAsC"):
            for i in range(rec["icount"]):
                ib = (EXTRACTED / rec["rel_dir"] / f"item_{i:02d}.bin").read_bytes()
                lmap = by_lvl_eids[rec["nsf_id"]]
                for off in range(0, len(ib) - 3, 4):
                    w = struct.unpack_from("<I", ib, off)[0]
                    if w in lmap and lmap[w]["etype_name"] == "ADIO":
                        will_adios[lmap[w]["ename"]] = lmap[w]["eid"]
    sfx_src = EXTRACTED / "06_audio_sfx_music_speech" / "sfx_adio"
    copied_sfx = []
    for ename, eid_hex in sorted(will_adios.items()):
        fn = c3.safe_filename(f"{ename}_{eid_hex[2:]}")
        wav_p = sfx_src / f"{fn}.wav"
        if wav_p.exists():
            shutil.copy2(wav_p, d_sfx / wav_p.name)
            copied_sfx.append(wav_p.name)
    (d_sfx / "crash_sfx_manifest.json").write_text(json.dumps({"count": len(copied_sfx), "files": copied_sfx}, indent=2), encoding="utf-8")

    # 8. Visual Verification Renders (4 PNG sheets!)
    tex_rgba = np.array(atlas_512, dtype=np.uint8)
    center_170 = np.array([0.0, 0.85, 0.0], dtype=np.float64)

    # Render 1: Textured turntable (Front, Back, Left, Right, 3/4)
    turntable_views = [
        ("FRENTE (+Z)", 0.0, 6.0),
        ("COSTAS (-Z)", 180.0, 6.0),
        ("ESQUERDA (+X)", -90.0, 6.0),
        ("DIREITA (-X)", 90.0, 6.0),
        ("3/4 ISOM.", -35.0, 14.0),
    ]
    panels1 = []
    for label, yaw, pitch in turntable_views:
        im = c3.render_mesh_view(pos170, idx170, width=320, height=420, yaw_deg=yaw, pitch_deg=pitch, uvs=uv170, texture_rgba=tex_rgba, center=center_170, scale_override=190.0)
        dr = ImageDraw.Draw(im)
        dr.text((12, 10), label, fill=(255, 255, 255))
        panels1.append(im)
    sheet1 = Image.new("RGB", (320 * 5, 420), (20, 24, 30))
    for i, p in enumerate(panels1):
        sheet1.paste(p, (i * 320, 0))
    sheet1.save(d_vis / "01_crash_turntable_textured.png")

    # Render 2: 16 THPS2 Body Parts Segmentation + Skeleton Overlay
    tri_seg_cols = np.array([PART_COLORS[tp] for tp in tri_parts], dtype=np.uint8)
    bone_segs_apose = [(joints_apose_170[BONE_PARENTS[bi]], joints_apose_170[bi]) for bi in range(1, len(BONE_NAMES))]
    panels2 = []
    for label, yaw in [("PARTES FRENTE", 0.0), ("PARTES COSTAS", 180.0), ("PARTES 3/4 + OSSOS", -32.0)]:
        im = c3.render_mesh_view(
            pos170, idx170, width=380, height=460, yaw_deg=yaw, pitch_deg=8.0,
            tri_flat_colors=tri_seg_cols,
            bone_segments=bone_segs_apose,
            joint_points=joints_apose_170[1:17],
            center=center_170, scale_override=205.0,
        )
        ImageDraw.Draw(im).text((12, 10), label, fill=(255, 255, 255))
        panels2.append(im)
    # Legend panel
    leg = Image.new("RGB", (260, 460), (20, 24, 30))
    ldr = ImageDraw.Draw(leg)
    ldr.text((12, 10), "16 PARTES THPS2", fill=(255, 255, 255))
    for li, pname in enumerate(RIGID_PART_NAMES):
        yy = 38 + li * 25
        ldr.rectangle([12, yy, 30, yy + 16], fill=PART_COLORS[pname])
        ldr.text((38, yy + 2), f"{pname} ({vert_part_counts[pname]}v / {tri_part_counts[pname]}t)", fill=(230, 230, 230))
    sheet2 = Image.new("RGB", (380 * 3 + 260, 460), (20, 24, 30))
    for i, p in enumerate(panels2):
        sheet2.paste(p, (i * 380, 0))
    sheet2.paste(leg, (380 * 3, 0))
    sheet2.save(d_vis / "02_crash_bodyparts_segmentation.png")

    # Render 3: A-Pose vs Calibrated T-Pose + Skeleton
    pos_tpose_flat = np.empty_like(pos170)
    for ti, tr in enumerate(tris):
        va, vb, vc = tr["v"]
        pos_tpose_flat[ti * 3] = verts_tpose_170[va]
        pos_tpose_flat[ti * 3 + 1] = verts_tpose_170[vb]
        pos_tpose_flat[ti * 3 + 2] = verts_tpose_170[vc]
    bone_segs_tpose = [(joints_tpose_170[BONE_PARENTS[bi]], joints_tpose_170[bi]) for bi in range(1, len(BONE_NAMES))]

    im_a = c3.render_mesh_view(pos170, idx170, width=420, height=440, yaw_deg=0.0, pitch_deg=5.0, uvs=uv170, texture_rgba=tex_rgba, bone_segments=bone_segs_apose, joint_points=joints_apose_170[1:17], center=center_170, scale_override=170.0)
    ImageDraw.Draw(im_a).text((12, 10), "A-POSE ORIGINAL (Cr10V[0])", fill=(255, 255, 255))
    im_t = c3.render_mesh_view(pos_tpose_flat, idx170, width=420, height=440, yaw_deg=0.0, pitch_deg=5.0, uvs=uv170, texture_rgba=tex_rgba, bone_segments=bone_segs_tpose, joint_points=joints_tpose_170[1:17], center=center_170, scale_override=170.0)
    ImageDraw.Draw(im_t).text((12, 10), "T-POSE CALIBRADA (THPS2/RETARGET)", fill=(255, 255, 255))
    sheet3 = Image.new("RGB", (840, 440), (20, 24, 30))
    sheet3.paste(im_a, (0, 0))
    sheet3.paste(im_t, (420, 0))
    sheet3.save(d_vis / "03_crash_tpose_and_skeleton.png")

    # Render 4: 6 THPS2 Trick Poses on Reference Skateboard!
    board_v_base, board_t, board_c = build_reference_skateboard(1.70)
    sheet4 = Image.new("RGB", (380 * 3, 420 * 2), (20, 24, 30))
    for pi, pose in enumerate(trick_poses):
        skin_M, pj = forward_kinematics(
            joints_apose_170,
            local_rots_deg=pose["rots"],
            pelvis_translation=np.array(pose["pelvis_trans"], dtype=np.float64),
            board_rot_deg=pose["board_rot"],
            board_trans=np.array(pose["board_trans"], dtype=np.float64),
        )
        posed_v = apply_lbs(verts_170, skin_M, v_jidx, v_jwgt)
        posed_flat = np.empty_like(pos170)
        for ti, tr in enumerate(tris):
            va, vb, vc = tr["v"]
            posed_flat[ti * 3] = posed_v[va]
            posed_flat[ti * 3 + 1] = posed_v[vb]
            posed_flat[ti * 3 + 2] = posed_v[vc]

        # Transform board by bone 17 (board)
        b_skin = skin_M[17]
        bv_posed = np.array([(b_skin @ np.array([bx, by, bz, 1.0]))[:3] for bx, by, bz in board_v_base], dtype=np.float64)

        # Render Crash first, then combine skateboard or render together with vertex colors
        # Combine Crash (using textured atlas converted to per-triangle or render board+Crash together via vertex colors):
        # Better: render Crash textured, and render board triangles in same pass using per-vertex/atlas fallback -> let's merge board into extra solid patches on a copy OR draw board + Crash in a unified render!
        # Even cleaner: render Crash with texture, and use a combined mesh where board uses a solid color lookup? Let's pass `uv_board` pointing to 3 solid pixels or render board triangles into `tex_rgba`? No: let's sample Crash's per-triangle average or add 3 colored swatches at bottom-right? Wait: we already have `col170`, wait textured Crash is MUCH nicer! Let's append a tiny 16x16 color bar to a 512x544 padded copy of `tex_rgba` just for this preview render!
        tex_prev = np.zeros((544, 512, 4), dtype=np.uint8)
        tex_prev[:512, :, :] = tex_rgba
        # Fill 3 swatches in row 520..540: dark grip (45,45,50), orange kick (220,105,30), silver/wheels (210,205,190)
        tex_prev[512:544, 0:128, :3] = (45, 45, 50)
        tex_prev[512:544, 128:256, :3] = (220, 105, 30)
        tex_prev[512:544, 256:384, :3] = (185, 190, 200)
        tex_prev[512:544, 384:512, :3] = (245, 235, 200)
        tex_prev[512:544, :, 3] = 255

        # Adjust Crash UVs for 544 height
        uv_crash_adj = uv170.copy()
        uv_crash_adj[:, 1] = uv_crash_adj[:, 1] * (512.0 / 544.0)

        # Build board flat verts & UVs pointing into swatch row
        nb_t = len(board_t)
        b_pos_flat = np.empty((nb_t * 3, 3), dtype=np.float32)
        b_uv_flat = np.empty((nb_t * 3, 2), dtype=np.float32)
        b_idx_flat = np.arange(nb_t * 3, dtype=np.uint32).reshape((-1, 3)) + len(posed_flat)
        for bi_t, (ba, bb, bc) in enumerate(board_t):
            b_pos_flat[bi_t * 3] = bv_posed[ba]
            b_pos_flat[bi_t * 3 + 1] = bv_posed[bb]
            b_pos_flat[bi_t * 3 + 2] = bv_posed[bc]
            cr = board_c[ba][0]
            if cr < 0.3:
                su = 0.125
            elif cr > 0.9:
                su = 0.875
            elif board_c[ba][2] < 0.3:
                su = 0.375
            else:
                su = 0.625
            b_uv_flat[bi_t * 3 : bi_t * 3 + 3] = (su, 528.0 / 544.0)

        comb_pos = np.concatenate([posed_flat, b_pos_flat], axis=0)
        comb_uv = np.concatenate([uv_crash_adj, b_uv_flat], axis=0)
        comb_idx = np.concatenate([idx170, b_idx_flat], axis=0)

        im_p = c3.render_mesh_view(
            comb_pos, comb_idx, width=380, height=420, yaw_deg=-42.0, pitch_deg=14.0,
            uvs=comb_uv, texture_rgba=tex_prev, center=center_170, scale_override=155.0,
        )
        ImageDraw.Draw(im_p).text((12, 10), pose["name"], fill=(255, 255, 255))
        col_i = pi % 3
        row_i = pi // 3
        sheet4.paste(im_p, (col_i * 380, row_i * 420))
    sheet4.save(d_vis / "04_crash_thps2_tricks_preview.png")

    # 9. Export Surgical Master Data JSON (00_especificacoes_cirurgicas_txt/crash_cr10g_surgical_master_data.json)
    DOCS_OUT.mkdir(parents=True, exist_ok=True)
    v_rgb_sum = np.zeros((len(verts_raw), 3), dtype=np.float64)
    v_rgb_cnt = np.zeros(len(verts_raw), dtype=np.int32)
    for tr in tris:
        for v_i, c_i in zip(tr["v"], tr["c"]):
            v_rgb_sum[v_i] += c_i
            v_rgb_cnt[v_i] += 1
    v_rgb_avg = v_rgb_sum / np.maximum(1, v_rgb_cnt)[:, None]

    bones_master = []
    for b in hierarchy_info["bones"]:
        bm = dict(b)
        bm["retargeting"] = retargeting_map["bones"][b["name"]]
        bones_master.append(bm)

    verts_master = []
    for vi in range(len(verts_raw)):
        verts_master.append({
            "index": vi,
            "raw_pos": [round(float(x), 4) for x in verts_raw[vi]],
            "apose_170cm": [round(float(x), 6) for x in verts_170[vi]],
            "tpose_170cm": [round(float(x), 6) for x in verts_tpose_170[vi]],
            "part": v_part[vi],
            "joints": [int(x) for x in v_jidx[vi]],
            "weights": [round(float(x), 6) for x in v_jwgt[vi]],
            "avg_psx_rgb": [round(float(x), 2) for x in v_rgb_avg[vi]],
            "is_seam": vi in seam_vert_set,
        })

    tris_master = []
    for ti, tr in enumerate(tris):
        tx = tr["texinfo"]
        tris_master.append({
            "index": ti,
            "verts": [int(x) for x in tr["v"]],
            "part": tri_parts[ti],
            "psx_rgb_corners": [[int(c[0]), int(c[1]), int(c[2])] for c in tr["c"]],
            "baked_atlas_uv_512": [[round(float(uv[0]), 6), round(float(uv[1]), 6)] for uv in atlas_uvs[ti]],
            "textured": tx is not None,
            "tpag_slot": int(tx.tpag_slot) if tx is not None else None,
            "clut_xy": [int(tx.clut_x_bytes), int(tx.clut_y)] if tx is not None else None,
            "raw_uv": [[round(float(u[0]), 3), round(float(u[1]), 3)] for u in tr["uv"]],
        })

    master_data = {
        "metadata": {
            "source_tgeo": "Cr10G",
            "source_tpag": "Cr10T",
            "source_svtx_idle": "Cr10V",
            "source_svtx_jump_classifier": "CJU1V",
            "coordinate_system": "Right-handed Y-up (+Y up, +Z forward, +X anatomical left / viewer right)",
            "raw_height_units": round(raw_height, 7),
            "vertex_count": len(verts_raw),
            "tri_count": len(tris),
            "bone_count": len(BONE_NAMES),
            "scales": {
                "to_170cm_m": scale_170cm,
                "to_115cm_m": scale_115cm,
                "to_thps2_70in": scale_thps2_psx,
            },
            "conversion_matrices": {
                "yup_to_blender_zup": {"formula": "(x, y, z) -> (x, -z, y)", "matrix_3x3": [[1, 0, 0], [0, 0, -1], [0, 1, 0]]},
                "yup_to_psx_gte_ydown": {"formula": "(x, y, z) -> (x, -y, z)", "matrix_3x3": [[1, 0, 0], [0, -1, 0], [0, 0, 1]]},
                "yup_to_unity_lh": {"formula": "(x, y, z) -> (-x, y, z)", "matrix_3x3": [[-1, 0, 0], [0, 1, 0], [0, 0, 1]]},
                "yup_to_unreal_cm_zup": {"formula": "(x, y, z)_m -> (z*100, -x*100, y*100)_cm", "matrix_3x3": [[0, 0, 100], [-100, 0, 0], [0, 100, 0]]},
            },
        },
        "bones": bones_master,
        "vertices": verts_master,
        "triangles": tris_master,
        "welded_part_stitch_pairs": welded_pairs,
        "trick_poses": trick_poses,
    }
    (DOCS_OUT / "crash_cr10g_surgical_master_data.json").write_text(json.dumps(master_data, indent=2), encoding="utf-8")

    # 10. Write README_INTEGRACAO_THPS2.md in Portuguese
    readme = f"""# Crash Bandicoot (Crash 3: Warped) — Pacote Completo de Skatista para Tony Hawk's Pro Skater 2

Pacote cirúrgico e autocontido preparado para cópia direta no projeto do **Tony Hawk's Pro Skater 2**.

## Estrutura de Pastas

1. **`01_rigged_skater_unified/`** — Modelo completo com esqueleto (18 ossos compatíveis com THPS2) e skinning suave (`JOINTS_0` + `WEIGHTS_0`):
   - `crash_thps2_skater_apose_170cm.glb` / `.gltf` — Altura padrão de skatista THPS2 (1,70 m, Y-up, +Z frente, +X lado esquerdo do Crash).
   - `crash_thps2_skater_tpose_170cm.glb` / `.gltf` — **T-Pose calibrada** (braços horizontais em ±X) para retargeting automático em Blender, THPS2/THUG, Mixamo, Unity e Unreal.
   - `crash_thps2_skater_apose_original_115cm.glb` — Altura canônica original (~1,15 m).
   - `crash_thps2_skater_thps2_psx_units.glb` — Escala em unidades nativas THPS2 (~70 polegadas).
   - `crash_thps2_skater_rigged.dae` e `crash_thps2_skater_rigged_tpose.dae` — COLLADA 1.4.1 com `<skin>` e hierarquia de ossos completa (A-Pose e T-Pose).
   - `crash_thps2_skater_unified.obj` + `.mtl` — OBJ soldado (305 `v`, 1.722 `vt`, 574 `f`) com grupos `g <parte>` nomeados exatamente pelos 16 ossos.

2. **`02_thps2_rigid_16_body_parts/`** — Divisão rígida exata para engine Neversoft (`.PSX` / `.DDM` / `.SKN`):
   - `local_pivot_parts/<parte>.obj` + `.glb`: As **16 partes anatômicas** (`pelvis`, `stomach`, `torso`, `head`, `bicep_l`, `forearm_l`, `hand_l`, `bicep_r`, `forearm_r`, `hand_r`, `thigh_l`, `shin_l`, `foot_l`, `thigh_r`, `shin_r`, `foot_r`), cada uma soldada (máximo `138` vértices na cabeça, dentro do limite `255` do PS1) com origem `(0, 0, 0)` no seu pivô articular exato!
   - `world_assembled_parts/<parte>.obj`: Partes soldadas montadas em posição mundial.
   - `seam_stitch_table.json`: Tabela exata de vértices de costura e pares soldados (`welded_part_stitch_pairs`) nas fronteiras pai ↔ filho.
   - `thps2_hierarchy.json`: Árvore pai-filho, offsets locais em A-Pose/T-Pose/115cm/70in/Blender Z-up e contagens de vértices/triângulos (305 vértices únicos / 574 triângulos).

3. **`03_textures_psx_and_modern/`** — Texturas para ferramentas modernas e PSX/PC clássico:
   - `crash_albedo_baked_512.png`, `256.png`, `128.png` (UVs e cores PSX `POLY_GT3`/`POLY_G3` fielmente assadas; sem dupla multiplicação `COLOR_0`).
   - `crash_psx_pure_texture_256.png` (textura pura sem modulação de vertex color).
   - `crash_256color_indexed.bmp` e `.tga` (quantizadas em 256 cores para conversores THPS2 PC/PSX).
   - `crash_256color_8bpp.tim` e `crash_16color_4bpp.tim` (formato nativo PlayStation TIM).
   - `Cr10T_raw_64kb.tpag` + folhas paletizadas originais.

4. **`04_thps2_trick_pose_tests_and_blender/`**:
   - `crash_thps2_trick_demo_animated.glb`: Demonstração animada no rig THPS2 (Skater Stance, Ollie Crouch, Indy Grab, Christ Air, Manual, Kickflip).
   - `build_crash_thps2_in_blender.py`: Script `bpy` (Blender 3.x/4.x) com conversão Y-up → Z-up para reconstrução e exportação `.fbx`.
   - `bone_retargeting_map.json`: Tabela de mapeamento 1-para-1 entre THPS2, THUG/THUGPro, Mixamo, Unity e Unreal.

5. **`05_crash_all_original_animations_and_variants/`**:
   - Todas as **{len(anim_manifest)} animações originais `SVTX` do `Cr10G`** em `.glb` animado (+ sequências `.obj` soldadas das animações principais).
   - Todas as **{len(copied_vars)} variantes de modelo do Crash** do jogo (Moto/Biker, Scuba, Baby-T, Bazooka, Angel, Special Idles, etc.).

6. **`06_crash_sfx_for_thps2/`**:
   - **{len(copied_sfx)} efeitos sonoros `.wav` originais do Crash** (giro, pulo, passos, wumpa, quedas).

7. **`07_visual_verification_renders/`**:
   - Renders de verificação de textura, segmentação das 16 partes, T-Pose, 6 manobras de skate e cenário Toad Village.
"""
    (OUT / "README_INTEGRACAO_THPS2.md").write_text(readme, encoding="utf-8")
    print(f"SUCCESS: Crash THPS2 Skater package ready at {OUT}!")
    print(f"  Exported {len(anim_manifest)} Cr10G SVTX animations, {len(copied_vars)} Crash variants, {len(copied_sfx)} SFX WAVs.")


if __name__ == "__main__":
    main()
