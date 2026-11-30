# Changelog — Engenharia Reversa Crash Bandicoot 3 (PS1) -> THPS2

## [v3.3.0] — Tela Cheia `[ ]` PC/Mobile, Paisagem Horizontal Automática + Controle Touch Exclusivo Mobile & Cadeado de Trava/Destrava
- **Tela Cheia Real no PC e no Mobile ([`index.html`](index.html), [`web/css/style.css`](web/css/style.css), [`web/js/psx_emulator_bridge.js`](web/js/psx_emulator_bridge.js), [`web/js/app.js`](web/js/app.js)):**
  - Adicionado botão flutuante com ícone clássico de cantos **`[ ]` / `] [`** (`#emuStageFsBtn`) diretamente sobre a tela do jogo (além do atalho `F` no teclado e ícone na barra superior).
  - Corrigida expansão do canvas `#psxCanvasMount` em tela cheia (removendo trava `860×640` em `:fullscreen` / `.is-pseudo-fullscreen`), expandindo o jogo para **100% da altura útil** mantendo `4:3` nítido (ou `16:9` expandido).
- **Mobile Horizontal Automático + Controle Touch Exclusivo para Dispositivos Touch:**
  - Removida a media query `(max-width: 900px)` que podia exibir botões touch em janelas estreitas de PC; detecção agora usa capacidade real de toque (`pointer: coarse` / `hover: none` / `maxTouchPoints` + UA mobile), mantendo **zero botões touch no Desktop/PC** por padrão.
  - Ao ativar Tela Cheia no Mobile, tenta `requestFullscreen({ navigationUI: "hide" })` + `screen.orientation.lock("landscape")` + `WakeLock`; em navegadores que recusam rotação nativa (ex.: iOS Safari ou Android com trava de rotação), ativa automaticamente rotação horizontal CSS 90° no container interno `.psx-stage-viewport` (com compensação exata de coordenadas no D-Pad 8-direções).
  - Ocultada completamente a barra superior de telemetria (`Core / Runtime / BIOS / Controle / FPS`) em celulares/dispositivos touch (normal e tela cheia) e no Fullscreen Desktop, eliminando o corte vertical do jogo em smartphones paisagem (`1024×472` / `844×390`).
  - Overlay **transparente (`rgba(8, 13, 24, 0.22)`)** diretamente sobre o jogo expandido (`16:9` no mobile paisagem) com **14 botões PS1 tocáveis** (`D-Pad` contínuo 8 direções, `△ ○ ✕ □`, `L1/L2`, `R1/R2`, `SELECT`, `START`), respeitando `safe-area-inset` e sem `backdrop-filter` (evitando stalls de GPU WebGL).
- **Cadeado Mobile de Trava/Destrava da Tela (`#emuScreenLockBtn`):**
  - Disponível exclusivamente no Mobile (oculto no PC Desktop): ao travar (`🔒 Destravar`), oculta o botão de sair da tela cheia, bloqueia saída acidental por toque em qualquer área vazia da tela, bloqueia rolagem/menu de contexto/botão Voltar (`popstate`) e mantém a tela imersiva travada mesmo se o sistema tentar recolher o fullscreen, deixando todos os 14 botões do controle 100% jogáveis; ao tocar novamente no cadeado (`🔓 Travar`), destrava imediatamente e reexibe o botão `] [` para retornar à tela normal.

## [v3.2.0] — Template Cloudflare Worker Gratuito (Zero Cartão) para Google Drive + Zero 404 no GitHub Pages
- **Proxy Streaming CORS Grátis (`Tools/cloudflare_drive_worker/` — [`worker.js`](Tools/cloudflare_drive_worker/worker.js), [`wrangler.toml`](Tools/cloudflare_drive_worker/wrangler.toml), [`README.md`](Tools/cloudflare_drive_worker/README.md)):**
  - Permite reproduzir seu backup pessoal `.chd` hospedado no **Google Drive (15 GB grátis, zero cartão)** através do **Cloudflare Workers Plano Free (100.000 req/dia, \$0, zero cartão)** em streaming puro Web Streams (`Cache-Control: private, no-store`, suporte a `HEAD` e `Range 206`).
  - Resolve automaticamente a tela de confirmação de antivírus > 25 MB do Google Drive (`drive.usercontent.google.com/download` + formulário `uuid`/`confirm` + cookies), restringe CORS estritamente via `ALLOWED_ORIGINS` e mantém `GDRIVE_FILE_ID` exclusivamente como *Secret* criptografado fora do Git.
