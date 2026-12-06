"use strict";

const $ = (id) => document.getElementById(id);
const state = {
  paused: false,
  ws: null,
  retry: null,
  reportLoaded: false,
  pageSize: 100,
  offset: 0,
  total: 0,
  loading: false,
  unseenAlerts: 0,
  sound: false,
  demo: false,
  titleTimer: null,
  audioCtx: null,
  latencyHistory: [],
  throughput: {},
  feed: [],
  clockTimer: null,
  role: "developer",
  authRequired: false,
  userTimer: null,
  userBusy: false,
};

function filters() {
  const p = new URLSearchParams();
  for (const [key, id] of [
    ["status", "f-status"], ["label", "f-label"], ["model", "f-model"],
    ["min_score", "f-min"], ["since", "f-since"], ["q", "f-q"],
  ]) {
    const value = $(id).value.trim();
    if (value) p.set(key, value);
  }
  return p;
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function fmt(value) {
  return value === null || value === undefined || value === "" ? "-" : value;
}

const STATUS_ZH = { ok: "检测到", no_detection: "未检测到", invalid: "无效" };
const LABEL_ZH = { scratch: "划痕", dent: "凹坑", crack: "裂纹", stain: "污渍" };
const KIND_ZH = {
  NO_DETECTION: "连续未检测到",
  LOW_CONFIDENCE: "低置信度",
  SOURCE_STALE: "数据源超时",
  SOURCE_RECOVERED: "数据源恢复",
};
const SEV_ZH = { info: "提示", warning: "警告", error: "错误", critical: "严重" };
const SOURCE_STATE_ZH = {
  CONNECTED: "已连接",
  CONNECTING: "连接中",
  DISCONNECTED: "已断开",
  OPEN: "已打开",
  IDLE: "空闲",
  ERROR: "错误",
  STALE: "超时",
};

function zhStatus(value) {
  return STATUS_ZH[value] || value || "-";
}

function zhLabels(value) {
  if (!value || value === "-") return "-";
  return String(value).split(",").map((v) => LABEL_ZH[v.trim()] || v.trim()).join("、");
}

function zhKind(value) {
  return KIND_ZH[value] || value || "-";
}

function zhSeverity(value) {
  return SEV_ZH[value] || value || "-";
}

function zhSourceName(value) {
  if (!value) return "-";
  return value === "mqtt" ? "MQTT" : value === "serial" ? "串口" : value;
}

function zhSourceState(value) {
  return SOURCE_STATE_ZH[value] || value || "-";
}

function setupCanvas(canvas) {
  if (!canvas) return null;
  const rect = canvas.getBoundingClientRect();
  const width = Math.max(1, Math.round(rect.width));
  const height = Math.max(1, Math.round(rect.height));
  const dpr = window.devicePixelRatio || 1;
  canvas.width = width * dpr;
  canvas.height = height * dpr;
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, width, height };
}

function updateClock() {
  const el = $("clock");
  if (el) {
    el.textContent = new Date().toLocaleTimeString("zh-CN", { hour12: false });
  }
}

