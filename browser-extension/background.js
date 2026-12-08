// GlassDeck Media Bridge
// Keeps a WebSocket to GlassDeck (ws://127.0.0.1:47819). When you click the
// Now Playing tile, GlassDeck asks every connected browser to bring the tab
// that is playing that title to the front.
//
// Chrome 116+ keeps an extension service worker alive while its WebSocket
// is active; GlassDeck pings every 20 s, and an alarm reconnects after a
// browser restart or when GlassDeck was not running yet.

const URL_WS = "ws://127.0.0.1:47819/glassdeck";
let ws = null;
let retry = 0;

function browserName() {
  const brands = (navigator.userAgentData && navigator.userAgentData.brands) || [];
  const names = brands.map(b => b.brand.toLowerCase());
  if (names.some(n => n.includes("brave"))) return "brave";
  if (names.some(n => n.includes("edge"))) return "edge";
  if (names.some(n => n.includes("opera"))) return "opera";
  if (names.some(n => n.includes("vivaldi"))) return "vivaldi";
  if (names.some(n => n.includes("google chrome"))) return "chrome";
  return "chromium";
}

function connect() {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
  try {
    ws = new WebSocket(URL_WS);
  } catch (e) {
    return;
  }
  ws.onopen = () => {
    retry = 0;
    send({ type: "hello", browser: browserName(), version: chrome.runtime.getManifest().version });
  };
  ws.onmessage = ev => {
    let msg;
    try { msg = JSON.parse(ev.data); } catch (e) { return; }
    if (msg.type === "ping") send({ type: "pong" });
    else if (msg.type === "focus") focusPlaying(msg).then(r => send({ type: "result", id: msg.id, ...r }));
  };
  ws.onclose = () => {
    ws = null;
    // back off: 2 s, 4 s … max 30 s (the alarm below also retries)
    retry = Math.min(retry + 1, 4);
    setTimeout(connect, Math.min(30000, 1000 * 2 ** retry));
  };
  ws.onerror = () => {};   // onclose follows
}

function send(obj) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
}

const norm = s => (s || "").toLowerCase().replace(/\s+/g, " ").trim();

async function focusPlaying({ title }) {
  const want = norm(title);
  const all = await chrome.tabs.query({});
  const audible = all.filter(t => t.audible);
  const byTitle = t => want && norm(t.title).includes(want.slice(0, 60));
  const pick =
    audible.find(byTitle) ||
    all.find(byTitle) ||
    (audible.length === 1 ? audible[0] : null);
  if (!pick) return { found: false };
  await chrome.tabs.update(pick.id, { active: true });
  const win = await chrome.windows.get(pick.windowId);
  const update = { focused: true };
  if (win.state === "minimized") update.state = "normal";
  await chrome.windows.update(pick.windowId, update);
  return { found: true, tabTitle: pick.title, windowId: pick.windowId };
}

chrome.alarms.create("glassdeck-reconnect", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(a => { if (a.name === "glassdeck-reconnect") connect(); });
chrome.runtime.onStartup.addListener(connect);
chrome.runtime.onInstalled.addListener(connect);
connect();
