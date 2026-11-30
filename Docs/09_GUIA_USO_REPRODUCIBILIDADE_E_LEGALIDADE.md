# Guia de Uso, Reprodutibilidade e Escopo Legal

> **Finalidade deste documento:** Explicar passo a passo como reproduzir localmente toda a extração a partir de um disco legítimo *Crash Bandicoot: Warped (USA)* (`SCUS-94244`), como integrar os arquivos extraídos no projeto *Tony Hawk's Pro Skater 2* (inclusive no repositório irmão [`Tony_Hawk-s_Pro_Skater_2_Mod_PSX`](https://github.com/WagnerxOliveira/Tony_Hawk-s_Pro_Skater_2_Mod_PSX)), como executar o visualizador Web localmente e quais são os limites legais deste repositório.

---

## 1. Requisitos de Ambiente (Reprodução Local)

- **Sistema Operacional:** Windows 10/11 (testado em Python `3.14`), Linux ou macOS (a telemetria Win32 `psapi!GetProcessMemoryInfo` é específica do Windows; o restante dos scripts é multiplataforma).
- **Dependências Python:** `numpy`, `pillow` (`PIL`), biblioteca padrão (`json`, `struct`, `wave`, `zlib`, `xml.etree.ElementTree`, `ctypes`).
- **Mídia de Entrada (não incluída neste repositório):** Imagem pessoal legítima em formato `MODE2/2352` (`Crash Bandicoot - Warped (USA).bin` + `.cue`).

---

## 2. Pipeline Completo de Reexecução (`Tools/`)

Assumindo uma pasta de trabalho contendo o `.bin`/`.cue` e os scripts de [`Tools/`](../Tools/):

```powershell
# 1. Estágio 1: Extração do ISO-9660, executável SCUS_942.44, demo Spyro e todos os 42 NSFs / 14.778 entries
python Tools/extract_all_disc_and_nsf.py

# 2. Estágio 2: Decodificação de TPAGs, CLUTs, SPU ADPCM (ADIO/SDIO/INST), MIDI (pQES), GOOL, ZDAT, SLST, VCOL, RAWD, PBAK e VIDO
python Tools/extract_textures_audio_misc.py

# 3. Estágio 3: Exportação de todos os 1.042 TGEO, 445 WGEO e 34 cenários combinados em GLB/OBJ
python Tools/extract_all_3d_models_and_worlds.py

# 4. Estágio 4: Construção do skatista Crash para THPS2 (18 ossos, 16 partes soldadas, DAE/GLB/GLTF/OBJ, TIM 4bpp/8bpp, 89 anims, 35 variantes, 79 SFX)
python Tools/build_crash_thps2_skater.py

# 5. Estágio 5: Geração da documentação cirúrgica .txt e relatórios JSON
python Tools/generate_surgical_docs_and_data.py

# 6. Auditoria independente (deve retornar 15/15 PASS de qualquer CWD)
python Tools/verify_bundle_integrity.py

# 7. Geração das pranchas visuais reais, telemetria Win32 PC e payload web/js/data.js
python Tools/generate_web_gallery_and_telemetry.py

# 8. Geração dos bancos web de áudio (974 faixas), VIDO (27) e vídeos WebM (3) + web/js/media_data.js
python Tools/build_web_audio_video_banks.py

# 9. (Opcional recomendado) Converter seu .bin/.cue local (271,9 MiB) para .chd lossless (~99,2 MiB)
python Tools/prepare_crash3_disc.py --download-chdman

# 10. Baixar runtime PlayStation 1 WASM local (~3,1 MiB) para rodar 100% offline
python Tools/setup_local_psx_runtime.py
```

### 2.1 Importação Automática no Blender (3.x / 4.x)

Dentro da pasta do pacote do skatista (`01_crash_thps2_skater_ready/04_thps2_trick_pose_tests_and_blender/`), execute em modo headless ou GUI:

```powershell
blender --background --python Tools/build_crash_thps2_in_blender.py
```

O script converte explicitamente as coordenadas `Y-up` (`glTF`/`PS1`) para **`Z-up` do Blender** usando `(px, -pz, py)`, organiza as **`16` partes rígidas** na coleção `THPS2_16_Rigid_Parts` no pivô exato de cada junta e exporta `crash_thps2_skater_tpose_blender.fbx`.

---

## 3. Como Integrar no Projeto *Tony Hawk's Pro Skater 2*

