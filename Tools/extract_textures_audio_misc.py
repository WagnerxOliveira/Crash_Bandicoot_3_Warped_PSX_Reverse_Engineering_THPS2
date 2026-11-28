"""Stage 2: Extract & decode ALL textures (TPAG), audio (ADIO/SDIO/MIDI/INST),
and scripts/zones/misc (GOOL/ZDAT/SLST/VCOL/RAWD/PBAK/VIDO) from Crash 3.
"""

from __future__ import annotations

import collections
import json
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common_crash3 as c3


BUNDLE_ROOT = Path(__file__).resolve().parent.parent
OUT_BASE = BUNDLE_ROOT / "02_extracted_crash3_complete"
RAW_BY_LEVEL = OUT_BASE / "02_nsf_chunks_and_entries_raw" / "by_level"


def main() -> None:
    index_data = json.loads((OUT_BASE / "02_nsf_chunks_and_entries_raw" / "all_entries_index.json").read_text(encoding="utf-8"))
    entries = index_data["entries"]

    # Collect unique entries by (etype_name, eid) and preserve all occurrences
    unique_by_type: Dict[str, Dict[str, Dict[str, Any]]] = collections.defaultdict(dict)
    all_by_type: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    for rec in entries:
        etn = rec["etype_name"]
        all_by_type[etn].append(rec)
        if rec["eid"] not in unique_by_type[etn]:
            unique_by_type[etn][rec["eid"]] = rec

    # ---------------- 1. TPAG TEXTURES (122 unique, 334 total) ----------------
    tex_dir = OUT_BASE / "03_textures_tpag"
    for sub in ("raw_64kb", "4bpp_gray", "8bpp_gray", "15bpp_rgba", "cluts", "used_palettized_sheets"):
        (tex_dir / sub).mkdir(parents=True, exist_ok=True)

    tpags_by_eid: Dict[int, Tuple[str, bytes]] = {}
    for eid_hex, rec in sorted(unique_by_type["TPAG"].items(), key=lambda kv: kv[1]["ename"]):
        eid_int = int(eid_hex, 16)
        ename = rec["ename"]
        fn = c3.safe_filename(f"{ename}_{eid_hex[2:]}")
        tbytes = (OUT_BASE / rec["rel_dir"] / "tpag_64kb.bin").read_bytes()
        tpags_by_eid[eid_int] = (ename, tbytes)

        (tex_dir / "raw_64kb" / f"{fn}.tpag").write_bytes(tbytes)
        views = c3.decode_tpag_overview(tbytes)
        views["4bpp_gray"].save(tex_dir / "4bpp_gray" / f"{fn}_4bpp.png")
        views["8bpp_gray"].save(tex_dir / "8bpp_gray" / f"{fn}_8bpp.png")
        views["15bpp"].save(tex_dir / "15bpp_rgba" / f"{fn}_15bpp.png")
        views["cluts"].save(tex_dir / "cluts" / f"{fn}_cluts.png")

    # Also collect every (tpag_eid, bpp, subpage_x, clut_x, clut_y) used across all TGEO and WGEO!
    used_sheets: Set[Tuple[int, int, int, int, int]] = set()
    for rec in unique_by_type["TGEO"].values():
        edir = OUT_BASE / rec["rel_dir"]
        hdr = struct.unpack_from("<20I", (edir / "item_00.bin").read_bytes(), 0)
        tpag_eids = hdr[3 : 3 + hdr[16]]
        tex_b = (edir / "item_03.bin").read_bytes()
        for i in range(len(tex_b) // 12):
            ti = c3.parse_texinfo(tex_b[i * 12 : (i + 1) * 12])
            if ti.tpag_slot < len(tpag_eids) and tpag_eids[ti.tpag_slot] in tpags_by_eid:
                used_sheets.add((tpag_eids[ti.tpag_slot], ti.bpp_mode, ti.subpage_x, ti.clut_x_bytes, ti.clut_y))

    for rec in all_by_type["WGEO"]:
        edir = OUT_BASE / rec["rel_dir"]
        hdr_b = (edir / "item_00.bin").read_bytes()
        n_tpags = struct.unpack_from("<I", hdr_b, 40)[0]
        tpag_eids = struct.unpack_from(f"<{n_tpags}I", hdr_b, 44) if n_tpags > 0 else ()
        tex_b = (edir / "item_04.bin").read_bytes()
        for i in range(len(tex_b) // 12):
            ti = c3.parse_texinfo(tex_b[i * 12 : (i + 1) * 12])
            if ti.tpag_slot < len(tpag_eids) and tpag_eids[ti.tpag_slot] in tpags_by_eid:
                used_sheets.add((tpag_eids[ti.tpag_slot], ti.bpp_mode, ti.subpage_x, ti.clut_x_bytes, ti.clut_y))

    for teid, bpp, subx, cx, cy in sorted(used_sheets):
        ename, tbytes = tpags_by_eid[teid]
        # Construct dummy TexInfo for rendering this exact subpage+CLUT sheet
        clut_val = (cy << 6) | ((cx // 32) & 0x0F)
        tpage_val = (bpp << 7) | subx
        dummy_ti = c3.TexInfo(0, 0, clut_val, 0, 0, tpage_val, 0, 0, 0, 0, 0, bpp, 0, subx, cx, cy)
        rgba = c3.render_texinfo_subpage_rgba(tbytes, dummy_ti)
        out_name = c3.safe_filename(f"{ename}_sub{subx}_bpp{bpp}_clut_x{cx}_y{cy}.png")
        Image.fromarray(rgba, mode="RGBA").save(tex_dir / "used_palettized_sheets" / out_name)

    (tex_dir / "tpag_manifest.json").write_text(json.dumps({
        "unique_tpag_count": len(tpags_by_eid),
        "total_tpag_occurrences": len(all_by_type["TPAG"]),
        "used_palettized_sheet_count": len(used_sheets),
    }, indent=2), encoding="utf-8")
    print(f"Decoded {len(tpags_by_eid)} unique TPAGs + {len(used_sheets)} palettized color sheets.")

    # ---------------- 2. AUDIO: ADIO, SDIO, MIDI, INST ----------------
    audio_dir = OUT_BASE / "06_audio_sfx_music_speech"
    sfx_dir = audio_dir / "sfx_adio"
    speech_dir = audio_dir / "speech_sdio"
    midi_dir = audio_dir / "music_midi"
    inst_dir = audio_dir / "instruments_inst"
    for d in (sfx_dir, speech_dir, midi_dir, inst_dir):
        d.mkdir(parents=True, exist_ok=True)

    # ADIO (394 unique)
    adio_manifest = []
    for eid_hex, rec in sorted(unique_by_type["ADIO"].items(), key=lambda kv: kv[1]["ename"]):
        ename = rec["ename"]
        fn = c3.safe_filename(f"{ename}_{eid_hex[2:]}")
        raw = (OUT_BASE / rec["rel_dir"] / "item_00.bin").read_bytes()
        (sfx_dir / f"{fn}.vag").write_bytes(raw)
        pcm = c3.decode_spu_adpcm(raw, stop_on_end_flag=False)
        c3.write_wav_pcm16(sfx_dir / f"{fn}.wav", pcm, sample_rate=22050, channels=1)
        adio_manifest.append({"eid": eid_hex, "ename": ename, "raw_bytes": len(raw), "samples": len(pcm), "first_nsf": rec["nsf_id"]})
    (sfx_dir / "adio_manifest.json").write_text(json.dumps(adio_manifest, indent=2), encoding="utf-8")

    # SDIO (166 unique)
    sdio_manifest = []
    for eid_hex, rec in sorted(unique_by_type["SDIO"].items(), key=lambda kv: kv[1]["ename"]):
        ename = rec["ename"]
        fn = c3.safe_filename(f"{ename}_{eid_hex[2:]}")
        raw = (OUT_BASE / rec["rel_dir"] / "item_00.bin").read_bytes()
        (speech_dir / f"{fn}.vag").write_bytes(raw)
        pcm = c3.decode_spu_adpcm(raw, stop_on_end_flag=False)
        c3.write_wav_pcm16(speech_dir / f"{fn}.wav", pcm, sample_rate=22050, channels=1)
        sdio_manifest.append({"eid": eid_hex, "ename": ename, "raw_bytes": len(raw), "samples": len(pcm), "first_nsf": rec["nsf_id"]})
    (speech_dir / "sdio_manifest.json").write_text(json.dumps(sdio_manifest, indent=2), encoding="utf-8")

    # INST (76 unique) raw wavebanks + collect bytes by eid
    inst_bytes_by_eid: Dict[int, bytes] = {}
    for eid_hex, rec in sorted(unique_by_type["INST"].items(), key=lambda kv: kv[1]["ename"]):
        eid_int = int(eid_hex, 16)
        ename = rec["ename"]
        fn = c3.safe_filename(f"{ename}_{eid_hex[2:]}")
        edir = OUT_BASE / rec["rel_dir"]
        vb_data = (edir / "item_01.bin").read_bytes() if (edir / "item_01.bin").exists() else (edir / "item_00.bin").read_bytes()
        inst_bytes_by_eid[eid_int] = vb_data
        (inst_dir / f"{fn}.vb").write_bytes(vb_data)

    # MIDI (28 unique) + decode linked INST wavebanks into per-instrument WAVs
    midi_manifest = []
    decoded_inst_banks: Set[Tuple[int, ...]] = set()
    for eid_hex, rec in sorted(unique_by_type["MIDI"].items(), key=lambda kv: kv[1]["ename"]):
        ename = rec["ename"]
        fn = c3.safe_filename(f"{ename}_{eid_hex[2:]}")
        edir = OUT_BASE / rec["rel_dir"]
        it0 = (edir / "item_00.bin").read_bytes()
        vh = (edir / "item_01.bin").read_bytes()
        seq = (edir / "item_02.bin").read_bytes()
        (midi_dir / f"{fn}.vh").write_bytes(vh)
        (midi_dir / f"{fn}.seq").write_bytes(seq)
        smf = c3.psx_seq_to_midi(seq)
        if smf is not None:
            (midi_dir / f"{fn}.mid").write_bytes(smf)

        words = struct.unpack_from(f"<{len(it0)//4}I", it0, 0)
        inst_eids = [w for w in words if w in inst_bytes_by_eid]
        vh_info = c3.parse_vab_header(vh)

        # Concatenate wavebank chunks & slice exact VAG samples using VH vag_sizes
        bank_key = tuple(inst_eids)
        if inst_eids and bank_key not in decoded_inst_banks:
            decoded_inst_banks.add(bank_key)
            combined_vb = b"".join(inst_bytes_by_eid[ie] for ie in inst_eids)
            bdir = inst_dir / f"bank_{fn}"
            bdir.mkdir(parents=True, exist_ok=True)
            (bdir / f"{fn}_combined.vb").write_bytes(combined_vb)
            pos = 0
            vag_sizes = vh_info.get("vag_sizes", [])
            for vi, vsz in enumerate(vag_sizes):
                if vsz == 0:
                    continue
                if pos + vsz <= len(combined_vb):
                    chunk = combined_vb[pos : pos + vsz]
                    pcm = c3.decode_spu_adpcm(chunk, stop_on_end_flag=False)
                    if len(pcm) > 0:
                        c3.write_wav_pcm16(bdir / f"vag_{vi:02d}.wav", pcm, sample_rate=22050, channels=1)
                pos += vsz

        midi_manifest.append({
            "eid": eid_hex,
            "ename": ename,
            "inst_eids": [f"{c3.decode_eid(w)}(0x{w:08x})" for w in inst_eids],
            "vh_info": vh_info,
            "seq_bytes": len(seq),
            "midi_written": smf is not None,
        })
    (midi_dir / "midi_manifest.json").write_text(json.dumps(midi_manifest, indent=2), encoding="utf-8")

    # Fallback: decode any INST never linked to a MIDI by splitting on SPU end-flag (bit 0)
    linked_insts = {ie for k in decoded_inst_banks for ie in k}
    for eid_int, vb_data in inst_bytes_by_eid.items():
        if eid_int not in linked_insts:
            ename = c3.decode_eid(eid_int)
            bdir = inst_dir / f"unlinked_{c3.safe_filename(ename)}_{eid_int:08x}"
            bdir.mkdir(parents=True, exist_ok=True)
            # Split by end flag bit 0 in 16-byte blocks
            cur = bytearray()
            si = 0
            for off in range(0, len(vb_data) - 15, 16):
                blk = vb_data[off : off + 16]
                cur.extend(blk)
                if (blk[1] & 0x01) and len(cur) >= 32:
                    pcm = c3.decode_spu_adpcm(bytes(cur), stop_on_end_flag=False)
                    if len(pcm) > 0:
                        c3.write_wav_pcm16(bdir / f"vag_{si:03d}.wav", pcm, sample_rate=22050, channels=1)
                        si += 1
                    cur.clear()

    print(f"Decoded audio: {len(adio_manifest)} ADIO WAVs, {len(sdio_manifest)} SDIO WAVs, {len(midi_manifest)} MIDIs, {len(inst_bytes_by_eid)} INSTs.")

    # ---------------- 3. SCRIPTS, ZONES & MISC (GOOL, ZDAT, SLST, VCOL, RAWD, PBAK, VIDO) ----------------
    misc_dir = OUT_BASE / "07_scripts_zones_misc"
    gool_dir = misc_dir / "gool_scripts"
    zdat_dir = misc_dir / "zdat_zones"
    slst_dir = misc_dir / "slst_display_lists"
    vcol_dir = misc_dir / "vcol_vertex_colors"
    rawd_dir = misc_dir / "rawd_terrain_water"
    pbak_dir = misc_dir / "pbak_demos"
    vido_dir = misc_dir / "vido_warp_videos"
    for d in (gool_dir, zdat_dir, slst_dir, vcol_dir, rawd_dir, pbak_dir, vido_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Build global eid -> type lookup from all entries
    eid_lookup: Dict[int, Tuple[str, str]] = {}
    for rec in entries:
        eid_lookup[int(rec["eid"], 16)] = (rec["etype_name"], rec["ename"])

    # GOOL (113 unique)
    gool_manifest = []
    for eid_hex, rec in sorted(unique_by_type["GOOL"].items(), key=lambda kv: kv[1]["ename"]):
        ename = rec["ename"]
        fn = c3.safe_filename(f"{ename}_{eid_hex[2:]}")
        edir = OUT_BASE / rec["rel_dir"]
        items = [(edir / f"item_{i:02d}.bin").read_bytes() for i in range(rec["icount"])]
        hdr = list(struct.unpack_from(f"<{len(items[0])//4}I", items[0], 0)) if items and len(items[0]) >= 4 else []

        refs = []
        pairs = []
        for ii, it in enumerate(items):
            for off in range(0, len(it) - 3, 4):
                w = struct.unpack_from("<I", it, off)[0]
                if w in eid_lookup and w != c3.EID_NONE:
                    etn, ref_name = eid_lookup[w]
                    refs.append({"item": ii, "offset": off, "eid": f"0x{w:08x}", "type": etn, "name": ref_name})
            if ii == 5:
                for off in range(0, len(it) - 7, 4):
                    w1, w2 = struct.unpack_from("<II", it, off)
                    if w1 in eid_lookup and w2 in eid_lookup:
                        if eid_lookup[w1][0] == "TGEO" and eid_lookup[w2][0] == "SVTX":
                            pairs.append({"offset": off, "tgeo": eid_lookup[w1][1], "svtx": eid_lookup[w2][1]})

        (gool_dir / f"{fn}.json").write_text(json.dumps({
            "eid": eid_hex,
            "ename": ename,
            "first_nsf": rec["nsf_id"],
            "header_words": hdr,
            "item_sizes": rec["item_sizes"],
            "referenced_eids": refs,
            "tgeo_svtx_pairs": pairs,
        }, indent=2), encoding="utf-8")
        gool_manifest.append({"eid": eid_hex, "ename": ename, "refs": len(refs), "model_pairs": len(pairs)})
    (gool_dir / "gool_manifest.json").write_text(json.dumps(gool_manifest, indent=2), encoding="utf-8")

    # ZDAT (1717) -> parse header & camera/entity counts into manifest + per-level JSON
    zdat_by_lvl: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    for rec in all_by_type["ZDAT"]:
        edir = OUT_BASE / rec["rel_dir"]
        b0 = (edir / "item_00.bin").read_bytes()
        b1 = (edir / "item_01.bin").read_bytes() if (edir / "item_01.bin").exists() else b""
        wgeo_refs = []
        for off in range(0, len(b0) - 3, 4):
            w = struct.unpack_from("<I", b0, off)[0]
            if w in eid_lookup and eid_lookup[w][0] == "WGEO":
                wgeo_refs.append(eid_lookup[w][1])
        bbox = list(struct.unpack_from("<6i", b1, 0)) if len(b1) >= 24 else []
        zdat_by_lvl[rec["nsf_id"]].append({
            "ename": rec["ename"],
            "eid": rec["eid"],
            "icount": rec["icount"],
            "wgeo_refs": wgeo_refs,
            "bounds_or_hdr_i32": bbox,
        })
    for lvl, zlist in zdat_by_lvl.items():
        (zdat_dir / f"{lvl}_zdat.json").write_text(json.dumps(zlist, indent=2), encoding="utf-8")

    # SLST (2006) -> summary index
    slst_summary = [{"nsf_id": r["nsf_id"], "ename": r["ename"], "eid": r["eid"], "item_sizes": r["item_sizes"]} for r in all_by_type["SLST"]]
    (slst_dir / "slst_index.json").write_text(json.dumps(slst_summary, indent=2), encoding="utf-8")

    # VCOL (6) -> swatches PNG + JSON
    for eid_hex, rec in unique_by_type["VCOL"].items():
        ename = rec["ename"]
        fn = c3.safe_filename(f"{ename}_{eid_hex[2:]}")
        raw = (OUT_BASE / rec["rel_dir"] / "item_00.bin").read_bytes()
        (vcol_dir / f"{fn}.bin").write_bytes(raw)
        # Render raw bytes as RGBx / BGRx swatch strip
        n_words = len(raw) // 4
        w_img = 64
        h_img = max(1, (n_words + w_img - 1) // w_img)
        arr = np.zeros((h_img, w_img, 3), dtype=np.uint8)
        for i in range(n_words):
            c = struct.unpack_from("<I", raw, i * 4)[0]
            arr[i // w_img, i % w_img] = (c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF)
        Image.fromarray(arr, mode="RGB").resize((w_img * 8, h_img * 8), Image.NEAREST).save(vcol_dir / f"{fn}_swatch.png")

    # RAWD (18 unique) -> raw + 64x64 RGBA / heightmap PNGs
    rawd_manifest = []
    for eid_hex, rec in unique_by_type["RAWD"].items():
        ename = rec["ename"]
        fn = c3.safe_filename(f"{ename}_{eid_hex[2:]}")
        edir = OUT_BASE / rec["rel_dir"]
        items = [(edir / f"item_{i:02d}.bin").read_bytes() for i in range(rec["icount"])]
        for i, it in enumerate(items):
            (rawd_dir / f"{fn}_item{i}.bin").write_bytes(it)
            if len(it) == 16384:
                arr = np.frombuffer(it, dtype=np.uint8).reshape((64, 64, 4))
                Image.fromarray(arr[:, :, :3], mode="RGB").resize((256, 256), Image.NEAREST).save(rawd_dir / f"{fn}_item{i}_rgb.png")
                Image.fromarray(arr[:, :, 3], mode="L").resize((256, 256), Image.NEAREST).save(rawd_dir / f"{fn}_item{i}_height.png")
        rawd_manifest.append({"eid": eid_hex, "ename": ename, "item_sizes": rec["item_sizes"]})
    (rawd_dir / "rawd_manifest.json").write_text(json.dumps(rawd_manifest, indent=2), encoding="utf-8")

    # PBAK (7) -> raw + parsed header/demo samples JSON
    for eid_hex, rec in unique_by_type["PBAK"].items():
        ename = rec["ename"]
        fn = c3.safe_filename(f"{ename}_{eid_hex[2:]}")
        raw = (OUT_BASE / rec["rel_dir"] / "item_00.bin").read_bytes()
        (pbak_dir / f"{fn}.bin").write_bytes(raw)
        hdr = list(struct.unpack_from("<16I", raw, 0)) if len(raw) >= 64 else []
        (pbak_dir / f"{fn}.json").write_text(json.dumps({"eid": eid_hex, "ename": ename, "size": len(raw), "header_u32": hdr}, indent=2), encoding="utf-8")

    # VIDO (27) -> metadata + palette PNGs (256-color ABGR1555 palettes from odd items) + raw items
    vido_manifest = []
    for eid_hex, rec in sorted(unique_by_type["VIDO"].items(), key=lambda kv: kv[1]["ename"]):
        ename = rec["ename"]
        fn = c3.safe_filename(f"{ename}_{eid_hex[2:]}")
        edir = OUT_BASE / rec["rel_dir"]
        vsub = vido_dir / fn
        vsub.mkdir(parents=True, exist_ok=True)
        it0 = (edir / "item_00.bin").read_bytes()
        dims = struct.unpack_from("<4H", it0, 0) if len(it0) >= 8 else ()
        frame_palettes = 0
        for i in range(rec["icount"]):
            ib = (edir / f"item_{i:02d}.bin").read_bytes()
            (vsub / f"item_{i:02d}.bin").write_bytes(ib)
            if i >= 1 and (i % 2 == 1) and len(ib) == 520:
                pal_u16 = np.frombuffer(ib[8:], dtype="<u2")
                pal_img = np.zeros((16, 16, 4), dtype=np.uint8)
                for pi in range(256):
                    pal_img[pi // 16, pi % 16] = c3.abgr1555_to_rgba(int(pal_u16[pi]), zero_transparent=False)
                Image.fromarray(pal_img, mode="RGBA").resize((128, 128), Image.NEAREST).save(vsub / f"frame_{(i-1)//2:02d}_palette.png")
                frame_palettes += 1
        vido_manifest.append({"eid": eid_hex, "ename": ename, "icount": rec["icount"], "dims_u16": dims, "palette_count": frame_palettes})
    (vido_dir / "vido_manifest.json").write_text(json.dumps(vido_manifest, indent=2), encoding="utf-8")

    print("Decoded GOOL, ZDAT, SLST, VCOL, RAWD, PBAK, and VIDO assets.")


if __name__ == "__main__":
    main()