- **Eliminado 404 cosmético no GitHub Pages ([`web/js/psx_emulator_bridge.js`](web/js/psx_emulator_bridge.js), [`index.html`](index.html)):**
  - `ensureNostalgistLoaded()` agora só sonda o runtime offline local (`web/assets/psx_runtime/`) quando servido em `localhost` ou rede privada LAN, indo direto ao CDN `jsDelivr` no GitHub Pages (zero 404s no console).

## [v3.1.0] — Banner 1-Clique Nuvem (`?romUrl=...`), Auto-Cache OPFS & Assistente Cloudflare R2
- **Experiência 1-Clique de Qualquer Lugar (`#emuRemoteBanner` em [`index.html`](index.html), [`web/css/style.css`](web/css/style.css), [`web/js/psx_emulator_bridge.js`](web/js/psx_emulator_bridge.js), [`web/js/app.js`](web/js/app.js)):**
  - Ao abrir o site com `?romUrl=https://...` (ou com URL pessoal já salva no `localStorage`), exibe automaticamente o banner azul no topo com botão **"▶ Jogar Crash 3 da Nuvem (1 Clique)"**.
  - Valida o cabeçalho binário baixado (`MComprHD` / `MODE2/2352`), rejeitando páginas HTML de erro/antivírus, e **salva automaticamente o `.chd` no Cofre OPFS** na 1ª visita para reabrir offline em 1 clique nas próximas partidas.
  - Adicionado botão **"Copiar Link 1-Clique (`?romUrl=...`)"** para gerar o link favorito pronto.
- **Assistente 1-Comando para Cloudflare R2 ([`Tools/deploy_cloudflare_r2_backup.py`](Tools/deploy_cloudflare_r2_backup.py), [`Tools/r2_cors_policy.json`](Tools/r2_cors_policy.json), [`CONFIGURAR_CLOUDFLARE_R2.bat`](CONFIGURAR_CLOUDFLARE_R2.bat)):**
  - Automatiza login via `npx wrangler`, criação do bucket R2, aplicação da política CORS restrita ao GitHub Pages, upload do `.chd` (`99,24 MiB`, fora do Git), ativação da URL `r2.dev` e geração do link pessoal de 1 clique.

## [v3.0.0] — Console PlayStation 1 Real em WebAssembly (*Crash Bandicoot 3: Warped* Autêntico no Navegador)
- **Remoção Completa do Mini-Game Inventado (`crash3_webgl_game.js`, `crash3_playable.bin`, `web/emulator.html`, `build_playable_crash3_asset.py`):**
  - A seção `#jogar-crash3` ([`index.html`](index.html), [`web/css/style.css`](web/css/style.css), [`web/js/app.js`](web/js/app.js)) agora entrega **direta e exclusivamente o console PlayStation 1 real em WebAssembly**, rodando o executável autêntico `SCUS_942.44` e os `42` `.NSF` originais de 1998.
