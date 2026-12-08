// Eden Trader: the phone app. Three tabs (Chart, Calls, History) read the trading server's API; the notifications
// come from the native service (TraderService.java), which reads the same server and key from the app's storage.
'use strict';

const DEFAULT_SERVER = 'https://trade.munimo.online';
const P = () => (window.Capacitor && Capacitor.Plugins) || {};
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const num = (x, d = 2) => (x == null || isNaN(x)) ? '-' : Number(x).toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d });
const pts = (x) => (x == null || isNaN(x)) ? '-' : (x > 0 ? '+' : '') + Math.round(x);

let cfg = { server: '', key: '' };
let view = 'chart';
let histFilter = 'ALL';
let histShown = 60;
let history = null;
let timer = null;
let evList = [], evLast = 0;

// ---------------- settings (Capacitor Preferences = the native service's storage; localStorage in a browser) -----
async function getPref(k) {
  const Pr = P().Preferences;
  if (Pr) { const r = await Pr.get({ key: k }); return r && r.value || ''; }
  try { return localStorage.getItem(k) || ''; } catch (e) { return ''; }
}
async function setPref(k, v) {
  const Pr = P().Preferences;
  if (Pr) return Pr.set({ key: k, value: v });
  try { localStorage.setItem(k, v); } catch (e) { /* private mode */ }
}
const NATIVE = !!(window.Capacitor && window.Capacitor.isNativePlatform && window.Capacitor.isNativePlatform());
async function loadCfg() {
  if (!NATIVE && /^https?:$/.test(location.protocol) && location.pathname.startsWith('/web')) {
    await setPref('server', location.origin);          // in a web browser, from the server itself
  }
  const qk = new URLSearchParams(location.search).get('key');
  if (qk) {                                           // .../web/?key=... remembers the key, then hides it
    await setPref('key', qk);
    window.history.replaceState(null, '', location.pathname);
  }
  cfg.server = (await getPref('server')) || DEFAULT_SERVER;
  cfg.key = await getPref('key');
}
const ready = () => cfg.server && cfg.key;
const api = (path) => cfg.server.replace(/\/+$/, '') + path + (path.includes('?') ? '&' : '?') + 'key=' + encodeURIComponent(cfg.key);

async function getJSON(path) {
  const r = await fetch(api(path), { cache: 'no-store' });
  if (r.status === 403) throw new Error('The server refused the key: check it in Settings.');
  if (!r.ok) throw new Error('Server error ' + r.status);
  return r.json();
}
function live(ok, msg) {
  const el = $('live');
  el.className = 'live ' + (ok ? 'ok' : 'bad');
  el.title = msg || (ok ? 'connected' : 'not connected');
}

// ---------------- views ----------------
function show(v) {
  view = v;
  for (const s of document.querySelectorAll('.view')) s.classList.add('hidden');
  $('v-' + v).classList.remove('hidden');
  for (const b of document.querySelectorAll('nav button')) b.classList.toggle('on', b.dataset.v === v);
  const fr = $({chart: 'chart-frame', options: 'opt-frame', btc: 'btc-frame', flow: 'flow-frame'}[v]);
  if (fr) fr.dataset.tries = '0';                     // a tap on the tab always allows another try
  refresh();
}

// a chart page left open for hours (the app in the background) loads again, so it has the server's newest version
const stale = (f) => Date.now() - (+f.dataset.at || 0) > 30 * 60 * 1000;

