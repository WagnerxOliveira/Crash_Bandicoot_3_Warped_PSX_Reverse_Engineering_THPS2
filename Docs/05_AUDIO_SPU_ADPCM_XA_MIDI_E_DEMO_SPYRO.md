# Áudio PS1 (SPU ADPCM, XA-ADPCM, MIDI/VAB) e Demo Secreta de Spyro

> **Finalidade deste documento:** Documentar toda a arquitetura de áudio extraída de *Crash Bandicoot 3: Warped* (`SCUS-94244`) — efeitos sonoros (`ADIO`), falas (`SDIO`), bancos de instrumentos (`INST`/`VAB`), partituras (`MIDI`/`pQES`) — além da demo oculta de *Spyro the Dragon* presente na pasta `DRAGON/` do CD-ROM (`WAD.WAD`, `SPYRO.EXE` e streaming `CDEMO.STR` em XA-ADPCM).

![Análise espectral e formas de onda SPU e XA-ADPCM](../web/assets/images/12_audio_spu_xa_waveforms.png)

---

## 1. Inventário de Áudio Extraído (`06_audio_sfx_music_speech`)

| Subpasta / Artefato | Tipo NSF / Origem | Quantidade | Formato de Saída | Finalidade |
| :--- | :--- | ---: | :--- | :--- |
| `sfx_adio/` | `ADIO` | `394` entries | `.vag` / `.wav` PCM `16-bit` | Efeitos sonoros de jogo (caixas, giro, pulo, nitro, wumpa, motores) |
| `speech_sdio/` | `SDIO` | `166` entries | `.vag` / `.wav` PCM `16-bit` | Vozes e falas digitalizadas (Cortex, Uka Uka, Aku Aku, chefes) |
| `instruments_inst/` | `INST` (`pBAV`) | `76` bancos | `.vb` + samples `.wav` separados pelo *end-flag* SPU | Amostras de instrumentos sintetizadas via SPU |
| `music_midi/` | `MIDI` (`pQES` + `pBAV`) | `28` sequências | `.vh`, `.seq` e `.mid` (SMF Formato 0) | Trilhas musicais interativas e referências para bancos `INST` |
| `08_bonus_spyro_demo_dragon/cdemo_audio_wav/` | `DRAGON/CDEMO.STR` | `3` canais estéreo | `.wav` PCM `16-bit` @ `37.800 Hz` | Trilha sonora streaming XA-ADPCM da demo secreta de *Spyro* |

> **Áudio exclusivo do Skatista Crash (`01_crash_bandicoot_thps2_skater/audio_crash/`):** Seleciona os efeitos sonoros icônicos do personagem Crash para resposta imediata de áudio em eventos do skatista no THPS2 (giro, coleta Wumpa, caixa/explosão, dano e interações).

---

## 2. SPU ADPCM (`ADIO`, `SDIO`, `INST`)

No chip de som **SPU** do PS1 (`512 KiB` de SPU RAM dedicada), os áudios residem comprimidos em blocos fixos de **`16` bytes** representando **`28` amostras PCM de 16 bits** (compressão ~`3,5:1`):

```text
Offset   Tamanho   Descrição do Bloco SPU ADPCM (16 bytes)
0x00     1 byte    predict_nr:
                     shift  = byte & 0x0F        (deslocamento: 0..12)
                     filter = (byte >> 4) & 0x07 (índice 0..4 dos coeficientes K0/K1)
0x01     1 byte    flags:
                     bit 0 (0x01) = end flag (fim de amostra / loop end)
                     bit 1 (0x02) = loop repeat
                     bit 2 (0x04) = loop start
                     0x07         = bloco finalizador silencioso/término
0x02..0F 14 bytes  28 nibbles (4 bits signed com sinal estendido via << 12 -> sar shift)
```

Implementado em [`decode_spu_adpcm`](../Tools/common_crash3.py) usando exatamente os coeficientes `XA_K0 = [0, 60, 115, 98, 122]` e `XA_K1 = [0, 0, -52, -55, -60]`:

$$s_n = \text{clamp}_{[-32768,\, 32767]}\!\left(\Delta_n + \frac{K_0[\text{filter}] \cdot s_{n-1} + K_1[\text{filter}] \cdot s_{n-2} + 32}{64}\right)$$

### 2.1 Parsing de Bancos `pBAV` (`.vh`), `pQES` (`.seq` -> `.mid`) e Player Web Audio PS1

