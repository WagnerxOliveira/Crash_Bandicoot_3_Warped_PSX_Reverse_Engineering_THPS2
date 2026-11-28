"""Stage 1: Complete lossless extraction of Crash Bandicoot 3: Warped (USA) disc.

Extracts:
  - All 91 ISO 9660 files + raw boot/PVD/VDT/path-table system sectors -> 01_disc_raw_iso/
  - All 42 NSD index tables + all 2,282 NSF chunks + all 14,778 entries -> 02_nsf_chunks_and_entries_raw/
  - Bonus Spyro the Dragon demo (SPYRO.EXE header, WAD.WAD 12 slots + recursive sub-WADs,
    and CDEMO.STR 3 stereo CD-XA audio streams -> WAV) -> 08_bonus_spyro_demo_dragon/
"""

from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common_crash3 as c3


BUNDLE_ROOT = Path(__file__).resolve().parent.parent
BIN_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else (BUNDLE_ROOT.parent / "Crash Bandicoot - Warped (USA).bin")
OUT_BASE = BUNDLE_ROOT / "02_extracted_crash3_complete"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_wad_table(wad_bytes: bytes) -> List[Dict[str, int]]:
    """Parses Spyro-style 2048-byte (offset, length) WAD directory table."""
    if len(wad_bytes) < 2048:
        return []
    entries = []
    for i in range(256):
        off, ln = struct.unpack_from("<II", wad_bytes, i * 8)
        if ln > 0:
            if off + ln > len(wad_bytes) or off < 2048:
                return []
            entries.append({"slot": i, "offset": off, "size": ln})
    if not entries:
        return []
    # Verify non-overlapping reasonable header
    return entries