- **Novo Motor PlayStation 1 Real (`Nostalgist.js + Libretro pcsx_rearmed` WASM + `OpenBIOS MIT`):**
  - Reescrita completa de [`web/js/psx_emulator_bridge.js`](web/js/psx_emulator_bridge.js) com runtime offline-first (`web/assets/psx_runtime/`, `3,12 MiB` via [`Tools/setup_local_psx_runtime.py`](Tools/setup_local_psx_runtime.py)) e fallback automático para jsDelivr CDN no GitHub Pages.
  - Embarcado **OpenBIOS (PCSX-Redux · Licença MIT Clean-Room · `524.288 B`)** em [`web/assets/bios/openbios.bin`](web/assets/bios/openbios.bin) (+ [`OPENBIOS_LICENSE.txt`](web/assets/bios/OPENBIOS_LICENSE.txt)), validado empiricamente em *Crash Bandicoot 3: Warped* (boot → logos → tela de título → jogo + Memory Card `128 KiB`), mantendo prioridade automática para BIOS retail do próprio usuário (`scph5501.bin` etc.).
  - Otimização crítica de compositor WebGL (`body.psx-running` removendo `backdrop-filter`, `border-radius + overflow: hidden` e `radial-gradient` durante a emulação + pausa automática dos loops ociosos de `audioScopeCanvas` e `vidoMainCanvas`), eliminando *GPU ReadPixels stall* (`0 FPS` → **`37–40 FPS`** em headless SwiftShader e `60 Hz` em GPU real).
- **Pipeline Lossless `.CHD` (`-63,5%`) + Inspetor Forense Client-Side + Cofre OPFS / Memory Card `.MCR`:**
  - Novo [`Tools/prepare_crash3_disc.py`](Tools/prepare_crash3_disc.py) validando `MODE2/2352` / `CD001` / `SCUS_942.44` e convertendo `.cue+.bin` (`285.130.608 B` / `271,92 MiB`) para `.chd` v5 (`104.058.228 B` / `99,24 MiB`, `chdman verify PASS`).
  - Novo [`web/js/psx_disc_inspector.js`](web/js/psx_disc_inspector.js) validando cabeçalhos em `< 5 ms` (`<= 64 KiB`), normalizando `.cue`, sintetizando `.cue` `MODE2/2352` para `.bin` isolado e validando BIOS `512 KiB`.
  - Novo [`web/js/psx_storage_vault.js`](web/js/psx_storage_vault.js) com **OPFS** em blocos de `4 MiB`, **File System Access API Zero-Copy**, fallback **IndexedDB em chunks**, **Memory Card Slot 1 (`131.072 B` / `.mcr` exportável/importável)**, **4 Save States** com thumbnail via `nostalgist.screenshot()` e suporte opcional a **URL Privada de Backup Pessoal**.
- **Servidor Turnkey Local/Wi-Fi LAN & Suítes Automatizadas (`4/4` Unit + `7/7` E2E Chrome Real):**
  - [`Tools/start_play_server.py`](Tools/start_play_server.py) corrigido e acelerado (whitelist `.zip` corrigida, pareamento `.cue+.bin`, prioridade `.chd`, `GET/HEAD Range 206`, `TCP_NODELAY` + chunks `4 MiB` reduzindo boot local de `31,5 s` → **`3,3 s`**, flags `--lan` e `--open`) + lançadores [`JOGAR_CRASH_3.bat`](JOGAR_CRASH_3.bat) e [`JOGAR_CRASH_3.ps1`](JOGAR_CRASH_3.ps1).
  - Adicionadas suítes reproduzíveis [`Tools/test_psx_unit_and_server.py`](Tools/test_psx_unit_and_server.py) (`4/4 PASS`) e [`Tools/test_psx_browser_e2e.mjs`](Tools/test_psx_browser_e2e.mjs) (`7/7 PASS` em Google Chrome real via Playwright, incluindo modo offline local e simulação GitHub Pages BYOR).

## [v2.0.0] — Redesign Responsivo Multi-Dispositivo + Arena Jogável no Navegador (`#jogar-crash3`)
- **Identidade Visual Moderna & 100% Responsiva ([`index.html`](index.html), [`web/css/style.css`](web/css/style.css), [`web/js/app.js`](web/js/app.js)):**
  - Tipografia editorial (`Space Grotesk` + `Plus Jakarta Sans` + `JetBrains Mono`) sobre tema escuro *Time Twister* com vidro translúcido, hierarquia Play-First (`Hero -> #jogar-crash3 -> #audios-jogo -> #videos-jogo -> #galeria -> #skatista-thps2 -> #memoria-pc -> #extracao -> #pipeline -> #auditoria-repo`) e grids fluidos `minmax(min(100%, ...), 1fr)`.
  - Barra superior limpa em linha única para Desktop (`>= 1080px`, `62px`) e gaveta responsiva deslizante (`#mobileNavDrawer` + `#mobileMenuBtn`) para Tablet (`<= 1079px`) e Mobile (`<= 640px`), mantendo **zero overflow horizontal**.
