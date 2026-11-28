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

### 2.1 Parsing de Bancos `pBAV` (`.vh`) e `pQES` (`.seq` -> `.mid`)

- **VAB Header (`parse_vab_header`):** Assinatura `<4sIIIHHHH` iniciando em `"pBAV"`. A tabela de tamanhos de cada amostra VAG fica em `vag_tbl_off = 32 + 128 * 16 + nprog * 16 * 32`, com cada tamanho multiplicado por `8` bytes (`blk_size * 8`). Quando um `.vb` não tem `.vh` pareado na entrada `INST`, [`Tools/extract_textures_audio_misc.py`](../Tools/extract_textures_audio_misc.py) fatiou o fluxo pelo marcador SPU `flags & 0x01` (bloco de término).
- **SEQ -> Standard MIDI File (`psx_seq_to_midi`):** Assinatura `"pQES"` com resolução *big-endian* em `+0x08`, tempo de `3` bytes em `+0x0A..+0x0C`, fórmula de compasso em `+0x0D..+0x0E` e stream MIDI a partir do offset `+0x0F`, encapsulado em cabeçalho padrão `MThd` Formato `0` + chunk `MTrk`.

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