function setMetric(id, value) {
  const el = $(id);
  if (!el) return;
  const from = Number(el.dataset.value || 0);
  const to = Number(value || 0);
  el.dataset.value = String(to);
  if (from === to) { el.textContent = String(to); return; }
  const start = performance.now();
  const step = (now) => {
    const p = Math.min(1, (now - start) / 420);
    el.textContent = String(Math.round(from + (to - from) * (1 - Math.pow(1 - p, 3))));
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function updateSource(src) {
  src = src || {};
  const state = src.state || "IDLE";
  $("source").textContent = `数据源：${zhSourceName(src.name)} / ${zhSourceState(state)}`;
  $("source").className = `pill ${state === "CONNECTED" || state === "OPEN" ? "ok" : ""}`;
  const orb = $("source-orb");
  if (orb) {
    orb.className = `orb ${state === "CONNECTED" || state === "OPEN" ? "live" : state === "ERROR" || state === "STALE" ? "bad" : ""}`;
  }
}

function drawSpark() {
  const canvas = $("kpi-spark");
  const setup = setupCanvas(canvas);
  if (!setup) return;
  const { ctx, width, height } = setup;
  ctx.clearRect(0, 0, width, height);
  const values = state.latencyHistory.slice(-30);
  if (!values.length) return;
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const pad = 4;
  const x = (i) => pad + (i / Math.max(1, values.length - 1)) * (width - pad * 2);
  const y = (v) => height - pad - ((v - min) / Math.max(1, max - min)) * (height - pad * 2);

  ctx.beginPath();
  values.forEach((v, i) => { if (i === 0) ctx.moveTo(x(i), y(v)); else ctx.lineTo(x(i), y(v)); });
  ctx.strokeStyle = "#38bdf8";
  ctx.lineWidth = 1.6;
  ctx.stroke();

  ctx.lineTo(x(values.length - 1), height);
  ctx.lineTo(x(0), height);
  ctx.closePath();
  const grad = ctx.createLinearGradient(0, 0, 0, height);
  grad.addColorStop(0, "rgba(56,189,248,.28)");
  grad.addColorStop(1, "rgba(56,189,248,0)");
  ctx.fillStyle = grad;
  ctx.fill();
}

function drawDonut(status) {
  const canvas = $("donut");
  const setup = setupCanvas(canvas);
  if (!setup) return;
  const { ctx, width, height } = setup;
  ctx.clearRect(0, 0, width, height);
  const entries = Object.entries(status || {}).filter(([, v]) => Number(v) > 0);
  const total = entries.reduce((s, [, v]) => s + Number(v), 0);
  const colors = { ok: "#2dd4bf", no_detection: "#38bdf8", invalid: "#fb7185" };
  const names = { ok: "检测到", no_detection: "未检测到", invalid: "无效" };
  const cx = width / 2, cy = height / 2, r = Math.min(width, height) * 0.33;
  ctx.lineWidth = Math.max(9, r * 0.28);
  ctx.lineCap = "butt";
  ctx.strokeStyle = "rgba(125,141,157,.16)";
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.stroke();

  let angle = -Math.PI / 2;
  for (const [key, value] of entries) {
    const sweep = (Number(value) / Math.max(1, total)) * Math.PI * 2;
    ctx.beginPath();
    ctx.arc(cx, cy, r, angle, angle + sweep);
    ctx.strokeStyle = colors[key] || "#8b9bab";
    ctx.stroke();
    angle += sweep;
  }
  ctx.fillStyle = "#dbe7f0";
  ctx.textAlign = "center";
  ctx.font = "600 20px 'Segoe UI', 'Microsoft YaHei UI', sans-serif";
  ctx.fillText(String(total), cx, cy + 1);
  ctx.fillStyle = "#7d8d9d";
  ctx.font = "10px 'Segoe UI', 'Microsoft YaHei UI', sans-serif";
  ctx.fillText("总帧数", cx, cy + 16);

  $("donut-legend").innerHTML = entries.length
    ? entries.map(([k, v]) => `<span><i style="background:${colors[k] || "#8b9bab"}"></i>${names[k] || k} ${v}</span>`).join("")
    : '<span>暂无数据</span>';
}

function bumpThroughput() {
  const second = Math.floor(Date.now() / 1000);
  state.throughput[second] = (state.throughput[second] || 0) + 1;
  for (const key of Object.keys(state.throughput)) {
    if (Number(key) < second - 60) delete state.throughput[key];
  }
  drawThroughput();
}

function drawThroughput() {
  const canvas = $("throughput");
  const setup = setupCanvas(canvas);
  if (!setup) return;
  const { ctx, width, height } = setup;
  ctx.clearRect(0, 0, width, height);
  const now = Math.floor(Date.now() / 1000);
  const buckets = Array.from({ length: 60 }, (_, i) => state.throughput[now - 59 + i] || 0);
  const max = Math.max(1, ...buckets);
  const gap = 2;
  const bw = Math.max(1, (width - 8 - gap * 59) / 60);
  ctx.fillStyle = "rgba(45,212,191,.18)";
  ctx.fillRect(4, height - 2, width - 8, 1);
  buckets.forEach((v, i) => {
    const h = Math.max(v ? 2 : 0, (v / max) * (height - 10));
    ctx.fillStyle = v ? "#2dd4bf" : "rgba(125,141,157,.18)";
    ctx.fillRect(4 + i * (bw + gap), height - 2 - h, bw, h);
  });
}

function appendLiveFeed(frame) {
  const list = $("live-feed");
  if (!list) return;
  state.feed.unshift(frame);
  state.feed = state.feed.slice(0, 6);
  list.innerHTML = state.feed.map((f) => {
    const ok = f.status === "ok";
    return `<li><span class="t">${esc(String(f.received_at || "").slice(11, 19))}</span>
      <span class="s ${ok ? "" : "bad"}">${esc(zhStatus(f.status))}</span>
      <span>${esc(zhLabels(f.labels))}</span></li>`;
  }).join("");
}

function drawStatsChart(items) {
  const canvas = $("stats-chart");
  const setup = setupCanvas(canvas);
  if (!setup) return;
  const { ctx, width, height } = setup;
  ctx.clearRect(0, 0, width, height);
  if (!items.length) {
    ctx.fillStyle = "#7d8d9d";
    ctx.font = "12px 'Segoe UI', 'Microsoft YaHei UI', sans-serif";
    ctx.fillText("暂无数据", 16, 28);
    return;
  }
  const pad = { left: 34, right: 12, top: 16, bottom: 28 };
  const chartW = width - pad.left - pad.right;
  const chartH = height - pad.top - pad.bottom;
  const max = Math.max(1, ...items.map((x) => x.total));
  ctx.strokeStyle = "rgba(125,141,157,.18)";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const y = pad.top + (chartH / 4) * i;
    ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(width - pad.right, y); ctx.stroke();
    ctx.fillStyle = "#7d8d9d";
    ctx.font = "10px 'Segoe UI', sans-serif";
    ctx.fillText(String(Math.round(max - (max / 4) * i)), 8, y + 3);
  }
  const slot = chartW / items.length;
  const barW = Math.max(2, Math.min(18, slot * 0.55));
  items.forEach((x, i) => {
    const cx = pad.left + slot * i + slot / 2;
    const hTotal = (x.total / max) * chartH;
    const hValid = (x.valid / max) * chartH;
    const hOk = (x.ok / max) * chartH;
    const base = pad.top + chartH;
    ctx.fillStyle = "rgba(56,189,248,.42)";
    ctx.fillRect(cx - barW / 2, base - hTotal, barW, hTotal);
    ctx.fillStyle = "rgba(45,212,191,.65)";
    ctx.fillRect(cx - barW / 2, base - hValid, barW, hValid);
    ctx.fillStyle = "#fbbf24";
    ctx.fillRect(cx - barW / 2, base - hOk, barW, Math.max(1, hOk));
    if (items.length <= 24 || i % Math.ceil(items.length / 12) === 0) {
      ctx.save();
      ctx.translate(cx, height - 8);
      ctx.rotate(-Math.PI / 4);
      ctx.fillStyle = "#7d8d9d";
      ctx.font = "9px 'Segoe UI', sans-serif";
      ctx.textAlign = "right";
      ctx.fillText(String(x.hour).slice(11, 16), 0, 0);
      ctx.restore();
    }
  });
}

function showToast(text, kind = "") {
  const el = $("toast");
  el.textContent = text;
  el.className = `toast ${kind}`.trim();
  el.hidden = false;
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => { el.hidden = true; }, 4500);
}