- **VAB Header (`parse_vab_header` & Registro `VagAtr` de 32 Bytes):** Assinatura `<4sIIIHHHH` iniciando em `"pBAV"`. A tabela de tamanhos de cada amostra VAG fica em `vag_tbl_off = 32 + 128 * 16 + nprog * 16 * 32`, com cada tamanho multiplicado por `8` bytes (`blk_size * 8`). Verificação cruzada integral provou **`28/28` músicas (`MIDI+VH+VB`) pareadas exatamente byte a byte** entre os `19` bancos `_combined.vb` (`383` VAGs não nulos = `383` arquivos `.wav` em `instruments_inst/`). Dentro de cada `VagAtr` (`32` B), o campo **`vagId` reside no offset `+22` (`0x16`)** (com `389/389` tons válidos nos `19` `.vh`, casando `54.646/55.198 = 99,00%` notas MIDI) e `shift` em `+5` é *unsigned* `0..127` (`lbu v0, 5(v1)` em `SCUS_942.44 @ 0x80058be0`).
- **SEQ -> Standard MIDI File (`psx_seq_to_midi` + Offset `+19`):** Assinatura `"pQES"` com resolução *big-endian* em `+0x08` (`480`), tempo de `3` bytes em `+0x0A..+0x0C`, fórmula de compasso em `+0x0D..+0x0E` e prefixo `uint32 BE` em `+0x0F..+0x12` com o tamanho do corpo quando `19 + body_len <= len(seq) + 4` (caso de todas as `28` faixas `Sn01M..Sn2rM`, cuja stream MIDI real começa em **`+0x13` = byte `19`**).
- **Motor Sintetizador no Navegador ([`web/js/psx_media_engine.js`](../web/js/psx_media_engine.js)):** Decodifica em tempo real os bancos compactos (`adio_bank.bin`, `sdio_bank.bin`, `vab_inst_bank.bin`, `midi_seq_vh_bank.bin` e `cdemo_ch*.xa`), agenda os `16` canais via *lookahead* no Web Audio API respeitando marcadores de loop SPU (`flags & 0x04` / `flags & 0x03 == 0x03`), preserva os `15` blocos de loop único com `flags === 0x07` não-nulo, aplica `VagAtr` (`kmin..kmax`, `center`, `shift` unsigned, `vagId @ +22`), mantém buffer PCM base em `44.100 Hz` (clock SPU, evitando rejeição do navegador para taxas `< 8.000 Hz` como `WAp2A = 6.998 Hz`) e oferece **download individual direto em todas as `974` linhas** sem interromper a reprodução ativa no deck (`exportSpuVagWavBlob`, `exportXaTrackWavBlob`, `exportMidiSongMidBlob` com meta-eventos SMF `00 FF 51 03` Tempo + `00 FF 58 04` Compasso + `FF 2F 00`, e `exportMidiSongWavBlob` via `OfflineAudioContext` estéreo `44.100 Hz` sintetizando a partitura com os bancos VAB/SPU reais do PS1).

### 2.2 Auditoria Forense de Frequências / Taxas de Amostragem em `SCUS_942.44` e `557` Scripts `GOOL`

Como os blocos SPU ADPCM (`ADIO`/`SDIO`) não carregam cabeçalho de taxa de amostragem em `item_00.bin`, a engenharia reversa direta de `SCUS_942.44` e dos `557` scripts `GOOL` determinou a frequência exata de reprodução de cada item no hardware PS1:

