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

# 9. Empacotamento do ativo 3D morph jogável CR3M (35 keyframes SVTX -> 363,3 KiB) + atlas PNG (86,7 KiB)
python Tools/build_playable_crash3_asset.py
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

## 4. Abrindo e Jogando na Página Web Showcase Localmente

A interface estática funciona diretamente no **GitHub Pages** (incluindo o **Modo 1: Fase 3D WebGL 1.0 nativa**, `974` áudios e `30` vídeos em **Desktop, Tablet e Mobile**) ou localmente.

Para habilitar também **SharedArrayBuffer (`threads`)** e **autodetecção da sua ISO/ROM local** no **Modo 2 (Emulador PS1 `EmulatorJS pcsx_rearmed`)**, inicie o servidor dedicado incluído em [`Tools/start_play_server.py`](../Tools/start_play_server.py):

```powershell
python Tools/start_play_server.py --port 8765
# Abra no navegador: http://127.0.0.1:8765/index.html
```

Esse servidor ativa os cabeçalhos **`Cross-Origin-Opener-Policy: same-origin`**, **`Cross-Origin-Embedder-Policy: credentialless`**, suporte a **`HTTP 206 Partial Content` (`Range`)** e expõe em modo somente leitura os endpoints locais `/local-rom/status` e `/local-rom/<arquivo>` apontando para a pasta pai do repositório (customizável via `--rom-dir`). Se abrir via GitHub Pages ou servidor estático comum, basta arrastar sua própria cópia (`.bin`/`.chd`/`.pbp`/`.iso`/`.zip`/`.cue` + BIOS opcional) para a zona do emulador — os dados ficam armazenados somente no **IndexedDB** (`crash3_psx_rom_vault`) do seu navegador.

```powershell
# Alternativa estática simples (sem autodetecção /local-rom/status nem cabeçalhos COOP/COEP):
python -m http.server 8765 --bind 127.0.0.1
```

---

## 5. Aviso Legal e Política de Código Aberto

- **Código e Documentação (Licença MIT):** Todos os scripts Python de análise/extração em [`Tools/`](../Tools/), a interface web em [`web/`](../web/) e toda a documentação em [`Docs/`](./) estão sob licença **MIT** ([`LICENSE`](../LICENSE)).
- **Ativos Comerciais Protegidos por Direitos Autorais:** Este repositório público **NÃO distribui** a ISO/ROM original (`Crash Bandicoot - Warped (USA).bin`/`.cue`), arquivos de **BIOS** de PlayStation 1, contêineres `.NSF`/`.NSD`, executáveis `.EXE` originais, malhas `GLB/OBJ` brutas nem o dump completo dos `215.902` arquivos extraídos. Para demonstração interativa na Web (GitHub Pages), estão incluídas apenas capturas documentais (`web/assets/images/`), documentação técnica, o ativo compacto de demonstração WebGL `web/assets/models/crash3_playable.bin` (`363,3 KiB`) + `crash3_atlas.png` (`86,7 KiB`) e bancos compactos reempacotados em `web/assets/media/` (`< 8,2 MB`/arquivo). No **Modo 2 (Emulador PS1)**, cada usuário fornece sua própria imagem/BIOS local no navegador ou via `start_play_server.py` em loopback (`127.0.0.1`).
- *Crash Bandicoot* é marca registrada de seus respectivos detentores; *Tony Hawk's Pro Skater 2* é propriedade de seus respectivos detentores. Este projeto tem finalidade estritamente educacional, de pesquisa técnica em formatos históricos do PS1 e preservação/modding pessoal.