- **Modo 1 — Fase 3D WebGL 1.0 Nativa do Crash (`#playPanelWebgl`):**
  - Novo script [`Tools/build_playable_crash3_asset.py`](Tools/build_playable_crash3_asset.py) empacotando `35` keyframes reais `SVTX` do Crash (`Cr10V` parado, `CrR0V` corrida, `CrS1V` giro e `CJU1V` salto) em [`web/assets/models/crash3_playable.bin`](web/assets/models/crash3_playable.bin) (`372.008 B` / `363,3 KiB`) + [`web/assets/models/crash3_atlas.png`](web/assets/models/crash3_atlas.png) (`88.784 B` / `86,7 KiB`).
  - Motor WebGL 1.0 puro ([`web/js/crash3_webgl_game.js`](web/js/crash3_webgl_game.js)) com shader GPU *morph* (`mix(aPosA, aPosB, uMorph)`), `3` Eras jogáveis (*Era 1: Toad Village (Medieval)*, *Era 2: Time Twister Hub* e *Era 3: Tomb Time (Egito)*), caixas Wumpa, TNT (`3-2-1-BOOM`), Nitro, Aku Aku, Cristal e Portal, com controles de **Teclado**, **Gamepad API** e **Joystick/Botões Multi-Touch**.
  - Audio engine ([`web/js/psx_media_engine.js`](web/js/psx_media_engine.js)) estendido com `playAdioSfxByName`, `startBackgroundMidiByEname` e `stopBackgroundMidi` reproduzindo SFX `ADIO` polifônicos e músicas `VAB/SEQ` reais sem interromper o motor.
- **Modo 2 — Emulador PlayStation 1 Completo (`EmulatorJS pcsx_rearmed` WASM):**
  - Novo launcher isolado [`web/emulator.html`](web/emulator.html), ponte com cofre local IndexedDB (`crash3_psx_rom_vault`) em [`web/js/psx_emulator_bridge.js`](web/js/psx_emulator_bridge.js) e servidor local [`Tools/start_play_server.py`](Tools/start_play_server.py) com cabeçalhos `COOP: same-origin` / `COEP: credentialless`, suporte a HTTP `Range 206` e autodetecção somente leitura (`/local-rom/status`) do disco do próprio usuário, sem redistribuir ROMs ou BIOS no Git.

## [v1.4.2] — Download Individual em Cada Um dos 974 Áudios (`.WAV` Real + `.MID` SMF)
- **Download direto em todas as linhas das 5 abas (`974/974` itens) sem precisar dar play antes e sem interromper a música ativa no deck ([`web/js/psx_media_engine.js`](web/js/psx_media_engine.js), [`web/js/app.js`](web/js/app.js), [`index.html`](index.html), [`web/css/style.css`](web/css/style.css)):**
  - **`Músicas VAB/SEQ (28)`:** cada linha possui **`⬇ WAV`** (renderização *offline* real em estéreo `44.100 Hz` PCM 16-bit via `OfflineAudioContext` usando os bancos VAB/SPU originais do PS1) e **`⬇ MID`** (Standard MIDI File Tipo 0 corrigido em `encodeMidiBlob`, incluindo meta-eventos `00 FF 51 03` Tempo + `00 FF 58 04` Compasso + fatia exata por `bodyLen` terminada em `FF 2F 00`).
  - **`ADIO (394)`, `SDIO (166)`, `INST (383)` e `Spyro Demo XA (3)`:** cada linha possui **`⬇ WAV`** gerando RIFF PCM 16-bit na taxa exata PS1 (ou override manual / semitons ativos).
  - Deck superior atualizado com **`Baixar .WAV`** sempre disponível (inclusive renderizando faixas MIDI para `.WAV` PS1), botão contextual **`Baixar .MID`** para músicas e barra de status `#audioDlStatus`.

