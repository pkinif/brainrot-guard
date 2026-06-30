const API = "http://127.0.0.1:9876";
const params = new URLSearchParams(location.search);
const site = params.get("site") || "this site";

document.getElementById("site-msg").textContent =
  site + " is blocked. Idle energy? Use your body.";

let remaining = 0;
let timerId = null;

function showError(msg) {
  const el = document.getElementById("result");
  el.textContent = msg;
  el.classList.remove("hidden");
  document.getElementById("retry-btn").classList.remove("hidden");
}

function resetUi() {
  clearInterval(timerId);
  timerId = null;
  document.getElementById("idle").classList.remove("hidden");
  document.getElementById("active").classList.add("hidden");
  document.getElementById("honesty").classList.add("hidden");
  document.getElementById("result").classList.add("hidden");
  document.getElementById("retry-btn").classList.add("hidden");
  document.getElementById("result").textContent = "";
}

document.getElementById("retry-btn").onclick = resetUi;

async function api(path, body) {
  try {
    const r = await fetch(API + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : "{}",
    });
    const data = await r.json();
    if (!r.ok || data.ok === false) {
      return { ok: false, error: data.error || "Request failed" };
    }
    return data;
  } catch (e) {
    return {
      ok: false,
      error: "Service not running. Run: brainrot-guard repair",
    };
  }
}

async function redirectUnlocked() {
  chrome.runtime.sendMessage({ sync: true }, () => {
    setTimeout(() => {
      if (site) location.href = "https://" + site;
    }, 600);
  });
}

async function checkAlreadyUnlocked() {
  try {
    const r = await fetch(API + "/status");
    if (!r.ok) throw new Error("status failed");
    const s = await r.json();
    const until = s.state && s.state.unlock_until;
    if (until && new Date(until) > new Date()) {
      document.getElementById("site-msg").textContent =
        "Already unlocked. Opening " + site + "...";
      document.getElementById("idle").classList.add("hidden");
      await redirectUnlocked();
    }
  } catch (_e) {
    showError("Service not running. Run: brainrot-guard repair");
    document.getElementById("start-btn").disabled = true;
  }
}

document.getElementById("start-btn").onclick = async () => {
  const btn = document.getElementById("start-btn");
  btn.disabled = true;
  const data = await api("/unlock/begin");
  btn.disabled = false;
  if (!data.ok) {
    showError(data.error || "Cannot start unlock.");
    return;
  }
  if (data.already_unlocked) {
    document.getElementById("site-msg").textContent =
      "Already unlocked. Opening " + site + "...";
    document.getElementById("idle").classList.add("hidden");
    await redirectUnlocked();
    return;
  }
  document.getElementById("idle").classList.add("hidden");
  document.getElementById("active").classList.remove("hidden");
  document.getElementById("challenge").textContent = data.prompt;
  remaining = data.duration_seconds;
  tick();
  timerId = setInterval(tick, 250);
};

function tick() {
  const m = Math.floor(remaining / 60).toString().padStart(2, "0");
  const s = (remaining % 60).toString().padStart(2, "0");
  document.getElementById("timer").textContent = m + ":" + s;
  if (remaining <= 0) {
    clearInterval(timerId);
    document.getElementById("active").classList.add("hidden");
    document.getElementById("honesty").classList.remove("hidden");
    return;
  }
  remaining -= 0.25;
}

async function finish(honest) {
  const data = await api("/unlock/complete", { honest });
  document.getElementById("honesty").classList.add("hidden");
  const el = document.getElementById("result");
  el.classList.remove("hidden");
  if (!data.ok) {
    el.textContent = data.error || "Unlock failed.";
    document.getElementById("retry-btn").classList.remove("hidden");
    return;
  }
  if (data.granted) {
    let msg = "Unlocked for " + data.minutes + " min. Go. Re-block is automatic.";
    if (data.hosts_stale) {
      msg +=
        " If the site refuses to connect, run once in PowerShell (admin): brainrot-guard fix-hosts";
    }
    el.textContent = msg;
    await redirectUnlocked();
  } else {
    el.textContent = data.message || "Respect. Sites stay blocked.";
    document.getElementById("retry-btn").classList.remove("hidden");
  }
}

document.getElementById("yes-btn").onclick = () => finish(true);
document.getElementById("no-btn").onclick = () => finish(false);

checkAlreadyUnlocked();
