# 🎨 Mapa 03 — Texturas `TPAG`, Arquitetura de VRAM PS1, Paletas `CLUT` e `.TIM`

> **🎯 Finalidade — Para Quais Fins Este Documento Foi Criado:**
> Detalhar como os `64 KB` de cada página `TPAG` mapeiam dentro da VRAM física de `1 MB` do PlayStation 1, explicar o empacotamento de `TexInfo` (12 bytes), decodificação de cores `ABGR1555`, modulação de sombreamento PS1 `C × T / 128`, geração do atlas `512×512` sem artefatos e criação dos arquivos nativos PlayStation `.TIM` (`4bpp` e `8bpp`) para compilação no THPS2.  
> **Público-alvo:** Artistas técnicos 3D, programadores de shader/GPU PS1 e usuários de ferramentas THPS2 clássicas (`.PSX`/`.DDM`).

---

![Anatomia Real de VRAM PS1 — Cr10T 64 KB TPAG, CLUTs ABGR1555 e Atlas THPS2](../web/assets/images/09_vram_tpag_and_clut_anatomy.png)

---

## 1. Anatomia Física de uma Página `TPAG` (`65.536 B`)

No PS1, toda a VRAM tem **`1024 × 512` halfwords de 16 bits (`1.048.576 bytes` = `1 MB`)**. Cada página `TPAG` extraída do Crash 3 (total: **`122` páginas únicas** / `334` ocorrências) ocupa exatamente uma faixa de **`128` linhas por `512` bytes (`256` halfwords de largura = `65.536 bytes`)**.

Uma mesma região de `64 KB` pode conter simultaneamente:
- **Subpáginas de texels em `4bpp`** (cada subpágina tem `128 bytes` × `128 linhas` = `256 × 128` pixels 4-bit; nibble baixo no pixel par, nibble alto no ímpar).
- **Subpáginas em `8bpp`** (`256 bytes` × `128 linhas` = `256 × 128` pixels 8-bit).
- **Texels diretos em `15bpp` (`ABGR1555`)** (`128 × 128` pixels RGB).
- **Paletas `CLUT` (`16` ou `256` cores `ABGR1555`)** normalmente gravadas nas primeiras linhas (`clut_y` / `clut_x_bytes`) dentro do próprio bloco `TPAG`!

