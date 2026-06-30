document.getElementById("sync").onclick = async () => {
  const el = document.getElementById("status");
  el.textContent = "Syncing...";
  try {
    const r = await chrome.runtime.sendMessage({ sync: true });
    el.textContent = r && r.rules ? `${r.rules} rules active` : "Rules cleared";
  } catch (e) {
    el.textContent = "Sync failed — is service running?";
  }
};
