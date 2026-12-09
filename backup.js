window.FRUXA_BACKUP = {
  filesToPack: new Array(
    "index.html", "voices.js", "servers.js", "upscaler.js",
    "theme-ui.js", "voice-engine.js", "external-voices.js",
    "voice-fx.js", "plugins.js", "backup.js", "api/tts.py"
  ),
  createZipBase64: function (entries) {
    const enc = new TextEncoder();
    const parts = new Array();
    const central = new Array();
    let offset = 0;
    entries.forEach(item => {
      const nameB = enc.encode(item.name);
      const dataB = enc.encode(item.content);
      const lh = new Uint8Array(30 + nameB.length);
      const lv = new DataView(lh.buffer);
      lv.setUint32(0, 0x04034b50, true);
      lv.setUint16(4, 20, true);
      lv.setUint32(18, dataB.length, true);
      lv.setUint32(22, dataB.length, true);
      lv.setUint16(26, nameB.length, true);
      lh.set(nameB, 30);
      parts.push(lh);
      parts.push(dataB);
      const ch = new Uint8Array(46 + nameB.length);
      const cv = new DataView(ch.buffer);
      cv.setUint32(0, 0x02014b50, true);
      cv.setUint16(4, 20, true);
      cv.setUint16(6, 20, true);
      cv.setUint32(20, dataB.length, true);
      cv.setUint32(24, dataB.length, true);
      cv.setUint16(28, nameB.length, true);
      cv.setUint32(42, offset, true);
      ch.set(nameB, 46);
      central.push(ch);
      offset += lh.length + dataB.length;
    });
    const cdSize = central.reduce((a, b) => a + b.length, 0);
    const eocd = new Uint8Array(22);
    const ev = new DataView(eocd.buffer);
    ev.setUint32(0, 0x06054b50, true);
    ev.setUint16(8, entries.length, true);
    ev.setUint16(10, entries.length, true);
    ev.setUint32(12, cdSize, true);
    ev.setUint32(16, offset, true);
    const full = new Uint8Array(offset + cdSize + 22);
    let p = 0;
    parts.concat(central).concat(new Array(eocd)).forEach(arr => {
      full.set(arr, p);
      p += arr.length;
    });
    let bin = "";
    for (let i = 0; i < full.length; i++) {
      bin += String.fromCharCode(full.at(i));
    }
    return btoa(bin);
  },
  saveToGitHub: async function (ghToken, silent) {
    if (!ghToken) {
      if (!silent) alert("Auto GitHub ZIP Backup ke liye pehle Owner panel mein GitHub Token dalein.");
      return;
    }
    try {
      const entries = new Array();
      for (const f of this.filesToPack) {
        const r = await fetch("/" + f + "?t=" + Date.now());
        if (r.ok) entries.push({ name: f, content: await r.text() });
      }
      entries.push({ name: "user-clones.json", content: localStorage.getItem("fclones") || "[]" });
      const b64Zip = this.createZipBase64(entries);
      const ghHost = ["api", "github", "com"].join(".");
      const apiUrl = "https://" + ghHost + "/repos/guccidone0036-web/fruxastudio/contents/backups/studio-backup.zip";
      let sha = "";
      const chk = await fetch(apiUrl, { headers: { Authorization: "token " + ghToken } });
      if (chk.ok) {
        const j = await chk.json();
        sha = j.sha || "";
      }
      const put = await fetch(apiUrl, {
        method: "PUT",
        headers: { Authorization: "token " + ghToken, "Content-Type": "application/json" },
        body: JSON.stringify({
          message: "Auto ZIP Backup (" + new Date().toLocaleString() + ")",
          content: b64Zip,
          sha: sha || undefined
        })
      });
      if (!silent) alert(put.ok ? "GitHub ke andar backups/studio-backup.zip save ho gaya!" : "GitHub Token check karein.");
    } catch (e) {
      if (!silent) alert("Backup error: " + e.message);
    }
  }
};
                                
