# 📘 Mapa 01 — Disco ISO 9660, Setores `MODE2/2352` e Executável `SCUS_942.44`

> **🎯 Finalidade — Para Quais Fins Este Documento Foi Criado:**
> Documentar com precisão binária a estrutura física da imagem CD-ROM de *Crash Bandicoot 3: Warped (USA — `SCUS-94244`)*, explicar como o extrator [`Tools/extract_all_disc_and_nsf.py`](../Tools/extract_all_disc_and_nsf.py) lê os **91 arquivos** sem perdas (incluindo faixas Form 2 CD-XA e setores de sistema LBA `0..22`) e registrar os endereços reais no executável MIPS R3000A `SCUS_942.44` que fundamentam o decodificador.  
> **Público-alvo:** Engenheiros reversos de PS1, criadores de patches/mods e integradores do bundle no THPS2.

---

## 1. Geometria Física da Imagem CD-ROM

| Parâmetro | Valor Real Medido |
| :--- | :--- |
| **Volume ID (PVD LBA 16)** | `SCUS-94244` |
| **Tamanho Total do `.bin`** | `285.130.608 bytes` (~271,92 MiB) |
| **Formato de Setor** | PlayStation CD-ROM XA `MODE2/2352` (`SECTOR_RAW = 2.352 B`) |
| **Total de Setores (LBAs)** | `121.229` setores (`285.130.608 / 2.352`) |
| **Área de Usuário Form 1** | `2.048 B/setor` a partir do byte `+24` (`Sync 12B + Header 4B + Subheader 8B`) |
| **Área de Usuário Form 2 (CD-XA)** | `2.324 B/setor` a partir do byte `+24` (usada por vídeos/áudios `.STR`) |
| **Total de Arquivos no Sistema ISO** | `91` arquivos (validados `91/91` em `disc_manifest.json`) |

### Layout de um Setor `MODE2/2352` na Classe `DiscReader` ([`common_crash3.py`](../Tools/common_crash3.py#L100-L144))

```text
Offset   Tam    Campo
+0x000   12 B   Sync Pattern (00 FF FF FF FF FF FF FF FF FF FF 00)
+0x00C    4 B   MSF Address + Mode Byte (Mode 2 = 0x02)
+0x010    8 B   CD-XA Subheader (File, Channel, Submode, CodingInfo)
                  -> Submode bit 5 (0x20): Form 2 (True => 2.324 B user payload)
                  -> Submode bit 2 (0x04): AUDIO Real-Time Sector (ADPCM)
+0x018 2048 B   User Data Form 1 (arquivos binarios comuns, .NSF, .NSD, SCUS_942.44)
    ou 2324 B   User Data Form 2 (streams .STR como DRAGON/CDEMO.STR)
+...            EDC / ECC (Form 1) ou 4 B EDC (Form 2)
```

---

## 2. Setores de Sistema (`_system_sectors/`, LBA `0..22`)

Mesmo áreas fora dos arquivos nomeados na árvore ISO 9660 foram preservadas byte a byte em `01_disc_raw_iso/_system_sectors/`:

- `boot_license_lba0_15_raw2352.bin` (`37.632 B`) e `boot_license_lba0_15_user2048.bin` (`32.768 B`) — Área de licença Sony ("Licensed by Sony Computer Entertainment America") exigida no boot de console/emulador.
- `pvd_lba16.bin` (`2.048 B`) — Primary Volume Descriptor (`0x01 + "CD001"`), de onde `DiscReader.list_iso_files()` extrai `volume_id`, `volume_space_sectors`, `root_lba = 22` e `root_len = 2048`.
- `vdt_lba17.bin` (`2.048 B`) — Volume Descriptor Set Terminator.
- `path_tables_lba18_21.bin` (`8.192 B`) — Tabelas L/M de diretórios.
- `root_dir_lba22.bin` (`2.048 B`) — Directory Record raiz da árvore ISO.

---

## 3. Os 91 Arquivos ISO 9660 Extraídos

