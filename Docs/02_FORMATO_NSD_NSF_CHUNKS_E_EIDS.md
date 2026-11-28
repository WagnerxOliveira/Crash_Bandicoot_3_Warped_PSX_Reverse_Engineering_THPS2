# 📗 Mapa 02 — Formato `.NSD`, Chunks `.NSF` de `64 KB` e Codificação `EID`

> **🎯 Finalidade — Para Quais Fins Este Documento Foi Criado:**
> Explicar a arquitetura de empacotamento virtual da Naughty Dog (*Naughty Dog Paging System*) usada em todos os **42 pares `.NSD`/`.NSF`** do disco (`2.282` chunks, `14.778` entries), detalhar o algoritmo exato de desempacotamento e mostrar como o pareamento `GOOL item[5]` + paridade de vértices garantiu `1.042/1.042` modelos 3D sem nenhum órfão.  
> **Público-alvo:** Engenheiros de ferramentas de extração, modding de fases e análise de scripts `GOOL`.

---

## 1. Filosofia de Paging em `64 KB`

No PlayStation 1, a leitura contínua de CD-ROM precisa alimentar os `2 MB` de RAM principal sem fragmentação de heap nem múltiplos seeks lentos. A Naughty Dog resolveu isso empacotando todas as entidades de uma fase em blocos exatamente alinhados a **`65.536 bytes` (`64 KB`, `CHUNK_SIZE = 65536`)** dentro dos arquivos `.NSF`, enquanto o arquivo irmão `.NSD` atua como índice mestre de carregamento e alocação inicial.

### Totais Globais Extraídos ([`all_entries_index.json` via `extract_all_disc_and_nsf.py`](../Tools/extract_all_disc_and_nsf.py))

- **Arquivos `.NSF` / `.NSD`:** `42` pares completos (`assert len(nsf_bytes) % 65536 == 0`)
- **Total de Chunks `64 KB`:** `2.282` chunks (`~149,5 MB` de dados desempacotados em **201.323 arquivos** individuais na extração bruta)
- **Total de Entries:** `14.778` registros

---

## 2. Anatomia Binária dos Chunks (`ctype == 0` vs. `ctype == 1`)