function beep() {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    state.audioCtx = state.audioCtx || new Ctx();
    const ctx = state.audioCtx;
    if (ctx.state === "suspended") ctx.resume();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.value = 880;
    gain.gain.value = 0.08;
    osc.connect(gain).connect(ctx.destination);
    osc.start();
    setTimeout(() => { osc.stop(); }, 140);
  } catch (_) { /* 声音失败不影响主界面 */ }
}

function setUnseenAlerts(count) {
  state.unseenAlerts = Math.max(0, count);
  const badge = $("alert-badge");
  badge.hidden = state.unseenAlerts === 0;
  badge.textContent = `告警 ${state.unseenAlerts}`;
}

function notifyAlert(alert) {
  setUnseenAlerts(state.unseenAlerts + 1);
  const kind = zhKind(alert?.kind);
  const severity = zhSeverity(alert?.severity);
  const detail = zhAlertDetail(alert?.detail);
  showToast(`新告警 · ${kind} · ${severity}${detail && detail !== "-" ? ` · ${detail}` : ""}`, "warn");
  if (state.sound) beep();
  clearTimeout(state.titleTimer);
  document.title = `⚠ 新告警 ${state.unseenAlerts} · 工业视觉上位机`;
  state.titleTimer = setTimeout(() => { document.title = "工业视觉 · 上位机"; }, 4000);
}

