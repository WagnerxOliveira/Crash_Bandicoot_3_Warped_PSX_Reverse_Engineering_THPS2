# Índice Geral e Finalidade de Cada Arquivo do Repositório

> **Finalidade deste documento:** Mapear 100% dos diretórios e arquivos presentes neste repositório público — explicando **para qual finalidade exata** cada script Python, documento `.md`, especificação `.txt`, relatório `.json`, ativo web e prancha PNG foi criado.

---

## 1. Arquivos na Raiz do Repositório

| Arquivo | Finalidade |
| :--- | :--- |
| [`README.md`](../README.md) | Porta de entrada do projeto no GitHub: resumo executivo, console PlayStation 1 real em WebAssembly, arquitetura Mermaid, métricas reais do disco/PC, imagens reais, links diretos para o Showcase Web (GitHub Pages) e para o projeto irmão [`Tony_Hawk-s_Pro_Skater_2_Mod_PSX`](https://github.com/WagnerxOliveira/Tony_Hawk-s_Pro_Skater_2_Mod_PSX). |
| [`index.html`](../index.html) | Página Web Interativa principal servida diretamente pelo GitHub Pages (`/index.html`), com o **Console PlayStation 1 Real** (`#jogar-crash3`), 974 áudios, 27 VIDOs + 3 WebM, laboratório de memória do PC e galeria visual real. |
| [`JOGAR_CRASH_3.bat`](../JOGAR_CRASH_3.bat) / [`JOGAR_CRASH_3.ps1`](../JOGAR_CRASH_3.ps1) | Lançadores 1-clique Windows para subir o servidor local (e Wi-Fi LAN via `-Lan`), baixar automaticamente o runtime WASM offline (~3,1 MiB) e abrir o navegador direto no console PS1 real (`#jogar-crash3`). |
| [`CONFIGURAR_CLOUDFLARE_R2.bat`](../CONFIGURAR_CLOUDFLARE_R2.bat) | Assistente 1-clique para conectar sua conta Cloudflare R2 (10 GB grátis, \$0 egress), aplicar CORS restrito (`Tools/r2_cors_policy.json`), enviar seu `.chd` pessoal e imprimir seu link 1-clique (`?romUrl=...`). |
| [`HISTORIA_E_ENGENHARIA_DO_PROJETO.md`](../HISTORIA_E_ENGENHARIA_DO_PROJETO.md) | Crônica técnica completa descrevendo a jornada da mídia física/BIN até o skatista Crash funcional, todas as descobertas binárias, bugs vencidos e arquitetura cruzada PC ↔ PS1. |
| [`CHANGELOG.md`](../CHANGELOG.md) | Registro cronológico detalhado de cada marco de engenharia, correções de precisão e adição de telemetria real Win32. |
| [`LICENSE`](../LICENSE) | Licença MIT para ferramentas, documentação e interface Web + termo explícito de exclusão de ativos binários comerciais protegidos. |
| [`.gitignore`](../.gitignore) | Blindagem de repositório: impede acidentalmente versionar `.bin`, `.cue`, `.nsf`, `.nsd`, `.glb`, `.wav` ou caches pesados. |
| [`.nojekyll`](../.nojekyll) | Sinalizador para o GitHub Pages servir arquivos estáticos diretamente sem processamento Jekyll. |

---

## 2. Documentação Técnica Detalhada (`Docs/`)

| Arquivo `.md` | Finalidade Cirúrgica |
| :--- | :--- |
| [`00_INDICE_E_FINALIDADE_DOS_ARQUIVOS.md`](00_INDICE_E_FINALIDADE_DOS_ARQUIVOS.md) | Este índice mestre catalogando a finalidade exata de cada arquivo do repositório. |
| [`01_DISCO_ISO9660_SETORES_E_EXECUTAVEL_SCUS94244.md`](01_DISCO_ISO9660_SETORES_E_EXECUTAVEL_SCUS94244.md) | Disseca a estrutura RAW `MODE2/2352` do CD-ROM PS1 (`285.130.608` B / `121.229` setores), cabeçalho ISO-9660 PVD (`0x9318`) e localização das tabelas de EIDs dentro do executável `SCUS_942.44`. |
| [`02_FORMATO_NSD_NSF_CHUNKS_E_EIDS.md`](02_FORMATO_NSD_NSF_CHUNKS_E_EIDS.md) | Explica a codificação de 5 caracteres (`EID_CHARSET` `0x4c458..0x4c498`), chunks paginados de `64 KiB`, cabeçalhos de entry e a tabela completa dos `21` tipos NSF (`14.778` entries). |
| [`03_TEXTURAS_TPAG_VRAM_CLUT_E_TIM_PSX.md`](03_TEXTURAS_TPAG_VRAM_CLUT_E_TIM_PSX.md) | Explica o layout da VRAM `1024×512` do PS1, páginas `TPAG` (`65.536` B), paletas `ABGR1555` (`4bpp`/`8bpp`/`16bpp`), transparência `color0` e conversão para atlas `RGBA` e `.TIM`. |
| [`04_GEOMETRIA_3D_TGEO_SVTX_E_MUNDOS_WGEO.md`](04_GEOMETRIA_3D_TGEO_SVTX_E_MUNDOS_WGEO.md) | Documenta os formatos geométricos `TGEO` (`1.042`), animações por quadro `SVTX` (`+0x18`) e chunks espaciais de cenário `WGEO` (`445` chunks / `34` fases). |
| [`05_AUDIO_SPU_ADPCM_XA_MIDI_E_DEMO_SPYRO.md`](05_AUDIO_SPU_ADPCM_XA_MIDI_E_DEMO_SPYRO.md) | Detalha compressão IIR 4-bit SPU (`394` ADIO, `166` SDIO, `76` INST `pBAV`, `28` MIDI `pQES`), streaming XA `CDEMO.STR` (`3` canais estéreo `37.800 Hz`) e `DRAGON/WAD.WAD` + `SPYRO.EXE`. |
| [`06_PIPELINE_CRASH_SKATISTA_THPS2_RIGGING_E_COSTURAS.md`](06_PIPELINE_CRASH_SKATISTA_THPS2_RIGGING_E_COSTURAS.md) | Especifica o esqueleto de `18` ossos para THPS2, matrizes locais/mundiais, solda para `305` vértices (`<= 138/parte <= 255`), `145` pares de costura e escalas (`170 cm`, `115 cm`, `70 in`). |
| [`07_RADIOGRAFIA_MEMORIA_PC_VS_PS1.md`](07_RADIOGRAFIA_MEMORIA_PC_VS_PS1.md) | Comparação exata entre RAM/VRAM/SPU/Scratchpad do PS1 e o comportamento real na memória do PC (NTFS Cache, memória virtual Win32, `pymalloc` vs NumPy C-Heap, page faults, L1/L2/L3 e VBOs GPU). |
| [`08_AUDITORIA_BUGS_CORRIGIDOS_E_15_TESTES.md`](08_AUDITORIA_BUGS_CORRIGIDOS_E_15_TESTES.md) | Histórico de investigação e resolução cirúrgica dos 6 bugs críticos + espelho fiel dos `15` testes automatizados (`15/15 PASS`). |
| [`09_GUIA_USO_REPRODUCIBILIDADE_E_LEGALIDADE.md`](09_GUIA_USO_REPRODUCIBILIDADE_E_LEGALIDADE.md) | Manual prático de execução do pipeline do zero, fluxo Blender, integração THPS2 e delimitação legal de publicação no GitHub. |

---

## 3. Scripts Portáveis de Engenharia Reversa (`Tools/`)

| Script Python | Finalidade |
| :--- | :--- |
| [`common_crash3.py`](../Tools/common_crash3.py) | Biblioteca compartilhada central: leitor ISO-9660/RAW 2352 B, codec EID Naughty Dog (`EID_CHARSET`), decodificador de chunks `NSF`, decodificadores `SPU ADPCM`, `XA-ADPCM`, `pQES -> MIDI`, `pBAV` e utilitários portáveis livres de caminho absoluto fixo. |
| [`extract_all_disc_and_nsf.py`](../Tools/extract_all_disc_and_nsf.py) | **Estágio 1:** Extrai os `91` arquivos do disco ISO-9660 + demo oculta de *Spyro* (`SPYRO.EXE`, `WAD.WAD`, `CDEMO.STR`) e descompacta integralmente os `42` `.NSF` em `2.282` chunks e `14.778` entries indexadas. |
| [`extract_textures_audio_misc.py`](../Tools/extract_textures_audio_misc.py) | **Estágio 2:** Reconstrói `122` páginas `TPAG` / `5.927` texturas usadas, converte `ADIO`/`SDIO`/`INST`/`MIDI` para `.wav`/`.mid`/`.vh`/`.vb` e exporta `GOOL`, `ZDAT`, `SLST`, `VCOL`, `RAWD`, `PBAK` e `VIDO`. |
| [`extract_all_3d_models_and_worlds.py`](../Tools/extract_all_3d_models_and_worlds.py) | **Estágio 3:** Decodifica e exporta em lote todos os `1.042` modelos `TGEO`, `445` chunks `WGEO` e `34` cenários completos em `.glb`/`.obj` sem o bug de cor `COLOR_0`. |
| [`build_crash_thps2_skater.py`](../Tools/build_crash_thps2_skater.py) | **Estágio 4:** Constrói o pacote `01_crash_thps2_skater_ready` — rig de `18` ossos, A-Pose/T-Pose (`170cm`/`115cm`/`70in`), COLLADA `.dae`, `16` partes rígidas soldadas, tabela de `145` costuras, texturas `.tim`/`.png`/`.bmp`/`.tga`, `89` animações, `35` variantes e `79` SFX. |
| [`build_crash_thps2_in_blender.py`](../Tools/build_crash_thps2_in_blender.py) | Script Blender `bpy` que importa a T-Pose em GLB, aplica `(px, -pz, py)` às `16` partes rígidas e exporta `.fbx` unificado. |
| [`generate_surgical_docs_and_data.py`](../Tools/generate_surgical_docs_and_data.py) | **Estágio 5:** Inspeciona dinamicamente o pacote em disco para gerar os guias `.txt` em português e o JSON mestre `crash_cr10g_surgical_master_data.json`. |
| [`verify_bundle_integrity.py`](../Tools/verify_bundle_integrity.py) | Suíte auditora independente (`15` testes `T01..T15`) executada de diretório externo para provar portabilidade, ausência de caminhos fixos, exatidão matemática (<`1e-4`), limites `<= 255` e saúde de mídia. |
| [`generate_web_gallery_and_telemetry.py`](../Tools/generate_web_gallery_and_telemetry.py) | Rasteriza em software (Z-Buffer próprio) e via Pillow as pranchas `05_..12_` diretamente dos ativos extraídos, mede a memória do PC em tempo real (`tracemalloc` + Win32 `psapi`) e gera `pc_memory_telemetry.json` e `web/js/data.js`. |
| [`build_web_audio_video_banks.py`](../Tools/build_web_audio_video_banks.py) | Empacota sob `< 10 MB`/arquivo todos os `974` áudios reproduzíveis (`ADIO`, `SDIO`, `INST` + `MIDI VAB/SEQ`, `CDEMO XA`), todos os `27` `VIDO`s (`213` quadros), gera `3` vídeos `.webm` VP8 e exporta `web/js/media_data.js`. |
| [`prepare_crash3_disc.py`](../Tools/prepare_crash3_disc.py) | Validador forense de disco PS1 (`MODE2/2352`, `CD001`, `SCUS_942.44`) e conversor lossless `.cue/.bin` (`271,92 MiB`) → `.chd` v5 (`99,24 MiB`, `-63,5%`) via MAME `chdman` com verificação `chdman verify`. |
| [`setup_local_psx_runtime.py`](../Tools/setup_local_psx_runtime.py) | Baixa e valida (SHA-256 + magic `\x00asm`) o runtime PS1 WebAssembly (`nostalgist.umd.js`, `pcsx_rearmed_libretro.js` e `.wasm`, `~3,12 MiB`) em `web/assets/psx_runtime/` (ignorado pelo Git) para execução 100% offline. |
| [`start_play_server.py`](../Tools/start_play_server.py) | Servidor HTTP multi-thread (stdlib) com suporte completo `GET/HEAD Range 206`, exposição somente-leitura `/local-rom/status` (prioridade `.chd` > `.cue+.bin` > `.pbp` > `.bin` > `.iso` > `.zip`), proteção path-traversal, modo Wi-Fi `--lan` e autoabertura `--open`. |
| [`test_psx_unit_and_server.py`](../Tools/test_psx_unit_and_server.py) | Suíte automatizada `T-UNIT-01..04`: sintaxe Python/JS, testes HTTP Range 206/403/pareamento, inspector de disco/OpenBIOS e auditoria legal Git/`.gitignore`. |
| [`test_psx_browser_e2e.mjs`](../Tools/test_psx_browser_e2e.mjs) | Suíte E2E real via Playwright + Chrome (`T-E2E-01..07`): boot real `SCUS-94244`, prova matemática anti-tela-preta + progressão de quadros, inputs até título/gameplay, Save State + Memory Card `128 KiB .mcr`, simulação GitHub Pages BYOR e responsividade. |
| [`deploy_cloudflare_r2_backup.py`](../Tools/deploy_cloudflare_r2_backup.py) + [`r2_cors_policy.json`](../Tools/r2_cors_policy.json) | Automatiza via `npx wrangler` o provisionamento do bucket Cloudflare R2 do próprio usuário, aplica CORS restrito ao GitHub Pages, envia o `.chd` local fora do Git e imprime o link pessoal de 1 clique (`?romUrl=...`). |

---

## 4. Especificações Cirúrgicas e Telemetria (`Specs_And_Reports/`)

| Arquivo | Finalidade |
| :--- | :--- |
| [`.gitignore_recomendado_thps2.txt`](../Specs_And_Reports/.gitignore_recomendado_thps2.txt) | Modelo de `.gitignore` pronto para quem copiar os arquivos pesados extraídos para o repositório do THPS2. |
| [`LEIA_PRIMEIRO_GUIA_COPIA_THPS2.txt`](../Specs_And_Reports/LEIA_PRIMEIRO_GUIA_COPIA_THPS2.txt) | Instruções imediatas de cópia e organização de pastas antes de colar no projeto THPS2. |
| [`README_INTEGRACAO_THPS2.md`](../Specs_And_Reports/README_INTEGRACAO_THPS2.md) | Resumo prático da estrutura `01_crash_thps2_skater_ready/` voltado para modders. |
| [`01_MAPA_GERAL_DE_PASTAS_E_ARQUIVOS.txt`](../Specs_And_Reports/01_MAPA_GERAL_DE_PASTAS_E_ARQUIVOS.txt) | Mapa completo de diretórios e contagens exatas de arquivos gerados na extração. |
| [`02_ESQUELETO_18_OSSOS_E_CONVERSAO_COORDENADAS_THPS2.txt`](../Specs_And_Reports/02_ESQUELETO_18_OSSOS_E_CONVERSAO_COORDENADAS_THPS2.txt) | Posições mundiais/locais dos `18` ossos e matrizes de conversão de eixo (`Y-up`, `Z-up`, `70 in`). |
| [`03_16_PARTES_RIGIDAS_PIVOS_BBOX_E_COSTURAS.txt`](../Specs_And_Reports/03_16_PARTES_RIGIDAS_PIVOS_BBOX_E_COSTURAS.txt) | Bounding boxes locais, contagem exata de vértices por parte rígida (`max = 138`) e especificações dos `145` pares de costura. |
| [`04_TEXTURAS_UV_TIM_CLUT_VRAM_SPEC.txt`](../Specs_And_Reports/04_TEXTURAS_UV_TIM_CLUT_VRAM_SPEC.txt) | Especificação cirúrgica das texturas geradas (`PNG`, `BMP`, `TGA` e cabeçalhos binários `.TIM` `4bpp`/`8bpp`). |
| [`05_ANIMACOES_CR10G_E_VARIANTES_CRASH.txt`](../Specs_And_Reports/05_ANIMACOES_CR10G_E_VARIANTES_CRASH.txt) | Catálogo das `89` animações `SVTX` do `Cr10G` e das `35` variantes do Crash extraídas. |
| [`06_AUDIO_SFX_CRASH_E_DISCO_COMPLETO.txt`](../Specs_And_Reports/06_AUDIO_SFX_CRASH_E_DISCO_COMPLETO.txt) | Catálogo dos `79` SFX filtrados do Crash para o THPS2 e do inventário de áudio do disco. |
| [`07_GUIA_MODIFICACOES_FUTURAS_THPS2.txt`](../Specs_And_Reports/07_GUIA_MODIFICACOES_FUTURAS_THPS2.txt) | Roteiro técnico para modificações futuras dentro da engine THPS2 (rig, texturas e áudio). |
| [`RELATORIO_TESTES_INTEGRIDADE.txt`](../Specs_And_Reports/RELATORIO_TESTES_INTEGRIDADE.txt) | Versão legível em texto puro do resultado `15/15 PASS` da auditoria. |
| [`bone_retargeting_map.json`](../Specs_And_Reports/bone_retargeting_map.json) | Dicionário de mapeamento entre nomes dos `18` ossos e *rigs* THPS2 PSX, THUG, Mixamo, Unity e Unreal. |
| [`crash_cr10g_surgical_master_data.json`](../Specs_And_Reports/crash_cr10g_surgical_master_data.json) | Banco JSON completo da anatomia do `Cr10G` (`305` verts, `574` tris, `18` ossos, pivôs em todas as escalas). |
| [`seam_stitch_table.json`](../Specs_And_Reports/seam_stitch_table.json) | Pares exatos de costura pai-filho para manter membros fechados sob articulação. |
| [`thps2_hierarchy.json`](../Specs_And_Reports/thps2_hierarchy.json) | Árvore pai-filho serializada e metadados dos ossos consumidos pelo script Blender e pipeline Web. |
| [`verification_report.json`](../Specs_And_Reports/verification_report.json) | Saída JSON estruturada dos `15` testes (`T01..T15`) sem erros. |
| [`pc_memory_telemetry.json`](../Specs_And_Reports/pc_memory_telemetry.json) | Telemetria medida em runtime Windows (`tracemalloc` + Win32 `psapi!GetProcessMemoryInfo` + tamanho exato em bytes dos buffers PS1/PC/GPU). |

---

## 5. Página Web Showcase e Galeria Visual Real (`web/`)

| Arquivo | Finalidade |
| :--- | :--- |
| [`web/css/style.css`](../web/css/style.css) | Folha de estilos escura técnica (tema engenharia reversa PS1/Wumpa) responsiva com laboratório visual e modal lightbox. |
| [`web/js/data.js`](../web/js/data.js) | Payload estático auto-contido (`window.CRASH3_DATA`, ~`60 KB`) gerado diretamente dos arquivos do disco para funcionar até offline/via `file://`. |
| [`web/js/media_data.js`](../web/js/media_data.js) | Catálogo estático (`window.CRASH3_MEDIA`, `186.113 B`) com índices e offsets de todos os `974` áudios, `27` `VIDO`s, `6` salas Warp e `3` `.webm`. |
| [`web/js/psx_media_engine.js`](../web/js/psx_media_engine.js) | Motor PS1 em JavaScript puro: decoders SPU ADPCM 16B e CD-XA estéreo, sintetizador VAB+SEQ (`16` canais), exportador WAV/MID e decoder `VIDO` MIPS (`WARPSCUS.BIN`). |
| [`web/js/psx_disc_inspector.js`](../web/js/psx_disc_inspector.js) | Inspetor forense client-side de discos PS1 (lê apenas cabeçalhos `<= 64 KiB` para validar `MComprHD` `.chd`, `MODE2/2352` `SCUS_942.44`, normalizar `.cue`, gerar `.cue` sintético para `.bin` isolado e validar BIOS `512 KiB`). |
| [`web/js/psx_storage_vault.js`](../web/js/psx_storage_vault.js) | Cofre persistente multi-camada: **OPFS** em blocos de `4 MiB`, **File System Access API** zero-copy, fallback **IndexedDB em chunks**, Memory Card Slot 1 (`131.072 B` `.mcr`), 4 slots de Save State e URL privada pessoal. |
| [`web/js/psx_emulator_bridge.js`](../web/js/psx_emulator_bridge.js) | Controlador real do console PlayStation 1 via **Nostalgist.js + Libretro `pcsx_rearmed` WASM** com OpenBIOS MIT / Retail BIOS, Memory Card auto-sync, Save States com thumbnail, DualShock Gamepad/Teclado/Multi-Touch e shutdown limpo. |
| [`web/js/app.js`](../web/js/app.js) | Controlador interativo completo: **Console PlayStation 1 Real**, gráficos, explorador pesquisável de 5 abas, inspetor dos 18 ossos/16 partes, Laboratório de Memória PC, **Central de 974 Áudios**, **Central de 27 VIDOs + 3 WebM**, galeria e Lightbox. |
| `web/assets/bios/openbios.bin` | **OpenBIOS (PCSX-Redux · Licença MIT Clean-Room · `512 KiB`)** + [`OPENBIOS_LICENSE.txt`](../web/assets/bios/OPENBIOS_LICENSE.txt), validado empiricamente para dar boot no *Crash Bandicoot 3: Warped* real sem nenhuma BIOS proprietária Sony. |
| `web/assets/media/{audio,video}/` | Bancos compactos (`< 8,2 MB`/arquivo): `adio_bank.bin` (394), `sdio_bank.bin` (166), `vab_inst_bank.bin` (383), `midi_seq_vh_bank.bin` (28), `cdemo_ch{0,1,2}.xa` (3), `vido_bank.bin` (27) e `3` `.webm` VP8. |
| `web/assets/images/01_..12_*.png` | **12 pranchas visuais reais** renderizadas a partir dos próprios ativos extraídos do jogo (turntable, segmentação 16 partes, T-Pose, 6 manobras THPS2, variantes Crash, personagens icônicos, galerias WGEO A/B, VRAM/TPAG, comparação bug `COLOR_0`/TIM, explodido 16 partes e formas de onda SPU/XA-ADPCM). |