1. Copie a pasta completa `crash3_thps2_master/` para a raiz de desenvolvimento do seu projeto THPS2 (veja instruções completas em [`Specs_And_Reports/LEIA_PRIMEIRO_GUIA_COPIA_THPS2.txt`](../Specs_And_Reports/LEIA_PRIMEIRO_GUIA_COPIA_THPS2.txt) e [`Specs_And_Reports/README_INTEGRACAO_THPS2.md`](../Specs_And_Reports/README_INTEGRACAO_THPS2.md)).
2. Aplique [`Specs_And_Reports/.gitignore_recomendado_thps2.txt`](../Specs_And_Reports/.gitignore_recomendado_thps2.txt) no projeto destino caso não queira versionar os `215.902` arquivos binários crus dentro do Git do mod.
3. Escolha a rota conforme seu alvo no THPS2:
   - **PS1 Clássico / `.PSX` / `.DDM` / `.SKN`:** Utilize os `16` OBJs soldados em `02_thps2_rigid_16_body_parts/local_pivot_parts/`, pareados com [`Specs_And_Reports/thps2_hierarchy.json`](../Specs_And_Reports/thps2_hierarchy.json), [`Specs_And_Reports/seam_stitch_table.json`](../Specs_And_Reports/seam_stitch_table.json) (`145` pares soldados) e texturas `crash_256color_8bpp.tim` / `crash_16color_4bpp.tim`.
   - **PC / THUG / Engines Modernas / Blender:** Utilize `crash_thps2_skater_tpose_170cm.glb`, `.gltf` ou `crash_thps2_skater_rigged_tpose.dae` com [`Specs_And_Reports/bone_retargeting_map.json`](../Specs_And_Reports/bone_retargeting_map.json) e `crash_albedo_baked_512.png`.
   - **Áudio:** Utilize os `79` arquivos `.wav` (`22.050 Hz`, `mono 16-bit`) selecionados especificamente do Crash.

---

## 4. Jogando o Verdadeiro *Crash Bandicoot 3: Warped* (PS1) no Navegador

O console integrado em `#jogar-crash3` executa o **jogo original de PlayStation 1 de 1998 (`SCUS-94244`)** via **Nostalgist.js + Libretro `pcsx_rearmed` WebAssembly**, com **OpenBIOS (PCSX-Redux · Licença MIT Clean-Room)** embarcada em `web/assets/bios/openbios.bin`, **Memory Card `128 KiB` (`.mcr`) persistente** e **4 Save States**.

### 4.1 Modo A — Turnkey 1-Clique no PC & Rede Wi-Fi LAN (100% Offline)

Basta dar duplo clique em [`JOGAR_CRASH_3.bat`](../JOGAR_CRASH_3.bat) ou executar:

```powershell
python Tools/start_play_server.py --port 8765 --open
# Para jogar também no celular/tablet na mesma rede Wi-Fi:
python Tools/start_play_server.py --port 8765 --lan --open
```

O servidor detecta automaticamente o disco do usuário na pasta pai (priorizando `.chd` > par `.cue+.bin` > `.pbp` > `.bin` > `.iso` > `.zip`), serve com suporte completo a **`GET/HEAD HTTP 206 Partial Content` (`Range`)** e utiliza o runtime WASM em cache local (`web/assets/psx_runtime/`) sem precisar de internet.

### 4.2 Modo B — GitHub Pages / Celular / Tablet (BYOR 100% Client-Side + Cofre OPFS)

Ao abrir a página diretamente no **GitHub Pages**, arraste ou selecione sua própria imagem `.chd` (`~99 MiB`, recomendado) ou `.cue` + `.bin` (se enviar apenas `.bin`, o inspetor `web/js/psx_disc_inspector.js` gera o `.cue` `MODE2/2352` automaticamente em memória). O arquivo nunca sai do seu dispositivo — pode ser guardado localmente no **Cofre OPFS** (ou aberto em modo Zero-Copy via **File System Access API**). Também é possível apontar uma URL privada pessoal HTTPS/CORS (ex.: seu próprio bucket Cloudflare R2 / S3 / NAS) pelo painel colapsável da interface.

### 4.3 Validação Automatizada (Unit + E2E Real em Navegador)

```powershell
# Testes unitários, HTTP Range/403, inspetor de disco e auditoria legal Git (4/4 PASS)
python Tools/test_psx_unit_and_server.py

# Testes E2E em navegador real Chrome via Playwright (7/7 PASS)
node Tools/test_psx_browser_e2e.mjs
```

---

## 5. Aviso Legal e Política de Código Aberto

- **Código e Documentação (Licença MIT):** Todos os scripts Python de análise/extração em [`Tools/`](../Tools/), a interface web em [`web/`](../web/) e toda a documentação em [`Docs/`](./) estão sob licença **MIT** ([`LICENSE`](../LICENSE)).
- **OpenBIOS (Licença MIT Clean-Room):** [`web/assets/bios/openbios.bin`](../web/assets/bios/openbios.bin) (`524.288 B`) é uma implementação open-source limpa da BIOS do PlayStation 1 criada pelos autores do projeto **PCSX-Redux** sob licença **MIT** ([`web/assets/bios/OPENBIOS_LICENSE.txt`](../web/assets/bios/OPENBIOS_LICENSE.txt)), livre de código proprietário da Sony.
- **Ativos Comerciais Protegidos por Direitos Autorais:** Este repositório público **NÃO distribui** a ISO/ROM original (`Crash Bandicoot - Warped (USA).bin`/`.cue`/`.chd`), arquivos de **BIOS proprietária Sony** (`scph*.bin`, `psxonpsp660.bin`), contêineres `.NSF`/`.NSD`, executáveis `.EXE` originais, malhas `GLB/OBJ` brutas nem o dump completo dos `215.902` arquivos extraídos. Cada usuário fornece sua própria imagem legítima localmente no navegador ou via `start_play_server.py`.
- *Crash Bandicoot* é marca registrada de seus respectivos detentores; *Tony Hawk's Pro Skater 2* é propriedade de seus respectivos detentores. Este projeto tem finalidade estritamente educacional, de pesquisa técnica em formatos históricos do PS1 e preservação/modding pessoal.
