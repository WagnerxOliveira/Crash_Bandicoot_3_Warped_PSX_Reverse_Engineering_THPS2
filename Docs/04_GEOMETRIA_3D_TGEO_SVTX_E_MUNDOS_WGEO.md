# 🧊 Mapa 04 — Geometria 3D (`TGEO` + `SVTX`) e Mundos (`WGEO`)

> **🎯 Finalidade — Para Quais Fins Este Documento Foi Criado:**
> Detalhar o decodificador completo de modelos de objetos (`TGEO` + `SVTX`, **1.042 modelos únicos**) e de cenários inteiros (`WGEO`, **445 chunks** combinados em **34 fases**), documentando o bitstream delta de vértices de *Crash 3*, os comandos GPU `0x80000000`/`0x40000000`, o critério de winding verificado por volume assinado (`+12.066.928,95`) e os exportadores `.glb`/`.obj` sem dupla cor `COLOR_0`.  
> **Público-alvo:** Programadores gráficos 3D, importadores de fases/props para THPS2/Blender/Godot e engenheiros reversos de PS1.

---

![Variantes 3D Reais do Crash Extraídas](../web/assets/images/05_crash_variants_showcase.png)

![Objetos e Personagens Icônicos 3D](../web/assets/images/06_iconic_characters_and_objects.png)

---

## 1. Arquitetura `TGEO` + `SVTX` (Bitstreams e Buffer Circular de Vértices)

