window.FRUXA_PLUGINS = {
  addons: [
    function () {
      const s = document.createElement("script");
      s.src = "/studio-voices.js?t=" + Date.now();
      s.onload = function () {
        if (!window.FRUXA_STUDIO_VOICES) return;
        const bar = document.querySelector(".w .c.r .r");
        if (bar && !document.getElementById("svTopBtn")) {
          const btn = document.createElement("button");
          btn.id = "svTopBtn";
          btn.className = "btn-blue";
          btn.textContent = "Studio Voices";
          btn.onclick = () => FRUXA_STUDIO_VOICES.openModal();
          bar.insertBefore(btn, bar.firstChild);
        }
      };
      document.body.appendChild(s);
    }
  ],
  initAll: function () { this.addons.forEach(fn => { try { fn(); } catch (e) {} }); }
};
