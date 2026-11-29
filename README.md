<div align="center">

# Crash Bandicoot 3: Warped (PSX) — Engenharia Reversa Completa & Skatista para *Tony Hawk's Pro Skater 2*

[![Showcase Web Online](https://img.shields.io/badge/WEB_SHOWCASE-GitHub_Pages-ff7a00?style=for-the-badge&logo=githubpages&logoColor=white)](https://wagnerxoliveira.github.io/Crash_Bandicoot_3_Warped_PSX_Reverse_Engineering_THPS2/)
[![Auditoria](https://img.shields.io/badge/Auditoria_Cirúrgica-15%2F15_PASS-22c55e?style=for-the-badge)](#su%C3%ADte-de-testes-1515-pass)
[![Projeto Irmão THPS2](https://img.shields.io/badge/Projeto_Destino-THPS2_Mod_PSX-0ea5e9?style=for-the-badge&logo=github)](https://github.com/WagnerxOliveira/Tony_Hawk-s_Pro_Skater_2_Mod_PSX)
[![Plataforma](https://img.shields.io/badge/Alvo-PS1_SCUS--94244_%E2%86%92_THPS2-8b5cf6?style=for-the-badge)](#)

**Extração completa em sala limpa de todo o disco *Crash Bandicoot: Warped (USA)* (`SCUS-94244`) + reconstrução cirúrgica do personagem Crash com `18` ossos, `16` partes rígidas soldadas, `145` costuras, texturas `.TIM` `4bpp/8bpp`, `89` animações e `79` SFX prontos para o *Tony Hawk's Pro Skater 2* — acompanhado por radiografia real da memória do PC (`Win32 psapi` + `tracemalloc`).**

[**Abrir Página Web Interativa Completa (GitHub Pages)**](https://wagnerxoliveira.github.io/Crash_Bandicoot_3_Warped_PSX_Reverse_Engineering_THPS2/) · [**História e Engenharia**](HISTORIA_E_ENGENHARIA_DO_PROJETO.md) · [**Índice de Finalidade de Cada Arquivo**](Docs/00_INDICE_E_FINALIDADE_DOS_ARQUIVOS.md) · [**Radiografia da Memória do PC**](Docs/07_RADIOGRAFIA_MEMORIA_PC_VS_PS1.md)

</div>

---

## Capturas Reais dos Ativos Extraídos e Renderizados

<p align="center">
  <img src="web/assets/images/01_crash_turntable_textured.png" width="49%" alt="Crash Cr10G TurnTable Texturizado" />
  <img src="web/assets/images/04_crash_thps2_tricks_preview.png" width="49%" alt="Crash executando manobras no rig THPS2" />
</p>
<p align="center">
  <img src="web/assets/images/07_worlds_wgeo_gallery_a.png" width="49%" alt="Cenários WGEO reconstruídos diretamente do PS1" />
  <img src="web/assets/images/10_psx_tim_and_color0_bug_comparison.png" width="49%" alt="Comparação visual de correção do bug COLOR_0 e paletas TIM" />
</p>

> Veja todas as **12 pranchas em alta resolução**, além do inspetor interativo dos 18 ossos e o simulador de memória do PC na [**Página Web Showcase**](https://wagnerxoliveira.github.io/Crash_Bandicoot_3_Warped_PSX_Reverse_Engineering_THPS2/).

---

## Resumo Executivo dos Números Reais Extraídos

| Métrica | Valor Verificado em Disco | Referência Técnica |
| :--- | :---: | :--- |
| **Disco Fonte PS1 (`MODE2/2352`)** | `285.130.608` B (`121.229` setores / `91` arquivos ISO) | [`Docs/01`](Docs/01_DISCO_ISO9660_SETORES_E_EXECUTAVEL_SCUS94244.md) |
| **Contêineres Naughty Dog** | `42` `.NSF` · `2.282` chunks (`64 KiB`) · `14.778` entries (`21` tipos) | [`Docs/02`](Docs/02_FORMATO_NSD_NSF_CHUNKS_E_EIDS.md) |
| **VRAM & Texturas PS1** | `122` páginas `TPAG` únicas · `5.927` folhas paletizadas decodificadas | [`Docs/03`](Docs/03_TEXTURAS_TPAG_VRAM_CLUT_E_TIM_PSX.md) |
| **Geometria 3D & Fases** | `1.042` modelos `TGEO` · `445` chunks `WGEO` · `34` cenários combinados | [`Docs/04`](Docs/04_GEOMETRIA_3D_TGEO_SVTX_E_MUNDOS_WGEO.md) |
| **Áudio Completo & Demo Oculta** | `394` ADIO + `166` SDIO + `76` INST + `28` MIDI + Demo *Spyro* (`3` WAVs XA + `12` WAD slots) | [`Docs/05`](Docs/05_AUDIO_SPU_ADPCM_XA_MIDI_E_DEMO_SPYRO.md) |
| **Rig Skatista Crash (`Cr10G`)** | `305` verts / `574` tris · `18` ossos · `16` partes (`max=138 <= 255`) · `145` pares de costura | [`Docs/06`](Docs/06_PIPELINE_CRASH_SKATISTA_THPS2_RIGGING_E_COSTURAS.md) |
| **Animações, Variantes & SFX Crash** | `89` animações `SVTX` `.glb` · `35` variantes Crash · `79` SFX `.wav` (`22.050 Hz` mono) | [`Specs_And_Reports/05`](Specs_And_Reports/05_ANIMACOES_CR10G_E_VARIANTES_CRASH.txt) |
| **Auditoria Independente (CWD Externo)** | `15/15 PASS` sobre `215.902` arquivos (`1.883,18 MB` locais verificados) | [`Docs/08`](Docs/08_AUDITORIA_BUGS_CORRIGIDOS_E_15_TESTES.md) |

---

## Pipeline de Engenharia Reversa

```mermaid
flowchart LR
    A["Imagem BIN/CUE MODE2 2352"] --> B["Estagio 1: ISO 9660 + SCUS_942.44 + 42 NSF (14.778 entries)"]
    B --> C["Estagio 2: 122 TPAG VRAM + SPU/XA Audio + GOOL/ZDAT"]
    C --> D["Estagio 3: 1042 TGEO + 445 WGEO + 34 Mundos GLB/OBJ"]
    D --> E["Estagio 4: Crash Skater THPS2 (18 Ossos, 16 Partes, TIM, DAE/GLB)"]
    E --> F["Estagio 5 & 6: Docs .txt + Auditoria 15/15 PASS + Telemetria Win32"]
```

---

## Radiografia Real da Memória do PC vs PlayStation 1

Enquanto o PS1 original operava com limites rígidos fixos (`2.097.152` B de RAM principal, `1.048.576` B de VRAM e `1.024` B de Scratchpad do GTE), nossa instrumentação no Windows ([`Specs_And_Reports/pc_memory_telemetry.json`](Specs_And_Reports/pc_memory_telemetry.json)) registrou exatamente como cada operação atravessa o **Windows System File Cache (NTFS)**, **`pymalloc`**, **C-Heap zero-copy (`NumPy`)**, **`VirtualAlloc` / Page Faults**, **L1d/L2/L3** e **VRAM da GPU**:

- **Encerramento do processo instrumentado:** Working Set = **`71.475.200` B** (`68,16 MiB` / pico **`76.922.880` B**), Private Bytes = **`263.204.864` B**, Page Faults = **`44.418`**.
- **Buffer GPU contíguo do skatista Crash (`Cr10G`):** `103.320` B (`1.722` corners = POS `f32` + NORMAL `f32` + UV `f32` + JOINTS `u16` + WEIGHTS `f32` + `u32` índices), animado por `18` matrizes `4×4` (`1.152` B em L1d).
- **Por que o PS1 não tem Z-Buffer de software:** O rasterizador de software `480×520 float64` consome **`1.996.800` B** apenas no Z-Buffer + **`748.800` B** no framebuffer RGB (`2.745.600` B combinados — **maior que toda a RAM principal de `2,00 MiB` do console**).

Leia a análise completa com tabelas de todos os 9 estágios medidos em [**`Docs/07_RADIOGRAFIA_MEMORIA_PC_VS_PS1.md`**](Docs/07_RADIOGRAFIA_MEMORIA_PC_VS_PS1.md).

---

## Estrutura do Repositório e Finalidade de Cada Pasta

| Diretório / Arquivo | Finalidade |
| :--- | :--- |
| [**`Docs/`**](Docs/00_INDICE_E_FINALIDADE_DOS_ARQUIVOS.md) | Série técnica completa (`00_` a `09_`) documentando disco ISO, formato NSD/NSF, VRAM/TIM, TGEO/WGEO, áudio SPU/XA/Spyro, rig THPS2, memória do PC, auditoria de bugs/testes e reprodutibilidade. |
| [**`Tools/`**](Tools/) | Todos os `10` scripts Python portáveis e reproduzíveis responsáveis pela extração, rigging THPS2, Blender Z-up, telemetria Win32, auditoria `15/15 PASS` e geração dos bancos multimídia web. |
| [**`Specs_And_Reports/`**](Specs_And_Reports/) | Todos os `17` relatórios técnicos (`.txt`, `.md`, `.json`) contendo hierarquia dos 18 ossos, retargeting THPS2/THUG/Mixamo/Unity/Unreal, `145` costuras, `.gitignore` recomendado e telemetria real Win32. |
| [**`web/`**](web/) + [**`index.html`**](index.html) | Aplicação Web showcase (HTML/CSS/JS puro) no GitHub Pages com visualizador 3D/memória, **`974` áudios reproduzíveis** (`VAB/SEQ`, `ADIO`, `SDIO`, `INST`, `CD-XA`), **`27` streams `VIDO` decodificados via `WARPSCUS.BIN`** + `3` vídeos `.webm` e `12` pranchas PNG. |

> Consulte [`Docs/00_INDICE_E_FINALIDADE_DOS_ARQUIVOS.md`](Docs/00_INDICE_E_FINALIDADE_DOS_ARQUIVOS.md) para ver a lista individual de cada arquivo `.py`, `.md`, `.txt`, `.json` e `.png` e sua respectiva finalidade.

---

## Suíte de Testes (`15/15 PASS`)

Todos os testes em [`Tools/verify_bundle_integrity.py`](Tools/verify_bundle_integrity.py) foram executados a partir de diretório externo (`executed_from_external_cwd: true`) e aprovaram sem erros (`summary: "15/15 PASS"`), cobrindo portabilidade sem caminhos absolutos (`T01`), segurança NTFS `MAX_PATH` (`T02`), todos os `91` ISO + `42` NSFs (`T03`), todos os `1.042` `TGEO` + `445` `WGEO` (`T05`), rig THPS2 (`T06`–`T09`), `.TIM` round-trip (`T10`), `89` animações + `35` variantes (`T12`), `79` WAVs (`T13`) e compilação/dry-run Blender Z-up (`T14`). Relatório completo em [`Docs/08_AUDITORIA_BUGS_CORRIGIDOS_E_15_TESTES.md`](Docs/08_AUDITORIA_BUGS_CORRIGIDOS_E_15_TESTES.md).

---

## Aviso Legal & Direitos Autorais

Este repositório contém **apenas ferramentas de engenharia reversa em código aberto (MIT), documentação técnica, telemetria e imagens demonstrativas**. Nenhum arquivo binário proprietário do jogo original (`.bin`, `.cue`, `.nsf`, `.nsd`, executáveis `.EXE` originais ou modelos/áudios brutos extraídos) é redistribuído neste repositório. Consulte [`Docs/09_GUIA_USO_REPRODUCIBILIDADE_E_LEGALIDADE.md`](Docs/09_GUIA_USO_REPRODUCIBILIDADE_E_LEGALIDADE.md) e [`LICENSE`](LICENSE).
