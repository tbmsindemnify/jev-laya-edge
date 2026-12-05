const HOST = "org.jevlaya.page_classifier";

async function foreground() {
  const [tab] = await chrome.tabs.query({active: true, lastFocusedWindow: true});
  return tab;
}

async function activate(expectedTabId) {
  const [{enabled}, tab] = await Promise.all([chrome.storage.local.get("enabled"), foreground()]);
  if (!enabled || !tab?.id || !/^https?:/.test(tab.url ?? "")) return;
  if (expectedTabId !== undefined && expectedTabId !== tab.id) return;

  const target = {tabId: tab.id};
  const [{result: installed, documentId}] = await chrome.scripting.executeScript({
    target,
    files: ["page.js"],
  });
  if (installed) {
    await chrome.scripting.insertCSS({
      target: documentId ? {tabId: tab.id, documentIds: [documentId]} : target,
      files: ["highlights.css"],
    });
  }
}

async function refreshAction() {
  const {enabled} = await chrome.storage.local.get("enabled");
  await Promise.all([
    chrome.action.setBadgeBackgroundColor({color: "#12633f"}),
    chrome.action.setBadgeText({text: enabled ? "ON" : ""}),
    chrome.action.setPopup({popup: enabled ? "" : "off.html"}),
    chrome.action.setTitle({title: enabled ? "Jev · Stop in all tabs" : "Jev · Alt+Shift+J to start"}),
  ]);
}

function activateCurrent(tabId) {
  activate(tabId).catch(() => {});
}

let toggles = Promise.resolve();
function changeMode(allowStart) {
  toggles = toggles.then(async () => {
    const {enabled} = await chrome.storage.local.get("enabled");
    if (!enabled && !allowStart) return;
    await chrome.storage.local.set({enabled: !enabled});
    if (!enabled) activateCurrent();
  }).catch(error => console.warn("Jev toggle:", error.message));
}

chrome.action.onClicked.addListener(() => changeMode(false));
chrome.commands.onCommand.addListener(command => {
  if (command === "basilisk-toggle") changeMode(true);
});

chrome.tabs.onActivated.addListener(({tabId}) => activateCurrent(tabId));
chrome.tabs.onUpdated.addListener((tabId, change, tab) => {
  if (change.status === "complete" && tab.active) activateCurrent(tabId);
});
chrome.windows.onFocusChanged.addListener(windowId => {
  if (windowId !== chrome.windows.WINDOW_ID_NONE) activateCurrent();
});

function initialize() {
  refreshAction().catch(() => {});
  activateCurrent();
}
chrome.runtime.onStartup.addListener(initialize);
chrome.runtime.onInstalled.addListener(initialize);
chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && changes.enabled) refreshAction().catch(() => {});
});

async function classify(message, sender) {
  const [{enabled, criterion = ""}, tab] = await Promise.all([
    chrome.storage.local.get(["enabled", "criterion"]),
    foreground(),
  ]);
  if (!enabled || tab?.id !== sender.tab.id || criterion !== message.criterion ||
      (sender.documentLifecycle && sender.documentLifecycle !== "active")) {
    return {paused: true};
  }

  return chrome.runtime.sendNativeMessage(HOST, {criterion, items: message.items, scored: message.scored === true});
}

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (message.type !== "jev:classify" || sender.tab?.id == null || sender.frameId !== 0) return false;
  classify(message, sender).then(reply, error => {
    console.warn("Jev native host:", error.message);
    reply({error: "Jev could not reach its local helper. Check that the helper is installed."});
  });
  return true;
});
