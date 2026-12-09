window.FRUXA_UI = {
  brandTitle: "Fruxa Voice Studio",
  brandBadge: "MULTI-SPEAKER • ORIGINAL VOICES",
  buttons: {
    history: { label: "History", color: "btn-blue" },
    voiceClone: { label: "Voice Clone", color: "btn-green" },
    fishApi: { label: "Fish API", color: "btn-blue" },
    upscaler: { label: "8K Upscaler", color: "btn-orange" },
    backup: { label: "Auto Backup", color: "btn-purple" },
    logout: { label: "Logout", color: "btn-red" },
    uploadTxt: { label: "Upload .txt", color: "" },
    downloadTxt: { label: "Download .txt", color: "" },
    clear: { label: "Clear", color: "btn-red" },
    checkScript: { label: "Check My Script", color: "btn-green" },
    selectVoice: { label: "Select Voice", color: "btn-purple" },
    generate: { label: "Generate Audio", color: "btn-green" }
  },
  applyLayout: function () {
    document.querySelectorAll("[data-btn]").forEach(el => {
      const cfg = this.buttons[el.getAttribute("data-btn")];
      if (!cfg) return;
      el.textContent = cfg.label;
      if (cfg.color) el.className = cfg.color;
    });
  }
};
