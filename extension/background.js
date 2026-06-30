const API = "http://127.0.0.1:9876";

function blockPageUrl(domain) {
  const page = chrome.runtime.getURL("blocked.html");
  return `${page}?site=${encodeURIComponent(domain)}`;
}

async function fetchConfig() {
  const r = await fetch(`${API}/status`);
  if (!r.ok) throw new Error("API unavailable");
  return r.json();
}

async function fetchDomains() {
  const r = await fetch(`${API}/domains`);
  if (!r.ok) throw new Error("domains failed");
  const data = await r.json();
  return data.domains || [];
}

function isUnlocked(status) {
  const state = status.state || {};
  if (!state.unlock_until) return false;
  return new Date(state.unlock_until) > new Date();
}

function shouldBlock(status) {
  if (!status.chrome_enabled) return false;
  if (isUnlocked(status)) return false;
  const state = status.state || {};
  return state.active && state.blocked !== false;
}

function domainToRule(domain, id) {
  return {
    id,
    priority: 1,
    action: {
      type: "redirect",
      redirect: { url: blockPageUrl(domain) },
    },
    condition: {
      requestDomains: [domain],
      resourceTypes: ["main_frame"],
    },
  };
}

async function allRuleIds() {
  const existing = await chrome.declarativeNetRequest.getDynamicRules();
  return existing.map((r) => r.id);
}

async function applyRules(domains) {
  const rules = domains.map((d, i) => domainToRule(d, i + 1));
  await chrome.declarativeNetRequest.updateDynamicRules({
    removeRuleIds: await allRuleIds(),
    addRules: rules,
  });
}

async function clearRules() {
  await chrome.declarativeNetRequest.updateDynamicRules({
    removeRuleIds: await allRuleIds(),
    addRules: [],
  });
}

async function syncRules() {
  let domains = [];
  let block = false;
  try {
    const status = await fetchConfig();
    block = shouldBlock(status);
    if (block) {
      domains = await fetchDomains();
      await chrome.storage.local.set({ domains });
    }
  } catch (e) {
    console.warn("brainrot-guard API sync failed:", e);
    const stored = await chrome.storage.local.get(["domains"]);
    domains = stored.domains || [];
    block = domains.length > 0;
  }

  if (!block || domains.length === 0) {
    await clearRules();
    return { ok: true, rules: 0 };
  }

  await applyRules(domains);
  return { ok: true, rules: domains.length };
}

async function wipeLegacyRules() {
  await clearRules();
}

chrome.runtime.onInstalled.addListener(async () => {
  chrome.action.setBadgeText({ text: "" });
  await wipeLegacyRules();
  await syncRules();
  chrome.alarms.create("sync", { periodInMinutes: 1 });
});

chrome.runtime.onStartup.addListener(() => syncRules());

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "sync") syncRules();
});

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg && msg.sync) {
    syncRules().then((r) => sendResponse(r));
    return true;
  }
});

syncRules();
