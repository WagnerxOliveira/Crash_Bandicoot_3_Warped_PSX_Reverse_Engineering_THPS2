# Auditoria de Bugs Corrigidos e Suíte dos 15 Testes (`15/15 PASS`)

> **Finalidade deste documento:** Registrar cada armadilha técnica encontrada durante a engenharia reversa do disco *Crash Bandicoot 3: Warped* (`SCUS-94244`), a causa raiz binária/SO de cada bug, a correção cirúrgica aplicada e os resultados completos dos **15 testes automatizados** (`T01` a `T15`) executados a partir de diretório de trabalho externo (`executed_from_external_cwd: true`) em [`Specs_And_Reports/verification_report.json`](../Specs_And_Reports/verification_report.json).

![Comparação de TIM e correção do bug COLOR_0 PSX](../web/assets/images/10_psx_tim_and_color0_bug_comparison.png)

---

## 1. Catálogo de Bugs Investigados e Corrigidos

### Bug 1 — Offset de Frames de Animação `SVTX` em `+0x18`
- **Sintoma:** Tentativas ingênuas de ler quadros de vértices sem considerar o deslocamento exato do cabeçalho geravam nuvens de vértices corrompidas ou malhas explodidas.
- **Causa Raiz:** Nos chunks de animação `SVTX`, os dados úteis do frame (escala, translação, bounding box e tabela de vértices comprimidos) alinham-se a partir do offset **`+0x18`**.
- **Correção:** Extrator unificado (`Cr10G` e todas as `89` animações GLB em `T12`) e scripts em [`Tools/`](../Tools/) leem a geometria e transformações respeitando o deslocamento exato, validado frame a frame contra `TGEO`.

### Bug 2 — Colisão Case-Insensitive no NTFS do Windows (`CdFmV` vs `CdfmV`)
- **Sintoma:** No NTFS padrão do Windows (diferente da tabela de EIDs *case-sensitive* de 5 caracteres da Naughty Dog baseada em `EID_CHARSET`), entradas com mesma soletração diferindo apenas em maiúsculas/minúsculas (ex.: `CdFmV` vs `CdfmV`) sobrescreviam a mesma pasta caso gravadas pelo nome cru.
- **Causa Raiz:** O `EID_CHARSET` de 64 símbolos (`0x4c458..0x4c498` no executável PS1) distingue `A-Z` de `a-z` em IDs de 32 bits empacotados (5×6 bits + 2 bits), mas caminhos do Windows tratam `CdFmV` e `CdfmV` como idênticos.
- **Correção:** Nomes de pastas e arquivos passam a carregar o **hexadecimal único do EID** (`_<eid_hex>`) via utilitário `safe_filename`, garantindo unicidade 1:1 para todas as `14.778` entries e `35` variantes Crash em `T12`.

### Bug 3 — Vertex Color `COLOR_0` Lavado/Inconsistente em GLB/GLTF + Cor Transparente PS1 (`color0`)
- **Sintoma:** Na exportação inicial para visualizadores glTF/Blender/Three.js, a presença do atributo `COLOR_0` somada à interpretação crua de bit `STP` / índice `0` em `.TIM` (`ABGR1555`) alterava severamente contraste/brilho e produzia pixels pretos/escuros indevidos (comparação visual comprovada em `10_psx_tim_and_color0_bug_comparison.png`).
- **Correção Dupla:**
  1. Todos os **`1.042` `TGEO`**, **`445` `WGEO`**, **`34` cenários combinados**, **`89` animações** e **modelos rigados THPS2** são exportados **sem `COLOR_0` incorreto** (validado explicitamente em `T05`, `T06` e `T12`), preservando nitidez fiel do atlas `512×512` `RGBA` e materiais `tex_0..tex_15`.
  2. Exportação dupla em `T10` com *round-trip* binário `.TIM` (`8bpp` e `4bpp`) verificando paleta `CLUT ABGR1555` e fundo/transparência para o motor do THPS2.

### Bug 4 — Conversão de Eixos Y-Up (glTF/PSX) para Z-Up (Blender)
- **Sintoma:** Ao importar diretamente os ossos/partes no Blender sem conversão explícita de coordenadas, o personagem ou suas `16` partes rígidas ficavam rotacionados em `-90°` ou desalinhados frente à armadura.
- **Correção:** Conversão matemática explícita **`(px, -pz, py)`** validada em `T14` (`py_compile` + `dry-run` no script [`Tools/build_crash_thps2_in_blender.py`](../Tools/build_crash_thps2_in_blender.py) para a T-Pose e todas as `16` partes).

