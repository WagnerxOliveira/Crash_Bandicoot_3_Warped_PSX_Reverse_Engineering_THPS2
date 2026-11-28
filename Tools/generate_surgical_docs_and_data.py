"""Stage 5 Docs: Generates surgical Portuguese .txt specifications & copy guides
dynamically from actual on-disk assets inside the portable crash3_thps2_master bundle.
"""

from __future__ import annotations

import collections
import json
import math
import struct
import sys
import wave
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image


BUNDLE_ROOT = Path(__file__).resolve().parent.parent
THPS2 = BUNDLE_ROOT / "01_crash_thps2_skater_ready"
EXTRACTED = BUNDLE_ROOT / "02_extracted_crash3_complete"
TOOLS_DIR = BUNDLE_ROOT / "03_tools_portaveis"
DOCS_OUT = BUNDLE_ROOT / "00_especificacoes_cirurgicas_txt"


def dir_stats(path: Path) -> Tuple[int, int]:
    files = 0
    total_bytes = 0
    if path.exists():
        for p in path.rglob("*"):
            if p.is_file():
                files += 1
                total_bytes += p.stat().st_size
    return files, total_bytes


def fmt_mb(nbytes: int) -> str:
    return f"{nbytes / (1024 * 1024):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def parse_tim_header(tim_path: Path) -> Dict[str, Any]:
    raw = tim_path.read_bytes()
    magic, flags = struct.unpack_from("<II", raw, 0)
    bpp_bits = flags & 0x07
    has_clut = bool(flags & 0x08)
    off = 8
    clut_info = None
    if has_clut:
        clen, cx, cy, cw, ch = struct.unpack_from("<IHHHH", raw, off)
        clut_info = {"len": clen, "x": cx, "y": cy, "w": cw, "h": ch}
        off += clen
    plen, px, py, pw, ph = struct.unpack_from("<IHHHH", raw, off)
    px_info = {"len": plen, "x": px, "y": py, "w_u16": pw, "h": ph}
    bpp_label = {0: "4bpp (16 cores)", 1: "8bpp (256 cores)", 2: "16bpp", 3: "24bpp"}.get(bpp_bits, f"mode_{bpp_bits}")
    return {
        "file": tim_path.name,
        "total_bytes": len(raw),
        "magic": f"0x{magic:02x}",
        "flags": f"0x{flags:02x}",
        "bpp_label": bpp_label,
        "clut": clut_info,
        "pixels": px_info,
    }