function zhAlertDetail(value) {
  if (!value) return "-";
  return String(value)
    .replace(/(\d+) consecutive frames with no detection/g, "$1 帧连续未检测到")
    .replace(/(\d+) consecutive frames with max_score < ([\d.]+)/g, "$1 帧连续低于分数 $2")
    .replace(/no valid frame for >= (\d+)s/g, "连续 $1 秒无有效帧")
    .replace(/valid frame received after stale interval/g, "数据源恢复，收到有效帧");
}

function rowHtml(r) {
  return `<tr data-mid="${esc(r.message_id)}">
    <td>${esc(r.received_at)}</td><td>${esc(zhStatus(r.status))}</td>
    <td>${esc(zhLabels(r.labels))}</td><td>${esc(fmt(r.max_score))}</td>
    <td>${esc(fmt(r.inference_ms))}</td><td>${esc(fmt(r.trigger_id))}</td>
    <td>${esc(r.model || "-")}</td><td>${esc(r.message_id)}</td>
    <td>${r.valid ? "是" : "否"}</td><td>${esc(r.codes || "-")}</td>
  </tr>`;
}

function renderFrames(items, append = false) {
  const html = items.map(rowHtml).join("");
  if (append) {
    $("frames").insertAdjacentHTML("beforeend", html);
  } else {
    $("frames").innerHTML = html;
    state.offset = 0;
  }
  const shown = $("frames").children.length;
  $("footer").textContent = `已显示 ${shown} / ${state.total} 条`;
  $("load-older").disabled = shown >= state.total || items.length === 0;
}

function resetAndFetch() {
  state.offset = 0;
  return fetchFrames(false);
}

function renderSummary(s) {
  state.lastSummary = s;
  setMetric("c-total", s.total ?? 0);
  setMetric("c-valid", s.valid ?? 0);
  setMetric("c-invalid", s.invalid ?? 0);
  setMetric("c-duplicates", s.duplicates ?? 0);
  const lat = s.latency || {};
  $("c-latency").textContent =
    `${fmt(lat.p50_inference_ms)} / ${fmt(lat.p95_inference_ms)} 毫秒`;
  if (lat.p50_inference_ms !== null && lat.p50_inference_ms !== undefined) {
    state.latencyHistory.push(Number(lat.p50_inference_ms));
    state.latencyHistory = state.latencyHistory.slice(-30);
    drawSpark();
  }
  const status = Object.entries(s.status || {})
    .map(([k, v]) => `${zhStatus(k)}:${v}`).join("  ");
  const labels = Object.entries(s.labels || {})
    .map(([k, v]) => `${zhLabels(k)}:${v}`).join("  ");
  $("c-status").textContent = `状态 ${status || "-"}  |  类别 ${labels || "-"}`;
  drawDonut(s.status || {});
}

