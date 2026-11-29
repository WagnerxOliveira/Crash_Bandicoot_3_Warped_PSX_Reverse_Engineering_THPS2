(function () {
  "use strict";

  const XA_K0 = [0, 60, 115, 98, 122];
  const XA_K1 = [0, 0, -52, -55, -60];

  // Cache for fetched ArrayBuffers & decoded bank PCMs (raw + AudioContext-bound)
  const fetchCache = new Map();
  const vabRawCache = new Map();
  const bankPcmCache = new Map();
  const sfxBufferCache = new Map();
  let adioByNameMap = null;

  // AudioContext + analyser + memory accounting
  let audioCtx = null;
  let masterGain = null;
  let analyser = null;
  let cachedBankBytes = 0;
  let activeDecodedPcmBytes = 0;
  let activeVidoRgbaBytes = 0;

  function ensureAudioCtx() {
    if (!audioCtx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      audioCtx = new AC();
      masterGain = audioCtx.createGain();
      masterGain.gain.value = 0.85;
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = 1024;
      masterGain.connect(analyser);
      analyser.connect(audioCtx.destination);
    }
    if (audioCtx.state === "suspended") {
      audioCtx.resume();
    }
    return audioCtx;
  }

  async function fetchBankBytes(url) {
    if (fetchCache.has(url)) {
      return fetchCache.get(url);
    }
    const p = fetch(url).then((resp) => {
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status} ao baixar ${url}`);
      }
      return resp.arrayBuffer();
    }).then((ab) => {
      const u8 = new Uint8Array(ab);
      cachedBankBytes += u8.byteLength;
      return u8;
    });
    fetchCache.set(url, p);
    return p;
  }

  // ---------------- 1. Bit-Exact SPU ADPCM 16-Byte Block Decoder ----------------
  function decodeSpuAdpcm(data, stopOnEndFlag) {
    const nBlocks = (data.length / 16) | 0;
    const maxSamples = nBlocks * 28;
    const out = new Float32Array(maxSamples);
    let s1 = 0.0;
    let s2 = 0.0;
    let count = 0;
    let loopStart = -1;
    let loopEnd = -1;

    for (let b = 0; b < nBlocks; b++) {
      const off = b * 16;
      const predictNr = data[off];
      let shift = predictNr & 0x0F;
      if (shift > 12) shift = 9;
      let flt = (predictNr >> 4) & 0x07;
      if (flt > 4) flt = 4;
      const flags = data[off + 1];
      if (flags === 0x07 && b > 0) {
        let allZero = true;
        for (let bi = 2; bi < 16; bi++) {
          if (data[off + bi] !== 0) {
            allZero = false;
            break;
          }
        }
        if (allZero) break;
      }
      if ((flags & 0x04) && loopStart < 0) loopStart = count;

      const f0 = XA_K0[flt] / 64.0;
      const f1 = XA_K1[flt] / 64.0;

      for (let bi = 2; bi < 16; bi++) {
        const byteVal = data[off + bi];
        for (let k = 0; k < 2; k++) {
          const nib = k === 0 ? (byteVal & 0x0F) : ((byteVal >> 4) & 0x0F);
          const s = (nib << 28) >> 16;
          const sample = (s >> shift) + s1 * f0 + s2 * f1;
          s2 = s1;
          const clamped = sample > 32767 ? 32767 : (sample < -32768 ? -32768 : Math.round(sample));
          s1 = clamped;
          out[count++] = clamped / 32768.0;
        }
      }
      if ((flags & 0x03) === 0x03) {
        loopEnd = count;
      }
      if (stopOnEndFlag && (flags & 0x01)) break;
    }

    const pcm = count === maxSamples ? out : out.subarray(0, count);
    const effLoopStart = loopStart >= 0 ? loopStart : 0;
    return {
      pcm,
      loopStart: effLoopStart,
      loopEnd: loopEnd > 0 ? loopEnd : count,
      hasLoop: loopEnd > 0 && loopEnd > effLoopStart,
    };
  }

  // ---------------- 2. Bit-Exact CD-XA Stereo ADPCM Decoder ----------------
  function decodeXaAdpcm(xaBytes) {
    // Packed as exact 2304-byte (18 * 128B) XA sound-group payloads per sector
    const nSec = (xaBytes.length / 2304) | 0;
    const totalFrames = nSec * 18 * 4 * 28;
    const left = new Float32Array(totalFrames);
    const right = new Float32Array(totalFrames);
    let l1 = 0.0, l2 = 0.0;
    let r1 = 0.0, r2 = 0.0;
    let outIdx = 0;

    for (let si = 0; si < nSec; si++) {
      const secOff = si * 2304;
      for (let sg = 0; sg < 18; sg++) {
        const blk = secOff + sg * 128;
        const hdrOff = blk + 4;
        const payOff = blk + 16;

        for (let pair = 0; pair < 4; pair++) {
          const suL = pair * 2;
          const suR = pair * 2 + 1;

          const pL = xaBytes[hdrOff + suL];
          let shL = pL & 0x0F;
          if (shL > 12) shL = 9;
          let flL = (pL >> 4) & 0x03;
          if (flL > 3) flL = 3;
          const k0L = XA_K0[flL] / 64.0;
          const k1L = XA_K1[flL] / 64.0;

          const pR = xaBytes[hdrOff + suR];
          let shR = pR & 0x0F;
          if (shR > 12) shR = 9;
          let flR = (pR >> 4) & 0x03;
          if (flR > 3) flR = 3;
          const k0R = XA_K0[flR] / 64.0;
          const k1R = XA_K1[flR] / 64.0;

          const colL = suL >> 1;
          const nibL = (suL & 1) * 4;
          const colR = suR >> 1;
          const nibR = (suR & 1) * 4;

          for (let i = 0; i < 28; i++) {
            const bL = xaBytes[payOff + i * 4 + colL];
            const nL = (bL >> nibL) & 0x0F;
            const vL = (nL << 28) >> 16;
            const sL = (vL >> shL) + l1 * k0L + l2 * k1L;
            l2 = l1;
            l1 = sL;
            const cL = sL > 32767 ? 32767 : (sL < -32768 ? -32768 : Math.round(sL));
            left[outIdx] = cL / 32768.0;

            const bR = xaBytes[payOff + i * 4 + colR];
            const nR = (bR >> nibR) & 0x0F;
            const vR = (nR << 28) >> 16;
            const sR = (vR >> shR) + r1 * k0R + r2 * k1R;
            r2 = r1;
            r1 = sR;
            const cR = sR > 32767 ? 32767 : (sR < -32768 ? -32768 : Math.round(sR));
            right[outIdx] = cR / 32768.0;

            outIdx++;
          }
        }
      }
    }
    return { left, right };
  }

  // ---------------- 3. PSX VAB (.vh) & SEQ (pQES) Synthesizer ----------------
  function parseVabHeader(vhBytes) {
    const dv = new DataView(vhBytes.buffer, vhBytes.byteOffset, vhBytes.byteLength);
    const nprog = dv.getUint16(18, true);
    const nvag = dv.getUint16(22, true);
    const mvol = vhBytes[24];
    const programs = new Map();
    const toneBase = 32 + 128 * 16;
    let slot = 0;
    for (let pi = 0; pi < 128; pi++) {
      const pOff = 32 + pi * 16;
      const tcnt = vhBytes[pOff];
      const pvol = vhBytes[pOff + 1];
      if (tcnt > 0) {
        const tones = [];
        for (let ti = 0; ti < 16; ti++) {
          const toff = toneBase + (slot * 16 + ti) * 32;
          const vagId = dv.getUint16(toff + 22, true);
          if (vagId >= 1 && vagId <= nvag) {
            tones.push({
              vol: vhBytes[toff + 2],
              pan: vhBytes[toff + 3],
              center: vhBytes[toff + 4],
              shift: vhBytes[toff + 5],
              kmin: vhBytes[toff + 6],
              kmax: vhBytes[toff + 7],
              pbmin: vhBytes[toff + 12],
              pbmax: vhBytes[toff + 13],
              vagId,
            });
          }
        }
        programs.set(pi, { pvol, tones });
        slot++;
      }
    }
    const vagTblOff = toneBase + nprog * 16 * 32;
    const vagSizes = [];
    for (let vi = 0; vi <= nvag; vi++) {
      vagSizes.push(dv.getUint16(vagTblOff + vi * 2, true) * 8);
    }
    return { mvol, nprog, nvag, programs, vagSizes };
  }

  function decodeVabBankRaw(bankIdx, vhBytes, vbBytes) {
    const key = `vab_${bankIdx}`;
    if (vabRawCache.has(key)) return vabRawCache.get(key);

    const vab = parseVabHeader(vhBytes);
    const rawSamples = new Map();
    let curOff = 0;
    for (let vi = 1; vi <= vab.nvag; vi++) {
      const sz = vab.vagSizes[vi] || 0;
      if (sz > 0 && curOff + sz <= vbBytes.length) {
        const slice = vbBytes.subarray(curOff, curOff + sz);
        const dec = decodeSpuAdpcm(slice, false);
        if (dec.pcm.length > 0) {
          rawSamples.set(vi, {
            pcm: dec.pcm,
            loopStart: dec.loopStart,
            loopEnd: dec.loopEnd,
            hasLoop: dec.hasLoop,
          });
        }
        curOff += sz;
      }
    }
    const obj = { vab, rawSamples };
    vabRawCache.set(key, obj);
    return obj;
  }

  function buildVabContextSamples(ctx, rawObj) {
    const samples = new Map();
    for (const [vi, raw] of rawObj.rawSamples.entries()) {
      const buf = ctx.createBuffer(1, raw.pcm.length, 44100);
      buf.copyToChannel(raw.pcm, 0);
      samples.set(vi, {
        buffer: buf,
        loopStartSec: raw.loopStart / 44100.0,
        loopEndSec: raw.loopEnd / 44100.0,
        hasLoop: raw.hasLoop,
      });
    }
    return { vab: rawObj.vab, samples };
  }

  function decodeVabBankSamples(bankIdx, vhBytes, vbBytes) {
    const key = `vab_${bankIdx}`;
    if (bankPcmCache.has(key)) return bankPcmCache.get(key);

    const ctx = ensureAudioCtx();
    const rawObj = decodeVabBankRaw(bankIdx, vhBytes, vbBytes);
    const obj = buildVabContextSamples(ctx, rawObj);
    bankPcmCache.set(key, obj);
    return obj;
  }

  function parseSeqEvents(seqBytes) {
    const dv = new DataView(seqBytes.buffer, seqBytes.byteOffset, seqBytes.byteLength);
    const res = dv.getUint16(8, false) || 480;
    let tempo = (seqBytes[10] << 16) | (seqBytes[11] << 8) | seqBytes[12];
    const bodyLen = dv.getUint32(15, false);
    const use19 = (19 + bodyLen <= seqBytes.length + 4 && bodyLen > 16);
    let i = use19 ? 19 : 15;
    const end = use19 ? Math.min(seqBytes.length, 19 + bodyLen) : seqBytes.length;

    let running = 0;
    let curTime = 0.0;
    const events = [];

    while (i < end) {
      let dt = 0;
      while (i < end) {
        const b = seqBytes[i++];
        dt = (dt << 7) | (b & 0x7F);
        if (!(b & 0x80)) break;
      }
      curTime += (dt / res) * (tempo / 1000000.0);
      if (i >= end) break;

      let st = seqBytes[i];
      if (st & 0x80) {
        running = st;
        i++;
      } else {
        st = running;
      }
      const hi = st & 0xF0;
      const ch = st & 0x0F;

      if (hi === 0x80 || hi === 0x90 || hi === 0xA0 || hi === 0xB0 || hi === 0xE0) {
        if (i + 2 > seqBytes.length) break;
        const d1 = seqBytes[i++];
        const d2 = seqBytes[i++];
        events.push({ t: curTime, type: hi, ch, d1, d2 });
      } else if (hi === 0xC0 || hi === 0xD0) {
        if (i + 1 > seqBytes.length) break;
        const d1 = seqBytes[i++];
        events.push({ t: curTime, type: hi, ch, d1, d2: 0 });
      } else if (st === 0xFF) {
        if (i >= seqBytes.length) break;
        const meta = seqBytes[i++];
        if (meta === 0x2F) break;
        if (meta === 0x51) {
          if (i + 3 > seqBytes.length) break;
          tempo = (seqBytes[i] << 16) | (seqBytes[i + 1] << 8) | seqBytes[i + 2];
          i += 3;
        } else {
          if (i >= seqBytes.length) break;
          const ln = seqBytes[i++];
          i += ln;
        }
      } else {
        break;
      }
    }
    return { events, duration: Math.max(0.5, curTime) };
  }

  // ---------------- Unified Deck Controller ----------------
  let playbackState = {
    kind: null, // "midi" | "pcm"
    playing: false,
    paused: false,
    loop: false,
    duration: 0,
    pauseOffset: 0,
    startAudioTime: 0,
    channelMute: new Array(16).fill(false),
    channelLevel: new Array(16).fill(0),
    activeVoices: new Map(), // `${ch}:${note}` -> { src, gain }
    chProg: new Array(16).fill(0),
    chVol: new Array(16).fill(100),
    chExpr: new Array(16).fill(127),
    chPan: new Array(16).fill(64),
    chBend: new Array(16).fill(0),
    midiTimer: null,
    pcmSource: null,
    pcmBuffer: null,
    pcmBaseRateHz: 44100,
    pcmTargetRateHz: 44100,
    pcmRateMul: 1.0,
    pcmEffectiveRate: 1.0,
    seqData: null,
    seqCursor: 0,
    vabData: null,
    onEnded: null,
  };

  function stopVoices() {
    for (const vList of playbackState.activeVoices.values()) {
      for (const v of vList) {
        try {
          v.gain.gain.cancelScheduledValues(0);
          v.gain.gain.value = 0;
          v.src.stop();
        } catch (_) {}
      }
    }
    playbackState.activeVoices.clear();
  }

  function stopPlayback(keepBuffer = false) {
    if (playbackState.midiTimer) {
      clearInterval(playbackState.midiTimer);
      playbackState.midiTimer = null;
    }
    stopVoices();
    if (playbackState.pcmSource) {
      try {
        playbackState.pcmSource.onended = null;
        playbackState.pcmSource.stop();
      } catch (_) {}
      playbackState.pcmSource = null;
    }
    playbackState.playing = false;
    playbackState.paused = false;
    playbackState.pauseOffset = 0;
    if (!keepBuffer) {
      playbackState.pcmBuffer = null;
      activeDecodedPcmBytes = 0;
    }
  }

  function getCurrentTime() {
    if (!playbackState.playing) return playbackState.pauseOffset;
    if (!audioCtx) return 0;
    const elapsed = audioCtx.currentTime - playbackState.startAudioTime;
    return Math.min(playbackState.duration, Math.max(0, elapsed));
  }

  function scheduleMidiNoteOff(activeVoices, ev, when) {
    const key = `${ev.ch}:${ev.d1}`;
    const vList = activeVoices.get(key);
    if (!vList) return;
    for (const v of vList) {
      try {
        v.gain.gain.setTargetAtTime(0.0001, when, 0.04);
        v.src.stop(when + 0.14);
      } catch (_) {}
    }
    activeVoices.delete(key);
  }

  function scheduleMidiNoteOn(synth, ev, when) {
    const { ctx, dest, vabData, chProg, chVol, chExpr, chPan, chBend, activeVoices, channelLevel, channelMute } = synth;
    const { ch, d1: note, d2: vel } = ev;
    const key = `${ch}:${note}`;
    const prevList = activeVoices.get(key);
    if (prevList) {
      for (const prev of prevList) {
        try {
          prev.gain.gain.setTargetAtTime(0.0001, when, 0.015);
          prev.src.stop(when + 0.06);
        } catch (_) {}
      }
      activeVoices.delete(key);
    }
    if (vel === 0 || (channelMute && channelMute[ch])) return;

    const progId = chProg[ch];
    const prog = vabData.vab.programs.get(progId);
    if (!prog) return;

    const matched = prog.tones.filter((t) => note >= t.kmin && note <= t.kmax);
    let tones;
    if (matched.length) {
      tones = matched.slice(0, 2);
    } else if (prog.tones.length) {
      let best = prog.tones[0];
      let bestDist = Infinity;
      for (const candidate of prog.tones) {
        const d = note < candidate.kmin ? (candidate.kmin - note) : (note > candidate.kmax ? (note - candidate.kmax) : 0);
        if (d < bestDist) {
          bestDist = d;
          best = candidate;
        }
      }
      tones = [best];
    } else {
      tones = [];
    }
    const spawned = [];

    for (const t of tones) {
      const smp = vabData.samples.get(t.vagId);
      if (!smp) continue;

      const src = ctx.createBufferSource();
      src.buffer = smp.buffer;
      if (smp.hasLoop) {
        src.loop = true;
        src.loopStart = smp.loopStartSec;
        src.loopEnd = smp.loopEndSec;
      }

      // PsyQ libsnd note2pitch (SCUS_942.44 @ 0x80058be0): VagAtr.shift is unsigned 0..127 (0..+127/128 semitone)
      const fine = (t.shift / 128.0) * 100.0;
      const bendVal = chBend[ch];
      const pbRange = bendVal >= 0 ? (t.pbmax || 2) : (t.pbmin || 2);
      const semitones = (note - t.center) * 100.0 + fine + bendVal * pbRange * 100.0;
      const rate = Math.min(4.0, Math.max(0.015625, Math.pow(2.0, semitones / 1200.0)));
      src.playbackRate.setValueAtTime(rate, when);

      const gNode = ctx.createGain();
      const vNorm = (vel / 127.0) * (chVol[ch] / 127.0) * (chExpr[ch] / 127.0)
        * (Math.min(127, t.vol) / 127.0) * (Math.min(127, prog.pvol) / 127.0) * 0.42;
      gNode.gain.setValueAtTime(0.0001, when);
      gNode.gain.linearRampToValueAtTime(Math.max(0.001, vNorm), when + 0.006);
      if (!smp.hasLoop) {
        gNode.gain.setTargetAtTime(0.0001, when + Math.max(0.05, smp.buffer.duration / rate - 0.05), 0.04);
      }

      const panVal = Math.max(-1, Math.min(1, ((t.pan - 64) + (chPan[ch] - 64)) / 64.0));
      const panner = ctx.createStereoPanner();
      panner.pan.setValueAtTime(panVal, when);

      src.connect(gNode);
      gNode.connect(panner);
      panner.connect(dest);
      src.start(when);

      spawned.push({ src, gain: gNode });
      if (channelLevel) {
        channelLevel[ch] = Math.min(1.0, Math.max(channelLevel[ch], vel / 127.0));
      }
    }
    if (spawned.length) {
      activeVoices.set(key, spawned);
    }
  }

  function triggerMidiNoteOn(ev, when) {
    scheduleMidiNoteOn({
      ctx: audioCtx,
      dest: masterGain,
      vabData: playbackState.vabData,
      chProg: playbackState.chProg,
      chVol: playbackState.chVol,
      chExpr: playbackState.chExpr,
      chPan: playbackState.chPan,
      chBend: playbackState.chBend,
      activeVoices: playbackState.activeVoices,
      channelLevel: playbackState.channelLevel,
      channelMute: playbackState.channelMute,
    }, ev, when);
  }

  function triggerMidiNoteOff(ev, when) {
    scheduleMidiNoteOff(playbackState.activeVoices, ev, when);
  }

  function startMidiScheduler(startAtOffset = 0) {
    const ctx = ensureAudioCtx();
    playbackState.kind = "midi";
    playbackState.playing = true;
    playbackState.paused = false;
    playbackState.startAudioTime = ctx.currentTime - startAtOffset;
    playbackState.pauseOffset = startAtOffset;
    playbackState.chProg.fill(0);
    playbackState.chVol.fill(100);
    playbackState.chExpr.fill(127);
    playbackState.chPan.fill(64);
    playbackState.chBend.fill(0);

    // Advance state up to seek offset cleanly (program changes, CC)
    const evs = playbackState.seqData.events;
    let cur = 0;
    while (cur < evs.length && evs[cur].t < startAtOffset) {
      const e = evs[cur++];
      if (e.type === 0xC0) playbackState.chProg[e.ch] = e.d1;
      else if (e.type === 0xB0) {
        if (e.d1 === 7) playbackState.chVol[e.ch] = e.d2;
        else if (e.d1 === 10) playbackState.chPan[e.ch] = e.d2;
        else if (e.d1 === 11) playbackState.chExpr[e.ch] = e.d2;
      }
    }
    playbackState.seqCursor = cur;

    playbackState.midiTimer = setInterval(() => {
      if (!playbackState.playing) return;
      const now = ctx.currentTime;
      const elapsed = now - playbackState.startAudioTime;
      const horizon = elapsed + 0.14;

      for (let c = 0; c < 16; c++) {
        playbackState.channelLevel[c] *= 0.84;
      }

      while (playbackState.seqCursor < evs.length && evs[playbackState.seqCursor].t <= horizon) {
        const ev = evs[playbackState.seqCursor++];
        const when = Math.max(now, playbackState.startAudioTime + ev.t);
        if (ev.type === 0x90) triggerMidiNoteOn(ev, when);
        else if (ev.type === 0x80) triggerMidiNoteOff(ev, when);
        else if (ev.type === 0xC0) playbackState.chProg[ev.ch] = ev.d1;
        else if (ev.type === 0xB0) {
          if (ev.d1 === 7) playbackState.chVol[ev.ch] = ev.d2;
          else if (ev.d1 === 10) playbackState.chPan[ev.ch] = ev.d2;
          else if (ev.d1 === 11) playbackState.chExpr[ev.ch] = ev.d2;
        } else if (ev.type === 0xE0) {
          playbackState.chBend[ev.ch] = (((ev.d2 << 7) | ev.d1) - 8192) / 8192.0;
        }
      }

      if (elapsed >= playbackState.duration) {
        if (playbackState.loop) {
          stopVoices();
          clearInterval(playbackState.midiTimer);
          startMidiScheduler(0);
        } else {
          const cb = playbackState.onEnded;
          stopPlayback(true);
          if (cb) cb();
        }
      }
    }, 25);
  }

  function startPcmBuffer(audioBuf, startAtOffset = 0, targetRateHz = audioBuf.sampleRate, rateMul = 1.0) {
    const ctx = ensureAudioCtx();
    const effRate = Math.max(0.03, Math.min(4.0, (targetRateHz / audioBuf.sampleRate) * rateMul));
    playbackState.kind = "pcm";
    playbackState.pcmBuffer = audioBuf;
    playbackState.pcmBaseRateHz = audioBuf.sampleRate;
    playbackState.pcmTargetRateHz = targetRateHz;
    playbackState.pcmRateMul = rateMul;
    playbackState.pcmEffectiveRate = effRate;
    playbackState.duration = audioBuf.duration / effRate;
    playbackState.playing = true;
    playbackState.paused = false;
    playbackState.startAudioTime = ctx.currentTime - startAtOffset;
    playbackState.pauseOffset = startAtOffset;
    activeDecodedPcmBytes = audioBuf.numberOfChannels * audioBuf.length * 4;

    const src = ctx.createBufferSource();
    src.buffer = audioBuf;
    src.playbackRate.value = effRate;
    src.loop = playbackState.loop;
    src.connect(masterGain);
    src.onended = () => {
      if (playbackState.pcmSource === src && playbackState.playing && !playbackState.loop) {
        const cb = playbackState.onEnded;
        stopPlayback(true);
        if (cb) cb();
      }
    };
    const bufOffset = Math.min(audioBuf.duration, Math.max(0, startAtOffset * effRate));
    src.start(0, bufOffset);
    playbackState.pcmSource = src;
  }

  function setPcmPlaybackParams(targetRateHz, rateMul = 1.0) {
    if (playbackState.kind !== "pcm" || !playbackState.pcmBuffer) return null;
    const oldEff = playbackState.pcmEffectiveRate || 1.0;
    const baseHz = playbackState.pcmBaseRateHz || playbackState.pcmBuffer.sampleRate || 44100;
    const newEff = Math.max(0.03, Math.min(4.0, (targetRateHz / baseHz) * rateMul));

    if (playbackState.playing && playbackState.pcmSource && audioCtx) {
      const now = audioCtx.currentTime;
      const curWall = Math.min(playbackState.duration, Math.max(0, now - playbackState.startAudioTime));
      const curBufSec = curWall * oldEff;
      playbackState.pcmSource.playbackRate.setValueAtTime(newEff, now);
      playbackState.duration = playbackState.pcmBuffer.duration / newEff;
      playbackState.startAudioTime = now - (curBufSec / newEff);
    } else {
      const curBufSec = playbackState.pauseOffset * oldEff;
      playbackState.duration = playbackState.pcmBuffer.duration / newEff;
      playbackState.pauseOffset = Math.min(playbackState.duration, curBufSec / newEff);
    }
    playbackState.pcmTargetRateHz = targetRateHz;
    playbackState.pcmRateMul = rateMul;
    playbackState.pcmEffectiveRate = newEff;
    return { duration: playbackState.duration, effectiveRate: newEff, effectiveHz: targetRateHz * rateMul };
  }

  async function playSpuVag(bankUrl, offset, length, rateHz = 22050, playbackRate = 1.0, onEnded = null) {
    stopPlayback();
    playbackState.onEnded = onEnded;
    const bank = await fetchBankBytes(bankUrl);
    const dec = decodeSpuAdpcm(bank.subarray(offset, offset + length), false);
    const ctx = ensureAudioCtx();
    // Always construct the AudioBuffer at native PS1 SPU 44100 Hz so rates < 8000 Hz never throw NotSupportedError
    const buf = ctx.createBuffer(1, Math.max(1, dec.pcm.length), 44100);
    if (dec.pcm.length > 0) buf.copyToChannel(dec.pcm, 0);

    startPcmBuffer(buf, 0, rateHz, playbackRate);
    return {
      samples: dec.pcm.length,
      pcmBytes: activeDecodedPcmBytes,
      duration: playbackState.duration,
      rateHz,
      effectiveRate: playbackState.pcmEffectiveRate,
    };
  }

  async function playXaTrack(url, rateHz = 37800, playbackRate = 1.0, onEnded = null) {
    if (typeof rateHz === "function") {
      onEnded = rateHz;
      rateHz = 37800;
      playbackRate = 1.0;
    }
    stopPlayback();
    playbackState.onEnded = onEnded;
    const xaBytes = await fetchBankBytes(url);
    const { left, right } = decodeXaAdpcm(xaBytes);
    const ctx = ensureAudioCtx();
    const buf = ctx.createBuffer(2, left.length, 37800);
    buf.copyToChannel(left, 0);
    buf.copyToChannel(right, 1);
    startPcmBuffer(buf, 0, rateHz, playbackRate);
    return {
      frames: left.length,
      pcmBytes: left.length * 8,
      duration: playbackState.duration,
      rateHz,
      effectiveRate: playbackState.pcmEffectiveRate,
    };
  }

  async function playMidiSong(songMeta, banksMeta, onEnded = null) {
    stopPlayback();
    playbackState.onEnded = onEnded;
    const [seqBank, vbBank] = await Promise.all([
      fetchBankBytes(banksMeta.midi),
      fetchBankBytes(banksMeta.vab),
    ]);
    const vhBytes = seqBank.subarray(songMeta.vh_off, songMeta.vh_off + songMeta.vh_len);
    const seqBytes = seqBank.subarray(songMeta.seq_off, songMeta.seq_off + songMeta.seq_len);
    const vbBytes = vbBank.subarray(songMeta.vb_off, songMeta.vb_off + songMeta.vb_len);

    playbackState.vabData = decodeVabBankSamples(songMeta.bank_idx, vhBytes, vbBytes);
    playbackState.seqData = parseSeqEvents(seqBytes);
    playbackState.rawSeqBytes = seqBytes;
    playbackState.duration = playbackState.seqData.duration;
    let totalPcmB = 0;
    for (const s of playbackState.vabData.samples.values()) totalPcmB += s.buffer.length * 4;
    activeDecodedPcmBytes = totalPcmB;

    startMidiScheduler(0);
    return { notes: songMeta.notes, duration: playbackState.duration, pcmBytes: activeDecodedPcmBytes };
  }

  // ---------------- Polyphonic Non-Interrupting Game SFX + BGM Helpers ----------------
  async function playAdioSfxByName(ename, volume = 0.72) {
    const M = window.CRASH3_MEDIA;
    if (!M || !M.audio) return null;
    if (!adioByNameMap) {
      adioByNameMap = new Map(M.audio.adio.map((x) => [x.ename, x]));
    }
    const item = adioByNameMap.get(ename);
    if (!item) return null;

    const ctx = ensureAudioCtx();
    let entry = sfxBufferCache.get(ename);
    if (!entry) {
      const bank = await fetchBankBytes(M.audio.banks.adio);
      const dec = decodeSpuAdpcm(bank.subarray(item.off, item.off + item.len), false);
      const buf = ctx.createBuffer(1, Math.max(1, dec.pcm.length), 44100);
      if (dec.pcm.length > 0) buf.copyToChannel(dec.pcm, 0);
      entry = { buf, sr: item.sr };
      sfxBufferCache.set(ename, entry);
    }

    const src = ctx.createBufferSource();
    src.buffer = entry.buf;
    src.playbackRate.value = Math.max(0.05, Math.min(4.0, (entry.sr || 9991) / 44100.0));
    const gNode = ctx.createGain();
    gNode.gain.value = Math.max(0, Math.min(1.5, volume));
    src.connect(gNode);
    gNode.connect(masterGain);
    src.start(0);
    return { ename, sr: entry.sr };
  }

  async function startBackgroundMidiByEname(ename) {
    const M = window.CRASH3_MEDIA;
    if (!M || !M.audio) return null;
    const song = M.audio.midi_songs.find((s) => s.ename === ename);
    if (!song) return null;
    playbackState.loop = true;
    return playMidiSong(song, M.audio.banks, null);
  }

  function stopBackgroundMidi() {
    if (playbackState.kind === "midi") {
      playbackState.loop = false;
      stopPlayback(true);
    }
  }

  function togglePause() {
    if (!playbackState.playing && !playbackState.paused) return false;
    if (playbackState.playing) {
      const pos = getCurrentTime();
      if (playbackState.kind === "midi") {
        clearInterval(playbackState.midiTimer);
        stopVoices();
      } else if (playbackState.pcmSource) {
        try {
          playbackState.pcmSource.onended = null;
          playbackState.pcmSource.stop();
        } catch (_) {}
      }
      playbackState.playing = false;
      playbackState.paused = true;
      playbackState.pauseOffset = pos;
    } else if (playbackState.paused) {
      if (playbackState.kind === "midi" && playbackState.seqData) {
        startMidiScheduler(playbackState.pauseOffset);
      } else if (playbackState.pcmBuffer) {
        startPcmBuffer(playbackState.pcmBuffer, playbackState.pauseOffset, playbackState.pcmTargetRateHz, playbackState.pcmRateMul);
      }
    }
    return playbackState.playing;
  }

  function seekTo(sec) {
    if (playbackState.kind === "midi" && playbackState.seqData) {
      clearInterval(playbackState.midiTimer);
      stopVoices();
      startMidiScheduler(Math.max(0, Math.min(playbackState.duration, sec)));
    } else if (playbackState.pcmBuffer) {
      if (playbackState.pcmSource) {
        try {
          playbackState.pcmSource.onended = null;
          playbackState.pcmSource.stop();
        } catch (_) {}
      }
      startPcmBuffer(playbackState.pcmBuffer, Math.max(0, Math.min(playbackState.duration, sec)), playbackState.pcmTargetRateHz, playbackState.pcmRateMul);
    }
  }

  function setVolume(v) {
    ensureAudioCtx();
    if (masterGain) masterGain.gain.value = Math.max(0, Math.min(1.5, v));
  }

  function encodeWavFromChannels(channels, sampleRate = 44100) {
    const ch = channels.length;
    const sr = Math.max(2000, Math.round(sampleRate || 44100));
    const len = channels[0].length;
    const dataBytes = len * ch * 2;
    const ab = new ArrayBuffer(44 + dataBytes);
    const dv = new DataView(ab);
    const writeStr = (off, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(off + i, s.charCodeAt(i)); };
    writeStr(0, "RIFF");
    dv.setUint32(4, 36 + dataBytes, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    dv.setUint32(16, 16, true);
    dv.setUint16(20, 1, true);
    dv.setUint16(22, ch, true);
    dv.setUint32(24, sr, true);
    dv.setUint32(28, sr * ch * 2, true);
    dv.setUint16(32, ch * 2, true);
    dv.setUint16(34, 16, true);
    writeStr(36, "data");
    dv.setUint32(40, dataBytes, true);

    let ptr = 44;
    for (let i = 0; i < len; i++) {
      for (let c = 0; c < ch; c++) {
        const s = Math.max(-1, Math.min(1, channels[c][i]));
        dv.setInt16(ptr, s < 0 ? (s * 32768) : (s * 32767), true);
        ptr += 2;
      }
    }
    return new Blob([ab], { type: "audio/wav" });
  }

  function encodeWavBlob(audioBuf, overrideSampleRate = null) {
    const ch = audioBuf.numberOfChannels;
    const sr = Math.max(2000, Math.round(overrideSampleRate || audioBuf.sampleRate));
    const chans = [];
    for (let c = 0; c < ch; c++) chans.push(audioBuf.getChannelData(c));
    return encodeWavFromChannels(chans, sr);
  }

  function encodeMidiBlob(seqBytes) {
    const dvIn = new DataView(seqBytes.buffer, seqBytes.byteOffset, seqBytes.byteLength);
    const res = dvIn.getUint16(8, false) || 480;
    const t0 = seqBytes[10];
    const t1 = seqBytes[11];
    const t2 = seqBytes[12];
    const tsNum = seqBytes[13] || 4;
    const tsDen = seqBytes[14] || 2;
    const bodyLen = dvIn.getUint32(15, false);
    const use19 = (19 + bodyLen <= seqBytes.length + 4 && bodyLen > 16);
    const bodyEnd = use19 ? Math.min(seqBytes.length, 19 + bodyLen) : seqBytes.length;
    const body = seqBytes.subarray(use19 ? 19 : 15, bodyEnd);

    const prefix = new Uint8Array([
      0x00, 0xFF, 0x51, 0x03, t0, t1, t2, // Set Tempo
      0x00, 0xFF, 0x58, 0x04, tsNum, tsDen, 0x18, 0x08, // Time Signature
    ]);
    const hasEot = body.length >= 3
      && body[body.length - 3] === 0xFF
      && body[body.length - 2] === 0x2F
      && body[body.length - 1] === 0x00;
    const eot = hasEot ? new Uint8Array(0) : new Uint8Array([0x00, 0xFF, 0x2F, 0x00]);
    const trackLen = prefix.length + body.length + eot.length;

    const hdr = new Uint8Array([
      0x4D, 0x54, 0x68, 0x64, 0, 0, 0, 6, 0, 0, 0, 1, (res >> 8) & 0xFF, res & 0xFF,
      0x4D, 0x54, 0x72, 0x6B,
      (trackLen >>> 24) & 0xFF, (trackLen >>> 16) & 0xFF, (trackLen >>> 8) & 0xFF, trackLen & 0xFF,
    ]);
    return new Blob([hdr, prefix, body, eot], { type: "audio/midi" });
  }

  // ---------------- Playback-Independent Row Exporters (974 Items) ----------------
  async function exportSpuVagWavBlob(bankUrl, offset, length, rateHz = 22050) {
    const bank = await fetchBankBytes(bankUrl);
    const dec = decodeSpuAdpcm(bank.subarray(offset, offset + length), false);
    const targetSr = Math.max(2000, Math.round(rateHz || 22050));
    const blob = encodeWavFromChannels([dec.pcm], targetSr);
    return { blob, samples: dec.pcm.length, rateHz: targetSr, bytes: blob.size };
  }

  async function exportXaTrackWavBlob(url, rateHz = 37800) {
    const xaBytes = await fetchBankBytes(url);
    const { left, right } = decodeXaAdpcm(xaBytes);
    const targetSr = Math.max(2000, Math.round(rateHz || 37800));
    const blob = encodeWavFromChannels([left, right], targetSr);
    return { blob, frames: left.length, rateHz: targetSr, bytes: blob.size };
  }

  async function exportMidiSongMidBlob(songMeta, banksMeta) {
    const seqBank = await fetchBankBytes(banksMeta.midi);
    const seqBytes = seqBank.subarray(songMeta.seq_off, songMeta.seq_off + songMeta.seq_len);
    const blob = encodeMidiBlob(seqBytes);
    return { blob, bytes: blob.size };
  }

  async function exportMidiSongWavBlob(songMeta, banksMeta) {
    const [seqBank, vbBank] = await Promise.all([
      fetchBankBytes(banksMeta.midi),
      fetchBankBytes(banksMeta.vab),
    ]);
    const vhBytes = seqBank.subarray(songMeta.vh_off, songMeta.vh_off + songMeta.vh_len);
    const seqBytes = seqBank.subarray(songMeta.seq_off, songMeta.seq_off + songMeta.seq_len);
    const vbBytes = vbBank.subarray(songMeta.vb_off, songMeta.vb_off + songMeta.vb_len);

    const rawObj = decodeVabBankRaw(songMeta.bank_idx, vhBytes, vbBytes);
    const seqData = parseSeqEvents(seqBytes);
    const sr = 44100;
    const totalSec = Math.min(180, seqData.duration + 0.8);
    const OAC = window.OfflineAudioContext || window.webkitOfflineAudioContext;
    if (!OAC) {
      throw new Error("OfflineAudioContext indisponível neste navegador.");
    }
    const offCtx = new OAC(2, Math.ceil(totalSec * sr), sr);
    const offMaster = offCtx.createGain();
    offMaster.gain.value = 0.85;
    offMaster.connect(offCtx.destination);

    const vabData = buildVabContextSamples(offCtx, rawObj);
    const synth = {
      ctx: offCtx,
      dest: offMaster,
      vabData,
      chProg: new Array(16).fill(0),
      chVol: new Array(16).fill(100),
      chExpr: new Array(16).fill(127),
      chPan: new Array(16).fill(64),
      chBend: new Array(16).fill(0),
      activeVoices: new Map(),
      channelLevel: null,
      channelMute: null,
    };

    for (const ev of seqData.events) {
      const when = Math.max(0, ev.t);
      if (ev.type === 0x90) {
        scheduleMidiNoteOn(synth, ev, when);
      } else if (ev.type === 0x80) {
        scheduleMidiNoteOff(synth.activeVoices, ev, when);
      } else if (ev.type === 0xC0) {
        synth.chProg[ev.ch] = ev.d1;
      } else if (ev.type === 0xB0) {
        if (ev.d1 === 7) synth.chVol[ev.ch] = ev.d2;
        else if (ev.d1 === 10) synth.chPan[ev.ch] = ev.d2;
        else if (ev.d1 === 11) synth.chExpr[ev.ch] = ev.d2;
      } else if (ev.type === 0xE0) {
        synth.chBend[ev.ch] = (((ev.d2 << 7) | ev.d1) - 8192) / 8192.0;
      }
    }

    for (const vList of synth.activeVoices.values()) {
      for (const v of vList) {
        try {
          v.gain.gain.setTargetAtTime(0.0001, seqData.duration, 0.04);
          v.src.stop(seqData.duration + 0.35);
        } catch (_) {}
      }
    }
    synth.activeVoices.clear();

    const rendered = await offCtx.startRendering();
    const blob = encodeWavBlob(rendered, sr);
    return { blob, duration: seqData.duration, rateHz: sr, bytes: blob.size };
  }

  // ---------------- 4. Bit-Exact PS1 VIDO Hardware Video Decoder ----------------
  function vidoDecompRle(src) {
    const out = [];
    let i = 0;
    while (i < src.length) {
      const b = src[i++];
      const sb = b >= 128 ? b - 256 : b;
      if (sb >= 0) {
        let cnt = sb > 0 ? sb + 1 : ((src[i++] << 8) | src[i++]);
        if (sb === 0 && cnt === 0) break;
        const val = src[i++];
        for (let k = 0; k < cnt; k++) out.push(val);
      } else {
        const cnt = sb === -128 ? ((src[i++] << 8) | src[i++]) : -sb;
        for (let k = 0; k < cnt; k++) out.push(src[i++]);
      }
    }
    return new Uint8Array(out);
  }

  function vidoDecompLzss(src) {
    const flagLen = ((src[0] << 24) | (src[1] << 16) | (src[2] << 8) | src[3]) >>> 0;
    let fi = 4;
    let di = 4 + flagLen;
    const ring = new Uint8Array(4096);
    let rpos = 1;
    const out = [];

    while (fi < src.length) {
      const fbyte = src[fi++];
      let mask = 0x80;
      while (mask) {
        if (fbyte & mask) {
          const val = src[di++];
          out.push(val);
          ring[rpos] = val;
          rpos = (rpos + 1) & 0xFFF;
        } else {
          const b0 = src[di++];
          const b1 = src[di++];
          let pos = ((b0 & 0x0F) << 8) | b1;
          if (pos === 0) return new Uint8Array(out);
          const cnt = (b0 >> 4) + 2;
          for (let k = 0; k < cnt; k++) {
            const val = ring[pos];
            pos = (pos + 1) & 0xFFF;
            out.push(val);
            ring[rpos] = val;
            rpos = (rpos + 1) & 0xFFF;
          }
        }
        mask >>= 1;
      }
    }
    return new Uint8Array(out);
  }

  function vidoDecompAny(src, mode) {
    if (mode === 1) {
      const ln = (src[0] << 8) | src[1];
      return src.subarray(2, 2 + ln);
    }
    if (mode === 2) return vidoDecompRle(src);
    if (mode === 3) return vidoDecompLzss(src);
    return new Uint8Array(0);
  }

  function vidoApplyDelta(delta, maskBytes, fb, transposed, w, h) {
    let di = 0;
    const nd = delta.length;
    if (nd <= 0) return;
    if (!transposed) {
      let mi = 0;
      let fi = 0;
      while (di < nd && mi < maskBytes.length) {
        const mb = maskBytes[mi++];
        if (mb === 0) {
          fi += 8;
          continue;
        }
        for (let bit = 0x80; bit && di < nd; bit >>= 1) {
          if (mb & bit) fb[fi] = delta[di++];
          fi++;
        }
      }
    } else {
      const colsBytes = w >> 3;
      let fi = 0;
      for (let row = 0; row < h; row++) {
        let mptr = row;
        for (let cb = 0; cb < colsBytes; cb++) {
          const mb = maskBytes[mptr];
          mptr += h;
          if (mb === 0) {
            fi += 8;
            continue;
          }
          for (let bit = 0x80; bit && di < nd; bit >>= 1) {
            if (mb & bit) fb[fi] = delta[di++];
            fi++;
          }
        }
      }
    }
  }

  function palToRgbaLut(palBytes) {
    const lut = new Uint8ClampedArray(256 * 4);
    for (let i = 0; i < 256; i++) {
      const c16 = palBytes[i * 2] | (palBytes[i * 2 + 1] << 8);
      lut[i * 4] = (((c16 & 0x1F) * 255) / 31) | 0;
      lut[i * 4 + 1] = ((((c16 >> 5) & 0x1F) * 255) / 31) | 0;
      lut[i * 4 + 2] = ((((c16 >> 10) & 0x1F) * 255) / 31) | 0;
      lut[i * 4 + 3] = 255;
    }
    return lut;
  }

  function decodeVidoEntry(entryMeta, bankBytes) {
    const { w, h, items } = entryMeta;
    const fb = new Uint8Array(w * h);
    const pal = new Uint8Array(512);
    const frames = [];

    for (let idx = 1; idx < items.length; idx++) {
      const itMeta = items[idx];
      const it = bankBytes.subarray(itMeta.off, itMeta.off + itMeta.len);
      const fl = it[0];
      const itype = fl >> 6;
      const cmode = fl & 7;
      const dmode = (fl & 0x38) >> 3;

      if (itype === 1) {
        const p = vidoDecompAny(it.subarray(4), cmode);
        pal.set(p.subarray(0, 512));
      } else if (itype === 2) {
        if (dmode === 0 && cmode !== 0) {
          const dec = vidoDecompAny(it.subarray(1), cmode);
          fb.set(dec.subarray(0, w * h));
        } else if (dmode === 1) {
          const moff = (it[2] << 8) | it[3];
          const mmode = it[1] & 7;
          const mtrans = Boolean(it[1] & 8);
          const mb = vidoDecompAny(it.subarray(moff), mmode);
          const dp = vidoDecompAny(it.subarray(4), cmode);
          vidoApplyDelta(dp, mb, fb, mtrans, w, h);
        }
        const lut = palToRgbaLut(pal);
        const rgba = new Uint8ClampedArray(w * h * 4);
        for (let p = 0; p < w * h; p++) {
          const ci = fb[p] * 4;
          const po = p * 4;
          rgba[po] = lut[ci];
          rgba[po + 1] = lut[ci + 1];
          rgba[po + 2] = lut[ci + 2];
          rgba[po + 3] = 255;
        }
        frames.push({
          rgba,
          paletteRgba: lut,
          opcode: `0x${fl.toString(16).padStart(2, "0")}`,
          compBytes: it.length,
          rawBytes: w * h,
        });
      }
    }
    activeVidoRgbaBytes = frames.reduce((a, f) => a + f.rgba.byteLength, 0);
    return { w, h, frames };
  }

  function decodeStitchedRoom(roomMeta, allEntries, bankBytes) {
    const byName = new Map(allEntries.map((e) => [e.ename, e]));
    const quads = roomMeta.quadrants.map((q) => decodeVidoEntry(byName.get(q), bankBytes));
    const nf = quads[0].frames.length;
    const frames = [];

    for (let fi = 0; fi < nf; fi++) {
      const rgba = new Uint8ClampedArray(128 * 128 * 4);
      const qOrder = [
        { q: quads[0].frames[fi], ox: 0, oy: 0 },
        { q: quads[1].frames[fi], ox: 64, oy: 0 },
        { q: quads[2].frames[fi], ox: 0, oy: 64 },
        { q: quads[3].frames[fi], ox: 64, oy: 64 },
      ];
      let totalComp = 0;
      for (const { q, ox, oy } of qOrder) {
        totalComp += q.compBytes;
        for (let y = 0; y < 64; y++) {
          const srcOff = y * 64 * 4;
          const dstOff = ((oy + y) * 128 + ox) * 4;
          rgba.set(q.rgba.subarray(srcOff, srcOff + 64 * 4), dstOff);
        }
      }
      frames.push({
        rgba,
        paletteRgba: quads[0].frames[fi].paletteRgba,
        opcode: quads.map((x) => x.frames[fi].opcode).join("/"),
        compBytes: totalComp,
        rawBytes: 128 * 128,
      });
    }
    activeVidoRgbaBytes = frames.reduce((a, f) => a + f.rgba.byteLength, 0);
    return { w: 128, h: 128, frames };
  }

  window.PSXMediaEngine = {
    fetchBankBytes,
    decodeSpuAdpcm,
    decodeXaAdpcm,
    playSpuVag,
    playXaTrack,
    playMidiSong,
    playAdioSfxByName,
    startBackgroundMidiByEname,
    stopBackgroundMidi,
    togglePause,
    stopPlayback,
    seekTo,
    setPcmPlaybackParams,
    setVolume,
    getCurrentTime,
    encodeWavFromChannels,
    encodeWavBlob,
    encodeMidiBlob,
    exportSpuVagWavBlob,
    exportXaTrackWavBlob,
    exportMidiSongMidBlob,
    exportMidiSongWavBlob,
    decodeVidoEntry,
    decodeStitchedRoom,
    getState: () => playbackState,
    getAnalyser: () => analyser,
    getMemoryTelemetry: () => ({
      cachedBankBytes,
      activeDecodedPcmBytes,
      activeVidoRgbaBytes,
      totalBrowserMediaRam: cachedBankBytes + activeDecodedPcmBytes + activeVidoRgbaBytes,
    }),
  };
})();