No estágio 2 ([`Tools/extract_textures_audio_misc.py`](../Tools/extract_textures_audio_misc.py#L40-L97)), foram decodificadas:
- **`122` páginas brutas `.tpag`** (`64 KB` cada)
- **`4` visualizações por página** (`4bpp_gray`, `8bpp_gray`, `15bpp_rgba`, `cluts`)
- **`5.927` folhas paletizadas exatas (`used_palettized_sheets`)** combinando cada `(tpag_eid, bpp_mode, subpage_x, clut_x_bytes, clut_y)` efetivamente referenciado por qualquer `TGEO` ou `WGEO` do jogo!

---

## 2. Estrutura Binária `TexInfo` (`12 bytes` — [`parse_texinfo`](../Tools/common_crash3.py#L306-L337))

Cada entrada de textura em `TGEO.item_03` ou `WGEO.item_04` possui `12` bytes:

```text
Offset  Tipo    Campo   Campos Empacotados / Decodificacao Hardware PSX
+0x00   uint8   u0, v0  UV do vertice 0 em texels [0..255]
+0x02   uint16  clut    clut_x_bytes = (clut & 0x0F) * 32;  clut_y = (clut >> 6) & 0x7F
+0x04   uint8   u1, v1  UV do vertice 1
+0x06   uint16  tpage   tpag_slot = (tpage >> 10) & 7
                        bpp_mode  = (tpage >> 7)  & 3  (0=4bpp, 1=8bpp, 2=15bpp)
                        semi_tr   = (tpage >> 5)  & 3
                        subpage_x = tpage & 3          (deslocamento * 128 bytes)
+0x08   uint8   u2, v2  UV do vertice 2
+0x0A   uint8   u3, v3  UV do vertice 3 (usado em quads WGEO POLY_FT4/GT4)
```

### Conversão `ABGR1555` → `RGBA8888` ([`abgr1555_to_rgba`](../Tools/common_crash3.py#L266-L273))

```python
r = ((c16 & 0x1F) * 255) // 31
g = (((c16 >> 5) & 0x1F) * 255) // 31
b = (((c16 >> 10) & 0x1F) * 255) // 31
# c16 == 0 representa transparencia hardware no PlayStation 1 (alpha = 0)
```

---

## 3. Baking do Atlas PBR (`512×512`) vs. Sombreamento `POLY_GT3` do PS1

Na GPU do PS1 (`GP0`), a modulação de textura com vértices Gouraud (`POLY_GT3`) usa **`0x80` (`128`) como neutro `1,0×`**:

$$\text{Cor Final Pixel} = \mathrm{clamp}\!\left(\text{Texel}_{\mathrm{RGB}} \times \frac{\text{CorVértice}_{\mathrm{RGB}}}{128}, \; 0, \; 255\right)$$

Enquanto triângulos sem textura (`POLY_G3`) interpolam diretamente as cores `c0, c1, c2` dos vértices. A função `_pack_triangle_atlas()` ([`common_crash3.py`](../Tools/common_crash3.py#L718-L828)):

1. Empacota cada triângulo em uma célula quadrada com *padding* de `1 px` para evitar sangramento (*bleeding*) em filtragem bilinear.
2. Pré-computa a grade baricêntrica vetorial `(w0c, w1c, w2c)` **uma única vez** em NumPy para todos os triângulos.
3. Gera dois tipos de mapa para o Crash skatista (`03_textures_psx_and_modern/`):
   - **`crash_albedo_baked_512.png` / `256.png` / `128.png`:** UVs e sombreamento `POLY_G3` + `POLY_GT3` assados diretamente no atlas.
   - **`crash_psx_pure_texture_256.png`:** `bake_vertex_color=False` — apenas texels originais puros da VRAM (`108` folhas únicas de `Cr10T`).

> **Regra Crítica glTF / OBJ (Bug Corrigido):** Como o sombreamento PS1 já está assado no atlas `crash_albedo_baked_*.png`, **nenhum `.glb`, `.gltf` ou `.obj` texturizado inclui `COLOR_0` nem RGB nos vértices** — evitando a dupla multiplicação escura da especificação glTF 2.0 (`baseColorTexture * COLOR_0`).

---

## 4. Saídas Quantizadas e Binários `.TIM` para THPS2 Clássico

Todos os formatos clássicos e modernos encontram-se em `01_crash_thps2_skater_ready/03_textures_psx_and_modern/`, criados em [`build_crash_thps2_skater.py`](../Tools/build_crash_thps2_skater.py) e `write_psx_tim_from_indexed()` ([`common_crash3.py`](../Tools/common_crash3.py#L1262-L1297)):

| Arquivo | Tamanho | Formato / Modo | Dados Internos Verificados (`T10`) |
| :--- | ---: | :--- | :--- |
| `crash_albedo_baked_512.png` | `88.784 B` | PNG RGBA `512×512` | Uso padrão glTF / DAE / OBJ / Blender / Godot / Unity / Unreal |
| `crash_256color_indexed.bmp` | `66.614 B` | BMP Paletizado `P` `256×256` | Conversores THPS2 PC / PSX Mod Tools |
| `crash_256color_indexed.tga` | `66.322 B` | TGA Colormapped `8-bit` `256×256` | Ferramentas legadas Max / Neversoft `.PSH`/`.DDM` |
| `crash_256color_8bpp.tim` | `66.080 B` | PSX `.TIM` `8bpp` | `magic=0x10`, `flags=0x09`, CLUT `x=0,y=480` (`256` cores, `524 B`), Pixels `x=320,y=0` (`128×256` u16, `65.548 B`) |
| `crash_16color_4bpp.tim` | `32.832 B` | PSX `.TIM` `4bpp` | `magic=0x10`, `flags=0x08`, CLUT `x=0,y=480` (`16` cores, `44 B`), Pixels `x=320,y=0` (`64×256` u16, `32.780 B`) |
| `Cr10T_raw_64kb.tpag` | `65.536 B` | `TPAG` Bruto PS1 | Página original completa da VRAM de *Crash 3* |

---

⬅️ [Anterior: Formato NSD, Chunks NSF e EIDs](02_FORMATO_NSD_NSF_CHUNKS_E_EIDS.md) • ➡️ [Próximo: Geometria 3D `TGEO`/`SVTX` e Mundos `WGEO`](04_GEOMETRIA_3D_TGEO_SVTX_E_MUNDOS_WGEO.md)
