const _H = ["raw", "githubusercontent", "com"].join(".");
window.FRUXA_SERVERS = {
  voiceRawFolder: "https://" + _H + "/guccidone0036-web/fruxastudio/main/voices/",
  servers: [
    { id: "primary", name: "Primary Vercel Server", url: "/api/tts", active: true }
  ],
  getActiveUrl: function () {
    const s = this.servers.find(x => x.active);
    return s ? s.url : "/api/tts";
  }
};