Em [`common_crash3.py`](../Tools/common_crash3.py#L403-L605), a função `decode_tgeo_svtx(tgeo_items, svtx_frame, tpags_map)` separa **topologia/textura (`TGEO`)** de **poses por frame (`SVTX`)**:

### Itens Internos de uma Entry `TGEO`
- **`item_00.bin` (Cabeçalho 20× `uint32`):**
  - `sx, sy, sz` (`hdr[0..2]`): Escala fixa `4096` (`x * (sx / 4096.0)`)
  - `tpag_eids` (`hdr[3..10]`): Até 8 páginas `TPAG`
  - Contagens (`hdr[11..19]`): `n_cmds, unk30, n_tex, n_verts_hdr, n_cols, n_tpages, n_tris_hdr, n_anim, flags`
- **`item_01.bin` (`cmd_bytes`):** Stream de comandos de construção de triângulos / strip:
  - `0xFFFFFFFF` → Fim do stream
  - Bit 31 (`0x80000000`) → Lê **3 palavras** formando um novo triângulo independente `(v0, v1, v2)`
  - `(t0 >> 16) == 0` → Atualiza registradores de cor Gouraud
  - Caso contrário → Strip contínuo; Bit 30 (`0x40000000`) alterna a substituição de vértice (`v1=v2, v2=nv` vs. `v0=v1, v1=v2, v2=nv`)
  - Bit 26 (`1 << 26`) → Reutiliza vértice já armazenado no *ring buffer* `slot_vidx[0..255]` sem emitir novo vértice!
  - Bit 29 (`1 << 29`) → Orienta o *winding* CCW externo: mantém `(v0, v1, v2)` se `bit29 == 1`, ou troca `(v1, v2)` se `bit29 == 0`. Testado em `Cr10G` com **volume assinado positivo `+12.066.928,95`** (normais 100% voltadas para fora!).
- **`item_02.bin` (`col_bytes`):** Cores `RGB` dos vértices (`4 bytes` por entrada).
- **`item_03.bin` (`tex_bytes`):** Array de `TexInfo` (`12 bytes` cada).
- **`item_04.bin` (`anim_bytes`):** Índices para texturas animadas (`tex_raw >= 256`).
- **`item_05.bin` (`vpred_bytes`, opcional):** Presente apenas em `TGEO` de **6 itens** (`use_comp = len(vpred_bytes) > 0`), contendo descritores de bits `(nbx, nby, nbz)` e preditores delta para o bitstream do `SVTX`.

### Descompressão de Frame `SVTX`
- **`+0x00`..`+0x07`:** Origem do bounding box `(ox, oy)` (`int16`) e `oz` (`int32`).
- **`+0x10`:** `sv_vcount` — Deve bater com `TGEO.item_00[14*4]`.
- **`+0x14`:** `sv_hitbox_count` — Quantidade de caixas de colisão do frame.
- **`+0x18`:** `s4` — **Sempre o offset inicial dos dados de vértice** dentro do `svtx_frame` (nunca calculado sobre `+0x14`, descoberta crítica confirmada em `SCUS_942.44`).
- Para cada vértice novo: lê bytes crus `(b0, b1, b2)` se `!use_comp`, ou extrai `(bx, by, bz)` com sinal via `read_signed_bits()` + soma do acumulador `prev` se `use_comp == True`. Posição final:
  `x = s16(ox + b0 * 32) * (sx / 4096.0)`, `y = s16(oy + b2 * 32) * (sy / 4096.0)`, `z = (oz + b1 * 32) * (sz / 4096.0)`.

---

## 2. Exportação Completa: `1.042` `TGEO` + `445` `WGEO` (`34` Fases)

Em [`Tools/extract_all_3d_models_and_worlds.py`](../Tools/extract_all_3d_models_and_worlds.py):

- **Todos os `1.042` modelos `TGEO` únicos** foram pareados (`1.042 / 1.042`) com suas animações `SVTX` via `GOOL item[5]`, exportados em `.glb` (`extract.../04_models_3d_objects/glb/`) e `.obj` + `.mtl` + `.png` soldados (`weld_positions=True`, sem RGB extra nem `COLOR_0` duplicado!).
- **Todos os `445` chunks `WGEO`** divididos entre `34` arquivos `.NSF` de nível foram decodificados por `decode_wgeo()` ([`common_crash3.py`](../Tools/common_crash3.py#L607-L715)):
  - Suporta desempacotamento em duas extremidades (padrão Naughty Dog: parte do buffer de vértices `vdata` e triângulos `tdata` cresce de trás para frente até `split_v`/`split_t`, enquanto os 16 bits baixos crescem para frente!).
  - Suporta tanto triângulos (`item_02`) quanto quads (`item_03`, triangulados em `(0,2,1)` + `(1,2,3)` conforme ordem `POLY_FT4`/`POLY_GT4` do PS1) com cores por vértice `POLY_G3`/`POLY_GT4` assadas no atlas (`1024×1024` se `> 1.200` tris, caso contrário `512×512`).
  - Exportado chunk a chunk (`by_level/<NSF>/`) **E** montado como cena completa por nível (`combined_levels_glb/<NSF>_world_combined.glb`).

---

## 3. Cenarios Reais Extraídos (`WGEO`)

![Cenários Reais WGEO Parte 1 — Warp Room, Vila Oriental, Medieval e Pré-História](../web/assets/images/07_worlds_wgeo_gallery_a.png)

![Cenários Reais WGEO Parte 2 — Atlântida, Egito, Arábia e Cidade Futura](../web/assets/images/08_worlds_wgeo_gallery_b.png)

Todos os `1.042` `.glb` de `TGEO`, `445` `.glb` de `WGEO` e `34` `.glb` combinados passaram integralmente no teste `T05_stage3_all_1521_glbs_and_objs` em [`verify_bundle_integrity.py`](../Tools/verify_bundle_integrity.py).

---

⬅️ [Anterior: Texturas `TPAG`, VRAM e `.TIM`](03_TEXTURAS_TPAG_VRAM_CLUT_E_TIM_PSX.md) • ➡️ [Próximo: Áudio SPU ADPCM, CD-XA, MIDI e Demo Spyro](05_AUDIO_SPU_ADPCM_XA_MIDI_E_DEMO_SPYRO.md)
