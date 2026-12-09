window.FRUXA_PLUGINS = {
  addons: [],
  initAll: function () { this.addons.forEach(fn => { try { fn(); } catch (e) {} }); }
};