| Mecanismo / Endereço MIPS (`SCUS_942.44`) | Responsabilidade e Fórmula Verificada | Resultado Aplicado no Site (`974` Áudios) |
| :--- | :--- | :--- |
| **`AudioInit @ 0x80033050`** / **`0x80015638`** | Inicializa template de voz (`0x8006cf78+30 = 4096`) e multiplicador regional (`0x800690b4 = 4096` NTSC / `4118` PAL) | Base SPU `0x1000` (`4096`) = `44.100 Hz` |
| **`PlaySound @ 0x80033864`** & **`SetSoundAttr @ 0x80033c54` (`case 1`)** | Acionados pelos opcodes GOOL **`0x41`** e **`0x42`**; definem `SpuVoiceAttr.pitch = (u16 * 4096) >> 12`, ou seja $\text{Hz} = \text{pitch} \cdot \frac{44100}{4096}$ | **`331/394` ADIO** recuperados com pitch exato (ex.: `!sp0A = 8.958 Hz`, `1up0A = 9.991 Hz`, `tnt0A = 9.991 Hz`, `WAp2A = 6.998 Hz`); `63` restantes usam a mediana `9.991 Hz` (`0x03a0`) |
| **Player `PartC` (`SPAWN 0x46` sub `44`) & `IntOC` / `TitOC` / `GamOC`** | Define taxa de streaming das falas `SDIO` | **`154/166` SDIO** @ `22.050 Hz` (`0x0800`); **`12/166`** falas de introdução (`S30EO..S3bEO` em `S0000028`) @ `21.167 Hz` (`1966`) |
| **`libsnd note2pitch @ 0x80058bb8`** + tabela **`0x800606dc`** | $f(\text{Hz}) = 44100 \cdot 2^{\frac{\text{note} - \text{center}}{12} + \frac{\text{shift}}{1536}}$ com `shift` *unsigned* (`lbu 5(v1)`) | **`383` INST** na frequência natural (`369` via nota mediana real no `.seq`, `14` via `[kmin..kmax]`, mediana `15.904 Hz` vs `44.100 Hz` anterior) + `28` MIDI lendo `vagId @ +22` |
| **`DRAGON/CDEMO.STR` (`sec[19] coding = 0x01`)** | Modo 4-bit CD-XA Estéreo (`37.800 Hz`, `7.440` setores de áudio) | **`3` faixas CDEMO** @ `37.800 Hz` Estéreo (diferença máxima `0` amostras PCM vs WAV de referência) |

---

## 3. Streaming XA-ADPCM em `DRAGON/CDEMO.STR`

Diferente do SPU (que lê blocos de 16 B da RAM de som), músicas em streaming de CD usam setores **CD-ROM XA Mode 2 Form 2** (`2.324` bytes de payload dentro de setores RAW de `2.352` bytes). No subcabeçalho XA, setores de áudio são filtrados por **`submode & 0x04`** em [`Tools/extract_all_disc_and_nsf.py`](../Tools/extract_all_disc_and_nsf.py).

Cada setor de áudio (`2.324` B) contém **`18` Sound Groups** de **`128` bytes**, cada um dividido em:
- `16` bytes de cabeçalho de parâmetros (`shift`/`filter` para `8` sub-blocos alternados);
- `112` bytes de payload = `28` palavras de 32 bits empacotadas contendo `8` sub-blocos de `28` amostras de 4 bits (`28 L / 28 R` em canais estéreo).

Resultado real verificado de [`cdemo_audio_manifest.json`](../Specs_And_Reports/pc_memory_telemetry.json) (e manifestos do pacote):

| Canal XA (`CDEMO.STR`) | Setores XA | Frames PCM Stereo (`37.800 Hz`) | Duração (segundos) | Arquivo WAV Gerado |
| :--- | ---: | ---: | ---: | :--- |
| **`channel_0`** | `2.135` | `4.304.160` | `113,867 s` | `cdemo_channel_0_stereo_37800hz.wav` |
| **`channel_1`** | `2.444` | `4.927.104` | `130,347 s` | `cdemo_channel_1_stereo_37800hz.wav` |
| **`channel_2`** | `2.861` | `5.767.776` | `152,587 s` | `cdemo_channel_2_stereo_37800hz.wav` |

---

## 4. Conteúdo da Demo Oculta de Spyro (`08_bonus_spyro_demo_dragon`)

O disco norte-americano de *Crash Bandicoot 3: Warped* (`SCUS-94244`) inclui a demo jogável de *Spyro the Dragon* (acessível pelo código secreto `Up, Up, Down, Down, Left, Right, Left, Right, Square` na tela título). Toda a pasta `DRAGON/` foi extraída sem omissões:

- **`SPYRO.EXE` (`spyro_exe_info.json`):** Cabeçalho `"PS-X EXE"` validado com tamanho de arquivo **`393.216` bytes**, endereço inicial **`pc0 = 0x80057aa0`**, **`gp0 = 0x00000000`**, carregamento em RAM em **`t_addr = 0x80010000`** e segmento `.text`/`.data` de **`t_size = 0x0005f800`** (`391.168` bytes).
- **`WAD.WAD` (`wad_slots/`):** Contêiner da Insomniac Games indexado por tabela inicial de **`2.048` bytes** contendo **12 slots ativos** populados (índices `00..07`, `12`, `13`, `16` e `17`: `slot_00.bin` .. `slot_17.bin`), com desempacotamento adicional de sub-WADs detectado em [`Tools/extract_all_disc_and_nsf.py`](../Tools/extract_all_disc_and_nsf.py).

