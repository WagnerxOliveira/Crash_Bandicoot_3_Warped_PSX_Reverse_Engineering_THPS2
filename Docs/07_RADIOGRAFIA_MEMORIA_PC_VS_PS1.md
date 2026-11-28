# Radiografia da Memória do PC vs Hardware Original do PlayStation 1

> **Finalidade deste documento:** Explicar cirurgicamente, em nível de sistema operacional, barramentos de hardware, alocadores de heap e estruturas binárias, **tudo o que acontece na memória do PC** desde a leitura dos arquivos `.bin` do disco até a renderização WebGL/rasterização e exportação do skatista Crash para *Tony Hawk's Pro Skater 2* — contrastando cada etapa com as restrições físicas do **Sony PlayStation 1 (PS1 / PSX)**. Todos os números de telemetria abaixo foram medidos em execução real no Windows pelo script [`Tools/generate_web_gallery_and_telemetry.py`](../Tools/generate_web_gallery_and_telemetry.py) e gravados em [`Specs_And_Reports/pc_memory_telemetry.json`](../Specs_And_Reports/pc_memory_telemetry.json).

---

## 1. Visão Comparativa de Arquitetura: PS1 vs PC Moderno

No console original de 1998, a Naughty Dog projetou o motor de *Crash Bandicoot 3: Warped* (`SCUS-94244`) sob orçamentos de memória extremamente rígidos e sem memória virtual (`MMU` de paginação para swap em disco). No PC de engenharia reversa, o mesmo fluxo atravessa múltiplas camadas de abstração do kernel do Windows, memória virtual paginada, cache de arquivos NTFS, hierarquia de caches da CPU x86-64, dois heapes distintos (**`pymalloc`** em Python e **C-Heap / `VirtualAlloc`** via NumPy) e transferência por barramento **PCIe** para a VRAM da GPU.

| Domínio / Recurso | PlayStation 1 (`SCUS-94244`) | Pipeline no PC (Telemetria Real Medida) | Impacto na Engenharia Reversa |
| :--- | :--- | :--- | :--- |
| **RAM Principal** | `2.097.152` bytes (`2,00 MiB`) físicos | Espaço virtual 64-bit; processo encerrou em `71.475.200` B (`68,16 MiB` Working Set; pico `76.922.880` B; `263.204.864` B Private Bytes) | No PC podemos indexar todos os `42` `.NSF` (`14.778` entries) de uma vez sem streaming por chunk |
| **Memória de Vídeo (VRAM)** | `1.048.576` bytes (`1,00 MiB`) `1024×512 × 16-bit`, sem Z-Buffer de hardware | Texturas RGBA `8-bit/canal` em RAM + upload PCIe para GPU (`VBO/IBO` + atlas `512×512`) | Um único atlas `512×512 RGBA8` no PC consome `1.048.576` B — exatamente o tamanho de **toda a VRAM** do PS1 |
| **Áudio RAM (SPU)** | `524.288` bytes (`512 KiB`) dedicados ao SPU ADPCM 4-bit | Decodificação direta para `PCM int16` em RAM do sistema + driver WASAPI/WAV | `512` blocos ADPCM (`8.192` B) viram `14.336` amostras `int16` (`28.672` B) em `107,341 ms` |
| **Scratchpad / Cache Rápida** | `1.024` bytes (`1 KiB`) mapeados em endereço fixo para matrizes do `GTE` | Caches coerentes `L1d` / `L2` / `L3` da CPU x86-64 alimentando vetores AVX/SSE do NumPy | Operações de *Linear Blend Skinning* (305 vértices, 18 matrizes `4×4`) cabem integralmente em `L1d` |
| **Paginação / Swap** | Inexistente (acesso físico direto; estouro trava o console) | Paginação por demanda em blocos de `4 KiB` (`44.418` *page faults* suaves/hard ao longo do processo) | O Windows compromete páginas virtuais (`VirtualAlloc`) e só mapeia molduras físicas na primeira escrita |
| **Unidade de Mídia / I/O** | Drive CD-ROM 2× (`300 KiB/s`), setores de `2.352` bytes via DMA direto | SSD NVMe + *Windows System File Cache* (NTFS) + `mmap`/I/O em blocos de página | `256` setores RAW (`602 KB`) são lidos e parseados em `6,025 ms` no PC |

---

## 2. Fluxo Completo na Memória do PC (Do Disco `.bin` ao Frame na Tela)