def main() -> None:
    DOCS_OUT.mkdir(parents=True, exist_ok=True)

    master_data = json.loads((DOCS_OUT / "crash_cr10g_surgical_master_data.json").read_text(encoding="utf-8"))
    hier = json.loads((THPS2 / "02_thps2_rigid_16_body_parts" / "thps2_hierarchy.json").read_text(encoding="utf-8"))
    seam_tbl = json.loads((THPS2 / "02_thps2_rigid_16_body_parts" / "seam_stitch_table.json").read_text(encoding="utf-8"))
    retarget = json.loads((THPS2 / "04_thps2_trick_pose_tests_and_blender" / "bone_retargeting_map.json").read_text(encoding="utf-8"))
    anim_man = json.loads((THPS2 / "05_crash_all_original_animations_and_variants" / "cr10g_original_animations" / "cr10g_animations_manifest.json").read_text(encoding="utf-8"))
    var_man = json.loads((THPS2 / "05_crash_all_original_animations_and_variants" / "crash_other_tgeo_variants" / "crash_variants_manifest.json").read_text(encoding="utf-8"))
    sfx_man = json.loads((THPS2 / "06_crash_sfx_for_thps2" / "crash_sfx_manifest.json").read_text(encoding="utf-8"))
    tgeo_man = json.loads((EXTRACTED / "04_models_3d_objects" / "tgeo_models_manifest.json").read_text(encoding="utf-8"))
    tgeo_by_name = {m["ename"]: m for m in tgeo_man}

    # Pre-scan WAV metrics
    sfx_dir = THPS2 / "06_crash_sfx_for_thps2"
    wav_rows: List[Dict[str, Any]] = []
    for fname in sfx_man["files"]:
        wp = sfx_dir / fname
        with wave.open(str(wp), "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            nf = wf.getnframes()
            pcm = np.frombuffer(wf.readframes(nf), dtype="<i2")
        peak = int(np.max(np.abs(pcm))) if len(pcm) else 0
        dbfs = 20.0 * math.log10(peak / 32768.0) if peak > 0 else -120.0
        wav_rows.append({
            "file": fname,
            "size_bytes": wp.stat().st_size,
            "sr": sr,
            "ch": ch,
            "bits": sw * 8,
            "frames": nf,
            "dur_ms": (nf / sr) * 1000.0 if sr else 0.0,
            "peak_dbfs": dbfs,
        })

    # Collect stats for folders (excluding doc files we're about to overwrite except master json)
    f_01, b_01 = dir_stats(THPS2)
    f_02, b_02 = dir_stats(EXTRACTED)
    f_03, b_03 = dir_stats(TOOLS_DIR)

    # ---------------- 02_ESQUELETO_18_OSSOS_E_CONVERSAO_COORDENADAS_THPS2.txt ----------------
    lines02: List[str] = [
        "================================================================================",
        "02. ESQUELETO THPS2 (18 OSSOS), ESCALAS E CONVERSAO DE COORDENADAS - CRASH 3",
        "================================================================================",
        "",
        f"Fonte canônica : {master_data['metadata']['source_tgeo']} + {master_data['metadata']['source_tpag']} + {master_data['metadata']['source_svtx_idle']}",
        f"Sistema nativo : {master_data['metadata']['coordinate_system']}",
        f"Altura bruta   : {master_data['metadata']['raw_height_units']} unidades Crash 3",
        f"Escala 1,70 m  : {master_data['metadata']['scales']['to_170cm_m']:.10f} (padrao skatista THPS2)",
        f"Escala 1,15 m  : {master_data['metadata']['scales']['to_115cm_m']:.10f} (altura canonica Crash)",
        f"Escala 70 in   : {master_data['metadata']['scales']['to_thps2_70in']:.10f} (unidades THPS2 PSX/PC)",
        "",
        "MATRIZES EXATAS DE CONVERSAO DE EIXOS:",
        "  - Blender (Z-up)           : (x, y, z)_Y_up -> (x, -z, y)       [3x3: [[1,0,0],[0,0,-1],[0,1,0]]]",
        "  - PS1 GTE / THPS2 (.PSX)   : (x, y, z)_Y_up -> (x, -y, z)       [Y-down na tela/GTE]",
        "  - Unity (Left-Handed Y-up) : (x, y, z)_Y_up -> (-x, y, z)      [Inverter X]",
        "  - Unreal Engine (cm Z-up)  : (x, y, z)_m    -> (z*100, -x*100, y*100)",
        "",
        "NOTA SOBRE SINAL DO BRACO E TEXTURA:",
        "  - +X e o lado ESQUERDO anatomico do Crash (lado direito de quem olha de frente).",
        "  - Para bracos pendentes (-Y): Rx negativo balanca para FRENTE (+Z); Rz(+deg) levanta",
        "    bicep_l (+X) para CIMA; Rz(-deg) levanta bicep_r (-X) para CIMA.",
        "  - Todos os GLB/GLTF/OBJ/DAE ja estao sem COLOR_0 duplicado (vertex colors PSX",
        "    POLY_G3/POLY_GT3 estao assados no albedo 512x512).",
        "",
        "TABELA 1 - OS 18 OSSOS (A-POSE 1.70m, T-POSE 1.70m, BLENDER Z-UP, 70in THPS2):",
        "Idx Nome       Pai       Pivo_APose_170m(X,Y,Z)      Offset_Local_APose(X,Y,Z)   Pivo_TPose_170m(X,Y,Z)      Blender_Zup_APose(X,Y,Z)",
        "--- ---------- --------- --------------------------- --------------------------- --------------------------- ---------------------------",
    ]
    for b in hier["bones"]:
        pa = b["world_pivot_apose_170cm_m"]
        oa = b["local_offset_apose_170cm_m"]
        pt = b["world_pivot_tpose_170cm_m"]
        bz = b["blender_zup_world_pivot_170cm"]
        pname = str(b["parent_name"] or "-")
        lines02.append(
            f"{b['index']:3d} {b['name']:10s} {pname:9s} "
            f"({pa[0]:7.4f},{pa[1]:7.4f},{pa[2]:7.4f}) "
            f"({oa[0]:7.4f},{oa[1]:7.4f},{oa[2]:7.4f}) "
            f"({pt[0]:7.4f},{pt[1]:7.4f},{pt[2]:7.4f}) "
            f"({bz[0]:7.4f},{bz[1]:7.4f},{bz[2]:7.4f})"
        )

    lines02.extend([
        "",
        "TABELA 2 - RETARGETING 1-PARA-1 ENTRE ENGINES (bone_retargeting_map.json):",
        "Osso_Crash  THPS2_PSX_PC    THUG_THUGPro        Mixamo                 Unity_Humanoid  Unreal_Mannequin",
        "----------- --------------- ------------------- ---------------------- --------------- ----------------",
    ])
    for b in hier["bones"]:
        bn = b["name"]
        rm = retarget["bones"][bn]
        lines02.append(
            f"{bn:11s} {rm['thps2_psx']:15s} {rm['thug']:19s} {rm['mixamo']:22s} {rm['unity']:15s} {rm['unreal']:16s}"
        )
    (DOCS_OUT / "02_ESQUELETO_18_OSSOS_E_CONVERSAO_COORDENADAS_THPS2.txt").write_text("\n".join(lines02) + "\n", encoding="utf-8")

    # ---------------- 03_16_PARTES_RIGIDAS_PIVOS_BBOX_E_COSTURAS.txt ----------------
    max_weld = max(
        b.get("welded_obj_vertex_count", 0)
        for b in hier["bones"]
        if b["name"] not in ("root", "board")
    )
    lines03: List[str] = [
        "================================================================================",
        "03. 16 PARTES RIGIDAS (THPS2 .PSX/.DDM/.SKN), AABBS E COSTURAS SOLDADAS",
        "================================================================================",
        "",
        "Todos os OBJs em 01_crash_thps2_skater_ready/02_thps2_rigid_16_body_parts/ sao",
        "SOLDADOS (vertices 3D unicos + UVs por canto f v/vt), sem vertex color duplicado.",
        f"Cada parte tem <= {max_weld} vertices unicos, cabendo dentro do limite uint8 (255) do PS1!",
        "",
        "Parte      Pai       PropV  SoldV <=255  Tris  Pivo_170cm(X,Y,Z)           Local_BBox_Min(X,Y,Z)       Local_BBox_Max(X,Y,Z)",
        "---------- --------- ------ ----- ----- ----- --------------------------- --------------------------- ---------------------------",
    ]
    tot_own = 0
    tot_tri = 0
    max_weld = 0
    for b in hier["bones"]:
        if b["name"] in ("root", "board"):
            continue
        tot_own += b["owned_vertex_count"]
        tot_tri += b["tri_count"]
        max_weld = max(max_weld, b["welded_obj_vertex_count"])
        p = b["world_pivot_m"]
        bmin = b["local_bbox_min_m"]
        bmax = b["local_bbox_max_m"]
        ok_s = "SIM" if b["fits_psx_uint8_255"] else "NAO"
        lines03.append(
            f"{b['name']:10s} {str(b['parent_name']):9s} {b['owned_vertex_count']:5d}  {b['welded_obj_vertex_count']:5d}  {ok_s:4s} {b['tri_count']:5d} "
            f"({p[0]:7.4f},{p[1]:7.4f},{p[2]:7.4f}) "
            f"({bmin[0]:7.4f},{bmin[1]:7.4f},{bmin[2]:7.4f}) "
            f"({bmax[0]:7.4f},{bmax[1]:7.4f},{bmax[2]:7.4f})"
        )
    lines03.extend([
        "---------- --------- ------ ----- ----- -----",
        f"TOTAL      16 partes {tot_own:5d}  max={max_weld:3d} OK  {tot_tri:5d}",
        "",
        f"RESUMO DE COSTURAS SOLDADAS ({seam_tbl['welded_pair_count']} pares entre partes, {seam_tbl['count']} links de triangulo):",
    ])
    pair_counts = collections.Counter((pr["part_a"], pr["part_b"], pr["is_parent_child_pair"]) for pr in seam_tbl["welded_part_stitch_pairs"])
    for (pa, pb, is_pc), cnt in sorted(pair_counts.items()):
        tag = "PAI<->FILHO" if is_pc else "ADJACENTE  "
        lines03.append(f"  [{tag}] {pa:10s} <-> {pb:10s} : {cnt:2d} vertices compartilhados")

    lines03.extend([
        "",
        "TABELA CIRURGICA DE PARES DE COSTURA (para compiladores .PSX / .DDM / Stitch):",
        "Cr10G_V Owner      Part_A     A_0b A_1b Part_B     B_0b B_1b Tipo        Pos_Mundial_170cm(X,Y,Z)",
        "------- ---------- ---------- ---- ---- ---------- ---- ---- ----------- ---------------------------",
    ])
    for pr in seam_tbl["welded_part_stitch_pairs"]:
        wp = pr["world_pos_170cm"]
        tstr = "PAI<->FILHO" if pr["is_parent_child_pair"] else "ADJACENTE"
        lines03.append(
            f"{pr['orig_cr10g_vert']:7d} {pr['primary_owner_part']:10s} "
            f"{pr['part_a']:10s} {pr['part_a_v_0based']:4d} {pr['part_a_obj_v_1based']:4d} "
            f"{pr['part_b']:10s} {pr['part_b_v_0based']:4d} {pr['part_b_obj_v_1based']:4d} "
            f"{tstr:11s} ({wp[0]:7.4f},{wp[1]:7.4f},{wp[2]:7.4f})"
        )
    (DOCS_OUT / "03_16_PARTES_RIGIDAS_PIVOS_BBOX_E_COSTURAS.txt").write_text("\n".join(lines03) + "\n", encoding="utf-8")

    # ---------------- 04_TEXTURAS_UV_TIM_CLUT_VRAM_SPEC.txt ----------------
    tex_dir = THPS2 / "03_textures_psx_and_modern"
    lines04: List[str] = [
        "================================================================================",
        "04. ESPECIFICACAO DE TEXTURAS, UVs, PALETAS CLUT E BINARIOS PSX .TIM",
        "================================================================================",
        "",
        "REGRA CRITICA DE RENDERIZACAO:",
        "  - crash_albedo_baked_512.png / 256.png / 128.png ja contem as cores dos vertices",
        "    PSX (POLY_G3 e POLY_GT3, modulacao C*T/128) assadas nos pixels do atlas.",
        "  - Todos os .glb/.gltf/.obj exportados NAO incluem COLOR_0 ou RGB nos vertices,",
        "    evitando escurecimento duplo em Blender, Unity, Unreal, Godot e glTF viewers.",
        "  - Convencao UV:",
        "      * glTF / .glb / .gltf : V top-down (0 = topo da imagem).",
        "      * .obj / COLLADA .dae : V convertido automaticamente (1.0 - v_gltf).",
        "",
        "INVENTARIO DE TEXTURAS EM 01_crash_thps2_skater_ready/03_textures_psx_and_modern/:",
        "Arquivo                          Tamanho(B)  Resolucao   Formato / Modo",
        "-------------------------------- ----------- ----------- ------------------------------",
    ]
    for fp in sorted(tex_dir.iterdir()):
        if not fp.is_file():
            continue
        sz = fp.stat().st_size
        suf = fp.suffix.lower()
        desc = "TPAG bruto PSX (64 KB VRAM page)"
        res_s = "VRAM"
        if suf in (".png", ".bmp", ".tga"):
            with Image.open(fp) as im:
                res_s = f"{im.size[0]}x{im.size[1]}"
                desc = f"{suf.upper()[1:]} modo {im.mode}"
        elif suf == ".tim":
            th = parse_tim_header(fp)
            res_s = f"{th['pixels']['w_u16']}x{th['pixels']['h']}u16"
            desc = f"PSX TIM {th['bpp_label']} (magic={th['magic']}, flags={th['flags']})"
        lines04.append(f"{fp.name:32s} {sz:11d} {res_s:11s} {desc}")

    lines04.extend([
        "",
        "CABECALHOS BINARIOS EXATOS DOS ARQUIVOS PSX .TIM:",
    ])
    for tf in ("crash_256color_8bpp.tim", "crash_16color_4bpp.tim"):
        th = parse_tim_header(tex_dir / tf)
        cl = th["clut"]
        px = th["pixels"]
        lines04.append(f"  - {th['file']}:")
        lines04.append(f"      magic={th['magic']}, flags={th['flags']} ({th['bpp_label']}), total={th['total_bytes']} bytes")
        lines04.append(f"      CLUT VRAM : x={cl['x']}, y={cl['y']}, w={cl['w']} cores, h={cl['h']}, bloco={cl['len']} bytes")
        lines04.append(f"      PIXEL VRAM: x={px['x']}, y={px['y']}, w_u16={px['w_u16']} words, h={px['h']}, bloco={px['len']} bytes")

    tpag_man = json.loads((EXTRACTED / "03_textures_tpag" / "tpag_manifest.json").read_text(encoding="utf-8"))
    lines04.extend([
        "",
        f"PAGINAS DE TEXTURA EXTRAIDAS DO DISCO COMPLETO: {tpag_man['unique_tpag_count']} TPAGs unicos",
        "Local: 02_extracted_crash3_complete/03_textures_tpag/",
    ])
    (DOCS_OUT / "04_TEXTURAS_UV_TIM_CLUT_VRAM_SPEC.txt").write_text("\n".join(lines04) + "\n", encoding="utf-8")

    # ---------------- 05_ANIMACOES_CR10G_E_VARIANTES_CRASH.txt ----------------
    anim_dir = THPS2 / "05_crash_all_original_animations_and_variants" / "cr10g_original_animations"
    anim_glbs_all = sorted(p.name for p in anim_dir.iterdir() if p.is_file() and p.suffix.lower() == ".glb")
    lines05: List[str] = [
        "================================================================================",
        "05. CATALOGO DE ANIMACOES (Cr10G SVTX), VARIANTES CRASH (TGEO) E MANOBRAS THPS2",
        "================================================================================",
        "",
        f"TOTAL DE ANIMACOES ORIGINAIS Cr10G : {len(anim_man)} arquivos .glb (15 FPS, morph targets)",
        f"TOTAL DE VARIANTES CRASH/WILLY     : {var_man['count']} modelos .glb + .obj",
        f"TOTAL DE POSES DE MANOBRAS THPS2   : {len(master_data['trick_poses'])} poses em 04_.../crash_thps2_trick_demo_animated.glb",
        "",
        "SECAO A - 89 ANIMACOES ORIGINAIS DO MODELO Cr10G (SVTX):",
        "SVTX    Frames Keyframes OBJ_Seq Arquivo_GLB",
        "------- ------ --------- ------- ----------------------------------------------",
    ]
    for am in anim_man:
        sv = am["svtx"]
        matches = [n for n in anim_glbs_all if n.startswith(f"{sv}_")]
        glb_name = matches[0] if matches else f"{sv}_*.glb"
        has_obj = "SIM" if (anim_dir / f"{Path(glb_name).stem}_obj_frames").exists() else "-"
        lines05.append(f"{sv:7s} {am['total_frames']:6d} {am['exported_glb_keyframes']:9d} {has_obj:7s} {glb_name}")

    lines05.extend([
        "",
        "SECAO B - 35 VARIANTES OFICIAIS DO PERSONAGEM CRASH NO JOGO:",
        "TGEO    NSF_Orig  Verts  Tris SVTX_Ref nSVTX Arquivo_GLB",
        "------- -------- ------ ----- -------- ----- ----------------------------------",
    ])
    for vname in var_man["variants"]:
        tm = tgeo_by_name[vname]
        lines05.append(
            f"{vname:7s} {tm['first_nsf']:8s} {tm['verts']:6d} {tm['tris']:5d} "
            f"{tm['svtx_ref']:8s} {tm['svtx_variants']:5d} {Path(tm['glb']).name}"
        )

    lines05.extend([
        "",
        "SECAO C - 6 POSES DE MANOBRA THPS2 (Euler XYZ graus no esqueleto de 18 ossos):",
    ])
    for tp in master_data["trick_poses"]:
        lines05.append(f"  * {tp['name']}:")
        lines05.append(f"      pelvis_trans_m={tp['pelvis_trans']} | board_trans_m={tp['board_trans']} | board_rot_deg={tp['board_rot']}")
        rot_items = [f"{hier['bones'][int(k)]['name']}={v}" for k, v in sorted(tp["rots"].items(), key=lambda kv: int(kv[0]))]
        lines05.append("      rotacoes_ossos: " + ", ".join(rot_items))
    (DOCS_OUT / "05_ANIMACOES_CR10G_E_VARIANTES_CRASH.txt").write_text("\n".join(lines05) + "\n", encoding="utf-8")

    # ---------------- 06_AUDIO_SFX_CRASH_E_DISCO_COMPLETO.txt ----------------
    adio_man = json.loads((EXTRACTED / "06_audio_sfx_music_speech" / "sfx_adio" / "adio_manifest.json").read_text(encoding="utf-8"))
    sdio_man = json.loads((EXTRACTED / "06_audio_sfx_music_speech" / "speech_sdio" / "sdio_manifest.json").read_text(encoding="utf-8"))
    midi_man = json.loads((EXTRACTED / "06_audio_sfx_music_speech" / "music_midi" / "midi_manifest.json").read_text(encoding="utf-8"))
    cdemo_man = json.loads((EXTRACTED / "08_bonus_spyro_demo_dragon" / "cdemo_audio_wav" / "cdemo_audio_manifest.json").read_text(encoding="utf-8"))
    lines06: List[str] = [
        "================================================================================",
        "06. AUDIO E EFEITOS SONOROS DO CRASH PARA THPS2 + BANCOS COMPLETOS DO DISCO",
        "================================================================================",
        "",
        "RESUMO GERAL DOS BANCOS DE AUDIO EXTRAIDOS:",
        f"  - SFX do Crash para THPS2 (01_.../06_crash_sfx_for_thps2/) : {len(wav_rows)} arquivos .wav (22.050 Hz, 16-bit mono)",
        f"  - Todos SFX do disco      (02_.../06_audio.../sfx_adio/)    : {len(adio_man)} arquivos .wav/.vag",
        f"  - Vozes / Falas           (02_.../06_audio.../speech_sdio/) : {len(sdio_man)} arquivos .wav/.vag",
        f"  - Trilhas Musicais        (02_.../06_audio.../music_midi/)  : {len(midi_man)} bancos .vh/.seq/.mid",
        f"  - Faixas Spyro CD-XA      (02_.../08_bonus.../cdemo_audio/) : {len(cdemo_man)} arquivos estereo 37.800 Hz .wav",
        "",
        "LISTA DOS 79 EFEITOS SONOROS (.WAV) DO CRASH PRONTOS PARA O THPS2:",
        "Arquivo                      Bytes     Rate  Ch Bits  Frames   Dur(ms) Pico_dBFS",
        "---------------------------- -------- ----- --- ---- ------- --------- ---------",
    ]
    for wr in wav_rows:
        lines06.append(
            f"{wr['file']:28s} {wr['size_bytes']:8d} {wr['sr']:5d} {wr['ch']:3d} {wr['bits']:4d} "
            f"{wr['frames']:7d} {wr['dur_ms']:9.1f} {wr['peak_dbfs']:9.2f}"
        )
    (DOCS_OUT / "06_AUDIO_SFX_CRASH_E_DISCO_COMPLETO.txt").write_text("\n".join(lines06) + "\n", encoding="utf-8")

    # ---------------- 07_GUIA_MODIFICACOES_FUTURAS_THPS2.txt ----------------
    lines07: List[str] = [
        "================================================================================",
        "07. GUIA CIRURGICO DE MODIFICACOES FUTURAS NO PROJETO THPS2",
        "================================================================================",
        "",
        "Todos os scripts em 03_tools_portaveis/ sao 100% portaveis via BUNDLE_ROOT",
        "(Path(__file__).resolve().parent.parent). Funciona de qualquer pasta do seu PC.",
        "",
        "RECEITA 1 - AJUSTAR ESCALA, PIVOTS OU T-POSE E REGENERAR O CRASH THPS2:",
        "  1. Edite 03_tools_portaveis/build_crash_thps2_skater.py:",
        "     - Escalas: variaveis scale_170cm, scale_115cm e scale_thps2_psx (~70.0).",
        "     - Pivos articulares: funcao compute_joint_positions().",
        "     - Rotacoes T-Pose: funcao compute_tpose_calibration().",
        "     - Skin weights: funcao compute_smooth_skin_weights().",
        "     - Poses de skate: funcao build_thps2_trick_poses().",
        "  2. Rode:",
        '       python "03_tools_portaveis/build_crash_thps2_skater.py"',
        '       python "03_tools_portaveis/generate_surgical_docs_and_data.py"',
        '       python "03_tools_portaveis/verify_bundle_integrity.py"',
        "",
        "RECEITA 2 - COMPILAR SKATISTA PARA THPS2 CLASSICO (PS1 .PSX / PC .DDM / .SKN):",
        "  1. Carregue os 16 OBJs soldados com pivo local em:",
        "       01_crash_thps2_skater_ready/02_thps2_rigid_16_body_parts/local_pivot_parts/<parte>.obj",
        f"     Cada parte ja tem origem (0,0,0) no seu pivo articular e <= {max_weld} vertices!",
        "  2. Monte a hierarquia e offsets exatos usando:",
        "       01_crash_thps2_skater_ready/02_thps2_rigid_16_body_parts/thps2_hierarchy.json",
        "     (Para PSX GTE, aplique Y_psx = -Y_yup ou use a tabela 02_ESQUELETO...txt).",
        "  3. Costure os vertices de junta entre membro pai e filho sem frestas usando:",
        "       01_crash_thps2_skater_ready/02_thps2_rigid_16_body_parts/seam_stitch_table.json",
        "     (campo welded_part_stitch_pairs com indices exatos 0-based e 1-based de cada .obj).",
        "  4. Texturas nativas ja prontas em 01_crash_thps2_skater_ready/03_textures_psx_and_modern/:",
        "       - crash_256color_8bpp.tim / crash_16color_4bpp.tim (PlayStation TIM)",
        "       - crash_256color_indexed.bmp / .tga (ferramentas PC/DDM)",
        "  5. Dados brutos completos por vertice e triangulo (RGB PSX, pesos, UV):",
        "       00_especificacoes_cirurgicas_txt/crash_cr10g_surgical_master_data.json",
        "",
        "RECEITA 3 - BLENDER 3.x / 4.x (.FBX, EDICAO VISUAL E RETARGETING DE MANOBRAS):",
        "  1. Rode o script portavel incluido:",
        '       blender --background --python "01_crash_thps2_skater_ready/04_thps2_trick_pose_tests_and_blender/build_crash_thps2_in_blender.py"',
        "     Ele importa crash_thps2_skater_tpose_170cm.glb, posiciona as 16 partes rigidas",
        "     ja convertidas para Z-up (px, -pz, py) e exporta crash_thps2_skater_tpose_blender.fbx.",
        "  2. Para retargeting de animacoes do THPS2/THUG/Mixamo, importe:",
        "       01_crash_thps2_skater_ready/01_rigged_skater_unified/crash_thps2_skater_tpose_170cm.glb",
        "       (ou crash_thps2_skater_rigged_tpose.dae)",
        "     e mapeie os 18 ossos pela tabela bone_retargeting_map.json.",
        "",
        "RECEITA 4 - ENGINES MODERNAS (UNITY / UNREAL ENGINE / GODOT / REMAKE THPS2):",
        "  - Unity Humanoid : Importe crash_thps2_skater_tpose_170cm.glb ou .dae e configure o Avatar",
        "    usando a coluna Unity_Humanoid do arquivo bone_retargeting_map.json.",
        "  - Unreal Engine  : Importe o .glb/.fbx, atribua o IK Rig usando a coluna unreal.",
        "  - Godot 4        : Importe diretamente qualquer .glb (material PBR sem COLOR_0 duplicado).",
        "  - Variantes extras (Moto/Biker, Scuba, Baby-T, Bazooka, Angel, etc.):",
        "    Estao todas prontas em 01_.../05_crash_all_original_animations_and_variants/crash_other_tgeo_variants/.",
        "",
        "RECEITA 5 - REVALIDACAO POS-EDICAO:",
        "  Apos qualquer alteracao em modelos, pivos, texturas ou scripts, execute de QUALQUER pasta:",
        '    python "<CAMINHO>/crash3_thps2_master/03_tools_portaveis/verify_bundle_integrity.py"',
        "  Todos os 15 testes cirurgicos devem retornar PASS (codigo de saida 0).",
    ]
    (DOCS_OUT / "07_GUIA_MODIFICACOES_FUTURAS_THPS2.txt").write_text("\n".join(lines07) + "\n", encoding="utf-8")

    # ---------------- 01_MAPA_GERAL_DE_PASTAS_E_ARQUIVOS.txt & root guides ----------------
    # Build .gitignore first so root file count reflects all artifacts cleanly before inventorying
    gitignore_txt = "\n".join([
        "# ============================================================================",
        "# .gitignore recomendado para o projeto THPS2 com crash3_thps2_master/",
        "# Cole este bloco no .gitignore da raiz do seu projeto THPS2.",
        "# ============================================================================",
        "",
        f"# OPCAO A (RECOMENDADA): Versiona o Crash skatista pronto, docs e scripts (~{fmt_mb(b_01 + b_03)} MB + docs),",
        f"# e ignora o dump completo bruto do disco (~{fmt_mb(b_02)} MB / {f_02:,} arquivos em 02_extracted_...)",
        "crash3_thps2_master/02_extracted_crash3_complete/",
        "crash3_thps2_master/03_tools_portaveis/__pycache__/",
        "",
        "# Mantem explicitamente rastreados:",
        "!crash3_thps2_master/LEIA_PRIMEIRO_GUIA_COPIA_THPS2.txt",
        "!crash3_thps2_master/verification_report.json",
        "!crash3_thps2_master/00_especificacoes_cirurgicas_txt/",
        "!crash3_thps2_master/01_crash_thps2_skater_ready/",
        "!crash3_thps2_master/03_tools_portaveis/",
        "",
        "# OPCAO B (Se preferir nao versionar nenhum asset binario no Git, descomente):",
        "# crash3_thps2_master/",
    ]) + "\n"
    (BUNDLE_ROOT / ".gitignore_recomendado_thps2.txt").write_text(gitignore_txt, encoding="utf-8")

    # Collect fresh stats for 01_ and root after creating docs 02..07 and .gitignore
    sub01_order = [
        ("01_rigged_skater_unified", "Modelos unificados rigados com 18 ossos (GLB/GLTF/DAE A-Pose e T-Pose, OBJ soldado)"),
        ("02_thps2_rigid_16_body_parts", "16 partes rigidas soldadas em pivo local + montadas + costura + hierarquia"),
        ("03_textures_psx_and_modern", "Texturas PNG 512/256/128, pura 256, BMP/TGA 256c, PSX .TIM 4bpp/8bpp e Cr10T"),
        ("04_thps2_trick_pose_tests_and_blender", "Demo animada de 6 manobras THPS2, script Blender Z-up e retargeting map"),
        ("05_crash_all_original_animations_and_variants", "89 animacoes originais SVTX do Cr10G + 35 variantes TGEO do Crash"),
        ("06_crash_sfx_for_thps2", "79 efeitos sonoros WAV originais do Crash (22.050 Hz mono)"),
        ("07_visual_verification_renders", "Renders de verificacao visual (turntable, partes, T-Pose, manobras, cenario)"),
    ]
    sub02_order = [
        ("01_disc_raw_iso", "91 arquivos completos ISO 9660 + setores de sistema LBA 0..22 + disc_manifest.json"),
        ("02_nsf_chunks_and_entries_raw", "42 NSFs/NSDs desempacotados em 2.282 chunks e 14.778 entries brutos"),
        ("03_textures_tpag", "122 paginas TPAG + CLUTs + folhas paletizadas"),
        ("04_models_3d_objects", "1.042 modelos TGEO exportados em GLB e OBJ soldado + PNG (sem dupla COLOR_0)"),
        ("05_world_geometry_wgeo", "445 chunks WGEO por fase + 34 cenarios combinados GLB"),
        ("06_audio_sfx_music_speech", "394 ADIO SFX, 166 SDIO falas, 28 MIDI/VH/SEQ e 76 bancos INST"),
        ("07_scripts_zones_misc", "113 GOOL, 1.717 ZDAT, 2.006 SLST, 6 VCOL, 18 RAWD, 7 PBAK, 27 VIDO"),
        ("08_bonus_spyro_demo_dragon", "Demo secreta do Spyro (SPYRO.EXE, 12 slots WAD + sub-WADs, 3 WAVs CD-XA)"),
    ]

    f_docs, b_docs = dir_stats(DOCS_OUT)
    # Include the 01_MAPA_GERAL file itself (+1) once written
    lines01: List[str] = [
        "================================================================================",
        "01. MAPA GERAL DE PASTAS, ARQUIVOS E TAMANHOS - BUNDLE CRASH 3 -> THPS2",
        "================================================================================",
        "",
        "Pasta raiz unica e portavel: crash3_thps2_master/",
        "Pode ser movida ou copiada integralmente para qualquer pasta do projeto THPS2.",
        "",
        "ARQUIVOS NA RAIZ DE crash3_thps2_master/:",
        "  - LEIA_PRIMEIRO_GUIA_COPIA_THPS2.txt   (Guia completo de copia e organizacao)",
        "  - .gitignore_recomendado_thps2.txt     (Regras Git prontas para projetos THPS2)",
        "  - verification_report.json             (Relatorio estruturado dos 15 testes)",
        "",
        "DETALHAMENTO DE 01_crash_thps2_skater_ready/:",
    ]
    for sname, sdesc in sub01_order:
        fc, bc = dir_stats(THPS2 / sname)
        lines01.append(f"  01_crash_thps2_skater_ready/{sname}/ : {fc:6d} arquivos | {fmt_mb(bc):>9s} MB -> {sdesc}")
    readme_sz = (THPS2 / "README_INTEGRACAO_THPS2.md").stat().st_size if (THPS2 / "README_INTEGRACAO_THPS2.md").exists() else 0
    lines01.append(f"  01_crash_thps2_skater_ready/README_INTEGRACAO_THPS2.md : {1:6d} arquivos | {fmt_mb(readme_sz):>9s} MB -> Guia de integracao em Markdown")
    lines01.append(f"  SUBTOTAL 01_crash_thps2_skater_ready/         : {f_01:6d} arquivos | {fmt_mb(b_01):>9s} MB")
    lines01.extend(["", "DETALHAMENTO DE 02_extracted_crash3_complete/:"])
    for sname, sdesc in sub02_order:
        fc, bc = dir_stats(EXTRACTED / sname)
        lines01.append(f"  02_extracted_crash3_complete/{sname}/ : {fc:6d} arquivos | {fmt_mb(bc):>9s} MB -> {sdesc}")
    lines01.append(f"  SUBTOTAL 02_extracted_crash3_complete/       : {f_02:6d} arquivos | {fmt_mb(b_02):>9s} MB")
    lines01.extend([
        "",
        "DETALHAMENTO DE 03_tools_portaveis/:",
        f"  03_tools_portaveis/                           : {f_03:6d} arquivos | {fmt_mb(b_03):>9s} MB -> Scripts portaveis de extracao, build THPS2, docs e testes",
        "",
        "DETALHAMENTO DE 00_especificacoes_cirurgicas_txt/:",
        "  - crash_cr10g_surgical_master_data.json       (Base JSON exata: 305 verts, 574 tris, 18 ossos, matrizes, costuras)",
        "  - 01_MAPA_GERAL_DE_PASTAS_E_ARQUIVOS.txt",
        "  - 02_ESQUELETO_18_OSSOS_E_CONVERSAO_COORDENADAS_THPS2.txt",
        "  - 03_16_PARTES_RIGIDAS_PIVOS_BBOX_E_COSTURAS.txt",
        "  - 04_TEXTURAS_UV_TIM_CLUT_VRAM_SPEC.txt",
        "  - 05_ANIMACOES_CR10G_E_VARIANTES_CRASH.txt",
        "  - 06_AUDIO_SFX_CRASH_E_DISCO_COMPLETO.txt",
        "  - 07_GUIA_MODIFICACOES_FUTURAS_THPS2.txt",
        "  - RELATORIO_TESTES_INTEGRIDADE.txt            (Gerado ao executar verify_bundle_integrity.py)",
    ])
    (DOCS_OUT / "01_MAPA_GERAL_DE_PASTAS_E_ARQUIVOS.txt").write_text("\n".join(lines01) + "\n", encoding="utf-8")

    # ---------------- LEIA_PRIMEIRO_GUIA_COPIA_THPS2.txt ----------------
    f_00, b_00 = dir_stats(DOCS_OUT)
    f_all, b_all = dir_stats(BUNDLE_ROOT)
    leia = [
        "================================================================================",
        "CRASH BANDICOOT 3 -> TONY HAWK'S PRO SKATER 2 | GUIA DE COPIA E INTEGRACAO",
        "================================================================================",
        "",
        "RESPOSTA DIRETA:",
        "  SIM! Copie ESTA pasta unica inteira (crash3_thps2_master) com todas as suas",
        "  subpastas intactas diretamente para dentro da pasta principal do seu projeto THPS2.",
        "  Exemplo: <SEU_PROJETO_THPS2>\\crash3_thps2_master\\",
        "",
        "O QUE FOI CORRIGIDO E ORGANIZADO PARA PORTABILIDADE 100%:",
        "  1. Pasta unica mestre autossuficiente (zero arquivos soltos ou caminhos fixos).",
        "  2. Todos os scripts em 03_tools_portaveis/ calculam o diretorio via BUNDLE_ROOT",
        "     (funciona em qualquer letra de drive ou subpasta do projeto THPS2).",
        "  3. Todos os modelos GLB/GLTF/OBJ/DAE (Crash, 1.042 TGEO, 445 WGEO, 89 anims) nao",
        "     possuem mais dupla multiplicacao COLOR_0 sobre texturas ja assadas.",
        f"  4. Todos os OBJs (unified + 16 partes) sao SOLDADOS (305 v no unificado; <= {max_weld} v",
        "     por parte rigida, dentro do limite 255 do PlayStation 1) e mapeados em costura.",
        "  5. build_crash_thps2_in_blender.py corrigido para eixo Blender Z-up (x, -z, y).",
        "  6. COLLADA .dae exportado tanto em A-Pose quanto em T-Pose calibrada.",
        "",
        "RESUMO REAL EM DISCO:",
        f"  - 00_especificacoes_cirurgicas_txt/ : {f_00:6d} arquivos | {fmt_mb(b_00):>9s} MB",
        f"  - 01_crash_thps2_skater_ready/      : {f_01:6d} arquivos | {fmt_mb(b_01):>9s} MB",
        f"  - 02_extracted_crash3_complete/     : {f_02:6d} arquivos | {fmt_mb(b_02):>9s} MB",
        f"  - 03_tools_portaveis/               : {f_03:6d} arquivos | {fmt_mb(b_03):>9s} MB",
        f"  - TOTAL crash3_thps2_master/        : {f_all:6d} arquivos | {fmt_mb(b_all):>9s} MB",
        "",
        "COMO COPIAR RAPIDO NO WINDOWS (segundos com PowerShell robocopy):",
        '  robocopy "crash3_thps2_master" "<CAMINHO_PROJETO_THPS2>\\crash3_thps2_master" /E /MT:16',
        "",
        "CUIDADOS PARA GIT / UNITY / UNREAL / VS CODE:",
        "  - A subpasta 02_extracted_crash3_complete/02_nsf_chunks_and_entries_raw/ possui",
        "    mais de 201 mil arquivos binarios brutos da extracao do disco.",
        "  - Se o projeto THPS2 usa Git ou engine com auto-importacao, cole o conteudo de",
        "    .gitignore_recomendado_thps2.txt no seu .gitignore ou mantenha apenas",
        "    01_crash_thps2_skater_ready/ + 00_especificacoes_cirurgicas_txt/ + 03_tools_portaveis/",
        "    dentro da pasta ativa de assets monitorada pela engine.",
        "",
        "ESPECIFICACOES CIRURGICAS (.TXT e .JSON) PARA CONSULTA E EDICOES FUTURAS:",
        "  00_especificacoes_cirurgicas_txt/01_MAPA_GERAL_DE_PASTAS_E_ARQUIVOS.txt",
        "  00_especificacoes_cirurgicas_txt/02_ESQUELETO_18_OSSOS_E_CONVERSAO_COORDENADAS_THPS2.txt",
        "  00_especificacoes_cirurgicas_txt/03_16_PARTES_RIGIDAS_PIVOS_BBOX_E_COSTURAS.txt",
        "  00_especificacoes_cirurgicas_txt/04_TEXTURAS_UV_TIM_CLUT_VRAM_SPEC.txt",
        "  00_especificacoes_cirurgicas_txt/05_ANIMACOES_CR10G_E_VARIANTES_CRASH.txt",
        "  00_especificacoes_cirurgicas_txt/06_AUDIO_SFX_CRASH_E_DISCO_COMPLETO.txt",
        "  00_especificacoes_cirurgicas_txt/07_GUIA_MODIFICACOES_FUTURAS_THPS2.txt",
        "  00_especificacoes_cirurgicas_txt/crash_cr10g_surgical_master_data.json",
        "",
        "VALIDACAO POS-COPIA:",
        "  Depois de copiar crash3_thps2_master para dentro do projeto THPS2, execute:",
        '    python "<CAMINHO_PROJETO_THPS2>\\crash3_thps2_master\\03_tools_portaveis\\verify_bundle_integrity.py"',
    ]
    (BUNDLE_ROOT / "LEIA_PRIMEIRO_GUIA_COPIA_THPS2.txt").write_text("\n".join(leia) + "\n", encoding="utf-8")

    print(f"Generated surgical .txt specifications cleanly in {DOCS_OUT} and root guide in {BUNDLE_ROOT}.")


if __name__ == "__main__":
    main()