async function showDetail(messageId) {
  if (!messageId) return;
  $("modal").hidden = false;
  $("modal-body").textContent = "加载中...";
  try {
    const res = await fetch(`/api/frames/${encodeURIComponent(messageId)}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    $("modal-body").textContent = JSON.stringify(data.item, null, 2);
  } catch (e) {
    $("modal-body").textContent = `无法加载详情：${e.message}`;
  }
}

function closeDetail() {
  $("modal").hidden = true;
  $("modal-body").textContent = "";
}

async function fetchFrames(append = false) {
  if (state.loading) return;
  state.loading = true;
  try {
    const p = filters();
    p.set("limit", String(state.pageSize));
    p.set("offset", String(state.offset));
    const res = await fetch(`/api/frames?${p}`);
    if (!res.ok) throw new Error(`帧数据接口 HTTP ${res.status}`);
    const data = await res.json();
    state.total = Number(data.total ?? data.summary?.total ?? 0);
    renderSummary(data.summary);
    const shownBefore = append ? $("frames").children.length : 0;
    renderFrames(data.items, append);
    if (append) {
      state.offset = shownBefore + data.items.length;
    } else {
      state.offset = data.items.length;
    }
    $("footer").textContent = `已显示 ${$("frames").children.length} / ${state.total} 条`;
    $("load-older").disabled =
      $("frames").children.length >= state.total || data.items.length === 0;
  } finally {
    state.loading = false;
  }
}

async function fetchHealth() {
  const res = await fetch("/api/health");
  if (!res.ok) return;
  const data = await res.json();
  updateSource(data.source || {});
}

async function loadAlerts() {
  const res = await fetch("/api/alerts?limit=500");
  if (!res.ok) return;
  const data = await res.json();
  $("alerts").innerHTML = (data.items || []).map((a) => `<tr>
    <td>${esc(a.at)}</td><td>${esc(zhKind(a.kind))}</td>
    <td>${esc(zhSeverity(a.severity))}</td><td>${esc(zhAlertDetail(a.detail))}</td></tr>`).join("");
}

async function loadEvents() {
  const res = await fetch("/api/events?limit=500");
  if (!res.ok) return;
  const data = await res.json();
  $("events").innerHTML = (data.items || []).map((e) => `<tr>
    <td>${esc(e.at)}</td><td>${esc(zhSourceName(e.source))}</td>
    <td>${esc(zhSourceState(e.state))}</td><td>${esc(e.detail)}</td></tr>`).join("");
}

async function loadStats() {
  const hours = $("stats-hours").value;
  const res = await fetch(`/api/stats/hourly?hours=${encodeURIComponent(hours)}`);
  if (!res.ok) throw new Error(`统计接口 HTTP ${res.status}`);
  const data = await res.json();
  const items = data.items || [];
  const max = Math.max(1, ...items.map((x) => x.total));
  drawStatsChart(items);
  if (!items.length) {
    $("stats-bars").innerHTML = `<div class="muted">最近 ${hours} 小时没有帧</div>`;
    return;
  }
  $("stats-bars").innerHTML = items.map((x) => {
    const h = (v) => Math.max(2, Math.round((v / max) * 180));
    const label = String(x.hour).slice(11, 13);
    return `<div class="stats-bar" title="${esc(x.hour)} 总数=${x.total} 有效=${x.valid} 检测到=${x.ok}">
      <div class="bars">
        <div class="bar" style="height:${h(x.total)}px"></div>
        <div class="bar valid" style="height:${h(x.valid)}px"></div>
        <div class="bar ok" style="height:${h(x.ok)}px"></div>
      </div>
      <span class="hour">${esc(label)}</span>
    </div>`;
  }).join("");
}

async function loadPerformance() {
  const hours = $("perf-hours").value;
  const res = await fetch(`/api/performance?hours=${encodeURIComponent(hours)}`);
  if (!res.ok) throw new Error(`性能接口 HTTP ${res.status}`);
  const p = await res.json();
  const pair = (x) => (x && x.p50 != null ? `${x.p50} / ${x.p95 ?? "-"}` : "-");
  $("p-fps").textContent = p.fps ?? 0;
  $("p-interval").textContent = pair(p.interval_ms);
  $("p-inference").textContent = pair(p.inference_ms);
  $("p-total").textContent = pair(p.total_ms);
  $("p-capture").textContent = pair(p.capture_latency_ms);
  $("p-span").textContent = `${p.valid ?? 0} / ${p.span_s ?? 0}`;
  $("perf-meta").textContent =
    `窗口 ${hours} 小时 · 自 ${p.since || "-"} · 状态 ${JSON.stringify(p.status || {})}`;
}

async function loadReport() {
  const res = await fetch("/api/report");
  if (!res.ok) return;
  $("report").textContent = await res.text();
  state.reportLoaded = true;
}

function connectWs() {
  if (state.ws) state.ws.close();
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws`);
  state.ws = ws;
  ws.onopen = () => {
    $("ws").textContent = "实时连接：已连接";
    $("ws").className = "pill ok";
    clearTimeout(state.retry);
  };
  ws.onclose = () => {
    $("ws").textContent = "实时连接：已断开";
    $("ws").className = "pill bad";
    state.retry = setTimeout(connectWs, 2000);
  };
  ws.onerror = () => ws.close();
  ws.onmessage = (ev) => {
    let msg;
    try { msg = JSON.parse(ev.data); } catch { return; }
    if (msg.type === "summary") renderSummary(msg.summary);
    if (msg.type === "source") updateSource(msg.source || {});
    if (msg.type === "alert") {
      loadAlerts();
      notifyAlert(msg.alert || {});
    }
    if (msg.type === "frame") {
      bumpThroughput();
      appendLiveFeed(msg.frame);
      if (!state.paused) {
        const tbody = $("frames");
        tbody.insertAdjacentHTML("afterbegin", rowHtml(msg.frame));
        while (tbody.children.length > 200) tbody.removeChild(tbody.lastChild);
      }
      if (msg.summary) renderSummary(msg.summary);
    }
  };
}

function bindTabs() {
  document.querySelectorAll("[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-tab]").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      btn.classList.add("active");
      $(`tab-${btn.dataset.tab}`).classList.add("active");
      if (btn.dataset.tab === "alerts") {
        setUnseenAlerts(0);
        loadAlerts();
      }
      if (btn.dataset.tab === "events") loadEvents();
      if (btn.dataset.tab === "stats") loadStats().catch((e) => ($("stats-bars").textContent = e.message));
      if (btn.dataset.tab === "perf") loadPerformance().catch((e) => ($("perf-meta").textContent = e.message));
      if (btn.dataset.tab === "report") loadReport();
    });
  });
}

