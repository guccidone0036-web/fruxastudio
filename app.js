(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const els = {
    loginPanel:$("loginPanel"), appPanel:$("appPanel"), loginStatus:$("loginStatus"),
    globalStatus:$("globalStatus"), userEmail:$("userEmail"), signOut:$("signOut"),
    script:$("scriptText"), speakers:$("speakerList"), scriptStats:$("scriptStats"), ownerToggle:$("ownerToggle"), ownerPanel:$("ownerPanel")
  };
  let supabaseClient = null;
  let currentSession = null;
  const speakerSelections = new Map();
  const VOICE_BASE = "https://raw.githubusercontent.com/guccidone0036-web/fruxastudio/6ae098940abf37168e47e1618b51299d8a135519/voices/";
  const PLAN_SECONDS = {free:120,basic:3600,premium:8400};

  function getDeviceId() {
    const key = "fruxa_device_quota_id_v1";
    let value = "";
    try { value = window.localStorage.getItem(key) || ""; } catch (_) {}
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value)) {
      value = window.crypto && typeof window.crypto.randomUUID === "function"
        ? window.crypto.randomUUID()
        : "";
      if (!value) throw new Error("Is browser mein secure device quota ID support nahi hai.");
      try { window.localStorage.setItem(key, value); }
      catch (_) { throw new Error("Free quota ke liye browser storage enable hona zaroori hai."); }
    }
    return value;
  }
  function setStatus(el, message, isError) {
    el.textContent = message || "";
    el.className = isError ? "err small" : "muted small";
  }
  async function apiMe(session) {
    const response = await fetch("/api/me", {
      headers: {Authorization:"Bearer " + session.access_token,"X-Fruxa-Device-Id":getDeviceId()},
      cache:"no-store"
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || "Account usage load nahi hua.");
    return data;
  }
  function renderAccount(data) {
    const plan = data.plan;
    const cap = PLAN_SECONDS[plan];
    const used = Math.max(0, Number(data.used_seconds || 0));
    $("planName").textContent = plan.charAt(0).toUpperCase() + plan.slice(1);
    $("usageValue").textContent = (used / 60).toFixed(1) + " min";
    $("remainingValue").textContent = (Math.max(0, cap-used) / 60).toFixed(1) + " min";
    $("usageLimit").textContent = "of " + (cap / 60) + " min";
    $("usageNote").textContent = plan === "free"
      ? "Interim Free limit: 2 minute lifetime per browser profile; same profile ke doosre accounts ke saath shared hai. Alag browsers abhi alag quota de sakte hain."
      : "Paid plan quota har billing month reset hota hai.";
    $("upscalerStatus").textContent = plan === "free"
      ? "Free plan mein Image Upscaler included nahi hai."
      : "Plan access eligible hai, lekin AI model setup aur test pending hai.";
  }
  async function showSession(session) {
    currentSession = session;
    if (!session) {
      els.loginPanel.classList.remove("hidden");
      els.appPanel.classList.add("hidden");
      els.signOut.classList.add("hidden");
      els.userEmail.textContent = "";
      return;
    }
    const email = (session.user.email || "").toLowerCase();
    if (!email.endsWith("@gmail.com")) {
      await supabaseClient.auth.signOut();
      throw new Error("Sirf Gmail account allowed hai. Google se Gmail account select karein.");
    }
    els.loginPanel.classList.add("hidden");
    els.appPanel.classList.remove("hidden");
    els.signOut.classList.remove("hidden");
    els.userEmail.textContent = email;
    const data = await apiMe(session);
    renderAccount(data);
    if (data.is_owner) {
      els.ownerToggle.classList.remove("hidden");
      els.ownerPanel.classList.remove("hidden");
      await loadOwnerStats();
    } else {
      els.ownerToggle.classList.add("hidden");
      els.ownerPanel.classList.add("hidden");
    }
    updateScriptUI();
  }
  async function loadOwnerStats() {
    if (!currentSession) return;
    const status = $("ownerStatus");
    setStatus(status, "Owner stats load ho rahe hain…");
    try {
      const response = await fetch("/api/owner", {headers:{Authorization:"Bearer " + currentSession.access_token},cache:"no-store"});
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Owner stats load nahi hue.");
      $("ownerUsers").textContent = String(data.total_users || 0);
      $("ownerActive").textContent = String(data.active_users_30d || 0);
      $("ownerHours").textContent = Number(data.generated_hours || 0).toFixed(2) + " hr";
      const seconds = Number(data.generated_seconds || 0);
      $("ownerDuration").textContent = Math.floor(seconds/3600) + " hr " + Math.floor((seconds%3600)/60) + " min total";
      const compute = data.compute || {};
      $("ownerComputeState").textContent = compute.enabled
        ? "ON — manual switch enabled; billing guard still active."
        : compute.budget_paused
          ? "PAUSED — automatic billing safety lock is active."
          : "OFF — voice generation is disabled.";
      const table = document.createElement("table"); table.style.cssText="width:100%;border-collapse:collapse;font-size:13px;min-width:540px";
      const thead=document.createElement("thead"), head=document.createElement("tr");
      ["User Gmail","Plan","Generated","Last active"].forEach(label=>{const th=document.createElement("th");th.textContent=label;th.style.cssText="text-align:left;padding:8px;border-bottom:1px solid var(--line)";head.append(th);});
      thead.append(head);table.append(thead);const tbody=document.createElement("tbody");
      (data.users||[]).forEach(user=>{const tr=document.createElement("tr");const mins=Math.floor(Number(user.generated_seconds||0)/60);
        [user.email||"—",user.plan||"free",Math.floor(mins/60)+" hr "+(mins%60)+" min",user.last_seen_at?new Date(user.last_seen_at).toLocaleString():"Not yet active"].forEach(value=>{const td=document.createElement("td");td.textContent=String(value);td.style.cssText="padding:8px;border-bottom:1px solid var(--line)";tr.append(td);});tbody.append(tr);
      });table.append(tbody);$("ownerTable").replaceChildren(table);setStatus(status,"Stats updated. Total completed generation jobs ka sum hai.");
    } catch(error) { setStatus(status,error.message||"Owner stats error.",true); }
  }
  function parseSpeakers(text) {
    const names = new Set();
    for (const line of text.split(/\r?\n/)) {
      const match = line.trim().match(/^([^:]{1,35}):\s*(.*)$/);
      if (match && match[1].trim()) names.add(match[1].trim());
    }
    return Array.from(names).slice(0,30);
  }
  function updateScriptUI() {
    const text = els.script.value;
    const words = text.trim() ? text.trim().split(/\s+/).length : 0;
    const names = parseSpeakers(text);
    els.scriptStats.textContent = words + " words · " + names.length + " speakers";
    els.speakers.replaceChildren();
    if (!names.length) {
      const p = document.createElement("p"); p.className="muted"; p.textContent="Script likhne par speakers yahan dikhenge."; els.speakers.append(p); return;
    }
    names.forEach((name) => {
      const row = document.createElement("div"); row.className="voice";
      const info = document.createElement("div");
      const title = document.createElement("strong"); title.textContent=name;
      const hint = document.createElement("div"); hint.className="muted small"; hint.textContent="Voice select karein";
      info.append(title,hint);
      const select = document.createElement("select"); select.setAttribute("aria-label",name+" voice"); select.dataset.speaker=name;
      const placeholder = document.createElement("option"); placeholder.value=""; placeholder.textContent="Choose voice"; select.append(placeholder);
      (window.FRUXA_VOICES || []).forEach((voice) => {
        const option=document.createElement("option"); option.value=voice.file; option.textContent=voice.name.replace(/^\d+\.\s*/,""); select.append(option);
      });
      const preview = document.createElement("button"); preview.className="secondary"; preview.textContent="Preview"; preview.disabled=true;
      select.addEventListener("change", () => {
        speakerSelections.set(name, select.value);
        const voice=(window.FRUXA_VOICES||[]).find(v=>v.file===select.value);
        hint.textContent=voice ? voice.cat+" · "+voice.name : "Voice select karein";
        preview.disabled=!voice;
        preview.onclick=()=>{const audio=new Audio(VOICE_BASE+voice.file);audio.play().catch(()=>setStatus(els.globalStatus,"Voice preview play nahi ho paya.",true));};
      });
      row.append(info,select,preview); els.speakers.append(row);
      if(select.value) select.dispatchEvent(new Event("change"));
    });
  }
  els.ownerToggle.addEventListener("click",()=>{els.ownerPanel.classList.toggle("hidden");if(!els.ownerPanel.classList.contains("hidden"))loadOwnerStats();});
  $("ownerRefresh").addEventListener("click",loadOwnerStats);
  async function setOwnerCompute(action) {
    if (!currentSession) return;
    const status = $("ownerStatus");
    $("ownerEnable").disabled = true;
    $("ownerDisable").disabled = true;
    setStatus(status, action === "enable" ? "Compute ON request bhej rahe hain…" : "Compute OFF request bhej rahe hain…");
    try {
      const response = await fetch("/api/owner", {
        method:"POST",
        headers:{
          Authorization:"Bearer " + currentSession.access_token,
          "Content-Type":"application/json"
        },
        body:JSON.stringify({action}),
        cache:"no-store"
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || "Compute switch update nahi hua.");
      setStatus(status, data.message || "Compute switch updated.");
      await loadOwnerStats();
    } catch(error) {
      setStatus(status, error.message || "Compute switch error.", true);
    } finally {
      $("ownerEnable").disabled = false;
      $("ownerDisable").disabled = false;
    }
  }
  $("ownerEnable").addEventListener("click", () => setOwnerCompute("enable"));
  $("ownerDisable").addEventListener("click", () => setOwnerCompute("disable"));
  $("googleLogin").addEventListener("click", async () => {
    try {
      setStatus(els.loginStatus,"Google sign-in khol rahe hain…");
      const {error}=await supabaseClient.auth.signInWithOAuth({
        provider:"google",
        options:{redirectTo:window.location.origin,queryParams:{prompt:"select_account"}}
      });
      if(error) throw error;
    } catch(error) { setStatus(els.loginStatus,error.message || "Google sign-in failed.",true); }
  });
  els.signOut.addEventListener("click", async () => {
    const {error}=await supabaseClient.auth.signOut();
    if(error) setStatus(els.globalStatus,error.message,true);
    else await showSession(null);
  });
  els.script.addEventListener("input",updateScriptUI);
  $("clearScript").addEventListener("click",()=>{els.script.value="";updateScriptUI();});
  $("downloadScript").addEventListener("click",()=>{
    const blob=new Blob([els.script.value],{type:"text/plain;charset=utf-8"});
    const url=URL.createObjectURL(blob),a=document.createElement("a");
    a.href=url;a.download="fruxa-script.txt";a.click();URL.revokeObjectURL(url);
  });
  $("scriptFile").addEventListener("change",async(event)=>{
    const file=event.target.files && event.target.files[0];if(!file)return;
    if(file.size>1024*1024){setStatus(els.globalStatus,"TXT file 1 MB se chhoti honi chahiye.",true);return;}
    els.script.value=await file.text();updateScriptUI();event.target.value="";
  });
  async function init() {
    try {
      if(!window.supabase || !window.supabase.createClient) throw new Error("Supabase client load nahi hua.");
      const response=await fetch("/api/config",{cache:"no-store"});
      const config=await response.json().catch(()=>({}));
      if(!response.ok) throw new Error(config.error || "Server configuration missing hai.");
      supabaseClient=window.supabase.createClient(config.supabaseUrl,config.supabaseAnonKey,{
        auth:{storage:window.sessionStorage,persistSession:true,autoRefreshToken:true,detectSessionInUrl:true}
      });
      const {data:{session},error}=await supabaseClient.auth.getSession();
      if(error) throw error;
      await showSession(session);
      supabaseClient.auth.onAuthStateChange((_event,nextSession)=>{
        setTimeout(()=>showSession(nextSession).catch(error=>setStatus(els.globalStatus,error.message,true)),0);
      });
    } catch(error) {
      setStatus(els.loginStatus,error.message || "Setup pending hai.",true);
    }
  }
  init();
})();
