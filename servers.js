const _H = ["raw", "githubusercontent", "com"].join(".");
window.FRUXA_SERVERS = {
  voiceRawFolder: "https://" + _H + "/guccidone0036-web/fruxastudio/main/voices/",
  parallelWorkers: 3,
  servers: [
    { id: "s1", name: "Turbo Node 1 (Primary)", url: "/api/tts?node=1", active: true },
    { id: "s2", name: "Turbo Node 2 (Fast)", url: "/api/tts?node=2", active: true },
    { id: "s3", name: "Turbo Node 3 (Boost)", url: "/api/tts?node=3", active: true }
  ],
  getActiveServers: function () {
    const list = this.servers.filter(x => x.active);
    return list.length ? list : [{ url: "/api/tts" }];
  },
  getActiveUrl: function () {
    return this.getActiveServers()[0].url;
  }
};