async function openSettings() {
  const res = await fetch("/api/config");
  if (!res.ok) throw new Error(`设置接口 HTTP ${res.status}`);
  const cfg = await res.json();
  const a = cfg.alerts || {};
  $("s-no-det").value = a.no_detection_n ?? 3;
  $("s-low-n").value = a.low_confidence_n ?? 3;
  $("s-low-score").value = a.low_score ?? 0.25;
  $("s-stale").value = a.stale_after_s ?? 15;
  $("s-cooldown").value = a.cooldown_s ?? 30;
  $("s-auto").value = cfg.auto_export_minutes ?? 0;
  $("settings-msg").textContent = "";
  $("settings-modal").hidden = false;
}

function closeSettings() {
  $("settings-modal").hidden = true;
}

async function saveSettings() {
  const payload = {
    alerts: {
      no_detection_n: Number($("s-no-det").value),
      low_confidence_n: Number($("s-low-n").value),
      low_score: Number($("s-low-score").value),
      stale_after_s: Number($("s-stale").value),
      cooldown_s: Number($("s-cooldown").value),
    },
    auto_export_minutes: Number($("s-auto").value),
  };
  const res = await fetch("/api/config", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    $("settings-msg").textContent = `保存失败：HTTP ${res.status}`;
    return;
  }
  $("settings-msg").textContent = "已保存，立即生效";
  setTimeout(closeSettings, 700);
}

function toggleSound() {
  state.sound = !state.sound;
  localStorage.setItem("host.sound", state.sound ? "1" : "0");
  $("sound").textContent = state.sound ? "声音：开" : "声音：关";
  $("sound").classList.toggle("active", state.sound);
  if (state.sound) beep();
}

function toggleDemo() {
  state.demo = !state.demo;
  document.body.classList.toggle("demo", state.demo);
  $("demo").textContent = state.demo ? "退出演示" : "演示模式";
  if (state.demo) {
    document.documentElement.requestFullscreen?.().catch?.(() => {});
  } else if (document.fullscreenElement) {
    document.exitFullscreen?.().catch?.(() => {});
  }
}