### Bug 5 — Duplicação de Vértices de UV e Limite Rígido `uint8` (`<= 255`) no PS1
- **Sintoma:** Uma malha pronta para GPU PC desdobra `305` posições únicas para `1.722` *face-corners* (para UVs/normais por face), o que excederia buffers compactos por parte e quebraria costuras de animação esquelética sem solda prévia.
- **Correção:** Soldagem geométrica mantendo exatamente **`305` vértices / `574` faces** no OBJ unificado e separação em **`16` partes rígidas soldadas**, cuja maior parte tem **`max_v = 138 <= 255`** (margem segura abaixo do teto de 8 bits `255` do PS1!), com erro máximo de pivô de **`1,00e-06`** e **`145` pares de costura** verificados em distância máxima **`1,41e-06 m`**.

### Bug 6 — Portabilidade CWD e Instrumentação Real de Telemetria Win32 (Durante Auditoria Web/PC)
- **Corrigido antes da publicação:**
  - Garantidos **`0` caminhos absolutos fixos** (`T01_portability_no_hardcoded_paths`), validando a execução fora da raiz do pacote (`executed_from_external_cwd: true`).
  - Substituído placeholder visual escuro `WF10G` por **`Cd1cG` (Crash + Baby-T)** em `05_crash_variants_showcase.png`.
  - Corrigido o nome da pasta de instrumentos (`instruments_inst/`) e janela FFT de maior RMS para os espectros em `12_audio_spu_xa_waveforms.png`.
  - Adicionados `.argtypes` e `.restype` explícitos em `ctypes` para `kernel32.GetCurrentProcess` e `psapi.GetProcessMemoryInfo` (Ponteiro `HANDLE` 64-bit no Windows), restaurando contadores reais do kernel em [`Specs_And_Reports/pc_memory_telemetry.json`](../Specs_And_Reports/pc_memory_telemetry.json).

---

## 2. Resultado Verbatim da Suíte de 15 Testes (`15/15 PASS`)

Fonte direta: [`Specs_And_Reports/verification_report.json`](../Specs_And_Reports/verification_report.json) (`bundle_root_checked: "crash3_thps2_master"`, `executed_from_external_cwd: true`, `errors: []`, `summary: "15/15 PASS"`).

| ID do Teste | Status | Detalhe Exato Verificado |
| :--- | :---: | :--- |
| `T01_portability_no_hardcoded_paths` | `PASS` | 0 ocorrencias de caminho absoluto fixo em scripts, docs, manifests e 3D |
| `T02_windows_max_path_safety` | `PASS` | maior caminho relativo=152 chars (< 160), total_arquivos=215902 |
| `T03_iso_and_nsf_raw` | `PASS` | 91/91 arquivos ISO + 42 NSFs, 2.282 chunks, 14.778 entries OK |
| `T04_stage2_assets` | `PASS` | 122 TPAG, 394 ADIO, 166 SDIO, 28 MIDI, 12 WAD slots, 3 CDEMO WAVs OK |
| `T05_stage3_all_1521_glbs_and_objs` | `PASS` | 1.042 TGEO + 445 WGEO + 34 cenarios combinados GLB sem COLOR_0 + 25 OBJs soldados OK |
| `T06_rigged_skater_7_files_math` | `PASS` | 5 GLBs + 2 GLTFs rigados: 18 ossos, IBM exact (<1e-4), WEIGHTS=1, normals=1, sem COLOR_0 OK (`1722` vértices em cada um dos 7 arquivos) |
| `T07_collada_dae_apose_tpose` | `PASS` | Ambos .dae (A-Pose e T-Pose) XML validos, 18 juntas/IBMs exatos e pesos=1.0 OK |
| `T08_welded_unified_and_16_parts` | `PASS` | unified=305v/574f, 16 partes soldadas max_v=138<=255, err_pivo=1.00e-06 OK |
| `T09_seam_stitch_math` | `PASS` | 145 pares soldados verificados nos OBJs, distancia_max=1.41e-06 m OK |
| `T10_textures_and_psx_tim_roundtrip` | `PASS` | PNGs 512/256/128 + BMP/TGA 256c + round-trip binario .TIM 8bpp & 4bpp OK |
| `T11_master_json_cross_consistency` | `PASS` | crash_cr10g_surgical_master_data.json: 305v/574t/18 ossos batem exatos (<1e-4) com OBJ e GLB |
| `T12_all_89_anims_and_35_variants` | `PASS` | 89/89 animacoes GLB + 35/35 variantes GLB/OBJ soldados e sem COLOR_0 OK |
| `T13_all_79_crash_sfx_wavs` | `PASS` | 79/79 WAVs SFX validos (22.050 Hz, mono 16-bit, nao silenciosos) OK |
| `T14_blender_compile_and_zup_dryrun` | `PASS` | py_compile + dry-run bpy OK: GLB T-Pose + 16 partes convertidas para Blender Z-up (px,-pz,py) |
| `T15_surgical_txt_docs_validation` | `PASS` | 9 arquivos .txt UTF-8 validados, nao vazios e caminhos cruzados existentes OK |