## [v1.4.1] — Correção Cirúrgica de Frequências SPU / VAB (`SCUS_942.44` + `557` GOOLs)
- **Corrigido bug crítico de offset em `parseVabHeader` ([`web/js/psx_media_engine.js`](web/js/psx_media_engine.js)):** `vagId` de cada `VagAtr` é lido em `toff + 22` (`0x16`) em vez de `+26` (`389/389` tons válidos vs `0/389`, casando `99,00%` das `55.198` notas nas `28` músicas MIDI), com `shift` tratado como *unsigned* (`SCUS_942.44 @ 0x80058be0`), clamp de pitch estendido até `0.015625x`, preservação de blocos de loop único `flags === 0x07` não-nulos e manutenção de `playbackRate` durante *pause/seek* com `AudioBuffer` em `44.100 Hz` (compatível com taxas `< 8.000 Hz`).
- **Corrigidas frequências nativas de todos os `974` áudios ([`Tools/build_web_audio_video_banks.py`](Tools/build_web_audio_video_banks.py)):**
  - **`ADIO` (`394` SFX):** recuperados `331/394` pitches exatos via disassembly GOOL (`0x41`/`0x42`, ex.: `!sp0A = 8.958 Hz`, `1up0A = 9.991 Hz`, `tnt0A = 9.991 Hz`, `WAp2A = 6.998 Hz`, mediana `9.991 Hz` nos demais `63`), substituindo o `22.050 Hz` fixo que deixava os SFX ~`2.2x–3.1x` agudos demais.
  - **`INST` (`383` amostras VAB):** calculada a frequência natural via `VAB+SEQ` + `libsnd note2pitch` (`369/383` pela nota mediana real das `.seq`, `14/383` pelo `kmin..kmax`, mediana `15.904 Hz`), substituindo os `44.100 Hz` fixos (~1.5–2.5 oitavas agudos).
  - **`SDIO` (`166` vozes):** validadas via `PartC`/`IntOC` (`154` @ `22.050 Hz`, `12` intro `S30EO..S3bEO` @ `21.167 Hz`).
- Adicionado seletor interativo `#audioFreqSelect` em tempo real no deck de áudio ([`index.html`](index.html), [`web/js/app.js`](web/js/app.js)) e atualização de exportação `.WAV` com a taxa efetiva em Hz + auditoria em [`Docs/05_AUDIO_SPU_ADPCM_XA_MIDI_E_DEMO_SPYRO.md`](Docs/05_AUDIO_SPU_ADPCM_XA_MIDI_E_DEMO_SPYRO.md).

## [v1.4.0] — Central Completa de Áudios (974) e Vídeos (27 VIDOs + 3 WebM) no Navegador
- Criado [`Tools/build_web_audio_video_banks.py`](Tools/build_web_audio_video_banks.py) empacotando todos os arquivos abaixo de `8,2 MB` (`web/assets/media/` + `web/js/media_data.js`).
- Implementado [`web/js/psx_media_engine.js`](web/js/psx_media_engine.js): decoder SPU ADPCM 16B com loops PS1, decoder CD-XA estéreo (`37.800 Hz`), sintetizador VAB (`pBAV`) + SEQ (`pQES` offset `+19`) em Web Audio API (`16` canais mutáveis, export `.wav`/`.mid`) e decoder exato `VIDO` desmontado de `S0/WARPSCUS.BIN` (`0x8006ea78`: RLE, Split LZSS, Bitmask Delta transposto).
- Adicionadas as seções `#audios-jogo` (`28` músicas, `394` ADIO, `166` SDIO, `383` INST com pitch slider, `3` Spyro XA = `974` faixas) e `#videos-jogo` (`27` streams `VIDO` / `213` quadros, `6` salas Warp `128×128` costuradas, paleta CLUT ao vivo + `3` vídeos `.webm` VP8 incluindo animações 3D `SVTX` reais).
- Documentação em `Docs/05_` expandida com prova forense da ausência de MDEC em `CDEMO.STR` e tabela de endereços MIPS de `S0/WARPSCUS.BIN`.