// each tab's page tells the app when it has loaded; a page that never did (the server was restarting for an update, or
// no network) loads again when its tab is shown, and every 15 seconds while it is on screen (for up to 10 minutes)
window.addEventListener('message', (e) => {
  if (!e.data || e.data.eden !== 'loaded') return;
  for (const id of ['chart-frame', 'opt-frame', 'btc-frame', 'flow-frame']) {
    const f = $(id);
    if (f && f.contentWindow === e.source) { f.dataset.ok = '1'; f.dataset.tries = '0'; }
  }
});
const failed = (f) => !!f.dataset.src && f.dataset.ok !== '1' && Date.now() - (+f.dataset.at || 0) > 15000 && (+f.dataset.tries || 0) < 40;
function loadFrame(f, src) {
  if (f.dataset.src === src && !stale(f) && !failed(f)) return;
  f.dataset.tries = String(f.dataset.src === src && f.dataset.ok !== '1' ? (+f.dataset.tries || 0) + 1 : 0);
  f.src = src; f.dataset.src = src; f.dataset.at = Date.now(); f.dataset.ok = '';
}

function chartView() {
  const f = $('chart-frame');
  $('chart-empty').classList.toggle('hidden', !!ready());
  f.classList.toggle('hidden', !ready());
  if (!ready()) return;
  const src = cfg.server.replace(/\/+$/, '') + '/?key=' + encodeURIComponent(cfg.key);
  loadFrame(f, src);
}

function optionsView() {
  const f = $('opt-frame');
  $('opt-empty').classList.toggle('hidden', !!ready());
  f.classList.toggle('hidden', !ready());
  if (!ready()) return;
  const src = cfg.server.replace(/\/+$/, '') + '/options?key=' + encodeURIComponent(cfg.key);
  loadFrame(f, src);
}

function btcView() {
  const f = $('btc-frame');
  $('btc-empty').classList.toggle('hidden', !!ready());
  f.classList.toggle('hidden', !ready());
  if (!ready()) return;
  const src = cfg.server.replace(/\/+$/, '') + '/btc?key=' + encodeURIComponent(cfg.key);
  loadFrame(f, src);
}

// the Flow screen: heavyweights, dealer gamma, basis / order book, realised vs implied volatility, all assets
function flowView() {
  const f = $('flow-frame');
  $('flow-empty').classList.toggle('hidden', !!ready());
  f.classList.toggle('hidden', !ready());
  if (!ready()) return;
  loadFrame(f, cfg.server.replace(/\/+$/, '') + '/flow?key=' + encodeURIComponent(cfg.key));
}

function tgts(c) {
  // T1 = where the call books half (or its one target); T2 / T3 = the next price levels after it, for reference;
  // the % = how often calls of this kind got there (2023-2026)
  if (!c.targets) return '-';
  return c.targets.map((v, k) => `<span class="${c.hit && c.hit[k] ? 'ok' : ''}">T${k + 1} ${num(v, 0)}${k === 0 ? ' (' + esc(c.t1 || 'book half') + ')' : ''}${c.prob && c.prob[k] != null ? ' ' + c.prob[k] + '%' : ''}${c.hit && c.hit[k] ? ' ✓' : ''}</span>`).join(' · ');
}

// the breakout and magnet calls: right most often in 2026 (75-92% of them made money); see the Settings switch
const CORE = ['breakout', 'magnet'];

function callCard(c) {
  const side = c.side === 'BUY' ? 'buy' : 'sell';
  const res = c.open ? `<span class="open">open</span>` : `<b class="${c.pts > 0 ? 'ok' : 'no'}">${pts(c.pts)} pts</b>`;
  const hit = c.success ? `<span class="ok">✓ reached ${c.need} pts</span>` : (c.stopped ? `<span class="no">stop hit before ${c.need} pts</span>` : `<span class="muted">needs ${c.need} pts</span>`);
  return `<div class="call">
    <div class="row"><div><span class="badge ${side}">${c.side}</span> <b>${esc(c.time)}</b> <span class="muted">${esc(c.setup)}</span>${CORE.includes(c.setup) ? ' <span class="badge core">core</span>' : ''}</div><div>${res}</div></div>
    <div class="kv">
      <span>Entry</span><span>${num(c.entry)} · ${esc(c.option || '')}</span>
      <span>Stop</span><span>${num(c.stop)}${c.open && c.stop_now !== c.stop ? ' → now ' + num(c.stop_now) : ''}</span>
      <span>Status</span><span>${esc(c.status)}</span>
      <span>Targets</span><span>${tgts(c)}</span>
      <span>Went its way</span><span>${pts(c.mfe)} pts · ${hit}</span>
      <span>Went against</span><span>${c.mae == null ? '-' : '-' + Math.round(c.mae)} pts</span>
      ${c.delta ? `<span>Delta</span><span class="${c.delta.tag === 'with' ? 'ok' : c.delta.tag === 'against' ? 'no' : 'muted'}">${c.delta.tag === 'with' ? '<b>D ' + c.side + '</b> (paper) · ' : ''}${esc(c.delta.text)}</span>` : ''}
    </div></div>`;
}

