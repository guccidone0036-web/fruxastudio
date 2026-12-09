const _H = ["raw", "githubusercontent", "com"].join(".");
window.FRUXA_SERVERS = {
  voiceRawFolder: "https://" + _H + "/guccidone0036-web/fruxastudio/main/voices/",
  parallelWorkers: 10,
  servers: [
    { id: "s1", name: "Turbo Node 1", url: "/api/tts?node=1", active: true },
    { id: "s2", name: "Turbo Node 2", url: "/api/tts?node=2", active: true },
    { id: "s3", name: "Turbo Node 3", url: "/api/tts?node=3", active: true },
    { id: "s4", name: "Turbo Node 4", url: "/api/tts?node=4", active: true },
    { id: "s5", name: "Turbo Node 5", url: "/api/tts?node=5", active: true }
  ],
  getActiveServers: function () {
    const list = this.servers.filter(x => x.active);
    return list.length ? list : [{ url: "/api/tts" }];
  },
  getActiveUrl: function () {
    return this.getActiveServers()[0].url;
  }
};