## [v1.3.0] — Publicação GitHub, Documentação Completa & Web Showcase Interativo
- Estruturado repositório público portável [`Crash_Bandicoot_3_Warped_PSX_Reverse_Engineering_THPS2`](https://github.com/WagnerxOliveira/Crash_Bandicoot_3_Warped_PSX_Reverse_Engineering_THPS2) livre de binários comerciais protegidos (`.bin`, `.cue`, `.nsf`, `.glb`).
- Adicionada série documental completa `Docs/00_..09_.md`, `HISTORIA_E_ENGENHARIA_DO_PROJETO.md`, `CHANGELOG.md` e `README.md` detalhando **para que serve cada arquivo** do repositório.
- Gerada telemetria real de execução Windows em [`Specs_And_Reports/pc_memory_telemetry.json`](Specs_And_Reports/pc_memory_telemetry.json) via `tracemalloc` + Win32 `psapi!GetProcessMemoryInfo` (corrigindo ponteiros 64-bit `GetCurrentProcess`/`GetProcessMemoryInfo` no `ctypes`).
- Geradas 12 pranchas visuais reais (`01_`..`12_*.png`), corrigindo `WF10G` para `Cd1cG` (Crash + Baby-T), caminho `instruments_inst/` e janela FFT de maior RMS em `12_audio_spu_xa_waveforms.png`.
- Publicado site estático interativo em `/index.html` e **GitHub Pages** com Laboratório Interativo de Memória do PC (estágios medidos), Inspetor de `18` Ossos / `16` Partes Rígidas, Explorador pesquisável e Galeria Lightbox.

## [v1.2.0] — Auditoria Cirúrgica 15/15 PASS & Documentação THPS2 Portável
- Removidos `100%` dos caminhos absolutos fixos nos scripts Python, JSONs, OBJs e guias `.txt` (`T01_portability_no_hardcoded_paths: PASS`, `executed_from_external_cwd: true`).
- Gerados `11` guias e manifestos técnicos em `Specs_And_Reports/` e validador completo `Tools/verify_bundle_integrity.py` validando `215.902` arquivos do pacote local sem erros (`summary: "15/15 PASS"`).

## [v1.1.0] — Pipeline Skatista Crash Bandicoot -> THPS2
- Mapeado esqueleto completo de `18` ossos + Inverse Bind Matrices (`err < 1e-4`), geradas versões A-Pose e T-Pose em `170 cm`, `115 cm` e `70 in` THPS2 nativo (`.glb`, `.gltf`, `.dae`, `.obj`).
- Implementada soldagem rígida das `16` partes anatômicas (`max = 138 <= 255` vértices por parte) com `145` pares de costura (`distancia_max = 1,41e-06 m`) e script Blender Z-up (`(px, -pz, py)`).
- Exportação dupla de texturas modernas (`512/256/128 PNG`, `BMP/TGA 256 cores`) e PlayStation `.TIM` (`8bpp` e `4bpp`) com round-trip binário validado.

## [v1.0.0] — Extração Integral do CD-ROM `SCUS-94244`
- Implementado leitor ISO-9660 + setores RAW `2.352 B` extraindo `91` arquivos do disco (incluindo demo oculta de *Spyro*: `SPYRO.EXE`, `12` slots `WAD.WAD`, `3` canais XA `CDEMO.STR`).
- Implementado extrator completo de `42` `.NSF` (`2.282` chunks / `14.778` entries), `122` páginas `TPAG` (`5.927` folhas), áudio (`394` ADIO, `166` SDIO, `76` INST, `28` MIDI) e `1.042` `TGEO` + `445` `WGEO` (`34` fases combinadas) com remoção cirúrgica do bug `COLOR_0`.
