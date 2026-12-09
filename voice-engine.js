window.FRUXA_ENGINE = {
  refCache: {},
  parseScript: function (rawText) {
    const dialogues = [];
    const speakers = {};
    let curSpk = "Narrator";
    let curEmo = "";
    rawText.split("\n").forEach(line => {
      const l = line.trim();
      if (!l) return;
      const ci = l.indexOf(":");
      if (ci > 0 && ci < 35) {
        const name = l.slice(0, ci).replace(/\[[^\]]+\]/g, "").trim();
        const rest = l.slice(ci + 1).trim();
        const em = rest.match(/^\[([^\]]+)\]\s*(.*)$/);
        if (name && (Object.keys(speakers).length < 30 || speakers[name])) {
          curSpk = name;
          speakers[curSpk] = true;
          if (em) {
            curEmo = em[1];
            if (em[2]) dialogues.push({ s: curSpk, e: curEmo, t: em[2] });
          } else {
            curEmo = "";
            if (rest) dialogues.push({ s: curSpk, e: curEmo, t: rest });
          }
          return;
        }
      }
      const em2 = l.match(/^\[([^\]]+)\]\s*(.*)$/);
      if (em2) {
        curEmo = em2[1];
        if (em2[2]) { dialogues.push({ s: curSpk, e: curEmo, t: em2[2] }); speakers[curSpk] = true; }
      } else {
        dialogues.push({ s: curSpk, e: curEmo, t: l });
        speakers[curSpk] = true;
      }
    });
    return { dialogues, speakerList: Object.keys(speakers) };
  },
  buildWav: function (chunks, gapMs, sampleRate) {
    const sr = sampleRate || 24000;
    const gapSamples = Math.round(sr * (gapMs / 1000));
    const total = chunks.reduce((a, b) => a + b.length, 0) + Math.max(0, chunks.length - 1) * gapSamples;
    const out = new Float32Array(total);
    let pos = 0;
    chunks.forEach((arr, i) => {
      out.set(arr, pos);
      pos += arr.length + (i < chunks.length - 1 ? gapSamples : 0);
    });
    const ab = new ArrayBuffer(44 + out.length * 2), dv = new DataView(ab);
    const w = (o, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(o + i, s.charCodeAt(i)); };
    w(0, "RIFF"); dv.setUint32(4, 36 + out.length * 2, true); w(8, "WAVEfmt ");
    dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
    dv.setUint32(24, sr, true); dv.setUint32(28, sr * 2, true);
    dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
    w(36, "data"); dv.setUint32(40, out.length * 2, true);
    for (let i = 0; i < out.length; i++) {
      const s = Math.max(-1, Math.min(1, out[i]));
      dv.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
    }
    return new Blob([ab], { type: "audio/wav" });
  },
  prepareUniversalRefB64: async function (v, rawBase) {
    const cacheKey = v.data ? v.data.slice(0, 60) : (rawBase + v.file);
    if (this.refCache[cacheKey]) return this.refCache[cacheKey];
    const srcUrl = v.data ? v.data : (rawBase + v.file);
    const resp = await fetch(srcUrl);
    const ab = await resp.arrayBuffer();
    const refAc = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 44100 });
    const dec = await refAc.decodeAudioData(ab);
    let ch = dec.getChannelData(0);
    const minSamples = 44100 * 6;
    while (ch.length < minSamples) {
      const next = new Float32Array(ch.length * 2);
      next.set(ch, 0);
      next.set(ch, ch.length);
      ch = next;
    }
    if (ch.length > 44100 * 15) ch = ch.slice(0, 44100 * 15);
    const wavBlob = this.buildWav([ch], 0, 44100);
    const b64 = await new Promise(res => {
      const r = new FileReader();
      r.onload = () => res(r.result);
      r.readAsDataURL(wavBlob);
    });
    this.refCache[cacheKey] = b64;
    return b64;
  },
  generateSequential: async function (dialogues, speakerMap, allVoices, fishKey, onProgress) {
    const srvList = window.FRUXA_SERVERS.getActiveServers();
    const rawBase = window.FRUXA_SERVERS.voiceRawFolder;
    const ac = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 24000 });
    const pcmChunks = new Array(dialogues.length);
    let next = 0, done = 0;
    const workersCount = Math.min(window.FRUXA_SERVERS.parallelWorkers || 10, dialogues.length);
    const runWorker = async (wId) => {
      while (next < dialogues.length) {
        const idx = next++;
        const item = dialogues[idx];
        const vIdx = speakerMap[item.s] != null ? speakerMap[item.s] : 0;
        const v = allVoices[vIdx] || allVoices[0];
        const cleanTxt = item.t.replace(/[।|]+/g, ", ");
        const finalTxt = item.e ? `(${item.e}) ${cleanTxt}` : cleanTxt;
        const universalB64 = await this.prepareUniversalRefB64(v, rawBase);
        const ep = srvList[(idx + wId) % srvList.length].url;
        const res = await fetch(ep, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            key: fishKey,
            text: finalTxt,
            ref_url: "",
            ref_b64: universalB64
          })
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.error || "Server Error on Speaker: " + item.s);
        }
        const ab = await res.arrayBuffer();
        const dec = await ac.decodeAudioData(ab);
        pcmChunks[idx] = dec.getChannelData(0);
        done++;
        onProgress(done, dialogues.length, item.s);
      }
    };
    await Promise.all(Array.from({ length: workersCount }, (_, k) => runWorker(k)));
    return pcmChunks;
  }
};