```mermaid
flowchart TD
    DISK["1. Disco / SSD NVMe (.bin 2352 B/setor + JSONs)"] -->|"DMA NVMe -> NTFS File Cache (Kernel RAM)"| SYSCALL["2. Kernel I/O ReadFile -> Buffer Python bytes"]
    SYSCALL -->|"Parse binario e fatiamento em memoria"| PYHEAP["3A. Heap Python pymalloc (objetos PyObject, dicts, listas)"]
    SYSCALL -->|"np.frombuffer zero-copy (view sem copia)"| CHEAP["3B. C-Heap / VirtualAlloc (arrays contiguos NumPy f32/f64/u16)"]
    PYHEAP -->|"Construcao de tabelas TGEO/SVTX/WGEO e JSON"| SKIN["4. CPU L1/L2/L3: FK 18 Ossos + IBM + LBS Skinning"]
    CHEAP --> SKIN
    SKIN -->|"Rasterizacao CPU (Stage 5) OU Upload PCIe"| ZBUF["5A. Software Z-Buffer float64 (1.996.800 B) + Framebuffer RGB (748.800 B)"]
    SKIN -->|"Upload glTF/GLB via Driver (WebGL / Blender)"| GPU["5B. VRAM da GPU: VBO/IBO (103.320 B) + Atlas RGBA (1.048.576 B)"]
```

### 2.1 Camada 1 — Kernel do Windows, NTFS File Cache e Memória Virtual (`VirtualAlloc` / Page Faults)

Quando os scripts em [`Tools/`](../Tools/) abrem `Crash Bandicoot - Warped (USA).bin` ou os arquivos binários extraídos (`Cr10G`, `TPAG`, `WGEO`):

1. **Chamada de sistema (`NtReadFile`)**: O CPython chama a API Win32/CRT para leitura sequencial. O controlador **NVMe** transfere blocos por DMA para o **Windows System File Cache** (páginas gerenciadas pelo Kernel em RAM física antes mesmo de entrar no espaço de endereçamento do processo Python).
2. **Reserva vs Commit na Memória Virtual**: Quando o processo solicita buffers grandes (ex.: índice JSON com `14.778` entries ou arrays do rasterizador NumPy), o alocador C (`ucrtbase!malloc` / `VirtualAlloc`) reserva intervalos no espaço virtual de 64 bits. Isso aumenta **`Private Bytes`** (`263.204.864` B ao final do processo medido), mas a RAM física só é associada no momento em que a CPU toca cada página de `4 KiB`.
3. **Soft & Hard Page Faults**: O primeiro acesso de leitura/escrita em uma página recém-comprometida dispara uma exceção de página (*page fault*), contabilizada em **`PROCESS_MEMORY_COUNTERS_EX.PageFaultCount`** (`44.418` faltas totais registradas no processo). Como os dados cabem com folga na RAM do PC, a imensa maioria são *soft page faults* (mapeamento instantâneo de moldura já residente no kernel/zero-page pool) em vez de leitura física em pagefile.

### 2.2 Camada 2 — Dois Mundos de Alocação no CPython: `pymalloc` vs C-Heap (`zero-copy`)

O processo Python convive simultaneamente com dois gerenciadores de memória completamente distintos:

- **Heap gerenciado do Python (`pymalloc` + `PyObject`)**: Usado para dicionários (`manifest.json`), strings de EID (`Cr10G`, `9__aW`), listas de triângulos e nós AST durante o parse JSON. Cada `float` em lista Python não ocupa 8 bytes isolados: um `PyFloatObject` possui cabeçalho `PyObject` (contador de referências + ponteiro `PyTypeObject*`) mais o `double` IEEE-754 e o ponteiro de 8 bytes dentro da `PyListObject`. Esse custo explica por que o **pico rastreado pelo `tracemalloc`** ao carregar `14.778` entries do `nsf_index.json` chega a **`21.821.282` B** (`~20,8 MiB`), mesmo depois de apenas **`14.043` B** permanecerem retidos após a destruição das estruturas temporárias (*refcount* chegando a zero).
- **C-Heap contíguo do NumPy (`np.frombuffer` zero-copy)**: Ao decodificar páginas `TPAG` (`65.536` bytes exatamente) ou buffers de vértices/matrizes, funções baseadas em `np.frombuffer(tpag_bytes, ...)` apontam diretamente para o buffer bruto de bytes sem duplicar os pixels em objetos Python. Ao expandir cores indexadas PS1 (`CLUT ABGR1555`) para texturas `RGBA8` ou ao alocar o atlas `512×512×4`, o NumPy aloca um bloco único linear de **`1.048.576` B** no heap nativo em C — ideal para varredura sequencial (*cache prefetching*) nos níveis **L1d / L2 / L3** da CPU.

---

## 3. Radiografia Passo a Passo com Telemetria Real Medida

