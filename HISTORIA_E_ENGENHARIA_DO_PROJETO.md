# História e Engenharia do Projeto: Do CD-ROM PS1 (`SCUS-94244`) ao Skatista no *Tony Hawk's Pro Skater 2*

Este documento narra a arquitetura de engenharia reversa executada passo a passo neste projeto — partindo de uma imagem binária bruta de CD-ROM do PlayStation 1 até a reconstrução completa de todos os arquivos de *Crash Bandicoot 3: Warped* e a preparação cirúrgica do personagem **Crash Bandicoot** para ser jogável dentro de *Tony Hawk's Pro Skater 2* (integrado ao projeto irmão [`Tony_Hawk-s_Pro_Skater_2_Mod_PSX`](https://github.com/WagnerxOliveira/Tony_Hawk-s_Pro_Skater_2_Mod_PSX)).

---

## Ato I — Anatomia do Disco Físico e Superação da Arquitetura Proprietária

Um CD-ROM de PlayStation 1 não armazena apenas arquivos soltos de 2.048 bytes: cada setor físico RAW no `.bin` ocupa **`2.352` bytes** (`12` B sync + `4` B header MSF + `8` B subheader XA + **`2.048` B** em Mode 2 Form 1 ou **`2.324` B** em Mode 2 Form 2 + ECC/EDC).

Embora o sistema ISO-9660 exponha **`91` arquivos** no disco — incluindo a demo secreta de *Spyro the Dragon* escondida em `DRAGON/` (`SPYRO.EXE`, `WAD.WAD` com `12` slots populados e `CDEMO.STR` em XA-ADPCM estéreo) —, a real riqueza de *Crash Bandicoot 3: Warped* mora dentro de **`42` contêineres `.NSF`** indexados por `.NSD`. Ao aplicar engenharia reversa sobre o decodificador proprietário da Naughty Dog (`EID_CHARSET` localizado em `0x4c458` no executável `SCUS_942.44`), reconstruímos integralmente **`2.282` chunks de 64 KiB** e **`14.778` entries** classificadas em `21` tipos (`TGEO`, `SVTX`, `WGEO`, `TPAG`, `ADIO`, `SDIO`, `INST`, `MIDI`, `GOOL`, `ZDAT`, `SLST`, `VCOL`, `RAWD`, `PBAK`, `VIDO`, etc.).

---

## Ato II — Decodificação de Mídia, Áudio e Geometria em Massa

1. **VRAM e Texturas (`122` TPAG / `5.927` folhas):** Mapeamento completo das páginas de `64 KiB` da VRAM do PS1, reconstrução de pixels `4bpp`/`8bpp`/`16bpp` via `CLUT ABGR1555` e resolução de problemas de cor transparente `color0` e `COLOR_0` em shaders modernos.
2. **Áudio Completo (`ADIO`, `SDIO`, `INST`, `MIDI`, `CDEMO.STR`):** Implementação fiel dos preditores IIR 4-bit SPU ADPCM (`XA_K0`/`XA_K1`), extração de bancos `pBAV` (`.vh`/`.vb`) e conversão de `28` sequências `pQES` para Standard MIDI File (`.mid`), além de `3` trilhas estéreo `37.800 Hz` da demo *Spyro*.
3. **Geometria Total do Jogo (`1.042` `TGEO` + `445` `WGEO` + `34` fases combinadas):** Exportação integral de modelos de personagens/objetos e chunks de fases em GLB/OBJ prontos para inspeção 3D sem sobre-exposição `COLOR_0`.

---

## Ato III — Engenharia Cirúrgica do Skatista Crash para o THPS2

Para que o Crash execute manobras completas no *Tony Hawk's Pro Skater 2* sem defeitos visuais:

- Mapeamos o modelo canônico **`Cr10G`** (`305` vértices brutos, `574` triângulos) em um **esqueleto compatível de `18` ossos** (`root`, `pelvis`, `stomach`, `torso`, `head`, braços/mãos L/R, pernas/pés L/R e `board`).
- Criamos saídas tanto em **A-Pose** quanto em **T-Pose calibrada** em múltiplas escalas (`1,70 m`, `1,15 m` canônico e `~70 in` THPS2 nativo), nos formatos `.glb`, `.gltf`, COLLADA `.dae`, `.obj` e `.fbx` via script `bpy` com conversão `(px, -pz, py)`.
- Soldamos duplicatas de UV para respeitar o **teto físico `uint8` (`<= 255` vértices)** por nó no PS1 — obtendo pico de **`138` vértices** na cabeça, zero rasgos de malha (`145` pares de costura com tolerância `1,41e-06 m`) e retrocompatibilidade dupla de textura (`RGBA 512/256/128`, `BMP/TGA 256 cores` e binários PlayStation `.TIM` `8bpp` e `4bpp`).

---

## Ato IV — Radiografia da Memória do PC & Portabilidade Comprovada (`15/15 PASS`)

Para entender não apenas o formato estático, mas **tudo o que acontece na memória do computador** ao processar esses dados, instrumentamos um benchmark real de ponta a ponta combinando `tracemalloc` (heap Python `pymalloc`) e `psapi!GetProcessMemoryInfo` (Win32 kernel `WorkingSetSize`, `Private Bytes` e `PageFaults`), revelando a física real por trás da conversão de `2 MiB` de PS1 para buffers x86-64/PCIe modernos. Por fim, a suíte `verify_bundle_integrity.py` auditou `215.902` arquivos fora do diretório raiz com resultado **`15/15 PASS`**.