def main() -> None:
    iso_dir = OUT_BASE / "01_disc_raw_iso"
    sys_dir = iso_dir / "_system_sectors"
    nsf_out_dir = OUT_BASE / "02_nsf_chunks_and_entries_raw"
    nsd_dir = nsf_out_dir / "nsd_parsed"
    by_level_dir = nsf_out_dir / "by_level"
    spyro_dir = OUT_BASE / "08_bonus_spyro_demo_dragon"

    for d in (iso_dir, sys_dir, nsf_out_dir, nsd_dir, by_level_dir, spyro_dir):
        d.mkdir(parents=True, exist_ok=True)

    with c3.DiscReader(BIN_PATH) as disc:
        pvd_meta, iso_files = disc.list_iso_files()
        print(f"ISO Volume: {pvd_meta['volume_id']} | Total files: {len(iso_files)} | Total sectors: {disc.total_sectors}")

        # 1. Extract system sectors (LBA 0..22)
        sys_dir.joinpath("boot_license_lba0_15_raw2352.bin").write_bytes(disc.read_file_raw_sectors(0, 16))
        sys_dir.joinpath("boot_license_lba0_15_user2048.bin").write_bytes(
            b"".join(disc.read_sector_form1(s) for s in range(16))
        )
        sys_dir.joinpath("pvd_lba16.bin").write_bytes(disc.read_sector_form1(16))
        sys_dir.joinpath("vdt_lba17.bin").write_bytes(disc.read_sector_form1(17))
        sys_dir.joinpath("path_tables_lba18_21.bin").write_bytes(
            b"".join(disc.read_sector_form1(s) for s in range(18, 22))
        )
        sys_dir.joinpath("root_dir_lba22.bin").write_bytes(disc.read_sector_form1(22))

        # 2. Extract ALL 91 ISO files
        manifest_files: List[Dict[str, Any]] = []
        file_bytes_cache: Dict[str, bytes] = {}
        for idx, fe in enumerate(iso_files):
            dest = iso_dir / fe.clean_path
            dest.parent.mkdir(parents=True, exist_ok=True)
            n_sec = (fe.size + 2047) // 2048
            if fe.form2:
                # CD-XA streaming file: extract lossless raw 2352-byte sectors!
                raw_sec = disc.read_file_raw_sectors(fe.lba, n_sec)
                dest_raw = dest.with_name(dest.stem + "_raw2352" + dest.suffix)
                dest_raw.write_bytes(raw_sec)
                # Also write 2324-byte Form2 user data for convenience
                f2_data = b"".join(raw_sec[s * 2352 + 24 : s * 2352 + 24 + 2324] for s in range(n_sec))
                dest.write_bytes(f2_data)
                manifest_files.append({
                    "index": idx,
                    "iso_path": fe.iso_path,
                    "extracted_path": str(dest_raw.relative_to(OUT_BASE)),
                    "extracted_form2_path": str(dest.relative_to(OUT_BASE)),
                    "lba": fe.lba,
                    "iso_size": fe.size,
                    "sectors": n_sec,
                    "form2": True,
                    "sha256_raw2352": sha256_bytes(raw_sec),
                })
            else:
                data = disc.read_file_form1(fe.lba, fe.size)
                dest.write_bytes(data)
                if fe.clean_path.endswith((".NSF", ".NSD")) or fe.clean_path in ("DRAGON/SPYRO.EXE", "DRAGON/WAD.WAD", "SCUS_942.44"):
                    file_bytes_cache[fe.clean_path] = data
                manifest_files.append({
                    "index": idx,
                    "iso_path": fe.iso_path,
                    "extracted_path": str(dest.relative_to(OUT_BASE)),
                    "lba": fe.lba,
                    "iso_size": fe.size,
                    "sectors": n_sec,
                    "form2": False,
                    "sha256": sha256_bytes(data),
                })

        manifest = {
            "source_bin": BIN_PATH.name,
            "bin_size_bytes": disc.file_size,
            "total_sectors": disc.total_sectors,
            "iso_meta": pvd_meta,
            "files": manifest_files,
        }
        (iso_dir / "disc_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(f"Extracted {len(manifest_files)} / {len(iso_files)} ISO files.")

        # 3. Extract ALL 42 NSD + NSF files -> chunks & entries
        nsf_paths = sorted(p for p in file_bytes_cache if p.endswith(".NSF"))
        all_entries_index: List[Dict[str, Any]] = []
        total_chunks = 0
        total_entries = 0
        type_counts: Dict[str, int] = {}

        for nsf_rel in nsf_paths:
            nsf_id = Path(nsf_rel).stem  # e.g. S000000A
            nsd_rel = str(Path(nsf_rel).with_suffix(".NSD")).replace("\\", "/")
            nsd_bytes = file_bytes_cache.get(nsd_rel, b"")
            if nsd_bytes:
                nsd_words = list(struct.unpack_from(f"<{len(nsd_bytes)//4}I", nsd_bytes, 0))
                (nsd_dir / f"{nsf_id}_nsd.json").write_text(
                    json.dumps({"nsf_id": nsf_id, "size": len(nsd_bytes), "words_hex": [f"0x{w:08x}" for w in nsd_words]}, indent=2),
                    encoding="utf-8",
                )

            parsed = c3.parse_nsf_bytes(file_bytes_cache[nsf_rel], nsf_id)
            total_chunks += len(parsed["chunks"])
            lvl_dir = by_level_dir / nsf_id
            lvl_dir.mkdir(parents=True, exist_ok=True)

            # Save chunk summary
            chunk_summary = []
            for ch in parsed["chunks"]:
                if ch["ctype"] == 1:
                    eid = ch["tpag_eid"]
                    ename = ch["tpag_name"]
                    total_entries += 1
                    type_counts["TPAG"] = type_counts.get("TPAG", 0) + 1
                    edir = lvl_dir / "TPAG" / c3.safe_filename(f"{ename}_{eid:08x}")
                    edir.mkdir(parents=True, exist_ok=True)
                    (edir / "tpag_64kb.bin").write_bytes(ch["raw"])
                    (edir / "entry_meta.json").write_text(
                        json.dumps({
                            "nsf_id": nsf_id,
                            "chunk_index": ch["chunk_index"],
                            "ctype": 1,
                            "eid": f"0x{eid:08x}",
                            "ename": ename,
                            "etype": 5,
                            "etype_name": "TPAG",
                            "size": len(ch["raw"]),
                        }, indent=2),
                        encoding="utf-8",
                    )
                    all_entries_index.append({
                        "nsf_id": nsf_id,
                        "chunk_index": ch["chunk_index"],
                        "eid": f"0x{eid:08x}",
                        "ename": ename,
                        "etype": 5,
                        "etype_name": "TPAG",
                        "icount": 1,
                        "item_sizes": [len(ch["raw"])],
                        "rel_dir": str(edir.relative_to(OUT_BASE)),
                    })
                    chunk_summary.append({"chunk_index": ch["chunk_index"], "ctype": 1, "tpag": ename})
                else:
                    chunk_summary.append({
                        "chunk_index": ch["chunk_index"],
                        "ctype": ch["ctype"],
                        "cid": ch["cid"],
                        "entry_count": ch["entry_count"],
                    })
                    for ent in ch["entries"]:
                        total_entries += 1
                        etn = ent["etype_name"]
                        type_counts[etn] = type_counts.get(etn, 0) + 1
                        edir = lvl_dir / etn / c3.safe_filename(f"{ent['ename']}_{ent['eid']:08x}")
                        edir.mkdir(parents=True, exist_ok=True)
                        for ii, item_b in enumerate(ent["items"]):
                            (edir / f"item_{ii:02d}.bin").write_bytes(item_b)
                        meta = {
                            "nsf_id": nsf_id,
                            "chunk_index": ent["chunk_index"],
                            "entry_index": ent["entry_index"],
                            "chunk_offset": ent["chunk_offset"],
                            "eid": f"0x{ent['eid']:08x}",
                            "ename": ent["ename"],
                            "etype": ent["etype"],
                            "etype_name": etn,
                            "icount": ent["icount"],
                            "item_sizes": [len(x) for x in ent["items"]],
                        }
                        (edir / "entry_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
                        all_entries_index.append({
                            "nsf_id": nsf_id,
                            "chunk_index": ent["chunk_index"],
                            "eid": f"0x{ent['eid']:08x}",
                            "ename": ent["ename"],
                            "etype": ent["etype"],
                            "etype_name": etn,
                            "icount": ent["icount"],
                            "item_sizes": meta["item_sizes"],
                            "rel_dir": str(edir.relative_to(OUT_BASE)),
                        })

            (lvl_dir / "chunks_summary.json").write_text(json.dumps(chunk_summary, indent=2), encoding="utf-8")

        (nsf_out_dir / "all_entries_index.json").write_text(
            json.dumps({
                "nsf_count": len(nsf_paths),
                "total_chunks": total_chunks,
                "total_entries": total_entries,
                "type_counts": type_counts,
                "entries": all_entries_index,
            }, indent=2),
            encoding="utf-8",
        )
        print(f"Unpacked {len(nsf_paths)} NSFs: {total_chunks} chunks, {total_entries} entries.")
        print("Entry counts:", type_counts)

        # 4. Bonus Spyro Demo Extraction
        spyro_exe = file_bytes_cache["DRAGON/SPYRO.EXE"]
        pc0, gp0, t_addr, t_size = struct.unpack_from("<4I", spyro_exe, 0x10)
        (spyro_dir / "spyro_exe_info.json").write_text(json.dumps({
            "magic": spyro_exe[:8].decode("ascii", errors="replace"),
            "pc0": f"0x{pc0:08x}",
            "gp0": f"0x{gp0:08x}",
            "t_addr": f"0x{t_addr:08x}",
            "t_size": f"0x{t_size:08x}",
            "file_size": len(spyro_exe),
        }, indent=2), encoding="utf-8")

        wad_bytes = file_bytes_cache["DRAGON/WAD.WAD"]
        wad_slots = parse_wad_table(wad_bytes)
        wad_dir = spyro_dir / "wad_slots"
        wad_dir.mkdir(parents=True, exist_ok=True)
        wad_manifest = []
        for sl in wad_slots:
            s_idx = sl["slot"]
            s_data = wad_bytes[sl["offset"] : sl["offset"] + sl["size"]]
            s_path = wad_dir / f"slot_{s_idx:02d}.bin"
            s_path.write_bytes(s_data)
            sub_slots = parse_wad_table(s_data)
            sub_list = []
            if sub_slots:
                sub_dir = wad_dir / f"slot_{s_idx:02d}_subwad"
                sub_dir.mkdir(parents=True, exist_ok=True)
                for ssl in sub_slots:
                    ss_data = s_data[ssl["offset"] : ssl["offset"] + ssl["size"]]
                    ss_path = sub_dir / f"subslot_{ssl['slot']:03d}.bin"
                    ss_path.write_bytes(ss_data)
                    sub_list.append({"subslot": ssl["slot"], "offset": ssl["offset"], "size": ssl["size"]})
            wad_manifest.append({"slot": s_idx, "offset": sl["offset"], "size": sl["size"], "subslots": sub_list})
        (wad_dir / "wad_manifest.json").write_text(json.dumps(wad_manifest, indent=2), encoding="utf-8")
        print(f"Extracted DRAGON/WAD.WAD: {len(wad_slots)} slots.")

        # Demux & decode DRAGON/CDEMO.STR XA audio channels (chan 0, 1, 2)
        cdemo_fe = next(fe for fe in iso_files if "CDEMO.STR" in fe.iso_path)
        n_sec = (cdemo_fe.size + 2047) // 2048
        raw_str = disc.read_file_raw_sectors(cdemo_fe.lba, n_sec)
        channels_sec: Dict[int, List[bytes]] = {0: [], 1: [], 2: []}
        for s in range(n_sec):
            sec = raw_str[s * 2352 : (s + 1) * 2352]
            sub = sec[16:24]
            chan = sub[1]
            submode = sub[2]
            # Audio real-time sector: submode bit 2 (0x04 = AUDIO) & bit 6 (0x40 = RT)
            if (submode & 0x04) and chan in channels_sec:
                channels_sec[chan].append(sec[24 : 24 + 2324])

        cdemo_wav_dir = spyro_dir / "cdemo_audio_wav"
        cdemo_wav_dir.mkdir(parents=True, exist_ok=True)
        cdemo_summary = {}
        for ch_id, sec_list in sorted(channels_sec.items()):
            pcm = c3.decode_xa_adpcm_sectors(sec_list, stereo=True)
            wav_p = cdemo_wav_dir / f"cdemo_channel_{ch_id}_stereo_37800hz.wav"
            c3.write_wav_pcm16(wav_p, pcm, sample_rate=37800, channels=2)
            cdemo_summary[f"channel_{ch_id}"] = {
                "xa_sectors": len(sec_list),
                "pcm_frames": len(pcm) // 2,
                "duration_sec": round(len(pcm) / (2 * 37800), 3),
                "wav": wav_p.name,
            }
        (cdemo_wav_dir / "cdemo_audio_manifest.json").write_text(json.dumps(cdemo_summary, indent=2), encoding="utf-8")
        print("Decoded CDEMO.STR XA channels:", cdemo_summary)


if __name__ == "__main__":
    main()