O script [`Tools/generate_web_gallery_and_telemetry.py`](../Tools/generate_web_gallery_and_telemetry.py) instrumentou cada estágio com **dois sensores independentes**:
1. **`tracemalloc`**: Mede alocações rastreadas pelo alocador do Python (`heap_retained_bytes` após o estágio e `heap_peak_bytes` durante picos temporários).
2. **Win32 `psapi!GetProcessMemoryInfo`**: Lê diretamente do kernel do Windows o `WorkingSetSize` (RAM física mapeada no processo), `PagefileUsage` (`Private Bytes`) e `PageFaultCount`.

| Estágio Medido | Tempo (ms) | `tracemalloc` Retido (B) | `tracemalloc` Pico (B) | Delta Working Set Win32 (B) | Page Faults | O que acontece na memória |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| **Stage 1:** ISO 9660 + 256 Setores `MODE2/2352` (`602 KB`) | `6,025` | `38.173` | `771.809` | `+32.768` (`34.582.528 -> 34.615.296`) | `190` | Leitura RAW do disco em setores de `2.352` B; PVD `0x8000` (setor 16, salto `0x9318` em Mode 2 Form 1) e árvore ISO-9660. |
| **Stage 1B:** Index JSON `42` NSFs / `14.778` Entries | `385,355` | `14.043` | `21.821.282` | `+1.871.872` | `17.363` | Construção transitória da árvore de dicionários Python em `pymalloc`; após sumarizar, o GC/refcount libera `~21,8 MB` mantendo apenas o índice resumido. |
| **Stage 2:** `TPAG` `64 KB` Zero-Copy + CLUT `ABGR1555 -> RGBA` | `2,025` | `334.171` | `761.081` | `+2.052.096` | `502` | Página `65.536` B da VRAM fatiada sem cópia; expansão de 16 bits PS1 (com correção `color0`/não-preto) para matriz `RGBA8`. |
| **Stage 2B:** Decoder SPU ADPCM (`512` blocos -> `int16` PCM) | `107,341` | `7.774` | `308.256` | `+311.296` | `76` | Loop por `512` blocos de `16` B (`8.192` B); predição IIR 2ª ordem em `int32` com *clamping* `[-32768, 32767]` e saída PCM `16-bit`. |
| **Stage 3A:** Bitstream `TGEO`+`SVTX` `Cr10G` (`305` verts / `574` tris) | `45,262` | `624.404` | `632.773` | `+1.105.920` | `270` | Desempacotamento de coordenadas `fixed-point` (`+0x18` SVTX), triângulos, quads (`2` tris) e referências CLUT/UV de página `TPAG`. |
| **Stage 3B:** Baking Atlas `512×512` RGBA (`1,0 MB` pixels) | `301,221` | `1.305.387` | `2.341.035` | `+1.445.888` | `626` | Empacotamento de folhas retangulares em canvas `512×512×4 = 1.048.576` B no heap + geração de UV normalizado `[0, 1]`. |
| **Stage 3C:** Decode `WGEO` `9__aW` (`52 KB` chunk) | `373,898` | `3.524.836` | `3.540.618` | `+3.485.696` | `2.275` | Expansão do chunk compacto de geometria de cenário PS1 para listas de vértices com cor por vértice e faces texturizadas na RAM do PC. |
| **Stage 4:** FK `18` Ossos + IBM + LBS Skinning (`305` verts) | `11,966` | `11.344` | `13.136` | `+143.360` (`Private +33.619.968`) | `35` | Multiplicação hierárquica de `18` matrizes `4×4` (`1.152` B total -> residem 100% em L1d) e transformação dos `305` vértices (`7.320` B em `f64`). O salto em *Private Bytes* vem do commit de arenas do runtime NumPy/C. |
| **Stage 5:** Rasterizador Software Z-Buffer (`480×520 float64`) | `1.044,689` | `14.568` | `3.305.852` | `+2.445.312` | `1.088` | Alocação dos dois buffers de imagem (`1.996.800` B de `zbuffer float64` + `748.800` B de `framebuffer RGB`), rasterização baricêntrica por triângulo na CPU e liberação quase total ao salvar o PNG. |

> **Observação cirúrgica sobre o Stage 4 (`win32_private_delta_bytes = 33.619.968`):** Mesmo quando o trabalho matemático do *skinning* usa apenas `11.344` B no heap Python e `1.152` B para as `18` matrizes `4×4 float32`, o primeiro disparo de rotinas pesadas de álgebra linear/vetorização faz o runtime nativo reservar/cometer segmentos virtuais de memória privada (`~32,06 MiB`) — algo completamente invisível olhando apenas para `tracemalloc`, mas imediatamente exposto pela telemetria Win32 `GetProcessMemoryInfo`.

---

## 4. Anatomia Exata dos Footprints Binários (Em Bytes)

