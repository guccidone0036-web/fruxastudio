window.FRUXA_STUDIO_VOICES = {
  voices: [
    { id: "Aoede", name: "Aoede (Female - Soft & Clear)" },
    { id: "Kore", name: "Kore (Female - Warm & Natural)" },
    { id: "Leda", name: "Leda (Female - Youthful)" },
    { id: "Zephyr", name: "Zephyr (Female - Bright)" },
    { id: "Puck", name: "Puck (Male - Energetic)" },
    { id: "Charon", name: "Charon (Male - Deep Narrator)" },
    { id: "Fenrir", name: "Fenrir (Male - Bold & Strong)" },
    { id: "Orus", name: "Orus (Male - Calm & Steady)" }
  ],
  pcmToWav: function (b64Pcm) {
    const bin = atob(b64Pcm);
    const pcmLen = bin.length;
    const ab = new ArrayBuffer(44 + pcmLen);
    const dv = new DataView(ab);
    const w = (o, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(o + i, s.charCodeAt(i)); };
    w(0, "RIFF"); dv.setUint32(4, 36 + pcmLen, true); w(8, "WAVEfmt ");
    dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
    dv.setUint32(24, 24000, true); dv.setUint32(28, 48000, true);
    dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
    w(36, "data"); dv.setUint32(40, pcmLen, true);
    const u8 = new Uint8Array(ab);
    for (let i = 0; i < pcmLen; i++) u8[44 + i] = bin.charCodeAt(i);
    return new Blob([ab], { type: "audio/wav" });
  },
  openModal: function () {
    let m = document.getElementById("svModal");
    if (!m) {
      m = document.createElement("div");
      m.id = "svModal";
      m.className = "ov";
      m.innerHTML = `<div class="md" style="max-width:480px">
        <div class="r"><h3 style="margin:0;color:#38bdf8">Studio Voices</h3><button onclick="document.getElementById('svModal').style.display='none'" class="btn-red" style="border-radius:50%;width:28px;height:28px;padding:0">X</button></div>
        <div style="font-size:11px;color:#8aa8b8;margin-top:8px">Google AI Studio Key:</div>
        <input id="svKey" type="password" style="width:100%;margin:5px 0;border-radius:10px" placeholder="Paste Google AI Studio Key here...">
        <div style="font-size:11px;color:#8aa8b8;margin-top:6px">Select Voice:</div>
        <select id="svPick" style="width:100%;margin:5px 0;border-radius:10px">${this.voices.map(v => `<option value="${v.id}">${v.name}</option>`).join("")}</select>
        <textarea id="svTxt" style="height:110px" placeholder="Enter your text here..."></textarea>
        <button id="svGo" class="btn-blue" style="width:100%;padding:10px" onclick="FRUXA_STUDIO_VOICES.generate()">Generate Studio Voice</button>
        <div id="svStat" style="font-size:11px;color:#10b981;margin-top:6px"></div>
        <audio id="svAu" controls style="display:none;width:100%;margin-top:8px"></audio>
        <a id="svDl" download="studio-voice.wav" style="display:none"><button class="btn-green" style="width:100%;margin-top:6px;padding:8px">Download Audio (.WAV)</button></a>
      </div>`;
      document.body.appendChild(m);
    }
    const saved = localStorage.getItem("f_studio_gkey") || "";
    document.getElementById("svKey").value = saved;
    m.style.display = "grid";
  },
  generate: async function () {
    const gKey = document.getElementById("svKey").value.trim();
    const txt = document.getElementById("svTxt").value.trim();
    const vName = document.getElementById("svPick").value;
    const stat = document.getElementById("svStat");
    const au = document.getElementById("svAu");
    const dl = document.getElementById("svDl");
    if (!gKey) return alert("Please enter Google AI Studio Key in the top box!");
    if (!txt) return alert("Please enter text in the text box!");
    localStorage.setItem("f_studio_gkey", gKey);
    stat.textContent = "Generating Studio Voice...";
    au.style.display = "none"; dl.style.display = "none";
    try {
      const host = ["generativelanguage", "googleapis", "com"].join(".");
      const isBearer = gKey.startsWith("AQ.");
      const url = isBearer
        ? `https://${host}/v1beta/models/gemini-2.5-flash-preview-tts:generateContent`
        : `https://${host}/v1beta/models/gemini-2.5-flash-preview-tts:generateContent?key=${encodeURIComponent(gKey)}`;
      const hdrs = { "Content-Type": "application/json" };
      if (isBearer) hdrs["Authorization"] = "Bearer " + gKey;
      const res = await fetch(url, {
        method: "POST",
        headers: hdrs,
        body: JSON.stringify({
          contents: [{ parts: [{ text: txt }] }],
          generationConfig: {
            responseModalities: ["AUDIO"],
            speechConfig: { voiceConfig: { prebuiltVoiceConfig: { voiceName: vName } } }
          }
        })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ? data.error.message : "Studio Voice Error");
      const b64 = data.candidates[0].content.parts[0].inlineData.data;
      const wavBlob = this.pcmToWav(b64);
      const blobUrl = URL.createObjectURL(wavBlob);
      au.src = blobUrl; au.style.display = "block";
      dl.href = blobUrl; dl.style.display = "block";
      stat.textContent = "Studio Voice Ready (" + vName + ")!";
    } catch (e) {
      stat.textContent = "Error: " + e.message;
    }
  }
};