async function boot() {
  let me;
  try {
    const res = await fetch("/api/me", { cache: "no-store" });
    me = await res.json();
  } catch {
    $("footer").textContent = "无法连接后端，请确认服务已启动。";
    return;
  }
  if (!me.authenticated) {
    location.href = "/login";
    return;
  }
  state.role = me.role || "user";
  state.authRequired = Boolean(me.auth_required);
  document.body.classList.add(`role-${state.role}`);
  $("who").textContent = me.name || me.username || "用户";
  $("role-pill").textContent = state.role === "developer" ? "开发者模式" : "用户模式";
  $("role-pill").className = `pill ${state.role === "developer" ? "dev" : "ok"}`;
  $("logout").onclick = async () => {
    await fetch("/api/logout", { method: "POST" });
    location.href = "/login";
  };
  bindTabs();
  state.sound = localStorage.getItem("host.sound") === "1";
  $("sound").textContent = state.sound ? "声音：开" : "声音：关";
  $("sound").classList.toggle("active", state.sound);
  $("sound").onclick = toggleSound;
  $("demo").onclick = toggleDemo;
  $("settings-open").onclick = () => openSettings().catch((e) => showToast(`设置加载失败：${e.message}`, "warn"));
  $("settings-close").onclick = closeSettings;
  $("settings-save").onclick = () => saveSettings().catch((e) => ($("settings-msg").textContent = e.message));
  $("settings-modal").addEventListener("click", (ev) => {
    if (ev.target === $("settings-modal")) closeSettings();
  });
  $("frames").addEventListener("click", (ev) => {
    const tr = ev.target.closest("tr[data-mid]");
    if (tr) showDetail(tr.dataset.mid);
  });
  $("modal-close").onclick = closeDetail;
  $("modal").addEventListener("click", (ev) => {
    if (ev.target === $("modal")) closeDetail();
  });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") { closeDetail(); closeSettings(); }
  });
  $("apply").onclick = () => resetAndFetch().catch((e) => ($("footer").textContent = e.message));
  $("load-older").onclick = () => fetchFrames(true).catch((e) => ($("footer").textContent = e.message));
  $("pause").onclick = () => {
    state.paused = !state.paused;
    $("pause").textContent = state.paused ? "继续" : "暂停";
    if (!state.paused) resetAndFetch();
  };
  $("clear").onclick = () => {
    $("frames").innerHTML = "";
    state.offset = 0;
    $("footer").textContent = "视图已清空（数据库未变）";
  };
  $("export").onclick = () => { location.href = `/api/export.csv?${filters()}`; };
  $("refresh-report").onclick = loadReport;
  $("refresh-stats").onclick = () => loadStats().catch((e) => ($("stats-bars").textContent = e.message));
  $("refresh-perf").onclick = () => loadPerformance().catch((e) => ($("perf-meta").textContent = e.message));
  $("perf-hours").onchange = () => loadPerformance().catch((e) => ($("perf-meta").textContent = e.message));
  $("stats-export").onclick = () => {
    const hours = $("stats-hours").value;
    location.href = `/api/stats/hourly.csv?hours=${encodeURIComponent(hours)}`;
  };
  $("stats-hours").onchange = () => loadStats().catch((e) => ($("stats-bars").textContent = e.message));
  updateClock();
  setInterval(updateClock, 1000);

  if (state.role === "user") {
    activateTab("user");
    $("footer").textContent = "现场监测模式 · 结果与设备状态";
    try {
      await loadUserOverview();
    } catch (e) {
      $("u-status-detail").textContent = `读取概览失败：${e.message}`;
    }
    state.userTimer = setInterval(() => loadUserOverview().catch(() => {}), 3000);
    return;
  }

  activateTab("frames");
  try {
    await fetchFrames();
    await fetchHealth();
  } catch (e) {
    $("footer").textContent = `后端不可用：${e.message}`;
  }
  connectWs();
  drawThroughput();
  setInterval(drawThroughput, 2000);
  window.addEventListener("resize", () => {
    drawSpark();
    drawDonutFromState();
    drawThroughput();
    if ($("tab-stats").classList.contains("active")) {
      loadStats().catch(() => {});
    }
  });
  setInterval(() => {
    if (!state.ws || state.ws.readyState !== WebSocket.OPEN) {
      fetchFrames().catch(() => {});
      fetchHealth().catch(() => {});
    }
  }, 3000);
}

function drawDonutFromState() {
  const last = state.lastSummary;
  if (last) drawDonut(last.status || {});
}

function activateTab(name) {
  document.querySelectorAll("[data-tab]").forEach((b) => b.classList.remove("active"));
  document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
  const btn = document.querySelector(`[data-tab="${name}"]`);
  const tab = $(`tab-${name}`);
  if (btn) btn.classList.add("active");
  if (tab) tab.classList.add("active");
}

function zhSourceState(value) {
  return SOURCE_STATE_ZH[value] || value || "未知";
}