Cada bloco de `64 KB` inicia com cabeçalho `struct.unpack_from("<HHIII", ch, 0)` em `parse_nsf_bytes()` ([`common_crash3.py`](../Tools/common_crash3.py#L203-L263)):

| Offset | Tipo | Campo | Significado |
| :---: | :---: | :--- | :--- |
| `+0x00` | `uint16` | `magic` | Sempre `0x1234` |
| `+0x02` | `uint16` | `ctype` | `1` = Chunk inteiro é uma **Página de Textura `TPAG`** de `64 KB`; `0` (ou `!=1`) = Chunk multi-entry |
| `+0x04` | `uint32` | `cid` | Se `ctype == 1`: é o **`EID` da `TPAG`**; caso contrário, é o Chunk ID |
| `+0x08` | `uint32` | `ecount` | Se `ctype == 1`: é o tipo (`etype = 5 = TPAG`); caso contrário, número de entries no chunk |
| `+0x0C` | `uint32` | `checksum` | Checksum de integridade do bloco |
| `+0x10` | `uint32[]` | `offs[ecount+1]` | *(Quando `ctype != 1`)* Tabela de offsets locais de cada entry + offset final |

### Anatomia de uma Entry (`eo = offs[ei]`)

```text
+0x00  uint32   emagic  == 0x0100FFFF
+0x04  uint32   eid     -> 5 caracteres compactados de 6 bits
+0x08  uint32   etype   -> 0..21 (ENTRY_TYPE_NAMES)
+0x0C  uint32   icount  -> Quantidade de sub-itens binarios (item_00 .. item_N)
+0x10  uint32[] ioffs   -> (icount + 1) offsets relativos ao inicio da entry (eo)
```

---

## 3. Codificação de Identificadores `EID` (5 Caracteres em `32 bits`)

Extraída diretamente de `SCUS_942.44` (`0x4c458..0x4c498`), a função [`decode_eid()`](../Tools/common_crash3.py#L59-L60) extrai 5 índices de 6 bits pelos shifts `(25, 19, 13, 7, 1)`:

```python
EID_CHARSET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_!"
EID_NONE = 0x6396347F  # Decodifica como "NONE!"

def decode_eid(eid: int) -> str:
    return "".join(EID_CHARSET[(eid >> s) & 0x3F] for s in (25, 19, 13, 7, 1))
```

> **Cuidado Crítico no Windows NTFS:**  
> Como `EID_CHARSET` diferencia minúsculas e maiúsculas (`a-z` vs `A-Z`), duas entries válidas podem diferir apenas pelo *case* — por exemplo **`CdFmV` (`0x4c6d2b73`)** vs **`CdfmV` (`0x4c69eb73`)**. Sistemas de arquivos Windows NTFS preservam *case*, mas colidem em nomes idênticos se ignorarem maiúsculas/minúsculas. Por isso todas as exportações usam sufixo hexadecimal único (`{ename}_{eid_hex}`, ex.: `CdFmV_4c6d2b73.glb` e `CdfmV_4c69eb73.glb`).

---

## 4. Censo Completo dos 14.778 Entries pelos Tipos de `SCUS_942.44`

Distribuição exata medida em `all_entries_index.json`:

| `etype` | Nome | Ocorrências Totais | Unicos / Destino | Descrição Técnica |
| :---: | :--- | ---: | :--- | :--- |
| `1` | **`SVTX`** | `4.366` | Keyframes de vértices | Geometria por frame (delta comprimida ou crua) ligada a um `TGEO` |
| `2` | **`TGEO`** | `2.922` | `1.042` modelos únicos | Topologia, stream de comandos GPU, cores, UV `TexInfo`, predição `vpred` |
| `4` | **`SLST`** | `2.006` | Lista de oclusão/Pvs | Listas de visibilidade usadas em zonas de câmera `ZDAT` |
| `12` | **`ADIO`** | `1.977` | `394` SFX únicos | Blocos SPU ADPCM de efeitos sonoros (`22.050 Hz`) |
| `7` | **`ZDAT`** | `1.717` | Dados de zona / câmera | Limites 3D (`6x int32`), referências a `WGEO` e entidades da zona |
| `11` | **`GOOL`** | `557` | `113` scripts únicos | Naughty Dog bytecode (máquinas de estado, colisões, áudio e vínculo `TGEO↔SVTX`) |
| `3` | **`WGEO`** | `445` | `34` níveis combinados | Chunks de geometria estática de cenários e skyboxes |
| `5` | **`TPAG`** | `334` | `122` páginas únicas | Páginas VRAM de `64 KB` com texels 4bpp/8bpp/15bpp e CLUTs ABGR1555 |
| `20` | **`SDIO`** | `166` | `166` falas únicas | Diálogos/vozes comprimidas em SPU ADPCM |
| `14` | **`INST`** | `156` | `76` bancos únicos | Bancos de instrumentos (amostras `.vb` associadas aos `.vh`/`.seq`) |
| `13` | **`MIDI`** | `64` | `28` músicas únicas | Cabeçalho `.vh` (`VAB`) + sequência `.seq` (`pQES`) convertida para SMF `.mid` |
| `17` | **`RAWD`** | `28` | `18` únicos | Texturas/heightmaps crus `64×64 RGBA` (`16.384 B`) |
| `21` | **`VIDO`** | `27` | `27` sequências | Frames/paletas de animação `520 B` para telas/portais do Warp Room |
| `19` | **`PBAK`** | `7` | `7` gravações | Playbacks de demonstração pré-gravados (inputs de demo) |
| `15` | **`VCOL`** | `6` | `6` tabelas | Tabelas de paletas/cores de vértice de ambiente |

*(Os tipos `0 NONE`, `6 LDAT`, `8 CPAT`, `9 BINF`, `10 OPAT`, `16 LINK`, `18 IPAL` existem na tabela de `SCUS_942.44`, com `0` ocorrências nos `.NSF` de nível.)*

---

## 5. Vínculo Exato `GOOL item[5]` (`TGEO ↔ SVTX`)

Modelos `TGEO` **não carregam vértices**: eles definem o grafo de primitivas, slots de vértice e texturas, enquanto os arquivos `SVTX` guardam as posições comprimidas de cada frame. Em [`extract_all_3d_models_and_worlds.py`](../Tools/extract_all_3d_models_and_worlds.py#L106-L125):

1. Varre-se `item_05.bin` de cada `GOOL` em palavras de `32 bits` buscando pares consecutivos `(eid_tgeo, eid_svtx)` presentes no mesmo nível.
2. Verifica-se a **paridade exata de vértices**: `uint32(TGEO.item_00[14*4]) == uint32(SVTX.item_00[0x10])`.
3. Resultado observado: **`1.042 / 1.042` (`100%`) dos `TGEO`s únicos mapeados** sem nenhum modelo perdido.

---

⬅️ [Anterior: Disco ISO 9660 e `SCUS_942.44`](01_DISCO_ISO9660_SETORES_E_EXECUTAVEL_SCUS94244.md) • ➡️ [Próximo: Texturas `TPAG`, VRAM, CLUT e `.TIM`](03_TEXTURAS_TPAG_VRAM_CLUT_E_TIM_PSX.md)