Do arquivo [`Specs_And_Reports/pc_memory_telemetry.json`](../Specs_And_Reports/pc_memory_telemetry.json), seção `exact_struct_footprints_bytes`:

```mermaid
flowchart LR
    subgraph PS1["Hardware PS1 (Limites Fisicos Fixos)"]
        SPAD["Scratchpad GTE: 1.024 B"]
        SPURAM["SPU RAM Audio: 524.288 B"]
        PSXVRAM["VRAM PS1: 1.048.576 B"]
        PSXRAM["RAM Principal PS1: 2.097.152 B"]
    end
    subgraph PC["Estruturas do Crash THPS2 no PC (Cr10G)"]
        BONES["18 Matrizes Bone 4x4 f32: 1.152 B"]
        VERTS["305 Vertices f64: 7.320 B"]
        VBOIBO["VBO+IBO Completos (1722 corners): 103.320 B"]
        ATLAS["Atlas RGBA 512x512: 1.048.576 B"]
        SWFB["Software Framebuffer 480x520 RGB: 748.800 B"]
        SWZB["Software Z-Buffer 480x520 f64: 1.996.800 B"]
    end
    PS1 --- PC
```

Detalhamento campo a campo do `VBO`/`IBO` exportado para o skatista Crash (`Cr10G`, `305` vértices brutos e `574` triângulos = `1.722` *face-corners* desdobrados para suportar descontinuidades de UV/normal sem compartilhamento indevido):

1. `cr10g_1722_corner_pos_f32_bytes`: **`20.664` B** (`1.722 × 3 floats × 4 B`)
2. `cr10g_1722_normals_f32_bytes`: **`20.664` B** (`1.722 × 3 floats × 4 B`)
3. `cr10g_1722_uv_f32_bytes`: **`13.776` B** (`1.722 × 2 floats × 4 B`)
4. `cr10g_1722_joints_u16_bytes`: **`13.776` B** (`1.722 × 4 uint16 × 2 B`)
5. `cr10g_1722_weights_f32_bytes`: **`27.552` B** (`1.722 × 4 floats × 4 B`)
6. `cr10g_indices_u32_bytes`: **`6.888` B** (`1.722 índices × 4 B`)
- **Total contíguo em GPU (`total_gpu_vbo_ibo_bytes`)**: **`103.320` B** (`~100,9 KiB`) — cabe folgado em cache L2 de CPU e ocupa menos de 5% da RAM de um PS1 inteiro.
- **Total por frame no Rasterizador CPU (`Stage 5`)**: `1.996.800` B (`zbuffer float64`) + `748.800` B (`framebuffer RGB uint8`) = **`2.745.600` B** (`~2,62 MiB`), ultrapassando sozinho os `2,00 MiB` de RAM principal do PS1 (motivo pelo qual o PS1 **não possui Z-Buffer** e recorre à *Ordering Table* em VRAM/DMA!).

### 4.1 Ciclo de Vida no Garbage Collector e Encerramento do Processo

- Ao término de cada estágio, referências locais deixam o escopo e objetos Python sem ciclos retornam ao `pymalloc` imediatamente por *reference counting*.
- Arrays NumPy de trabalho do Z-buffer (`Stage 5`) só devolvem blocos ao `VirtualFree` quando a arena inteira é liberada pelo alocador C; pequenas listas são recicladas na *free list* do interpretador.
- Medição final registrada pelo kernel no encerramento da suíte: **`working_set_bytes = 71.475.200` B**, **`peak_working_set_bytes = 76.922.880` B**, **`private_bytes = 263.204.864` B**, **`page_faults = 44.418`**.

---

## 5. Do Host PC de Volta ao *Tony Hawk's Pro Skater 2* (PS1 / PC)

Quando o modelo exportado (`crash_bandicoot_apose_170cm.obj`/`.glb`) entra no pipeline do *Tony Hawk's Pro Skater 2*:
- Os `18` ossos do Crash são soldados (*vertex welding*) por osso para reduzir vértices duplicados de textura (`305` vértices brutos e contagem por osso `<= 138`, sempre **abaixo do limite rígido `<= 255` `uint8` por nó do PS1**!).
- Os pares de costura (*stitch pairs*) e links entre ossos pai-filho (`18` matrizes) reconectam membros rígidos de Crash Bandicoot 3 durante dobras extremas de manobras (*Grab*, *Kickflip*, *Grind*) sem rasgar joelhos, cotovelos ou pescoço na memória de vértices do THPS2.
- Consulte [`Docs/06_PIPELINE_CRASH_SKATISTA_THPS2_RIGGING_E_COSTURAS.md`](06_PIPELINE_CRASH_SKATISTA_THPS2_RIGGING_E_COSTURAS.md) para os desvios de solda e tabelas completas por osso.