async function loadUserOverview() {
  if (state.userBusy) return;
  state.userBusy = true;
  try {
    const res = await fetch("/api/user/overview", { cache: "no-store" });
    if (res.status === 401) { location.href = "/login"; return; }
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    renderUserOverview(await res.json());
  } finally {
    state.userBusy = false;
  }
}

function renderUserOverview(s) {
  const last = s.last;
  const status = $("u-status");
  const detail = $("u-status-detail");
  const badge = $("u-last-result");
  const total = Number(s.valid ?? 0);
  const good = Number(s.no_detection ?? 0);
  const defect = Number(s.ok ?? 0);
  const rate = Number(s.defect_rate ?? 0);

  $("u-total").textContent = total;
  $("u-good").textContent = good;
  $("u-defect").textContent = defect;
  $("u-rate").textContent = rate.toFixed(1);

  if (!last) {
    status.textContent = "正在等待检测数据";
    detail.textContent = "系统已启动，等待第一件产品进入检测区。";
    badge.textContent = "等待中";
    badge.className = "result-badge neutral";
    $("u-last-label").textContent = "暂无结果";
    $("u-last-score").textContent = "置信度 --";
    $("u-last-time").textContent = "--";
  } else if (last.status === "ok") {
    const label = zhLabels(last.labels);
    status.textContent = "发现缺陷，请关注";
    detail.textContent = `最近一次检测：${label}，置信度 ${(Number(last.score || 0) * 100).toFixed(1)}%。`;
    badge.textContent = "发现缺陷";
    badge.className = "result-badge bad";
    $("u-last-label").textContent = label;
    $("u-last-score").textContent = `置信度 ${(Number(last.score || 0) * 100).toFixed(1)}%`;
    $("u-last-time").textContent = (last.time || "").replace("T", " ").slice(0, 19);
  } else {
    status.textContent = "运行正常，未发现缺陷";
    detail.textContent = "最近一次检测未发现划痕、凹坑、裂纹或污渍。";
    badge.textContent = "合格";
    badge.className = "result-badge ok";
    $("u-last-label").textContent = "未发现缺陷";
    $("u-last-score").textContent = "置信度 --";
    $("u-last-time").textContent = (last.time || "").replace("T", " ").slice(0, 19);
  }

  const dist = $("u-dist");
  const entries = Object.entries(s.labels || {}).filter(
    ([k, v]) => Number(v) > 0 && k && k !== "-" && !k.includes(","),
  );
  if (!entries.length) {
    dist.innerHTML = `<p class="muted small">还没有缺陷记录。</p>`;
  } else {
    const max = Math.max(...entries.map(([, v]) => Number(v)));
    dist.innerHTML = entries
      .sort((a, b) => Number(b[1]) - Number(a[1]))
      .map(([k, v]) => `<div class="dist-row"><span>${esc(zhLabels(k))}</span><div class="dist-bar"><i style="width:${Math.max(4, Number(v) / max * 100)}%"></i></div><b>${v}</b></div>`)
      .join("");
  }

  const src = s.source || {};
  const connected = ["CONNECTED", "OPEN"].includes(src.state);
  $("u-source").textContent = `${zhSourceName(src.name)} / ${zhSourceState(src.state)}`;
  $("u-source-orb").className = `orb ${connected ? "ok" : "bad"}`;
  $("u-dev-k230").textContent = connected ? "采集中" : "待连接";
  $("u-dev-bridge").textContent = connected ? "转发中" : "待连接";
  $("u-alerts").textContent = s.alerts ?? 0;

  const recent = s.recent || [];
  $("u-recent").innerHTML = recent.length
    ? recent.slice(0, 7).map((f) => {
        const ok = f.status === "ok";
        return `<div class="recent-item"><time>${esc((f.time || "").slice(11, 19))}</time><span class="result-badge ${ok ? "bad" : "ok"}">${ok ? "缺陷" : "合格"}</span><span>${esc(zhLabels(f.labels))}</span><span class="r-label">${ok ? "需关注" : "正常"}</span><span class="r-score">${f.score == null ? "-" : Number(f.score).toFixed(2)}</span></div>`;
      }).join("")
    : `<p class="muted small">等待检测结果...</p>`;
  $("u-updated").textContent = (s.time || "").replace("T", " ").slice(0, 19);
}

boot();