---

## 5. Auditoria Forense de Vídeos & Engenharia Reversa Completa do Codec `VIDO` (`S0/WARPSCUS.BIN`)

### 5.1 Prova Forense sobre `CDEMO.STR` e Vídeos MDEC
Uma varredura em todos os `22.888` setores de `DRAGON/CDEMO_raw2352.STR` (`53.832.576` bytes) provou que o disco de *Crash Bandicoot 3: Warped (USA)* possui **`0` setores MDEC** (assinatura `0x80010160` inexistente; `mdec_hits = 0`):
- **`7.440` setores** (`submode & 0x04`): exclusivamente áudio estéreo CD-XA em `3` canais (`2.135 + 2.444 + 2.861`).
- **`15.448` setores** (`! (submode & 0x04)`): setores de preenchimento repetitivo/controle (todos os `15.448` contêm apenas 2 assinaturas estáticas). Todas as cutscenes do jogo são renderizadas em tempo real pela GPU + modelos 3D (`TGEO`/`SVTX`).

### 5.2 Desmontagem MIPS R3000A do Decoder `VIDO` em `S0/WARPSCUS.BIN`
Os únicos vídeos pré-compactados nativos do jogo são os **`27` streams `VIDO`** (em `S0000002` e `S000003C`). Pela tabela `ENTRY_TYPE_NAMES` em `SCUS_942.44+0x4c498` (`type 21 VIDO`), os ponteiros `0x8006f64c` e `0x8006f780` caem no módulo dinâmico **`S0/WARPSCUS.BIN`** (`14.336` bytes), cujo endereço exato de carga em RAM foi identificado como **`0x8006ea78`** (pares de prólogos com delta exato `0x0d08 - 0x0bd4 = 0x134`):

| Função MIPS (`VRAM`) | Offset em `WARPSCUS.BIN` | Responsabilidade no Codec `VIDO` |
| :--- | :---: | :--- |
| **`0x8006f64c` / `0x8006f780`** | `+0x0bd4` / `+0x0d08` | Inicialização e liberação do ring buffer de vídeo na RAM do Warp Room |
| **`0x8006eed0`** | `+0x0458` | Dispatcher de itens: bits `[7..6]` (`1`=paleta `ABGR1555`, `2`=quadro), `[5..3]` (`dmode` `0`=cru, `1`=delta por bitmask), `[2..0]` (`cmode`) |
| **`0x8006f7e0`** | `+0x0d68` | **Descompressor RLE (`cmode == 2`, opcode `0x82`)** |
| **`0x8006f8a8`** | `+0x0e30` | **Descompressor Split LZSS 4096-byte ring (`cmode == 3`, opcode `0x83`)**: cabeçalho BE com tamanho dos flags seguido pelo stream de flags + tokens/literais |
| **`0x8006f118`** | `+0x06a0` | **Aplicador de Delta Bitmask (`dmode == 1`, opcode `0x8a`)**: atualiza apenas pixels marcados em máscara normal ou transposta por colunas de 8 pixels (`it[1] & 8`) |

Resultado validado bit a bit sobre **`27/27` entradas (`213` quadros totais, `0` erros)** em [`Tools/build_web_audio_video_banks.py`](../Tools/build_web_audio_video_banks.py) e no decodificador JavaScript em [`web/js/psx_media_engine.js`](../web/js/psx_media_engine.js):
- **`bseiD` (`S000003C`):** faixa de efeitos `512×8`, `32` quadros.
- **`ic12D` / `ic22D` (`S0000002`):** ícones `64×64` animados em `19` e `18` quadros.
- **`w102D` .. `w632D` (`S0000002`):** `24` quadrantes `64×64` × `6` quadros que formam, costurados `2×2`, os **`6` portais completos `128×128`** das salas do Time Twister (com idênticas paletas nos 4 quadrantes por sala e continuidade de borda comprovada).
- **Saídas WebM VP8 (`web/assets/media/video/`):** `vido_warp_rooms_master.webm` (`2.708.750` B), `vido_icons_and_banner.webm` (`1.744.069` B) e `crash3_3d_realtime_cutscene_showcase.webm` (`1.281.523` B — renderizando animações 3D `SVTX` reais).