```mermaid
flowchart LR
    BIN["Imagem .bin 285.130.608 B"] -->|"LBA 0..22"| SYS["_system_sectors/ (Licenca + PVD)"]
    BIN -->|"Form 1 (2048 B/sec)"| F1["90 arquivos Form 1: SCUS_942.44, 42 NSD + 42 NSF, ZDUMMY.BIN, DRAGON/SPYRO.EXE, WAD.WAD"]
    BIN -->|"Form 2 (2324 B/sec + raw 2352)"| F2["DRAGON/CDEMO.STR -> CDEMO_raw2352.STR (51,3 MB) + CDEMO.STR (44,7 MB Form 2)"]
```

Destaques importantes encontrados na raiz e subpastas da ISO:

1. **`SCUS_942.44`** — Executável principal PS-X EXE do *Crash Bandicoot 3: Warped* (MIPS R3000A little-endian).
2. **`42` pares `.NSD` / `.NSF`** — Bancos compactados de níveis, menus, chefes, warp rooms e telas de título/créditos (`S0000002`..`S000003C`).
3. **`ZDUMMY.;1` (`ZDUMMY.BIN`, 40 MB)** — Arquivo de preenchimento em zeros usado pela Naughty Dog para empurrar os dados reais do jogo para a borda externa do CD-ROM (onde a leitura angular constante CAV/CLV entrega maior largura de banda de leitura no drive 2× do PlayStation 1).
4. **Pasta `DRAGON/`** — Demo oculta jogável de *Spyro the Dragon* embarcada no disco:
   - `DRAGON/SPYRO.EXE` (`393.216 B`, `192` setores LBA `96235`)
   - `DRAGON/WAD.WAD` (container WAD com 12 slots + sub-WADs recursivos)
   - `DRAGON/CDEMO.STR` (`46.874.624 B` ISO size / `22.888` setores XA com 3 canais de áudio estéreo `37.800 Hz`, extraído em duplicidade lossless: bruto `2352 B/setor` + user data Form 2 `2324 B/setor`)

---

## 4. Desmontagem e Constantes Extraídas Diretamente de `SCUS_942.44`

Ao inspecionar o binário MIPS R3000A de `SCUS_942.44`, as seguintes tabelas estáticas foram localizadas e portadas diretamente para [`Tools/common_crash3.py`](../Tools/common_crash3.py#L23-L61):

| Símbolo / Tabela | Offset em `SCUS_942.44` | Papel no Motor Naughty Dog |
| :--- | :---: | :--- |
| `EID_CHARSET` (`64` caracteres) | `0x4c458 .. 0x4c498` | `"0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_!"` — Tabela de 6 bits usada para decodificar cada palavra `uint32` em nomes de 5 caracteres (`decode_eid()`). |
| `ENTRY_TYPE_NAMES` (`22` tipos, stride `28 B`) | `0x4c498` | Dicionário de tipos de entry dentro dos chunks NSF (`0=NONE`, `1=SVTX`, `2=TGEO`, `3=WGEO`, `4=SLST`, `5=TPAG`, ..., `11=GOOL`, ..., `20=SDIO`, `21=VIDO`). |
| Bitstream & flags `TGEO`/`SVTX` | Código do renderer MIPS | Confirma que `TGEO` pode possuir 5 itens (sem compressão) ou 6 itens (com `item_05` tabela de predição delta de vértices), e que `SVTX+0x14` é contagem de hitboxes e `SVTX+0x18` é sempre o offset inicial dos vértices. |

---

## 5. Verificação de Integridade (`T03`)

O teste automático `T03_iso_and_nsf_raw` em [`Tools/verify_bundle_integrity.py`](../Tools/verify_bundle_integrity.py) valida o manifesto `disc_manifest.json` (`91/91` arquivos não nulos em disco + checksums SHA-256) e garante ausência de caminhos fixos do host.

---

⬅️ [Anterior: Índice de Documentos e Finalidade](00_INDICE_E_FINALIDADE_DOS_ARQUIVOS.md) • ➡️ [Próximo: Formato NSD, Chunks 64 KB NSF e EIDs](02_FORMATO_NSD_NSF_CHUNKS_E_EIDS.md)