async function callsView() {
  if (!ready()) { $('calls').innerHTML = '<div class="empty">Set the server and key in Settings (⚙) first.</div>'; return; }
  try {
    const [st, ev] = await Promise.all([getJSON('/api/state'), getJSON('/api/events?all=1&since=' + evLast)]);
    evList = evList.concat(ev.events || []).slice(-30);           // only the new alerts come each time
    if (ev.last != null) evLast = Math.max(evLast, ev.last);
    live(true, 'updated ' + st.updated);
    const parts = [];
    for (const n of ['nifty', 'sensex']) {
      const d = st.indices[n];
      if (!d) continue;
      const calls = d.calls || [];
      parts.push(`<div class="card">
        <div class="row"><div class="idx">${esc(d.name)}</div><div class="price">${num(d.last)}${d.live ? `<span class="livepx">● live ${esc(d.live)}</span>` : ''}</div></div>
        <div class="status">${esc(d.day || '')} · ${calls.length ? calls.length + ' call' + (calls.length > 1 ? 's' : '') + ' today' : 'no call yet today'} · updated ${esc(d.updated || '')}</div>
        ${d.trend ? `<div class="trend ${d.trend.dir < 0 ? 'dn' : d.trend.dir > 0 ? 'up' : ''}">${esc(d.trend.short)}</div>` : ''}
        ${calls.slice().reverse().map(callCard).join('')}
        ${d.plan ? `<details><summary>Today's plan</summary><pre>${esc(d.plan)}</pre></details>` : ''}
      </div>`);
    }
    const dp = st.delta && st.delta.groups;
    if (dp) {                                                     // the paper score of the delta (order flow) tags
      const row = (k) => { const g = dp[k] || {n: 0, won: 0, pts: 0}; return `<span>${esc(k)}</span><span>${g.n} trades, ${g.won} won, ${pts(g.pts)} pts</span>`; };
      parts.push(`<div class="card"><div class="idx">Delta (order flow), paper only</div>
        <div class="status">D BUY / D SELL = a call the Nifty future's delta agreed with. Not traded: watching whether they do better${st.delta.since ? ' (since ' + esc(st.delta.since) + ')' : ''}.</div>
        <div class="kv">${row('D calls (delta agreed)')}${row('delta against')}${row('delta flat')}</div></div>`);
    }
    $('calls').innerHTML = parts.join('') || '<div class="empty">The server has no data yet today.</div>';
    const evs = evList.slice().reverse();
    $('feed').innerHTML = evs.map((e) => `<div class="ev"><div class="t">${esc(e.title)}</div><div class="when">${esc(e.at)}</div>
      <div class="small">${esc(e.text).slice(0, 400)}</div></div>`).join('') || '<p class="muted">No alerts yet.</p>';
  } catch (e) {
    live(false, e.message);
    $('calls').innerHTML = `<div class="empty">${esc(e.message || 'Cannot reach the server.')}</div>`;
  }
}

function statCard(label, s) {
  const a = s.all, l = s.last30;
  const tr = a.t1 == null ? '' : `<div class="lbl">T1 ${a.t1}% · T2 ${a.t2}% · T3 ${a.t3}%</div>`;
  const ud = a.up == null ? '' : `<div class="lbl">avg <span class="ok">+${a.up}</span> / <span class="no">-${a.down}</span> pts</div>`;
  return `<div class="stat"><div class="lbl">${label}</div><div class="big">${a.rate == null ? '-' : a.rate + '%'}</div>
    <div class="lbl">${a.success}/${a.calls} calls · ${pts(a.pts)} pts</div>${ud}${tr}
    <div class="lbl">last 30 days ${l.rate == null ? '-' : l.rate + '%'} (${l.success}/${l.calls})</div></div>`;
}

function renderHistory() {
  if (!history) return;
  const r = history.rule || {};
  const cp = history.cpr || {};
  $('rule').textContent = `A call is a success when the index went at least ${r.NIFTY || 50} points (Nifty) / ${r.SENSEX || 150} points (Sensex) its way before the stop loss. The extra calls (CPR break, open high low, gap fill, second chance, OI wall) have their own cards: one is a success when it reached its target before its stop (second chance: ${r.NIFTY || 50} / ${r.SENSEX || 150} points); they win less often than the others (about 4-6 in 10) and still made money. Points = the call's result after costs. avg + / - = how far the index went its way (before the stop) and against it (while the call was open). T1 = how often the call reached its book-half price (a volume-line or CPR break call: its target); T2 / T3 = how often the next two price levels after it were reached.`;
  const st = history.stats;
  $('stats').innerHTML = statCard('All', st.ALL) + statCard('Nifty', st.NIFTY) + statCard('Sensex', st.SENSEX) +
    (st['X NIFTY'] ? statCard('Extra calls Nifty', st['X NIFTY']) : '') + (st['X SENSEX'] ? statCard('Extra calls Sensex', st['X SENSEX']) : '');
  const cb = document.querySelector('.filter [data-f="X"]');
  if (cb) cb.classList.toggle('hidden', !st['X NIFTY'] && !st['X SENSEX']);
  const extra = ['cpr break', 'open high low', 'gap fill', 'second chance', 'oi wall'];
  const rows = history.calls.filter((c) => histFilter === 'ALL' || c.index === histFilter || (histFilter === 'X' && extra.includes(c.setup)));
  let html = '', day = '';
  for (const c of rows.slice(0, histShown)) {
    if (c.d !== day) { day = c.d; html += `<div class="day">${esc(new Date(day + 'T00:00:00').toDateString())}</div>`; }
    html += `<div class="h"><div class="mark ${c.success ? 'ok' : 'no'}">${c.success ? '✓' : '✗'}</div>
      <div><b>${esc(c.index)}</b> <span class="badge ${c.side === 'BUY' ? 'buy' : 'sell'}">${c.side}</span> ${esc(c.time)}
        <div class="sub">${esc(c.setup)} at ${num(c.entry)} · <span class="ok">${pts(c.mfe)}</span> / <span class="no">-${Math.round(c.mae || 0)}</span>${c.hit ? ' · ' + c.hit.map((h, k) => 'T' + (k + 1) + (h ? '✓' : '·')).join(' ') : ''}</div></div>
      <div class="pts ${c.pts > 0 ? 'ok' : 'no'}">${pts(c.pts)}</div></div>`;
  }
  $('hist').innerHTML = html || '<p class="muted">No calls yet.</p>';
  $('more').classList.toggle('hidden', rows.length <= histShown);
}

async function historyView() {
  if (!ready()) { $('hist').innerHTML = '<div class="empty">Set the server and key in Settings (⚙) first.</div>'; return; }
  try {
    history = await getJSON('/api/history');
    live(true);
    renderHistory();
  } catch (e) {
    live(false, e.message);
    $('hist').innerHTML = `<div class="empty">${esc(e.message || 'Cannot reach the server.')}</div>`;
  }
}

function settingsView() {
  $('s-server').value = cfg.server || DEFAULT_SERVER;
  $('s-key').value = cfg.key || '';
  optAlerts();
  btcAlerts();
  coreAlerts();
  flowAlerts();
}

// the option alerts switch is kept on the server, so the notification service (and every phone) follows it
let optOn = null;
async function optAlerts(change) {
  const b = $('s-opt');
  if (!ready()) { b.textContent = 'Option alerts: set the server and key first'; return; }
  try {
    const d = await getJSON('/api/settings' + (change == null ? '' : '?opt_alerts=' + (change ? 1 : 0)));
    optOn = !!d.opt_alerts;
    b.textContent = optOn ? 'Option alerts: ON (tap to turn off)' : 'Option alerts: OFF (tap to turn on)';
    b.classList.toggle('primary', optOn);
  } catch (e) {
    b.textContent = 'Option alerts: ' + (e.message || 'cannot reach the server');
  }
}

// notifications for the core calls only (breakout and magnet), kept on the server so the phone's service follows it
let coreOn = null;
async function coreAlerts(change) {
  const b = $('s-core');
  if (!ready()) { b.textContent = 'Core calls only: set the server and key first'; return; }
  try {
    const d = await getJSON('/api/settings' + (change == null ? '' : '?core_only=' + (change ? 1 : 0)));
    coreOn = !!d.core_only;
    b.textContent = coreOn ? 'Notify: breakout + magnet only (tap for every call)' : 'Notify: every call (tap for breakout + magnet only)';
    b.classList.toggle('primary', coreOn);
  } catch (e) {
    b.textContent = 'Core calls only: ' + (e.message || 'cannot reach the server');
  }
}

// the Flow alerts switch (the Flow screen's trade signals), kept on the server like the others
let flowOn = null;
async function flowAlerts(change) {
  const b = $('s-flow');
  if (!ready()) { b.textContent = 'Flow alerts: set the server and key first'; return; }
  try {
    const d = await getJSON('/api/settings' + (change == null ? '' : '?flow_alerts=' + (change ? 1 : 0)));
    flowOn = !!d.flow_alerts;
    b.textContent = flowOn ? 'Flow alerts: ON (tap to turn off)' : 'Flow alerts: OFF (tap to turn on)';
    b.classList.toggle('primary', flowOn);
  } catch (e) {
    b.textContent = 'Flow alerts: ' + (e.message || 'cannot reach the server');
  }
}

// the BTC alerts switch, kept on the server like the option alerts
let btcOn = null;
async function btcAlerts(change) {
  const b = $('s-btc');
  if (!ready()) { b.textContent = 'BTC alerts: set the server and key first'; return; }
  try {
    const d = await getJSON('/api/settings' + (change == null ? '' : '?btc_alerts=' + (change ? 1 : 0)));
    btcOn = !!d.btc_alerts;
    b.textContent = btcOn ? 'BTC alerts: ON (tap to turn off)' : 'BTC alerts: OFF (tap to turn on)';
    b.classList.toggle('primary', btcOn);
  } catch (e) {
    b.textContent = 'BTC alerts: ' + (e.message || 'cannot reach the server');
  }
}

async function refresh() {
  if (view === 'chart') chartView();
  else if (view === 'options') optionsView();
  else if (view === 'btc') btcView();
  else if (view === 'flow') flowView();
  else if (view === 'calls') await callsView();
  else if (view === 'history') await historyView();
  else if (view === 'settings') settingsView();
}

// ---------------- notifications (the native service sends them; this asks for permission and tests) ----------
async function askPermission() {
  const LN = P().LocalNotifications;
  if (!LN) { if (NATIVE) $('s-msg').textContent = 'Notifications work in the installed app.'; return; }
  const r = await LN.requestPermissions();
  $('s-msg').textContent = r.display === 'granted' ? 'Notifications are on.' : 'Notifications are off: allow them in the phone settings.';
}
async function testNotification() {
  const LN = P().LocalNotifications;
  if (!LN) { $('s-msg').textContent = 'Notifications work in the installed app.'; return; }
  await askPermission();
  await LN.schedule({ notifications: [{ id: 7, title: 'Eden Trader', body: 'Test: calls will arrive like this.', schedule: { at: new Date(Date.now() + 1500) } }] });
}

// ---------------- over-the-air updates (boot.js loads them) and a newer APK ----------------
let otaBusy = false;
async function checkOta() {
  if (!NATIVE || !ready() || otaBusy) return;          // the web version always has the server's newest screens
  otaBusy = true;
  try {
    const j = await getJSON('/app/ota.json');
    const up = $('update');
    if (up && j.apk && j.apk > (window.__apkBuild || 0)) {
      up.href = cfg.server.replace(/\/+$/, '') + '/app.apk';
      up.classList.remove('hidden');
    }
    let bad = null;
    try { bad = localStorage.getItem('ota_bad'); } catch (e) { /* ignore */ }
    if (!j.ver || !j.files || j.ver === window.__otaVer || j.ver === bad || (j.min || 0) > (window.__apkBuild || 0)) return;
    localStorage.setItem('ota', JSON.stringify({ ver: j.ver, min: j.min || 0, status: 'ready', files: j.files }));
    if (view !== 'settings') location.reload();       // the new screens now (in Settings: when the app next opens)
  } catch (e) {
    /* offline or an older server: try again later */
  } finally {
    otaBusy = false;
  }
}

// ---------------- start ----------------
async function main() {
  await loadCfg();
  for (const b of document.querySelectorAll('nav button')) b.onclick = () => show(b.dataset.v);
  $('gear').onclick = () => show('settings');
  for (const b of document.querySelectorAll('.filter button')) {
    b.onclick = () => {
      histFilter = b.dataset.f; histShown = 60;
      for (const x of document.querySelectorAll('.filter button')) x.classList.toggle('on', x === b);
      renderHistory();
    };
  }
  $('more').onclick = () => { histShown += 60; renderHistory(); };
  $('s-perm').onclick = askPermission;
  $('s-test').onclick = testNotification;
  $('s-opt').onclick = () => { if (optOn !== null) optAlerts(!optOn); };
  $('s-btc').onclick = () => { if (btcOn !== null) btcAlerts(!btcOn); };
  $('s-core').onclick = () => { if (coreOn !== null) coreAlerts(!coreOn); };
  $('s-flow').onclick = () => { if (flowOn !== null) flowAlerts(!flowOn); };
  $('s-save').onclick = async () => {
    cfg.server = ($('s-server').value || DEFAULT_SERVER).trim().replace(/\/+$/, '');
    if (!/^https?:\/\//.test(cfg.server)) cfg.server = 'https://' + cfg.server;
    cfg.key = $('s-key').value.trim();
    await setPref('server', cfg.server);
    await setPref('key', cfg.key);
    $('s-msg').textContent = 'Checking ...';
    try {
      await getJSON('/api/state');
      $('s-msg').textContent = NATIVE ? 'Connected. Calls will arrive as notifications.' : 'Connected.';
      await askPermission();
      checkOta();
      show('calls');
    } catch (e) {
      $('s-msg').textContent = e.message || 'Cannot reach the server.';
    }
  };
  timer = setInterval(() => { if (!document.hidden && view === 'calls') callsView(); }, 3000);
  setInterval(() => { if (!document.hidden && (view === 'chart' || view === 'options' || view === 'btc' || view === 'flow')) refresh(); }, 15000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { refresh(); checkOta(); } });
  if (window.__otaBooted) window.__otaBooted();
  if (!ready()) { show('settings'); return; }
  show('calls');
  askPermission().catch(() => {});
  checkOta();
}
main();
