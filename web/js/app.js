(function () {
  "use strict";

  const D = window.CRASH3_DATA;
  if (!D) {
    console.error("CRASH3_DATA nao carregado.");
    return;
  }

  const REPO_URL = D.repo_url || "https://github.com/WagnerxOliveira/Crash_Bandicoot_3_Warped_PSX_Reverse_Engineering_THPS2";
  const fmtInt = (n) => Number(n).toLocaleString("pt-BR");
  const fmtDec = (n, d = 2) => Number(n).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });
  const fmtBytes = (b) => {
    const abs = Math.abs(b);
    const sign = b < 0 ? "-" : "";
    if (abs >= 1024 * 1024) return `${sign}${fmtDec(abs / (1024 * 1024), 2)} MiB (${fmtInt(b)} B)`;
    if (abs >= 1024) return `${sign}${fmtDec(abs / 1024, 1)} KiB (${fmtInt(b)} B)`;
    return `${fmtInt(b)} B`;
  };
  const esc = (s) => String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

  // 1. Hero KPIs
  function renderKPIs() {
    const s = D.summary;
    const cards = [
      {
        label: "ISO 9660 + MODE2/2352",
        val: `${fmtInt(s.iso_files)} arqs / ${fmtInt(s.disc_sectors)} setores`,
        sub: `${fmtBytes(s.disc_size_bytes)} · SCUS_942.44 + Spyro Demo`
      },
      {
        label: "Bancos Naughty Dog (.NSF/.NSD)",
        val: `${s.nsf_count} NSFs · ${fmtInt(s.total_entries)} entries`,
        sub: `${fmtInt(s.total_chunks)} chunks alinhados em 64 KiB`
      },
      {
        label: "VRAM PS1 & Texturas TPAG",
        val: `${fmtInt(s.unique_tpags)} TPAG · ${fmtInt(s.palettized_sheets)} folhas`,
        sub: `CLUT ABGR1555 -> RGBA 512/256/128 + .TIM 4bpp/8bpp`
      },
      {
        label: "Modelos 3D & Fases Completas",
        val: `${fmtInt(s.unique_tgeos)} TGEO · ${fmtInt(s.wgeo_chunks)} WGEO`,
        sub: `${s.wgeo_levels} cenarios combinados GLB sem bug COLOR_0`
      },
      {
        label: "Audio SPU ADPCM & XA-ADPCM",
        val: `${s.adio_sfx + s.sdio_speech} SFX/Vozes · ${s.midi_banks} MIDI`,
        sub: `${s.adio_sfx} ADIO + ${s.sdio_speech} SDIO + ${s.inst_banks} INST + ${D.wad_slots_count} slots WAD`
      },
      {
        label: "Skatista Crash (Cr10G -> THPS2)",
        val: `${s.cr10g_anims} Anims · ${s.crash_variants} Variantes · ${s.crash_sfx} SFX`,
        sub: `18 ossos · 16 partes soldadas (max 138 <= 255) · ${s.welded_seam_pairs} costuras`
      },
      {
        label: "Pacote Completo Local em Disco",
        val: `${fmtInt(s.total_bundle_files)} arquivos`,
        sub: `${fmtDec(s.total_bundle_mb, 2)} MB total · skatista pronto: ${s.skater_pkg_files} arqs (${fmtDec(s.skater_pkg_mb, 2)} MB)`
      },
      {
        label: "Auditoria Externa Independente",
        val: s.tests_passed,
        sub: `Executada fora da raiz (executed_from_external_cwd: true)`
      }
    ];

    document.getElementById("kpiGrid").innerHTML = cards.map((c) => `
      <div class="kpi-card">
        <div class="kpi-label">${esc(c.label)}</div>
        <div class="kpi-val">${esc(c.val)}</div>
        <div class="kpi-sub">${esc(c.sub)}</div>
      </div>
    `).join("");
  }

  // 2. Extracted directories, NSF chart, CDEMO Spyro, Searchable Explorer
  function renderExtractionSection() {
    const dirs = [
      { dir: "01_disc_raw_iso/", stat: "99 arqs · 293,85 MB", desc: "Todos os 91 arquivos ISO-9660 + setores de sistema LBA 0..22 (licenca Sony, PVD 0x8000) + disc_manifest.json." },
      { dir: "02_nsf_chunks_and_entries_raw/", stat: "201.323 arqs · 144,39 MB", desc: "42 NSFs/NSDs descompactados em 2.282 chunks 64 KiB e 14.778 entries binarias brutas com EIDs únicos." },
      { dir: "03_textures_tpag/", stat: "6.538 arqs · 153,30 MB", desc: "122 páginas TPAG únicas de VRAM (65.536 B cada) + CLUTs ABGR1555 + 5.927 folhas paletizadas." },
      { dir: "04_models_3d_objects/", stat: "4.169 arqs · 122,23 MB", desc: "1.042 modelos TGEO exportados em .glb e .obj soldado + PNG (sem bug COLOR_0)." },
      { dir: "05_world_geometry_wgeo/", stat: "480 arqs · 977,52 MB", desc: "445 chunks estáticos WGEO por fase + 34 cenários completos combinados em GLB." },
      { dir: "06_audio_sfx_music_speech/", stat: "1.685 arqs · 69,85 MB", desc: "394 SFX ADIO, 166 vozes SDIO, 28 sequências MIDI (.vh/.seq/.mid) e 76 bancos de instrumentos INST (.vb/.wav)." },
      { dir: "07_scripts_zones_misc/", stat: "861 arqs · 4,00 MB", desc: "113 bytecode scripts GOOL, 1.717 zonas ZDAT, 2.006 listas SLST, 6 VCOL, 18 RAWD, 7 PBAK e 27 VIDO." },
      { dir: "08_bonus_spyro_demo_dragon/", stat: "18 arqs · 65,37 MB", desc: "Demo secreta de Spyro: SPYRO.EXE (393.216 B), 12 slots WAD + sub-WADs e 3 WAVs XA-ADPCM 37.800 Hz." }
    ];
    document.getElementById("extractedDirsGrid").innerHTML = dirs.map((d) => `
      <div class="dir-card">
        <div class="dir-name">${esc(d.dir)}</div>
        <div class="dir-stat">${esc(d.stat)}</div>
        <div class="dir-desc">${esc(d.desc)}</div>
      </div>
    `).join("");

    const entries = Object.entries(D.nsf_type_counts || {}).sort((a, b) => b[1] - a[1]);
    const maxVal = entries.length ? entries[0][1] : 1;
    document.getElementById("nsfChart").innerHTML = entries.map(([k, v]) => {
      const pct = Math.max(2, (v / maxVal) * 100);
      return `
        <div class="bar-row">
          <strong class="mono">${esc(k)}</strong>
          <div class="bar-track"><div class="bar-fill" style="width:${pct.toFixed(1)}%"></div></div>
          <span class="mono" style="text-align:right; color:var(--text-muted);">${fmtInt(v)}</span>
        </div>
      `;
    }).join("");

    document.getElementById("wadSlotsCount").textContent = D.wad_slots_count;
    const cdemoRows = Object.entries(D.cdemo || {}).map(([ch, info]) => {
      const pct = (info.duration_sec / 160) * 100;
      return `
        <div class="bar-row" style="grid-template-columns: 95px 1fr 90px;">
          <strong class="mono">${esc(ch)}</strong>
          <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, pct).toFixed(1)}%; background:linear-gradient(90deg, #38bdf8, #818cf8);"></div></div>
          <span class="mono" style="text-align:right; color:var(--text-muted);">${fmtDec(info.duration_sec, 1)}s (${fmtInt(info.xa_sectors)})</span>
        </div>
      `;
    }).join("");
    document.getElementById("cdemoList").innerHTML = cdemoRows;

    // Interactive Explorer
    let currentTab = "animations";
    let query = "";
    const thead = document.getElementById("explorerThead");
    const tbody = document.getElementById("explorerTbody");
    const countPill = document.getElementById("explorerCountPill");

    function renderExplorer() {
      const rows = (D.explorers && D.explorers[currentTab]) || [];
      const q = query.trim().toLowerCase();
      const filtered = q ? rows.filter((r) => JSON.stringify(r).toLowerCase().includes(q)) : rows;
      countPill.textContent = `${filtered.length} de ${rows.length} itens`;

      if (currentTab === "animations") {
        thead.innerHTML = "<tr><th>SVTX EID</th><th>Frames Totais SVTX</th><th>Keyframes Exportados (.glb)</th></tr>";
        tbody.innerHTML = filtered.map((r) => `
          <tr><td class="mono">${esc(r.svtx)}</td><td>${fmtInt(r.total_frames)}</td><td>${fmtInt(r.exported_glb_keyframes)}</td></tr>
        `).join("");
      } else if (currentTab === "variants") {
        thead.innerHTML = "<tr><th>Modelo (TGEO)</th><th>NSF Inicial</th><th>Vértices</th><th>Triângulos</th><th>Ref SVTX</th><th>Quadros SVTX</th></tr>";
        tbody.innerHTML = filtered.map((r) => `
          <tr><td class="mono">${esc(r.ename)}</td><td class="mono">${esc(r.first_nsf)}</td><td>${fmtInt(r.verts)}</td><td>${fmtInt(r.tris)}</td><td class="mono">${esc(r.svtx_ref || "-")}</td><td>${fmtInt(r.svtx_variants || 0)}</td></tr>
        `).join("");
      } else if (currentTab === "worlds") {
        thead.innerHTML = "<tr><th>NSF / Fase</th><th>Chunks WGEO</th><th>Vértices</th><th>Triângulos</th><th>Páginas TPAG Utilizadas</th></tr>";
        tbody.innerHTML = filtered.map((r) => `
          <tr><td class="mono">${esc(r.nsf_id)}</td><td>${fmtInt(r.chunks)}</td><td>${fmtInt(r.verts)}</td><td>${fmtInt(r.tris)}</td><td class="mono">${esc((r.tpags || []).join(", "))}</td></tr>
        `).join("");
      } else if (currentTab === "sfx") {
        thead.innerHTML = "<tr><th>Arquivo WAV (22.050 Hz Mono)</th><th>Tamanho (Bytes)</th><th>Duração (ms)</th></tr>";
        tbody.innerHTML = filtered.map((r) => `
          <tr><td class="mono">${esc(r.file)}</td><td>${fmtInt(r.bytes)} B</td><td>${fmtDec(r.dur_ms, 1)} ms</td></tr>
        `).join("");
      } else {
        thead.innerHTML = "<tr><th>#</th><th>Caminho ISO-9660</th><th>LBA Inicial</th><th>Setores</th><th>Tamanho (Bytes)</th><th>Modo</th></tr>";
        tbody.innerHTML = filtered.map((r) => `
          <tr><td>${fmtInt(r.index)}</td><td class="mono">${esc(r.iso_path)}</td><td class="mono">${fmtInt(r.lba)}</td><td>${fmtInt(r.sectors)}</td><td>${fmtInt(r.size)} B</td><td>${r.form2 ? "Mode 2 Form 2 (XA)" : "Mode 2 Form 1"}</td></tr>
        `).join("");
      }
    }

    document.getElementById("explorerTabs").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-tab]");
      if (!btn) return;
      document.querySelectorAll("#explorerTabs .tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      currentTab = btn.dataset.tab;
      renderExplorer();
    });
    document.getElementById("explorerSearch").addEventListener("input", (e) => {
      query = e.target.value;
      renderExplorer();
    });
    renderExplorer();
  }

  // 3. 6-Stage Pipeline + Binary Specs
  function renderPipelineSection() {
    const stages = [
      {
        title: "1. Disco RAW & NSF",
        script: "Tools/extract_all_disc_and_nsf.py",
        summary: "Leitura setor-a-setor MODE2/2352 (285.130.608 B / 121.229 setores), extração dos 91 arquivos ISO + demo Spyro (SPYRO.EXE, WAD.WAD, CDEMO.STR) e desempacotamento de 42 .NSF em 2.282 chunks 64 KiB e 14.778 entries.",
        code: `EID_CHARSET @ SCUS_942.44+0x4c458 -> 64 simbolos (case-sensitive!)\nCollision Fix: CdFmV (0x4c6d2b73) vs CdfmV (0x4c69eb73) salvos com sufixo hex único para evitar sobrescrita no NTFS.`
      },
      {
        title: "2. VRAM TPAG, Áudio & GOOL",
        script: "Tools/extract_textures_audio_misc.py",
        summary: "Mapeamento de 122 páginas TPAG (65.536 B), decodificação de 5.927 folhas paletizadas ABGR1555 -> RGBA, 394 ADIO + 166 SDIO + 76 INST (pBAV) + 28 MIDI (pQES -> .mid) + GOOL/ZDAT/SLST/RAWD/VIDO.",
        code: `SPU ADPCM 16B = [predict_nr | flags | 14B (28 nibbles 4-bit)]\nK0=[0, 60, 115, 98, 122], K1=[0, 0, -52, -55, -60] -> PCM int16\nXA-ADPCM CDEMO: 2.324 B = 18 Sound Groups x 128 B @ 37.800 Hz.`
      },
      {
        title: "3. Geometria Total 3D (TGEO + WGEO)",
        script: "Tools/extract_all_3d_models_and_worlds.py",
        summary: "Exportação de 1.042 modelos TGEO, 445 chunks de cenário WGEO e 34 fases combinadas para .glb e .obj soldado sem multiplicação dupla de vértices escuros/lavados.",
        code: `SVTX animation frames @ offset +0x18 (descoberto no SCUS_942.44)\nRemocao global de COLOR_0 nos GLBs modernos (validada em T05, T06 e T12) -> fidelidade visual fiel ao PS1.`
      },
      {
        title: "4. Skatista Crash 18 Ossos THPS2",
        script: "Tools/build_crash_thps2_skater.py",
        summary: "Segmentação Union-Find + vetor de pulo (CJU1V - Cr10V) em 16 partes rígidas soldadas (max 138 <= 255 PSX), esqueleto de 18 ossos, A-Pose/T-Pose 170cm/115cm/70in, COLLADA .dae, Blender Z-up (px,-pz,py) e .TIM 4bpp/8bpp.",
        code: `unified: 305 v / 574 f (soldado) | GPU GLB: 1.722 corners (103.320 B VBO+IBO)\nCostura pai-filho: 145 pares soldados (erro_max = 1,41e-06 m) · err_pivo = 1,00e-06.`
      },
      {
        title: "5. Documentação Cirúrgica & JSONs",
        script: "Tools/generate_surgical_docs_and_data.py",
        summary: "Geração dinâmica sem nenhum caminho absoluto fixo (T01 PASS) dos guias .txt em português, crash_cr10g_surgical_master_data.json, bone_retargeting_map.json e seam_stitch_table.json.",
        code: `Escalas: to_170cm = ${D.scales.to_170cm_m.toFixed(6)} | to_115cm = ${D.scales.to_115cm_m.toFixed(6)} | to_thps2_70in = ${D.scales.to_thps2_70in.toFixed(6)}`
      },
      {
        title: "6. Auditoria 15/15 & Telemetria PC",
        script: "Tools/verify_bundle_integrity.py + generate_web_gallery_and_telemetry.py",
        summary: "Suíte de 15 testes executada fora da raiz (15/15 PASS em 215.902 arqs), captura Win32 GetProcessMemoryInfo (64-bit HANDLE corrigido) + tracemalloc e renderização das 12 pranchas PNG.",
        code: `End Working Set: ${fmtBytes(D.telemetry.process_end_memory.working_set_bytes)} | Private: ${fmtBytes(D.telemetry.process_end_memory.private_bytes)} | PageFaults: ${fmtInt(D.telemetry.process_end_memory.page_faults)}`
      }
    ];

    let activeStage = 0;
    const btnWrap = document.getElementById("pipelineButtons");
    const detailPanel = document.getElementById("pipelineDetailPanel");

    function renderStage() {
      btnWrap.innerHTML = stages.map((st, idx) => `
        <button class="stage-card-btn ${idx === activeStage ? "active" : ""}" data-st="${idx}">
          <span class="mono" style="font-size:0.72rem; color:var(--accent);">${esc(st.script)}</span>
          <strong>${esc(st.title)}</strong>
        </button>
      `).join("");
      const st = stages[activeStage];
      detailPanel.innerHTML = `
        <h3><span>${esc(st.title)}</span><span class="pill pill-orange">${esc(st.script)}</span></h3>
        <p style="color:var(--text-muted); margin-top:0;">${esc(st.summary)}</p>
        <div class="code-block">${esc(st.code)}</div>
      `;
    }

    btnWrap.addEventListener("click", (e) => {
      const b = e.target.closest("[data-st]");
      if (!b) return;
      activeStage = Number(b.dataset.st);
      renderStage();
    });
    renderStage();
  }

  // 4. 18-Bone & 16-Part Rig Inspector
  function renderRigSection() {
    let selectedBone = 4; // head
    let selectedScale = "apose_170";
    const grid = document.getElementById("boneGrid");
    const detail = document.getElementById("boneDetailBox");
    const retarget = document.getElementById("boneRetargetBox");

    function getPivot(b) {
      if (selectedScale === "tpose_170") return b.world_pivot_tpose_170cm_m;
      if (selectedScale === "orig_115") return b.world_pivot_115cm_m;
      if (selectedScale === "thps2_70in") return b.world_pivot_thps2_70in;
      if (selectedScale === "blender_zup") return b.blender_zup_world_pivot_170cm;
      return b.world_pivot_apose_170cm_m;
    }

    function updateRigUI() {
      grid.innerHTML = D.bones.map((b) => `
        <button class="bone-chip ${b.index === selectedBone ? "active" : ""}" data-bidx="${b.index}">
          <span>#${b.index} ${esc(b.name)}</span>
          <span style="color:var(--accent);">${b.welded_obj_vertex_count}v</span>
        </button>
      `).join("");

      const b = D.bones[selectedBone];
      const pv = getPivot(b) || [0, 0, 0];
      const fitBadge = b.fits_psx_uint8_255
        ? `<span class="pill pill-green">PASS (${b.welded_obj_vertex_count} &le; 255 PSX uint8)</span>`
        : `<span class="pill">Limite excedido</span>`;

      detail.innerHTML = `
        <h3 style="margin-top:0;"><span>#${b.index} · <code>${esc(b.name)}</code></span>${fitBadge}</h3>
        <table>
          <tr><th>Osso Pai</th><td class="mono">#${b.parent_index} (${esc(b.parent_name || "raiz")})</td></tr>
          <tr><th>Pivô na Escala Selecionada</th><td class="mono">(${pv.map((v) => fmtDec(v, 5)).join(", ")})</td></tr>
          <tr><th>Vértices Únicos / Soldados OBJ</th><td><strong>${b.owned_vertex_count}</strong> / <strong>${b.welded_obj_vertex_count}</strong> vértices</td></tr>
          <tr><th>Triângulos da Parte</th><td>${b.tri_count} triângulos</td></tr>
          <tr><th>Pares de Costura (Seam Links)</th><td>${b.stitch_pair_count} vértices conectados na junta</td></tr>
        </table>
      `;

      const rt = b.retargeting || {};
      retarget.innerHTML = `
        <h3 style="margin-top:0;"><span>Mapeamento 1-para-1 (<code>bone_retargeting_map.json</code>)</span></h3>
        <table>
          <tr><th>THPS2 PSX / PC</th><td class="mono">${esc(rt.thps2_psx || "-")}</td></tr>
          <tr><th>THUG / THUGPro</th><td class="mono">${esc(rt.thug || "-")}</td></tr>
          <tr><th>Mixamo</th><td class="mono">${esc(rt.mixamo || "-")}</td></tr>
          <tr><th>Unity Humanoid</th><td class="mono">${esc(rt.unity || "-")}</td></tr>
          <tr><th>Unreal Mannequin</th><td class="mono">${esc(rt.unreal || "-")}</td></tr>
        </table>
      `;
    }

    grid.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-bidx]");
      if (!btn) return;
      selectedBone = Number(btn.dataset.bidx);
      updateRigUI();
    });
    document.getElementById("scaleTabs").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-scale]");
      if (!btn) return;
      document.querySelectorAll("#scaleTabs .tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      selectedScale = btn.dataset.scale;
      updateRigUI();
    });
    updateRigUI();
  }

  // 5. Interactive PC Memory vs PS1 Hardware Lab
  function renderMemoryLab() {
    const t = D.telemetry;
    const end = t.process_end_memory;
    const fp = t.exact_struct_footprints_bytes;
    const stages = t.measured_stages || [];

    document.getElementById("memKernelSummary").innerHTML = [
      { l: "Win32 Working Set (Final / Pico)", v: `${fmtDec(end.working_set_bytes / (1024 * 1024), 2)} MiB`, s: `Pico medido: ${fmtBytes(end.peak_working_set_bytes)}` },
      { l: "Win32 Private Bytes (Virtual Commit)", v: `${fmtDec(end.private_bytes / (1024 * 1024), 2)} MiB`, s: `${fmtInt(end.private_bytes)} B comprometidos no espaço virtual` },
      { l: "Page Faults Totais (Páginas 4 KiB)", v: fmtInt(end.page_faults), s: `Soft/Demand paging no kernel Windows 64-bit` },
      { l: "Z-Buffer CPU vs RAM do PS1", v: `${fmtDec((fp.software_zbuffer_480x520_f64_bytes + fp.software_framebuffer_480x520_rgb_bytes) / (1024 * 1024), 2)} MiB`, s: `Excede toda a RAM física de 2,00 MiB do PS1!` }
    ].map((c) => `
      <div class="kpi-card">
        <div class="kpi-label">${esc(c.l)}</div>
        <div class="kpi-val">${esc(c.v)}</div>
        <div class="kpi-sub">${esc(c.s)}</div>
      </div>
    `).join("");

    // Map active hardware layers per measured stage
    const activeLayerMap = [
      ["layer-disk", "layer-win32", "layer-pymalloc"],
      ["layer-disk", "layer-win32", "layer-pymalloc"],
      ["layer-disk", "layer-win32", "layer-cheap"],
      ["layer-win32", "layer-pymalloc", "layer-cheap"],
      ["layer-disk", "layer-pymalloc", "layer-cheap"],
      ["layer-win32", "layer-cheap", "layer-gpu"],
      ["layer-disk", "layer-win32", "layer-pymalloc", "layer-cheap"],
      ["layer-win32", "layer-cheap"],
      ["layer-win32", "layer-cheap", "layer-gpu"]
    ];

    const stageNotes = [
      "O driver NVMe envia setores RAW de 2.352 B via DMA para o Windows System File Cache; apenas +32 KiB entram no Working Set do Python porque os setores são fatiados em stream.",
      "Ao ler JSON com 14.778 entries, o pymalloc expande PyDict/PyList até 20,8 MiB (21.821.282 B de pico) gerando 17.363 page faults de demanda; após o resumo, ficam apenas 14.043 B.",
      "Uma página TPAG (65.536 B) é mapeada sem cópia por np.frombuffer(); a conversão ABGR1555 -> RGBA acontece em vetores C-Heap contíguos amigáveis ao L1/L2.",
      "Blocos de 16 B da SPU são decodificados com preditores IIR K0/K1 em aritmética int32/int16 na cache L1d da CPU, liberando quase todo o heap após a escrita WAV.",
      "Descompacta o bitstream delta de Cr10G (offset +0x18 do SVTX) para 305 vértices float64 e 574 triângulos (624 KB retidos em tabelas geométricas).",
      "Aloca canvas C-Heap de 1.048.576 B (512x512x4 RGBA) — exatamente igual ao tamanho de TODA a VRAM do PS1 — e reamostra sub-folhas TPAG com UV normalizado.",
      "Parse de chunk espacial de cenário WGEO expandindo vértices e cores para listas geométricas (~3,5 MB em RAM e 2.275 page faults).",
      "18 matrizes 4x4 (1.152 B -> cabem inteiras no cache L1d!) realizam FK+LBS em 11,97 ms. Apesar do heap Python subir só 11 KB, Private Bytes salta +33,6 MB pelo commit de runtime NumPy/C.",
      "Aloca zbuffer float64 (1.996.800 B) + framebuffer RGB (748.800 B) no C-Heap para rasterização na CPU e os devolve ao gravar o PNG (retidos: apenas 14.568 B)."
    ];

    let curStage = 0;
    const btnsEl = document.getElementById("memStageButtons");
    const detailEl = document.getElementById("memStageDetail");

    function renderMemStage() {
      btnsEl.innerHTML = stages.map((st, idx) => `
        <button class="mem-stage-btn ${idx === curStage ? "active" : ""}" data-m="${idx}">${esc(st.stage.split(":")[0])}</button>
      `).join("");

      const hotIds = activeLayerMap[curStage] || [];
      ["layer-disk", "layer-win32", "layer-pymalloc", "layer-cheap", "layer-gpu"].forEach((id) => {
        const el = document.getElementById(id);
        el.classList.remove("hot", "active-cyan");
        if (hotIds.includes(id)) {
          el.classList.add(id === "layer-cheap" || id === "layer-gpu" ? "hot" : "active-cyan");
        }
      });

      const s = stages[curStage];
      detailEl.innerHTML = `
        <div style="margin-bottom:0.5rem;">
          <strong style="font-size:1.05rem;">${esc(s.stage)}</strong>
          <span class="pill pill-orange" style="margin-left:0.45rem;">PS1 equivalente: ${esc(s.ps1_counterpart)}</span>
        </div>
        <p class="section-desc" style="margin-bottom:0.75rem;">${esc(stageNotes[curStage] || "")}</p>
        <div class="metric-pair">
          <div class="metric-box"><small>Duração Medida</small><strong>${fmtDec(s.duration_ms, 3)} ms</strong></div>
          <div class="metric-box"><small>tracemalloc Retido</small><strong>${fmtBytes(s.python_heap_retained_bytes)}</strong></div>
          <div class="metric-box"><small>tracemalloc Pico Temporário</small><strong>${fmtBytes(s.python_heap_peak_bytes)}</strong></div>
          <div class="metric-box"><small>Win32 Working Set Delta</small><strong>${fmtBytes(s.win32_working_set_delta_bytes)}</strong></div>
          <div class="metric-box"><small>Win32 Private Bytes Delta</small><strong>${fmtBytes(s.win32_private_delta_bytes)}</strong></div>
          <div class="metric-box"><small>Page Faults no Estágio</small><strong>+${fmtInt(s.win32_page_faults_delta)}</strong></div>
        </div>
      `;
    }

    btnsEl.addEventListener("click", (e) => {
      const b = e.target.closest("[data-m]");
      if (!b) return;
      curStage = Number(b.dataset.m);
      renderMemStage();
    });
    renderMemStage();

    // Footprints chart
    const fpList = [
      ["ZBuffer f64", fp.software_zbuffer_480x520_f64_bytes],
      ["RAM PS1", fp.psx_ram_total_bytes],
      ["Atlas 512", fp.atlas_512_rgba_gpu_bytes],
      ["VRAM PS1", fp.psx_vram_total_bytes],
      ["FB RGB", fp.software_framebuffer_480x520_rgb_bytes],
      ["SPU RAM", fp.psx_spu_ram_bytes],
      ["VBO+IBO", fp.total_gpu_vbo_ibo_bytes],
      ["TPAG 64K", fp.psx_tpag_page_bytes],
      ["Verts f64", fp.cr10g_305_verts_f64_bytes],
      ["18 Bones", fp.bone_matrices_18x_mat4_f32_bytes],
      ["SPad GTE", fp.psx_scratchpad_bytes]
    ];
    const maxB = Math.max(...fpList.map((x) => x[1]));
    document.getElementById("memFootprintsChart").innerHTML = fpList.map(([k, v]) => {
      const pct = Math.max(1.5, (v / maxB) * 100);
      return `
        <div class="bar-row" style="grid-template-columns: 82px 1fr 115px;">
          <strong class="mono">${esc(k)}</strong>
          <div class="bar-track"><div class="bar-fill" style="width:${pct.toFixed(1)}%; background:linear-gradient(90deg, #22c55e, #38bdf8);"></div></div>
          <span class="mono" style="text-align:right; color:var(--text-muted);">${fmtInt(v)} B</span>
        </div>
      `;
    }).join("");

    document.getElementById("ps1VsPcTableBox").innerHTML = `
      <table>
        <thead><tr><th>Componente</th><th>PS1 Físico Fixo</th><th>PC Medido / Exportado</th></tr></thead>
        <tbody>
          <tr><td>RAM Principal</td><td class="mono">${fmtInt(fp.psx_ram_total_bytes)} B (2 MiB)</td><td class="mono">WS ${fmtBytes(end.working_set_bytes)} / Private ${fmtBytes(end.private_bytes)}</td></tr>
          <tr><td>Memória de Vídeo</td><td class="mono">${fmtInt(fp.psx_vram_total_bytes)} B (1 MiB)</td><td class="mono">1 atlas 512RGBA (${fmtInt(fp.atlas_512_rgba_gpu_bytes)} B) + VBO ${fmtInt(fp.total_gpu_vbo_ibo_bytes)} B</td></tr>
          <tr><td>Cache Transform</td><td class="mono">${fmtInt(fp.psx_scratchpad_bytes)} B Scratchpad</td><td class="mono">18 mat4x4 = ${fmtInt(fp.bone_matrices_18x_mat4_f32_bytes)} B em CPU L1d</td></tr>
          <tr><td>Z-Buffer</td><td class="mono">Ausente (Ordering Table)</td><td class="mono">${fmtInt(fp.software_zbuffer_480x520_f64_bytes)} B f64 + ${fmtInt(fp.software_framebuffer_480x520_rgb_bytes)} B RGB</td></tr>
        </tbody>
      </table>
    `;
  }

  // 6. Gallery (12 Images) + Lightbox
  function renderGalleryAndLightbox() {
    let curCat = "all";
    const grid = document.getElementById("galleryGrid");
    const modal = document.getElementById("lightboxModal");
    const lbImg = document.getElementById("lbImg");
    const lbTitle = document.getElementById("lbTitle");
    const lbDesc = document.getElementById("lbDesc");
    let lbIdx = 0;

    function openLightbox(idx) {
      const item = D.gallery[idx];
      if (!item) return;
      lbIdx = idx;
      lbImg.src = `web/assets/images/${item.file}`;
      lbImg.alt = item.title;
      lbTitle.textContent = `${idx + 1}/12 — ${item.title} (${item.file})`;
      lbDesc.textContent = item.desc;
      modal.classList.add("open");
    }

    function renderGrid() {
      const items = D.gallery.map((g, i) => ({ ...g, _idx: i }))
        .filter((g) => curCat === "all" || g.cat === curCat);
      grid.innerHTML = items.map((g) => `
        <article class="gallery-card">
          <img src="web/assets/images/${esc(g.file)}" alt="${esc(g.title)}" data-lightbox-idx="${g._idx}" loading="lazy" />
          <div class="gallery-body">
            <span class="pill pill-orange" style="align-self:flex-start;">${esc(g.cat.toUpperCase())}</span>
            <div class="gallery-title">${esc(g.title)}</div>
            <div class="gallery-desc">${esc(g.desc)}</div>
          </div>
        </article>
      `).join("");
    }

    document.getElementById("galleryFilters").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-cat]");
      if (!btn) return;
      document.querySelectorAll("#galleryFilters .tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      curCat = btn.dataset.cat;
      renderGrid();
    });

    document.body.addEventListener("click", (e) => {
      const img = e.target.closest("[data-lightbox-idx]");
      if (img) openLightbox(Number(img.dataset.lightboxIdx));
    });

    document.getElementById("lbClose").addEventListener("click", () => modal.classList.remove("open"));
    document.getElementById("lbPrev").addEventListener("click", () => openLightbox((lbIdx - 1 + D.gallery.length) % D.gallery.length));
    document.getElementById("lbNext").addEventListener("click", () => openLightbox((lbIdx + 1) % D.gallery.length));
    modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("open"); });
    document.addEventListener("keydown", (e) => {
      if (!modal.classList.contains("open")) return;
      if (e.key === "Escape") modal.classList.remove("open");
      if (e.key === "ArrowLeft") openLightbox((lbIdx - 1 + D.gallery.length) % D.gallery.length);
      if (e.key === "ArrowRight") openLightbox((lbIdx + 1) % D.gallery.length);
    });

    renderGrid();
  }

  // 7. 15/15 Verification Table & Complete GitHub Docs Grid
  function renderAuditAndDocs() {
    const v = D.verification;
    document.getElementById("verifSummaryBadge").textContent = v.summary;
    document.getElementById("heroTestBadge").textContent = `${v.summary} AUDITADOS`;
    document.getElementById("verifTableBody").innerHTML = Object.entries(v.tests).map(([id, obj]) => `
      <tr>
        <td class="mono">${esc(id)}</td>
        <td><span class="pill pill-green">${esc(obj.status)}</span></td>
        <td>${esc(obj.detail)}</td>
      </tr>
    `).join("");

    const docs = [
      { path: "README.md", desc: "Documentação mestre do repositório GitHub com links, imagens reais e resumo executivo." },
      { path: "HISTORIA_E_ENGENHARIA_DO_PROJETO.md", desc: "Crônica completa do disco físico BIN até o skatista Crash funcional no THPS2." },
      { path: "CHANGELOG.md", desc: "Registro cronológico de versões, correções cirúrgicas e telemetria Win32." },
      { path: "LICENSE", desc: "Licença MIT para código/documentação + restrição explícita contra binários comerciais." },
      { path: "Docs/00_INDICE_E_FINALIDADE_DOS_ARQUIVOS.md", desc: "Catálogo completo explicando para qual finalidade cada .md, .py, .json e .txt foi criado." },
      { path: "Docs/01_DISCO_ISO9660_SETORES_E_EXECUTAVEL_SCUS94244.md", desc: "Setores MODE2/2352, PVD ISO-9660 e offsets descobertos no executável SCUS_942.44." },
      { path: "Docs/02_FORMATO_NSD_NSF_CHUNKS_E_EIDS.md", desc: "Chunks alinhados em 64 KiB, codec EID 5-chars (64 símbolos) e censo de 14.778 entries." },
      { path: "Docs/03_TEXTURAS_TPAG_VRAM_CLUT_E_TIM_PSX.md", desc: "Páginas TPAG VRAM, CLUTs ABGR1555 4bpp/8bpp/16bpp e transparência color0/TIM." },
      { path: "Docs/04_GEOMETRIA_3D_TGEO_SVTX_E_MUNDOS_WGEO.md", desc: "1.042 modelos TGEO, offset +0x18 do SVTX e reconstrução de 34 cenários WGEO." },
      { path: "Docs/05_AUDIO_SPU_ADPCM_XA_MIDI_E_DEMO_SPYRO.md", desc: "SPU ADPCM, bancos VAB pBAV, MIDI pQES e demo secreta de Spyro (SPYRO.EXE, WAD, CDEMO)." },
      { path: "Docs/06_PIPELINE_CRASH_SKATISTA_THPS2_RIGGING_E_COSTURAS.md", desc: "18 ossos THPS2, A/T-Pose, 16 partes <= 138 verts, 145 costuras e script Blender Z-up." },
      { path: "Docs/07_RADIOGRAFIA_MEMORIA_PC_VS_PS1.md", desc: "Tudo sobre RAM virtual Win32, Cache NTFS, pymalloc, NumPy C-Heap, Page Faults e GPU PCIe." },
      { path: "Docs/08_AUDITORIA_BUGS_CORRIGIDOS_E_15_TESTES.md", desc: "6 bugs críticos investigados/corrigidos + resultados dos 15 testes (15/15 PASS)." },
      { path: "Docs/09_GUIA_USO_REPRODUCIBILIDADE_E_LEGALIDADE.md", desc: "Passo a passo de reprodução local, Blender FBX, THPS2 e licença MIT sem ROMs comerciais." },
      { path: "Tools/common_crash3.py", desc: "Motor binário compartilhado (DiscReader, EID codec, NSF, SPU/XA-ADPCM, pQES->MIDI)." },
      { path: "Tools/extract_all_disc_and_nsf.py", desc: "Estágio 1: Extrai os 91 arqs ISO-9660 + demo Spyro e 42 NSFs (2.282 chunks / 14.778 entries)." },
      { path: "Tools/extract_textures_audio_misc.py", desc: "Estágio 2: Decodifica 122 TPAG VRAM, ADIO/SDIO/INST/MIDI, GOOL, ZDAT, SLST, RAWD e VIDO." },
      { path: "Tools/extract_all_3d_models_and_worlds.py", desc: "Estágio 3: Exporta todos os 1.042 TGEO, 445 WGEO e 34 fases GLB/OBJ sem bug COLOR_0." },
      { path: "Tools/build_crash_thps2_skater.py", desc: "Estágio 4: Rig de 18 ossos THPS2, A/T-Pose DAE/GLB/OBJ, 16 partes <= 255 e .TIM 4bpp/8bpp." },
      { path: "Tools/build_crash_thps2_in_blender.py", desc: "Script bpy Blender (Z-up: px,-pz,py) que monta T-Pose + 16 partes rígidas e exporta .fbx." },
      { path: "Tools/generate_surgical_docs_and_data.py", desc: "Estágio 5: Gera dinamicamente todos os guias .txt em português e JSON mestre Cr10G." },
      { path: "Tools/verify_bundle_integrity.py", desc: "Auditor independente de 15 testes fora da raiz (0 caminhos fixos, IBM exact, uint8 <= 255)." },
      { path: "Tools/generate_web_gallery_and_telemetry.py", desc: "Rasteriza pranchas PNG reais, coleta telemetria Win32 psapi + tracemalloc e gera data.js." },
      { path: "Tools/build_web_audio_video_banks.py", desc: "Empacota todos os 974 áudios, 27 VIDOs e gera 3 vídeos WebM VP8 + media_data.js." },
      { path: "web/js/psx_media_engine.js", desc: "Motor PS1 no navegador: decoders SPU ADPCM, CD-XA, sintetizador VAB/SEQ e codec VIDO MIPS." },
      { path: "web/js/media_data.js", desc: "Catálogo completo dos 974 áudios, 27 streams VIDO, 6 salas Warp e 3 vídeos WebM." },
      { path: "Specs_And_Reports/README_INTEGRACAO_THPS2.md", desc: "Guia prático de integração direta da pasta crash3_thps2_master no projeto THPS2." },
      { path: "Specs_And_Reports/pc_memory_telemetry.json", desc: "Log JSON exato dos 9 estágios medidos no Windows com Win32 psapi + tracemalloc." }
    ];

    document.getElementById("repoDocsGrid").innerHTML = docs.map((item) => `
      <div class="doc-item">
        <a href="${REPO_URL}/blob/main/${item.path}" target="_blank" rel="noopener noreferrer">${esc(item.path)}</a>
        <p>${esc(item.desc)}</p>
      </div>
    `).join("");
  }

  // 8. Interactive All-Audio Hub (974 Playable Tracks)
  function renderAudioHub() {
    const M = window.CRASH3_MEDIA;
    const E = window.PSXMediaEngine;
    if (!M || !E || !M.audio) return;
    const A = M.audio;

    const fmtTime = (sec) => {
      const s = Math.max(0, Math.floor(sec || 0));
      const m = Math.floor(s / 60);
      return `${m}:${String(s % 60).padStart(2, "0")}`;
    };

    let curTab = "midi";
    let search = "";
    let adioCrashOnly = false;
    let sdioSpeaker = "ALL";
    let instBank = "ALL";
    let instSemitones = 0;
    let freqOverride = "auto";
    let currentFiltered = [];
    let activeTrack = null; // { tab, idxInFiltered, item, listRef }
    let scrubbing = false;

    const nowKind = document.getElementById("audioNowKind");
    const nowTitle = document.getElementById("audioNowTitle");
    const nowMeta = document.getElementById("audioNowMeta");
    const playPauseBtn = document.getElementById("audioPlayPauseBtn");
    const loopBtn = document.getElementById("audioLoopBtn");
    const dlBtn = document.getElementById("audioDownloadBtn");
    const dlMidBtn = document.getElementById("audioDownloadMidBtn");
    const dlStatus = document.getElementById("audioDlStatus");
    const seekEl = document.getElementById("audioSeek");
    const freqSelect = document.getElementById("audioFreqSelect");
    const timeLabel = document.getElementById("audioTimeLabel");
    const memPill = document.getElementById("audioMemPill");
    const crashOnlyBtn = document.getElementById("adioCrashOnlyBtn");
    const sdioSel = document.getElementById("sdioSpeakerSelect");
    const instBankSel = document.getElementById("instBankSelect");
    const pitchWrap = document.getElementById("instPitchWrap");
    const pitchSlider = document.getElementById("instPitchSlider");
    const pitchLabel = document.getElementById("instPitchLabel");
    const tbody = document.getElementById("audioTbody");
    const thead = document.getElementById("audioThead");
    const countPill = document.getElementById("audioCountPill");
    const scopeCanvas = document.getElementById("audioScopeCanvas");
    const scopeCtx = scopeCanvas.getContext("2d");

    // Populate subfilter selects
    const speakers = Array.from(new Set(A.sdio.map((x) => x.speaker))).sort();
    sdioSel.innerHTML = `<option value="ALL">Todos Personagens (${A.sdio.length})</option>`
      + speakers.map((sp) => `<option value="${esc(sp)}">${esc(sp)}</option>`).join("");

    instBankSel.innerHTML = `<option value="ALL">Todos 19 Bancos (${A.inst.length} amostras)</option>`
      + A.vab_banks.map((b) => `<option value="${b.bank_idx}">${esc(b.ename)} — ${esc(b.theme)} (${b.nvag})</option>`).join("");

    // Render 16 channel strips
    const chStrip = document.getElementById("midiChannelsStrip");
    chStrip.innerHTML = Array.from({ length: 16 }, (_, c) => `
      <button class="ch-meter" data-ch="${c}" title="Mutar/Desmutar Canal ${c + 1}">
        <span>C${String(c + 1).padStart(2, "0")}</span>
        <div class="ch-bar-bg"><div class="ch-bar-fill" id="chBar${c}"></div></div>
      </button>
    `).join("");

    chStrip.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-ch]");
      if (!btn) return;
      const ch = Number(btn.dataset.ch);
      const st = E.getState();
      st.channelMute[ch] = !st.channelMute[ch];
      btn.classList.toggle("muted", st.channelMute[ch]);
    });

    function refreshMemBadge() {
      const mt = E.getMemoryTelemetry();
      memPill.textContent = `RAM Browser Mídia: ${fmtBytes(mt.totalBrowserMediaRam)} (Bancos ${fmtBytes(mt.cachedBankBytes)})`;
    }

    function getFilteredList() {
      const q = search.trim().toLowerCase();
      if (curTab === "midi") {
        return A.midi_songs.filter((r) => !q || `${r.ename} ${r.title} ${r.variant} ${r.nsfs.join(" ")}`.toLowerCase().includes(q));
      }
      if (curTab === "adio") {
        return A.adio.filter((r) => (!adioCrashOnly || r.crash) && (!q || `${r.ename} ${r.eid} ${r.nsf}`.toLowerCase().includes(q)));
      }
      if (curTab === "sdio") {
        return A.sdio.filter((r) => (sdioSpeaker === "ALL" || r.speaker === sdioSpeaker) && (!q || `${r.ename} ${r.eid} ${r.speaker} ${r.nsf}`.toLowerCase().includes(q)));
      }
      if (curTab === "inst") {
        return A.inst.filter((r) => (instBank === "ALL" || String(r.bank_idx) === instBank) && (!q || `${r.name} ${r.theme} ${r.bank_ename}`.toLowerCase().includes(q)));
      }
      return A.cdemo.filter((r) => !q || `${r.title} ${r.file}`.toLowerCase().includes(q));
    }

    function renderTable() {
      crashOnlyBtn.style.display = curTab === "adio" ? "inline-flex" : "none";
      sdioSel.style.display = curTab === "sdio" ? "block" : "none";
      instBankSel.style.display = curTab === "inst" ? "block" : "none";
      pitchWrap.style.display = curTab === "inst" ? "flex" : "none";

      currentFiltered = getFilteredList();
      countPill.textContent = `${fmtInt(currentFiltered.length)} faixas`;

      if (curTab === "midi") {
        thead.innerHTML = "<tr><th>Ações</th><th>EID</th><th>Tema / Fase</th><th>Variante</th><th>NSFs</th><th>Duração / Notas</th></tr>";
        tbody.innerHTML = currentFiltered.map((r, i) => `
          <tr>
            <td><div class="row-actions">
              <button class="btn btn-primary btn-sm" data-play-idx="${i}">Tocar</button>
              <button class="btn btn-cyan btn-sm" data-dl-idx="${i}" data-dl-fmt="wav" title="Renderizar e baixar ${esc(r.ename)} em WAV Estéreo 44.100 Hz (VAB+SEQ PS1)" aria-label="Baixar WAV de ${esc(r.ename)}">&darr; WAV</button>
              <button class="btn btn-sm" data-dl-idx="${i}" data-dl-fmt="mid" title="Baixar partitura MIDI ${esc(r.ename)}.mid" aria-label="Baixar MIDI de ${esc(r.ename)}">&darr; MID</button>
            </div></td>
            <td class="mono">${esc(r.ename)}</td>
            <td><strong>${esc(r.title)}</strong></td>
            <td><span class="pill pill-orange">${esc(r.variant)}</span></td>
            <td class="mono" style="font-size:0.76rem;">${esc(r.nsfs.join(", "))}</td>
            <td class="mono">${fmtTime(r.dur)} (${fmtInt(r.notes)} notas)</td>
          </tr>
        `).join("");
      } else if (curTab === "adio") {
        thead.innerHTML = "<tr><th>Ações</th><th>SFX EID</th><th>Hex ID</th><th>NSF</th><th>Taxa PS1 / Origem</th><th>Duração</th><th>THPS2 Crash</th></tr>";
        tbody.innerHTML = currentFiltered.map((r, i) => `
          <tr>
            <td><div class="row-actions">
              <button class="btn btn-primary btn-sm" data-play-idx="${i}">Tocar</button>
              <button class="btn btn-cyan btn-sm" data-dl-idx="${i}" data-dl-fmt="wav" title="Baixar efeito ${esc(r.ename)} em WAV PCM 16-bit" aria-label="Baixar WAV de ${esc(r.ename)}">&darr; WAV</button>
            </div></td>
            <td class="mono"><strong>${esc(r.ename)}</strong></td>
            <td class="mono">${esc(r.eid)}</td>
            <td class="mono">${esc(r.nsf)}</td>
            <td class="mono"><strong>${fmtInt(r.sr)} Hz</strong> <span style="opacity:.72;font-size:.74rem;">(${esc(r.sr_src)})</span></td>
            <td class="mono">${fmtDec(r.dur * 1000, 0)} ms (${fmtInt(r.len)} B)</td>
            <td>${r.crash ? '<span class="pill pill-green">79 SFX THPS2</span>' : '<span class="pill">Geral</span>'}</td>
          </tr>
        `).join("");
      } else if (curTab === "sdio") {
        thead.innerHTML = "<tr><th>Ações</th><th>Voz EID</th><th>Personagem / Contexto</th><th>NSF</th><th>Taxa PS1 / Duração</th></tr>";
        tbody.innerHTML = currentFiltered.map((r, i) => `
          <tr>
            <td><div class="row-actions">
              <button class="btn btn-primary btn-sm" data-play-idx="${i}">Tocar</button>
              <button class="btn btn-cyan btn-sm" data-dl-idx="${i}" data-dl-fmt="wav" title="Baixar voz ${esc(r.ename)} em WAV PCM 16-bit" aria-label="Baixar WAV de ${esc(r.ename)}">&darr; WAV</button>
            </div></td>
            <td class="mono"><strong>${esc(r.ename)}</strong></td>
            <td><span class="pill pill-cyan">${esc(r.speaker)}</span></td>
            <td class="mono">${esc(r.nsf)}</td>
            <td class="mono"><strong>${fmtInt(r.sr)} Hz</strong> · ${fmtDec(r.dur, 2)}s (${fmtInt(r.len)} B)</td>
          </tr>
        `).join("");
      } else if (curTab === "inst") {
        thead.innerHTML = "<tr><th>Ações</th><th>Amostra VAG</th><th>Banco / Tema</th><th>Prog / Key Range</th><th>Taxa PS1 Natural</th><th>Duração</th></tr>";
        tbody.innerHTML = currentFiltered.map((r, i) => `
          <tr>
            <td><div class="row-actions">
              <button class="btn btn-primary btn-sm" data-play-idx="${i}">Tocar</button>
              <button class="btn btn-cyan btn-sm" data-dl-idx="${i}" data-dl-fmt="wav" title="Baixar instrumento ${esc(r.name)} em WAV PCM 16-bit" aria-label="Baixar WAV de ${esc(r.name)}">&darr; WAV</button>
            </div></td>
            <td class="mono"><strong>${esc(r.name)}</strong></td>
            <td>${esc(r.theme)}</td>
            <td class="mono">P${r.prog} [${r.kmin}..${r.kmax}]</td>
            <td class="mono"><strong>${fmtInt(r.sr)} Hz</strong> <span style="opacity:.74;font-size:.74rem;">(nota ${r.ref_note} · ctr ${r.center})</span></td>
            <td class="mono">${fmtDec(r.dur * 1000, 0)} ms (${fmtInt(r.len)} B)</td>
          </tr>
        `).join("");
      } else {
        thead.innerHTML = "<tr><th>Ações</th><th>Faixa XA Spyro Demo</th><th>Arquivo</th><th>Setores</th><th>Duração</th></tr>";
        tbody.innerHTML = currentFiltered.map((r, i) => `
          <tr>
            <td><div class="row-actions">
              <button class="btn btn-primary btn-sm" data-play-idx="${i}">Tocar</button>
              <button class="btn btn-cyan btn-sm" data-dl-idx="${i}" data-dl-fmt="wav" title="Baixar faixa ${esc(r.file)} em WAV Estéreo PCM 16-bit" aria-label="Baixar WAV de ${esc(r.file)}">&darr; WAV</button>
            </div></td>
            <td><strong>${esc(r.title)}</strong></td>
            <td class="mono">${esc(r.file)}</td>
            <td class="mono">${fmtInt(r.sectors)} XA (${fmtBytes(r.bytes)})</td>
            <td class="mono">${fmtTime(r.dur)} @ 37.800 Hz</td>
          </tr>
        `).join("");
      }
    }

    function safeDownloadName(s) {
      return String(s || "crash3_audio").replace(/[<>:"/\\|?*\x00-\x1f]+/g, "_");
    }

    function triggerBlobDownload(blob, filename) {
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 4000);
    }

    async function downloadItem(tab, item, fmt, triggerBtn = null) {
      if (!item) return;
      const origText = triggerBtn ? triggerBtn.textContent : "";
      let restoredLater = false;
      if (triggerBtn) {
        triggerBtn.disabled = true;
        triggerBtn.textContent = "...";
      }
      try {
        let blob = null;
        let bytes = 0;
        let fname = "crash3_audio.wav";

        if (tab === "midi" && fmt === "mid") {
          fname = `${safeDownloadName(item.ename)}.mid`;
          if (dlStatus) dlStatus.textContent = `Gerando ${fname}...`;
          const res = await E.exportMidiSongMidBlob(item, A.banks);
          blob = res.blob;
          bytes = res.bytes;
        } else if (tab === "midi" && fmt === "wav") {
          fname = `${safeDownloadName(item.ename)}_PS1_44100Hz.wav`;
          if (dlStatus) dlStatus.textContent = `Renderizando ${item.ename}.wav (${fmtTime(item.dur)} @ 44.100 Hz)...`;
          const res = await E.exportMidiSongWavBlob(item, A.banks);
          blob = res.blob;
          bytes = res.bytes;
        } else if (tab === "adio") {
          const hz = freqOverride === "auto" ? item.sr : Number(freqOverride);
          fname = `${safeDownloadName(item.ename)}_${hz}Hz.wav`;
          if (dlStatus) dlStatus.textContent = `Decodificando ${fname}...`;
          const res = await E.exportSpuVagWavBlob(A.banks.adio, item.off, item.len, hz);
          blob = res.blob;
          bytes = res.bytes;
        } else if (tab === "sdio") {
          const hz = freqOverride === "auto" ? item.sr : Number(freqOverride);
          fname = `${safeDownloadName(item.ename)}_${hz}Hz.wav`;
          if (dlStatus) dlStatus.textContent = `Decodificando ${fname}...`;
          const res = await E.exportSpuVagWavBlob(A.banks.sdio, item.off, item.len, hz);
          blob = res.blob;
          bytes = res.bytes;
        } else if (tab === "inst") {
          const hz = freqOverride === "auto" ? item.sr : Number(freqOverride);
          const effHz = Math.round(hz * Math.pow(2.0, instSemitones / 12.0));
          const stTag = instSemitones !== 0 ? `_${instSemitones > 0 ? "+" : ""}${instSemitones}st` : "";
          fname = `${safeDownloadName(item.name)}${stTag}_${effHz}Hz.wav`;
          if (dlStatus) dlStatus.textContent = `Decodificando ${fname}...`;
          const res = await E.exportSpuVagWavBlob(A.banks.vab, item.off, item.len, effHz);
          blob = res.blob;
          bytes = res.bytes;
        } else {
          const hz = freqOverride === "auto" ? (item.sr || 37800) : Number(freqOverride);
          const base = String(item.file || "cdemo").replace(/\.xa$/i, "");
          fname = `${safeDownloadName(base)}_${hz}Hz.wav`;
          if (dlStatus) dlStatus.textContent = `Decodificando ${fname}...`;
          const res = await E.exportXaTrackWavBlob(`web/assets/media/audio/${item.file}`, hz);
          blob = res.blob;
          bytes = res.bytes;
        }

        triggerBlobDownload(blob, fname);
        if (dlStatus) dlStatus.textContent = `Download pronto: ${fname} (${fmtBytes(bytes)})`;
        refreshMemBadge();
        if (triggerBtn) {
          restoredLater = true;
          triggerBtn.classList.add("btn-dl-done");
          triggerBtn.textContent = "\u2713";
          setTimeout(() => {
            triggerBtn.classList.remove("btn-dl-done");
            triggerBtn.textContent = origText;
            triggerBtn.disabled = false;
          }, 900);
        }
      } catch (err) {
        console.error(err);
        if (dlStatus) dlStatus.textContent = `Erro no download: ${err.message || err}`;
      } finally {
        if (triggerBtn && !restoredLater) {
          triggerBtn.textContent = origText;
          triggerBtn.disabled = false;
        }
      }
    }

    function updateDeckMetaForPcm(tab, item, targetHz, rateMul) {
      const effHz = Math.round(targetHz * rateMul);
      const modeTag = freqOverride === "auto" ? item.sr_src : "Override manual";
      if (tab === "adio") {
        const pitchHex = `0x${Number(item.spu_pitch || 928).toString(16).padStart(4, "0")}`;
        nowKind.textContent = `EFEITO SONORO SPU ADPCM · ${item.crash ? "INCLUSO NO PACK THPS2 CRASH" : "ADIO GERAL"}`;
        nowTitle.textContent = `${item.ename} (${item.eid})`;
        nowMeta.textContent = `NSF: ${item.nsf} · ${fmtInt(item.len)} B ADPCM -> ${fmtInt(item.samples)} amostras @ ${fmtInt(effHz)} Hz (${modeTag}, pitch ${pitchHex})`;
      } else if (tab === "sdio") {
        const pitchHex = `0x${Number(item.spu_pitch || 2048).toString(16).padStart(4, "0")}`;
        nowKind.textContent = `VOZ / DIÁLOGO SPU ADPCM · ${item.speaker}`;
        nowTitle.textContent = `${item.ename} (${item.eid})`;
        nowMeta.textContent = `NSF: ${item.nsf} · ${fmtInt(item.len)} B ADPCM -> ${fmtInt(item.samples)} amostras @ ${fmtInt(effHz)} Hz (${modeTag}, pitch ${pitchHex})`;
      } else if (tab === "inst") {
        nowKind.textContent = `AMOSTRA VAB INSTRUMENTO · BANCO ${item.bank_ename}`;
        nowTitle.textContent = `${item.name} (${instSemitones >= 0 ? "+" : ""}${instSemitones} st)`;
        nowMeta.textContent = `${item.theme} · Prog ${item.prog} · Nota ref ${item.ref_note} / Center ${item.center} · ${fmtInt(item.len)} B @ ${fmtInt(effHz)} Hz (base ${fmtInt(item.sr)} Hz · ${modeTag})`;
      } else if (tab === "cdemo") {
        nowKind.textContent = `STREAM CD-XA ESTÉREO · DRAGON/CDEMO.STR CANAL ${item.channel}`;
        nowTitle.textContent = item.title;
        nowMeta.textContent = `${fmtInt(item.sectors)} setores XA (${fmtBytes(item.bytes)}) -> ${fmtInt(effHz)} Hz Estéreo PCM`;
      }
    }

    function applyLiveRateChange() {
      const st = E.getState();
      if (!activeTrack || activeTrack.tab === "midi" || !st.pcmBuffer) return;
      const { tab, item } = activeTrack;
      const baseDefault = tab === "cdemo" ? (item.sr || 37800) : item.sr;
      const targetHz = freqOverride === "auto" ? baseDefault : Number(freqOverride);
      const rateMul = tab === "inst" ? Math.pow(2.0, instSemitones / 12.0) : 1.0;
      E.setPcmPlaybackParams(targetHz, rateMul);
      updateDeckMetaForPcm(tab, item, targetHz, rateMul);
    }

    async function playItemAt(idxInList) {
      const item = currentFiltered[idxInList];
      if (!item) return;
      activeTrack = { tab: curTab, idx: idxInList, item, listRef: currentFiltered };
      nowTitle.textContent = "Carregando banco PS1...";
      playPauseBtn.textContent = "...";
      dlBtn.disabled = true;
      if (dlMidBtn) {
        dlMidBtn.disabled = true;
        dlMidBtn.style.display = curTab === "midi" ? "inline-flex" : "none";
      }

      try {
        if (curTab === "midi") {
          nowKind.textContent = `SINTETIZADOR VAB+SEQ PS1 · ${item.ename} (${item.variant})`;
          nowTitle.textContent = item.title;
          nowMeta.textContent = `NSFs: ${item.nsfs.join(", ")} · ${item.progs} Programas · ${item.vags} VAGs · ${fmtInt(item.notes)} notas MIDI · Clock SPU 44.100 Hz`;
          await E.playMidiSong(item, A.banks, () => { playPauseBtn.textContent = "Tocar"; });
          dlBtn.textContent = "Baixar .WAV";
          if (dlMidBtn) dlMidBtn.disabled = false;
        } else if (curTab === "adio") {
          const targetHz = freqOverride === "auto" ? item.sr : Number(freqOverride);
          updateDeckMetaForPcm("adio", item, targetHz, 1.0);
          await E.playSpuVag(A.banks.adio, item.off, item.len, targetHz, 1.0, () => { playPauseBtn.textContent = "Tocar"; });
          dlBtn.textContent = "Baixar .WAV";
        } else if (curTab === "sdio") {
          const targetHz = freqOverride === "auto" ? item.sr : Number(freqOverride);
          updateDeckMetaForPcm("sdio", item, targetHz, 1.0);
          await E.playSpuVag(A.banks.sdio, item.off, item.len, targetHz, 1.0, () => { playPauseBtn.textContent = "Tocar"; });
          dlBtn.textContent = "Baixar .WAV";
        } else if (curTab === "inst") {
          const targetHz = freqOverride === "auto" ? item.sr : Number(freqOverride);
          const rateMul = Math.pow(2.0, instSemitones / 12.0);
          updateDeckMetaForPcm("inst", item, targetHz, rateMul);
          await E.playSpuVag(A.banks.vab, item.off, item.len, targetHz, rateMul, () => { playPauseBtn.textContent = "Tocar"; });
          dlBtn.textContent = "Baixar .WAV";
        } else {
          const targetHz = freqOverride === "auto" ? (item.sr || 37800) : Number(freqOverride);
          updateDeckMetaForPcm("cdemo", item, targetHz, 1.0);
          await E.playXaTrack(`web/assets/media/audio/${item.file}`, targetHz, 1.0, () => { playPauseBtn.textContent = "Tocar"; });
          dlBtn.textContent = "Baixar .WAV";
        }
        playPauseBtn.textContent = "Pausar";
        dlBtn.disabled = false;
        refreshMemBadge();
      } catch (err) {
        console.error(err);
        nowTitle.textContent = `Erro ao reproduzir: ${err.message || err}`;
        playPauseBtn.textContent = "Tocar";
      }
    }

    tbody.addEventListener("click", (e) => {
      const playBtn = e.target.closest("[data-play-idx]");
      if (playBtn) {
        playItemAt(Number(playBtn.dataset.playIdx));
        return;
      }
      const rowDlBtn = e.target.closest("[data-dl-idx]");
      if (rowDlBtn) {
        const item = currentFiltered[Number(rowDlBtn.dataset.dlIdx)];
        if (item) {
          downloadItem(curTab, item, rowDlBtn.dataset.dlFmt || "wav", rowDlBtn);
        }
      }
    });

    document.getElementById("audioTabs").addEventListener("click", (e) => {
      const b = e.target.closest("[data-atab]");
      if (!b) return;
      document.querySelectorAll("#audioTabs .tab-btn").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      curTab = b.dataset.atab;
      renderTable();
    });

    document.getElementById("audioSearch").addEventListener("input", (e) => {
      search = e.target.value;
      renderTable();
    });
    crashOnlyBtn.addEventListener("click", () => {
      adioCrashOnly = !adioCrashOnly;
      crashOnlyBtn.classList.toggle("btn-primary", adioCrashOnly);
      crashOnlyBtn.textContent = adioCrashOnly ? "Mostrando só 79 SFX THPS2" : "Somente 79 SFX Crash THPS2";
      renderTable();
    });
    sdioSel.addEventListener("change", (e) => { sdioSpeaker = e.target.value; renderTable(); });
    instBankSel.addEventListener("change", (e) => { instBank = e.target.value; renderTable(); });
    if (freqSelect) {
      freqSelect.addEventListener("change", (e) => {
        freqOverride = e.target.value;
        applyLiveRateChange();
      });
    }
    pitchSlider.addEventListener("input", (e) => {
      instSemitones = Number(e.target.value);
      pitchLabel.textContent = `${instSemitones > 0 ? "+" : ""}${instSemitones} st`;
      applyLiveRateChange();
    });

    playPauseBtn.addEventListener("click", () => {
      const st = E.getState();
      if (!st.playing && !st.paused) {
        if (activeTrack) {
          currentFiltered = activeTrack.listRef;
          playItemAt(activeTrack.idx);
        } else if (currentFiltered.length) {
          playItemAt(0);
        }
        return;
      }
      const isPlaying = E.togglePause();
      playPauseBtn.textContent = isPlaying ? "Pausar" : "Continuar";
    });
    document.getElementById("audioStopBtn").addEventListener("click", () => {
      E.stopPlayback(true);
      playPauseBtn.textContent = "Tocar";
      seekEl.value = 0;
    });
    document.getElementById("audioPrevBtn").addEventListener("click", () => {
      if (!currentFiltered.length) return;
      const nxt = activeTrack ? (activeTrack.idx - 1 + currentFiltered.length) % currentFiltered.length : 0;
      playItemAt(nxt);
    });
    document.getElementById("audioNextBtn").addEventListener("click", () => {
      if (!currentFiltered.length) return;
      const nxt = activeTrack ? (activeTrack.idx + 1) % currentFiltered.length : 0;
      playItemAt(nxt);
    });
    loopBtn.addEventListener("click", () => {
      const st = E.getState();
      st.loop = !st.loop;
      if (st.pcmSource) st.pcmSource.loop = st.loop;
      loopBtn.textContent = `Loop: ${st.loop ? "On" : "Off"}`;
      loopBtn.classList.toggle("btn-primary", st.loop);
      loopBtn.setAttribute("aria-pressed", String(st.loop));
    });
    document.getElementById("audioVol").addEventListener("input", (e) => {
      E.setVolume(Number(e.target.value));
    });
    seekEl.addEventListener("pointerdown", () => { scrubbing = true; });
    seekEl.addEventListener("change", (e) => {
      scrubbing = false;
      E.seekTo(Number(e.target.value));
    });
    dlBtn.addEventListener("click", () => {
      const st = E.getState();
      if (!activeTrack) return;
      if (activeTrack.tab !== "midi" && st.pcmBuffer) {
        const effRate = Math.round((st.pcmTargetRateHz || st.pcmBuffer.sampleRate) * (st.pcmRateMul || 1.0));
        const blob = E.encodeWavBlob(st.pcmBuffer, effRate);
        const base = String(activeTrack.item.ename || activeTrack.item.name || activeTrack.item.file || "crash3").replace(/\.xa$/i, "");
        const fname = `${safeDownloadName(base)}_${effRate}Hz.wav`;
        triggerBlobDownload(blob, fname);
        if (dlStatus) dlStatus.textContent = `Download pronto: ${fname} (${fmtBytes(blob.size)})`;
      } else {
        downloadItem(activeTrack.tab, activeTrack.item, "wav", dlBtn);
      }
    });
    if (dlMidBtn) {
      dlMidBtn.addEventListener("click", () => {
        if (!activeTrack || activeTrack.tab !== "midi") return;
        downloadItem("midi", activeTrack.item, "mid", dlMidBtn);
      });
    }

    // Live UI/Scope Loop
    let scopeBuf = new Uint8Array(512);
    function tickAudioVisuals() {
      const st = E.getState();
      const dur = st.duration || 0;
      const cur = E.getCurrentTime();
      if (!scrubbing && dur > 0) {
        seekEl.max = dur;
        seekEl.value = cur;
      }
      timeLabel.textContent = `${fmtTime(cur)} / ${fmtTime(dur)}`;

      for (let c = 0; c < 16; c++) {
        const el = document.getElementById(`chBar${c}`);
        if (el) el.style.width = `${Math.round((st.channelLevel[c] || 0) * 100)}%`;
      }

      const w = scopeCanvas.width;
      const h = scopeCanvas.height;
      scopeCtx.fillStyle = "#080c14";
      scopeCtx.fillRect(0, 0, w, h);
      scopeCtx.strokeStyle = "rgba(148,163,184,0.16)";
      scopeCtx.beginPath();
      scopeCtx.moveTo(0, h / 2);
      scopeCtx.lineTo(w, h / 2);
      scopeCtx.stroke();

      const an = E.getAnalyser();
      if (an && st.playing) {
        if (scopeBuf.length !== an.frequencyBinCount) scopeBuf = new Uint8Array(an.frequencyBinCount);
        an.getByteTimeDomainData(scopeBuf);
        scopeCtx.strokeStyle = "#38bdf8";
        scopeCtx.lineWidth = 2;
        scopeCtx.beginPath();
        for (let i = 0; i < scopeBuf.length; i++) {
          const x = (i / (scopeBuf.length - 1)) * w;
          const y = (scopeBuf[i] / 255.0) * h;
          if (i === 0) scopeCtx.moveTo(x, y);
          else scopeCtx.lineTo(x, y);
        }
        scopeCtx.stroke();
      }
      requestAnimationFrame(tickAudioVisuals);
    }

    renderTable();
    requestAnimationFrame(tickAudioVisuals);
  }

  // 9. Interactive Video Hub (27 PS1 VIDOs + 6 Stitched Rooms + 3 Native WebM Reels)
  function renderVideoHub() {
    const M = window.CRASH3_MEDIA;
    const E = window.PSXMediaEngine;
    if (!M || !E || !M.video) return;
    const V = M.video;

    let vTab = "rooms";
    let curStreamIdx = 0;
    let decoded = null; // { w, h, frames }
    let frameIdx = 0;
    let playing = true;
    let fps = 6;
    let smoothScale = false;
    let timerId = null;

    const mainCanvas = document.getElementById("vidoMainCanvas");
    const mainCtx = mainCanvas.getContext("2d");
    const clutCanvas = document.getElementById("vidoClutCanvas");
    const clutCtx = clutCanvas.getContext("2d");
    const offCanvas = document.createElement("canvas");
    const offCtx = offCanvas.getContext("2d");

    const streamListEl = document.getElementById("vidoStreamList");
    const metaBadge = document.getElementById("vidoActiveMeta");
    const frameCounter = document.getElementById("vidoFrameCounter");
    const scrubber = document.getElementById("vidoScrubber");
    const statsEl = document.getElementById("vidoFrameStats");
    const playBtn = document.getElementById("vidoPlayPauseBtn");
    const pixBtn = document.getElementById("vidoPixelToggle");

    function getStreamsForTab() {
      if (vTab === "rooms") return V.stitched_rooms;
      if (vTab === "special") return V.vido_entries.filter((e) => e.role === "special");
      return V.vido_entries.filter((e) => e.role === "quadrant");
    }

    function paintCurrentFrame() {
      if (!decoded || !decoded.frames.length) return;
      const f = decoded.frames[frameIdx];
      offCanvas.width = decoded.w;
      offCanvas.height = decoded.h;
      const imgData = offCtx.createImageData(decoded.w, decoded.h);
      imgData.data.set(f.rgba);
      offCtx.putImageData(imgData, 0, 0);

      mainCtx.fillStyle = "#04060b";
      mainCtx.fillRect(0, 0, mainCanvas.width, mainCanvas.height);
      mainCtx.imageSmoothingEnabled = smoothScale;

      let dw = mainCanvas.width;
      let dh = mainCanvas.height;
      let dx = 0;
      let dy = 0;
      if (decoded.w > decoded.h * 2) {
        // Horizontal banner strip (bseiD 512x8): display legible tall strip centered
        dh = 96;
        dy = ((mainCanvas.height - dh) / 2) | 0;
      }
      mainCtx.drawImage(offCanvas, dx, dy, dw, dh);

      // Draw 16x16 CLUT palette on clutCanvas
      const cell = clutCanvas.width / 16;
      for (let i = 0; i < 256; i++) {
        const ci = i * 4;
        clutCtx.fillStyle = `rgb(${f.paletteRgba[ci]},${f.paletteRgba[ci + 1]},${f.paletteRgba[ci + 2]})`;
        clutCtx.fillRect((i % 16) * cell, ((i / 16) | 0) * cell, cell, cell);
      }

      frameCounter.textContent = `Frame ${frameIdx + 1} / ${decoded.frames.length}`;
      scrubber.max = Math.max(0, decoded.frames.length - 1);
      scrubber.value = frameIdx;

      const ratio = f.compBytes ? (f.rawBytes / f.compBytes).toFixed(2) : "1.00";
      statsEl.textContent = [
        `Resolução PS1 nativa: ${decoded.w}x${decoded.h} (8bpp indexado)`,
        `Quadro atual        : ${frameIdx + 1} de ${decoded.frames.length}`,
        `Opcode MIPS S0/WARP : ${f.opcode} (RLE 0x82 / LZSS 0x83 / Delta 0x8a)`,
        `Compactado -> Cru   : ${fmtInt(f.compBytes)} B -> ${fmtInt(f.rawBytes)} B (${ratio}x)`,
        `Decodificador RAM PC: ${fmtBytes(decoded.w * decoded.h * 4 * decoded.frames.length)} (RGBA no navegador)`,
      ].join("\n");
    }

    function restartVidoTimer() {
      if (timerId) clearInterval(timerId);
      if (!playing || !decoded) return;
      timerId = setInterval(() => {
        frameIdx = (frameIdx + 1) % decoded.frames.length;
        paintCurrentFrame();
      }, Math.max(25, Math.round(1000 / fps)));
    }

    async function selectStream(idx) {
      const list = getStreamsForTab();
      if (!list.length) return;
      curStreamIdx = Math.max(0, Math.min(list.length - 1, idx));
      const item = list[curStreamIdx];

      streamListEl.innerHTML = list.map((s, i) => `
        <button class="mem-stage-btn ${i === curStreamIdx ? "active" : ""}" data-vidx="${i}">
          ${esc(vTab === "rooms" ? `Sala ${s.room} (${s.quadrants[0]}..3)` : `${s.ename} (${s.w}x${s.h})`)}
        </button>
      `).join("");

      metaBadge.textContent = vTab === "rooms"
        ? `${item.title} (${item.w}x${item.h} · ${item.frames}f)`
        : `${item.ename} · ${item.w}x${item.h} · ${item.frames}f · ${item.nsf}`;

      const bankBytes = await E.fetchBankBytes(V.vido_bank);
      decoded = vTab === "rooms"
        ? E.decodeStitchedRoom(item, V.vido_entries, bankBytes)
        : E.decodeVidoEntry(item, bankBytes);
      frameIdx = 0;
      paintCurrentFrame();
      restartVidoTimer();
      const mt = E.getMemoryTelemetry();
      document.getElementById("audioMemPill").textContent = `RAM Browser Mídia: ${fmtBytes(mt.totalBrowserMediaRam)} (Bancos ${fmtBytes(mt.cachedBankBytes)})`;
    }

    document.getElementById("vidoTabs").addEventListener("click", (e) => {
      const b = e.target.closest("[data-vtab]");
      if (!b) return;
      document.querySelectorAll("#vidoTabs .tab-btn").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      vTab = b.dataset.vtab;
      selectStream(0);
    });
    streamListEl.addEventListener("click", (e) => {
      const b = e.target.closest("[data-vidx]");
      if (b) selectStream(Number(b.dataset.vidx));
    });
    playBtn.addEventListener("click", () => {
      playing = !playing;
      playBtn.textContent = playing ? "Pausar" : "Reproduzir";
      restartVidoTimer();
    });
    document.getElementById("vidoPrevFrameBtn").addEventListener("click", () => {
      if (!decoded) return;
      playing = false;
      playBtn.textContent = "Reproduzir";
      restartVidoTimer();
      frameIdx = (frameIdx - 1 + decoded.frames.length) % decoded.frames.length;
      paintCurrentFrame();
    });
    document.getElementById("vidoNextFrameBtn").addEventListener("click", () => {
      if (!decoded) return;
      playing = false;
      playBtn.textContent = "Reproduzir";
      restartVidoTimer();
      frameIdx = (frameIdx + 1) % decoded.frames.length;
      paintCurrentFrame();
    });
    scrubber.addEventListener("input", (e) => {
      frameIdx = Number(e.target.value);
      paintCurrentFrame();
    });
    document.getElementById("vidoFpsSelect").addEventListener("change", (e) => {
      fps = Number(e.target.value);
      restartVidoTimer();
    });
    pixBtn.addEventListener("click", () => {
      smoothScale = !smoothScale;
      mainCanvas.style.imageRendering = smoothScale ? "auto" : "pixelated";
      pixBtn.textContent = `Pixel: ${smoothScale ? "Smooth" : "Nearest"}`;
      paintCurrentFrame();
    });

    // Populate HTML5 <video controls> WebM reels
    document.getElementById("webmReelsGrid").innerHTML = V.webm_reels.map((r) => `
      <article class="reel-card">
        <video controls loop playsinline preload="metadata" aria-label="${esc(r.title)}">
          <source src="${esc(r.file)}" type="video/webm" />
        </video>
        <div>
          <span class="pill pill-cyan">${r.w}x${r.h} · ${r.fps} FPS · ${r.frames} quadros · ${fmtBytes(r.bytes)}</span>
          <h3 style="margin:0.4rem 0 0.25rem; font-size:1rem;">${esc(r.title)}</h3>
          <p class="gallery-desc">${esc(r.desc)}</p>
          <a class="btn" style="margin-top:0.5rem;" href="${esc(r.file)}" download>Baixar .WEBM</a>
        </div>
      </article>
    `).join("");

    selectStream(0);
  }

  // 10. Responsive Header Drawer, Scroll-Spy & Playable Crash 3 Arena
  function initResponsiveChrome() {
    const menuBtn = document.getElementById("mobileMenuBtn");
    const drawer = document.getElementById("mobileNavDrawer");
    if (menuBtn && drawer) {
      const toggleDrawer = (forceClose = false) => {
        const nextOpen = forceClose ? false : !drawer.classList.contains("open");
        drawer.classList.toggle("open", nextOpen);
        menuBtn.setAttribute("aria-expanded", String(nextOpen));
      };
      menuBtn.addEventListener("click", () => toggleDrawer(false));
      drawer.addEventListener("click", (e) => {
        if (e.target.closest("a")) toggleDrawer(true);
      });
      document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && drawer.classList.contains("open")) toggleDrawer(true);
      });
    }

    const navLinks = Array.from(document.querySelectorAll("#desktopNavLinks a[href^='#']"));
    const sections = navLinks
      .map((a) => document.querySelector(a.getAttribute("href")))
      .filter(Boolean);
    if ("IntersectionObserver" in window && sections.length) {
      const obs = new IntersectionObserver((entries) => {
        for (const ent of entries) {
          if (ent.isIntersecting) {
            const id = `#${ent.target.id}`;
            navLinks.forEach((a) => a.classList.toggle("active-link", a.getAttribute("href") === id));
          }
        }
      }, { rootMargin: "-25% 0px -65% 0px" });
      sections.forEach((s) => obs.observe(s));
    }
  }

  function initPlayArena() {
    const modeTabs = document.getElementById("playModeTabs");
    const panelWebgl = document.getElementById("playPanelWebgl");
    const panelEmu = document.getElementById("playPanelEmu");
    if (!modeTabs || !panelWebgl || !panelEmu) return;

    const G = window.Crash3WebGLGame;
    const Emu = window.PSXEmulatorBridge;

    if (G) {
      G.mount({
        canvas: document.getElementById("crash3GameCanvas"),
        overlay: document.getElementById("gameOverlay"),
        overlayTitle: document.getElementById("gameOverlayTitle"),
        overlayDesc: document.getElementById("gameOverlayDesc"),
        startBtn: document.getElementById("gameStartBtn"),
        hudWumpa: document.getElementById("hudWumpa"),
        hudCrates: document.getElementById("hudCrates"),
        hudCrystal: document.getElementById("hudCrystal"),
        hudLives: document.getElementById("hudLives"),
        hudAku: document.getElementById("hudAku"),
        hudTime: document.getElementById("hudTime"),
        joyZone: document.getElementById("gameJoyZone"),
        joyKnob: document.getElementById("gameJoyKnob"),
        touchJump: document.getElementById("gameBtnJump"),
        touchSpin: document.getElementById("gameBtnSpin"),
      });

      const startHandler = () => G.start();
      document.getElementById("gameStartBtn")?.addEventListener("click", startHandler);
      document.getElementById("gameTopStartBtn")?.addEventListener("click", startHandler);
      document.getElementById("gameRestartBtn")?.addEventListener("click", () => G.restart());

      const eraTabs = document.getElementById("gameEraTabs");
      if (eraTabs) {
        eraTabs.addEventListener("click", (e) => {
          const b = e.target.closest("[data-era]");
          if (!b) return;
          eraTabs.querySelectorAll(".tab-btn").forEach((x) => x.classList.remove("active"));
          b.classList.add("active");
          G.setEra(Number(b.dataset.era));
        });
      }

      const musicBtn = document.getElementById("gameMusicBtn");
      if (musicBtn) {
        musicBtn.addEventListener("click", () => {
          const on = G.toggleMusic();
          musicBtn.textContent = `Música PS1: ${on ? "On" : "Off"}`;
          musicBtn.classList.toggle("btn-primary", on);
          musicBtn.setAttribute("aria-pressed", String(on));
        });
      }

      const touchLayer = document.getElementById("gameTouchLayer");
      const touchToggle = document.getElementById("gameTouchToggleBtn");
      let touchMode = "auto"; // auto | on | off
      if (touchLayer && touchToggle) {
        touchToggle.addEventListener("click", () => {
          touchMode = touchMode === "auto" ? "on" : (touchMode === "on" ? "off" : "auto");
          touchLayer.classList.toggle("force-on", touchMode === "on");
          touchLayer.classList.toggle("force-off", touchMode === "off");
          touchToggle.textContent = touchMode === "auto" ? "Touch: Auto" : (touchMode === "on" ? "Touch: On" : "Touch: Off");
        });
      }

      const fsBtn = document.getElementById("gameFsBtn");
      const vpWrap = document.getElementById("gameViewportWrap");
      if (fsBtn && vpWrap) {
        fsBtn.addEventListener("click", () => {
          if (document.fullscreenElement) {
            document.exitFullscreen().catch(() => {});
          } else if (vpWrap.requestFullscreen) {
            vpWrap.requestFullscreen().catch(() => {});
          }
        });
      }
    }

    if (Emu) {
      Emu.mount({
        iframe: document.getElementById("psxEmuFrame"),
        stageWrap: document.getElementById("emuStageWrap"),
        setupBox: document.getElementById("emuSetupBox"),
        status: document.getElementById("emuStatusText"),
        localBanner: document.getElementById("emuLocalBanner"),
        localText: document.getElementById("emuLocalText"),
        localBtn: document.getElementById("emuLocalBootBtn"),
        vaultBanner: document.getElementById("emuVaultBanner"),
        vaultText: document.getElementById("emuVaultText"),
        vaultPlayBtn: document.getElementById("emuVaultBootBtn"),
        vaultClearBtn: document.getElementById("emuVaultClearBtn"),
        dropzone: document.getElementById("emuDropzone"),
        romInput: document.getElementById("emuRomInput"),
        biosInput: document.getElementById("emuBiosInput"),
        biosLabel: document.getElementById("emuBiosLabel"),
        saveVaultCheck: document.getElementById("emuSaveVaultCheck"),
        resetBtn: document.getElementById("emuResetBtn"),
        stopBtn: document.getElementById("emuStopBtn"),
        fsBtn: document.getElementById("emuFsBtn"),
      });
    }

    modeTabs.addEventListener("click", (e) => {
      const b = e.target.closest("[data-pmode]");
      if (!b) return;
      modeTabs.querySelectorAll(".tab-btn").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      const mode = b.dataset.pmode;
      panelWebgl.style.display = mode === "webgl" ? "block" : "none";
      panelEmu.style.display = mode === "emu" ? "block" : "none";
      if (mode === "emu" && G) {
        G.pause();
        if (window.PSXMediaEngine) window.PSXMediaEngine.stopBackgroundMidi();
      } else if (mode === "webgl" && G && G.getStats().status === "playing") {
        G.resume();
      }
    });
  }

  initResponsiveChrome();
  initPlayArena();
  renderKPIs();
  renderExtractionSection();
  renderPipelineSection();
  renderRigSection();
  renderMemoryLab();
  renderGalleryAndLightbox();
  renderAuditAndDocs();
  renderAudioHub();
  renderVideoHub();
})();
