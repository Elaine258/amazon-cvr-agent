"use strict";

const sections = {
  overview: ["经营监控", "经营监控中心", "chart"],
  anomalies: ["异常管理", "异常管理中心", "alert"],
  agent: ["Agent 诊断", "Agent 诊断中心", "activity"],
  decisions: ["决策辅助", "决策辅助中心", "check"],
  history: ["历史诊断", "历史诊断中心", "history"],
  settings: ["系统管理", "系统管理", "settings"],
};

const icons = {
  chart: '<path d="M3 3v14h14M6 13l3-4 3 2 4-5"/>',
  alert: '<path d="M8.7 3.8 2.4 15a1 1 0 0 0 .9 1.5h13.4a1 1 0 0 0 .9-1.5L11.3 3.8a1.5 1.5 0 0 0-2.6 0Z"/><path d="M10 8v3m0 2.5h.01"/>',
  activity: '<path d="M2 10h4l3-6 3 12 3-6h3"/>',
  check: '<rect x="3.5" y="3.5" width="13" height="13" rx="2"/><path d="m7 10 2 2 4-4"/>',
  history: '<path d="M3 4v4h4m-3.9-.5a7 7 0 1 1 .9 7.1M10 6.5V10l3 1.5"/>',
  settings: '<path d="M3 5h14M3 10h14M3 15h14"/><circle cx="7" cy="5" r="1.5" fill="white"/><circle cx="13" cy="10" r="1.5" fill="white"/><circle cx="9" cy="15" r="1.5" fill="white"/>',
  boxes: '<rect x="3" y="3" width="5.5" height="5.5" rx="1"/><rect x="11.5" y="3" width="5.5" height="5.5" rx="1"/><rect x="3" y="11.5" width="5.5" height="5.5" rx="1"/><rect x="11.5" y="11.5" width="5.5" height="5.5" rx="1"/>',
  people: '<circle cx="8" cy="6.5" r="2.5"/><path d="M3.5 16v-1.5a3 3 0 0 1 3-3h3a3 3 0 0 1 3 3V16m1-11a2.5 2.5 0 0 1 0 4.8m1 1.9a3 3 0 0 1 2.5 3V16"/>',
  scan: '<path d="M16 7a6 6 0 0 0-10.3-1L4 8m0-4v4h4m-4 5a6 6 0 0 0 10.3 1l1.7-2m0 4v-4h-4"/>',
  next: '<path d="M3 10h13m-5-5 5 5-5 5"/>',
  chevronDown: '<path d="m5 8 5 5 5-5"/>',
  chevronUp: '<path d="m5 12 5-5 5 5"/>',
  calendar: '<rect x="3" y="4.5" width="14" height="12" rx="2"/><path d="M6.5 3v3m7-3v3M3 8.5h14"/>',
  photo: '<rect x="2.5" y="3" width="15" height="14" rx="2"/><path d="m3 14 4-4 3.5 3.5 2.5-2.5 4.5 4.5"/><circle cx="13.5" cy="7.5" r="1.5"/>',
};

const monitorStatuses = {
  normal: ["正常", "good"], anomaly: ["转化异常", "bad"], insufficient: ["数据不足", "warn"],
};
const diagnosticStatuses = {
  pending: ["待诊断", "warn"], diagnosed: ["已诊断", "good"], working: ["诊断中", "info"],
  normal: ["正常", "good"], insufficient: ["数据不足", "warn"],
};
const resultStatuses = {
  completed: ["正常完成", "good"], partial: ["部分完成", "info"], insufficient: ["证据不足", "warn"],
  conflict: ["证据冲突", "bad"], limited: ["资源受限", "warn"], failed: ["执行失败", "bad"],
};
const decisions = {accept: ["采纳", "good"], defer: ["暂缓", "warn"], reject: ["不采纳", "bad"]};
const revisions = {retained: ["保留", "good"], revised: ["修正", "info"], overturned: ["推翻", "warn"], new: ["新增", "info"], insufficient: ["证据不足", "warn"]};
const dimensions = {price: "价格与促销", content: "商品内容", reputation: "商品口碑", inventory: "库存与履约", competition: "竞争环境"};
const models = {fixture: ["模拟 Agent", "warn"], llm: ["真实模型模式", "good"], unconfigured: ["模型未配置", "bad"]};
const jobKinds = {auto: "自动监控诊断", diagnose: "人工诊断", manual: "人工诊断", monitor: "重新扫描", advance: "推进周期"};
const jobStates = {queued: ["排队中", "warn"], running: ["运行中", "info"], complete: ["完成", "good"], completed: ["完成", "good"], failed: ["失败", "bad"]};
const eventKinds = {
  job_start: "任务开始", job_finish: "任务结束", job_failed: "任务失败", start: "开始调查", plan: "调查计划",
  model_request: "模型调用", model_error: "模型错误", model_answer: "模型返回", tool_call: "工具调用",
  tool_result: "工具结果", tool_error: "工具错误", evidence: "证据", analysis: "证据分析", finish: "停止调查",
  stop_rejected: "继续调查要求", stop_validation: "停止条件核验", action_validation: "行动建议核验",
  budget: "预算", warning: "异常", error: "错误", recovery: "指标恢复", dispatch: "调度", scan: "监控扫描",
  model_response: "模型返回", model_retry: "模型重试", model_retry_skipped: "跳过重试",
  vision_requested: "请求主图对比", vision_result: "主图观察", vision_unavailable: "视觉证据不可用",
};
const assessmentLabels = {supported: "有支持证据", mixed: "证据冲突", unresolved: "仍待调查", insufficient: "证据不足", contradicted: "有反对证据"};
const sufficiencyLabels = {supporting: ["有支持证据", "good"], insufficient: ["证据不足", "warn"], conflicting: ["证据冲突", "bad"]};
const count = new Intl.NumberFormat("zh-CN");
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const main = document.querySelector("#main");
const topbar = document.querySelector(".topbar");
const stickyRecordBreakpoint = window.matchMedia("(min-width: 691px)");
const CVR_TICK_STEP = 0.005;
const CVR_AXIS_LEFT = 49;
const DAY_MILLISECONDS = 86_400_000;
let cvrChartView = null;
let cvrDetailsRequest = null;
const productPhotoDialog = document.querySelector("#product-photo-dialog");
const productPhotoPreview = document.querySelector("#product-photo-preview");
const view = {
  state: null, selected: null, job: null, query: "", status: "", page: 1, size: 10, busy: false,
  timer: null, error: null, settingsDraft: {}, decisionDrafts: {}, manualAsin: "", agentTrace: null,
};

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[char]);
}

function icon(name, size = 17) {
  return `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name] || ""}</svg>`;
}

function fmtNumber(value) { return Number.isFinite(value) ? count.format(value) : "—"; }
function fmtRate(value) { return Number.isFinite(value) ? percent.format(value) : "—"; }
function points(value, digits = 2) { return Number.isFinite(value) ? `${value > 0 ? "+" : ""}${(value * 100).toFixed(digits)} pp` : "—"; }
function fmtMoney(value, digits = 4) { return Number.isFinite(value) ? `$${value.toFixed(digits)}` : "—"; }
function fmtTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? String(value) : date.toLocaleString("zh-CN", {hour12: false});
}
function tag(label, tone = "") { return `<span class="tag ${tone}">${escapeHtml(label)}</span>`; }
function stateTag(collection, value, fallback = "—") { return tag(...(Object.hasOwn(collection, value) ? collection[value] : [value || fallback])); }
function listOf(items) { return Array.isArray(items) ? items : []; }
function currentPage() {
  const [section, id] = location.hash.slice(1).split("/");
  return {section: Object.hasOwn(sections, section) ? section : "overview", id: id || null};
}
function product(asin) { return view.state?.catalog?.[asin] || {}; }
function productPhotoUrl(asin) {
  const imageAsin = product(asin).reference_image_asin;
  return /^SIM[0-9]{7}$/.test(imageAsin) ? `/product-images/${imageAsin}.jpg` : "";
}
function productPhotoFrame(url, size, name = "") {
  const preview = size === 800;
  return `<span class="product-photo-frame">
    <span class="product-photo-placeholder" aria-hidden="true">${icon("photo", preview ? 42 : 22)}${preview ? "暂无商品图片" : ""}</span>
    ${url ? `<img data-product-photo-image src="${url}" width="${size}" height="${size}" alt="${escapeHtml(name)}"${preview ? "" : ' loading="lazy"'} decoding="async">` : ""}
  </span>`;
}
function productThumbnail(asin) {
  const url = productPhotoUrl(asin);
  const photo = productPhotoFrame(url, 64);
  if (!url) return photo;
  const name = escapeHtml(product(asin).name || asin);
  return `<button type="button" class="product-photo-button" data-product-photo="${escapeHtml(asin)}" aria-haspopup="dialog" aria-label="查看商品参考图 · ${name}">${photo}</button>`;
}
function productWithPhoto(asin, label) {
  return `<span class="product-with-photo">${productThumbnail(asin)}<span class="product-with-photo-label">${label}</span></span>`;
}
function openProductPhoto(asin) {
  const name = product(asin).name || asin;
  document.querySelector("#product-photo-title").textContent = `${name} · 商品参考图`;
  document.querySelector("#product-photo-note").textContent = `商品展示参考图 · ${asin}`;
  productPhotoPreview.innerHTML = productPhotoFrame(productPhotoUrl(asin), 800, `${name}的参考图`);
  productPhotoDialog.showModal();
}
function asins() { return listOf(view.state?.scan?.rows); }
function ranked() { return listOf(view.state?.scan?.ranked); }
function allHistory() { return listOf(view.state?.history).slice().sort((a, b) => (b.cycle - a.cycle) || String(b.created_at).localeCompare(String(a.created_at))); }
function summary() {
  const raw = view.state.scan?.summary || {};
  return {
    ...raw,
    total: raw.total_asins ?? raw.total ?? asins().length,
    normal: raw.normal_count ?? raw.normal ?? asins().filter(row => row.status === "normal").length,
    anomaly: raw.anomaly_count ?? raw.anomaly ?? ranked().length,
    insufficient: raw.insufficient_count ?? raw.insufficient ?? asins().filter(row => row.status === "insufficient").length,
    pending: raw.pending_count ?? ranked().filter(row => !hasDiagnosis(row)).length,
  };
}
function hasDiagnosis(row) {
  if (row.diagnostic_status) return row.diagnostic_status === "diagnosed";
  return listOf(view.state.history).some(result => result.asin === row.asin && result.cycle === row.cycle && !["failed", "limited"].includes(result.status));
}

function heading(title, detail, actions = "") {
  return `<div class="section-title"><div><h1>${title}</h1>${detail ? `<p>${detail}</p>` : ""}</div>${actions ? `<div class="actions">${actions}</div>` : ""}</div>`;
}
function panel(title, content, detail = "", action = "", padded = true) {
  return `<section class="panel"><div class="panel-head"><div><h2>${title}</h2>${detail ? `<p>${detail}</p>` : ""}</div>${action}</div>${padded ? `<div class="panel-content">${content}</div>` : content}</section>`;
}
function empty(message) { return `<p class="empty">${escapeHtml(message)}</p>`; }
function callout(message, tone = "") { return `<div class="callout ${tone}" role="status">${escapeHtml(message)}</div>`; }
function disableWhileBusy() { return view.busy || view.state?.active_job ? "disabled" : ""; }
function modelTag(value) { return stateTag(models, value); }

function renderChrome() {
  const {section} = currentPage();
  const [label] = sections[section];
  document.querySelector("#breadcrumb").textContent = label;
  const anomalies = view.state ? summary().anomaly : 0;
  document.querySelector("#nav").innerHTML = Object.entries(sections).map(([key, [name, , glyph]]) =>
    `<a href="#${key}" aria-label="${name}" ${section === key ? 'aria-current="page"' : ""}>${icon(glyph)}<span class="nav-label">${name}</span>${key === "anomalies" && anomalies ? `<span class="nav-count" aria-hidden="true">${fmtNumber(anomalies)}</span>` : ""}</a>`
  ).join("");
  const current = view.state;
  document.querySelector("#top-actions").innerHTML = current ? `
    ${tag("模拟数据", "warn")}
    <div class="cycle-chip">${icon("calendar", 15)} 周期 ${fmtNumber(current.cycle)} <span aria-hidden="true">·</span> ${escapeHtml(current.date)}</div>
    <button type="button" class="button" data-command="monitor" ${disableWhileBusy()}>${icon("scan", 15)} 扫描商品池</button>
    <button type="button" class="button primary" data-command="advance" ${disableWhileBusy()}>推进周期 ${icon("next", 15)}</button>` : "";
}

function render() {
  renderChrome();
  main.setAttribute("aria-busy", "false");
  if (!view.state) {
    main.innerHTML = `<div class="stack">${heading("经营监控中心", "")}${callout(view.error || "正在载入当前经营周期…", view.error ? "error" : "")}${view.error ? '<div><button class="button" data-command="reload">重新载入</button></div>' : ""}</div>`;
    return;
  }
  const {section, id} = currentPage();
  const pages = {overview, anomalies, agent, decisions: decisionPage, history: historyPage, settings: systemPage};
  const job = view.state.active_job;
  const jobNote = job && section !== "agent" ? `<div class="callout between" role="status"><div>${stateTag(jobStates, job.status)} ${escapeHtml(jobKinds[job.kind] || job.kind || "后台任务")} ${job.asin ? `· ${escapeHtml(job.asin)}` : ""}</div><a class="text-link nowrap" href="#agent">查看执行进度 →</a></div>` : "";
  const previousDebug = main.querySelector("[data-llm-debug-id]");
  const previousComparison = main.querySelector("[data-vision-compare]");
  const previousTrace = main.querySelector("[data-agent-trace]");
  const previousRecords = main.querySelector("[data-sticky-records]");
  const listScroll = previousRecords?.querySelector(".listbox")?.scrollTop;
  const focused = document.activeElement;
  if (section !== "agent") view.agentTrace = null;
  main.innerHTML = `<div class="stack">${jobNote}${pages[section](id)}</div>`;
  if (previousTrace) restoreTraceInteraction(previousTrace, main.querySelector("[data-agent-trace]"), focused);
  restoreStickyRecordList(previousRecords, listScroll, focused);
  mountCvrChart();
  const nextDebug = main.querySelector("[data-llm-debug-id]");
  if (nextDebug && previousDebug?.dataset.llmDebugId === nextDebug.dataset.llmDebugId) {
    nextDebug.replaceWith(previousDebug);
  }
  if (previousComparison) {
    const nextComparison = main.querySelector("[data-vision-compare]");
    if (nextComparison) nextComparison.replaceWith(previousComparison);
    else for (const image of previousComparison.querySelectorAll("[data-vision-local-preview] img")) URL.revokeObjectURL(image.src);
  }
}

function kpi(label, value, note, glyph, tone = "") {
  return `<section class="panel kpi-card"><div class="kpi-label"><span>${label}</span><span class="kpi-icon ${tone}">${icon(glyph, 16)}</span></div><strong class="kpi-value number">${value}</strong><p class="kpi-note">${note}</p></section>`;
}

function chart() {
  if (!listOf(view.state.trend).slice(-12).some(item => Number.isFinite(item.cvr))) {
    return empty("最近暂无可比 CVR 记录");
  }
  return `<div class="chart cvr-chart" data-cvr-chart>
    <p class="cvr-axis-title">商品池 CVR（%）</p>
    <div class="cvr-plot" data-cvr-plot><div data-cvr-surface></div>
      <div class="cvr-tooltip" id="cvr-trend-tooltip" data-cvr-tooltip role="tooltip" hidden></div>
    </div>
  </div>`;
}

function cvrPlot(items, width) {
  const values = items.map(item => item.cvr).filter(Number.isFinite);
  const min = Math.min(...values), max = Math.max(...values);
  const pad = Math.min(CVR_TICK_STEP, Math.max(0.00075, (max - min) * 0.1));
  const minTick = Math.max(0, Math.floor((min - pad) / CVR_TICK_STEP));
  const maxTick = Math.max(minTick + 2, Math.ceil((max + pad) / CVR_TICK_STEP));
  const tickCount = maxTick - minTick;
  const left = CVR_AXIS_LEFT, right = width - 23, top = 19;
  const plotHeight = Math.max(width < 400 ? 260 : 165, tickCount * 18);
  const base = top + plotHeight, height = base + 28;
  const last = items.length - 1;
  const distance = last ? (right - left) / last : right - left;
  const x = index => last ? left + index * distance : (left + right) / 2;
  const y = value => top + plotHeight * (maxTick - value / CVR_TICK_STEP) / tickCount;
  const latest = items.findLastIndex(item => Number.isFinite(item.cvr));
  const stride = Math.max(1, Math.ceil(43 / distance));

  const grid = Array.from({length: tickCount + 1}, (_, index) => {
    const tick = maxTick - index;
    const position = top + plotHeight * index / tickCount;
    return `<line x1="${left}" x2="${right}" y1="${position}" y2="${position}" class="gridline"/>
      <text class="axis cvr-axis-value" x="${left - 8}" y="${position}" text-anchor="end" dominant-baseline="middle">${(tick / 2).toFixed(1)}%</text>`;
  }).join("");
  const segments = [[]];
  const dots = items.map((item, index) => {
    if (!Number.isFinite(item.cvr)) {
      if (segments.at(-1).length) segments.push([]);
      return "";
    }
    const cx = x(index), cy = y(item.cvr);
    segments.at(-1).push([cx, cy]);
    return `<circle cx="${cx}" cy="${cy}" r="${index === latest ? 5 : 3}" class="cvr-point${index === latest ? " is-latest" : ""}" data-cvr-point="${index}"/>`;
  }).join("");
  const paths = segments.filter(points => points.length > 1).map(points => {
    const line = points.map(point => point.join(",")).join(" ");
    return `<polygon points="${points[0][0]},${base} ${line} ${points.at(-1)[0]},${base}" fill="url(#trend-fill)"/>
      <polyline points="${line}" class="cvr-line"/>`;
  }).join("");
  const dates = items.map((item, index) => {
    if (index && index !== last && (index % stride || last - index < stride)) return "";
    return `<text class="axis cvr-axis-date" x="${x(index)}" y="${height - 9}" text-anchor="middle">${escapeHtml(item.date.slice(5).replace("-", "/"))}</text>`;
  }).join("");
  const hits = items.map(({date, cvr}, index) => {
    const cx = x(index);
    const from = index ? (x(index - 1) + cx) / 2 : Math.max(0, left - 10);
    const to = index < last ? (x(index + 1) + cx) / 2 : width;
    return `<rect x="${from}" width="${to - from}" y="0" height="${height}" fill="transparent"
      data-cvr-day="${index}" data-cvr-date="${escapeHtml(date)}" data-cvr-x="${cx}" tabindex="0"
      aria-label="${escapeHtml(`${date}，商品池 CVR ${fmtRate(cvr)}`)}"/>`;
  }).join("");
  const current = items[latest];
  const labelOnLeft = x(latest) - left >= 64;
  const label = `<text class="cvr-latest-label" x="${x(latest) + (labelOnLeft ? -7 : 7)}" y="${y(current.cvr) - 9}" text-anchor="${labelOnLeft ? "end" : "start"}">${fmtRate(current.cvr)}</text>`;
  return `<svg viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="group" aria-label="商品池 CVR 趋势">
    <defs><linearGradient id="trend-fill" x1="0" y1="0" x2="0" y2="1" gradientUnits="objectBoundingBox">
      <stop stop-color="#d9efe6"/><stop offset="1" stop-color="#f4faf7"/></linearGradient></defs>
    ${grid}${paths}<line class="cvr-guide" data-cvr-guide y1="${top}" y2="${base}" visibility="hidden"/>
    ${dots}${label}${dates}${hits}
  </svg>`;
}

function getCvrTrendDetails(cycle) {
  if (cvrDetailsRequest?.cycle === cycle) return cvrDetailsRequest.result;
  const result = api("cvr-trend-details").then(report => {
    if (report.cycle !== cycle) throw new Error("趋势口径对应的日期已更新");
    return new Map(listOf(report.periods).map(day => [day.date, day]));
  }).catch(() => {
    if (cvrDetailsRequest?.cycle === cycle) cvrDetailsRequest = null;
    return new Map();
  });
  cvrDetailsRequest = {cycle, result};
  return result;
}

function cvrTooltipContent(day, previous, details) {
  const delta = Number.isFinite(day.cvr) && Number.isFinite(previous?.cvr) ? day.cvr - previous.cvr : null;
  const relative = delta !== null && previous.cvr > 0 ? delta / previous.cvr : null;
  const signed = (value, formatted) => value > 0 ? `+${formatted}` : formatted;
  const rows = [
    ["当日商品池 CVR", fmtRate(day.cvr)], ["昨日商品池 CVR", fmtRate(previous?.cvr)],
    ["较昨日变化", delta === null ? "—" : signed(delta, `${(delta * 100).toFixed(2)} 个百分点`)],
    ["较昨日相对变化率", relative === null ? "—" : signed(relative, fmtRate(relative))],
    ["可比商品数量", fmtNumber(details?.comparable_products)],
    ["可比样本 Sessions", fmtNumber(details?.comparable_sessions)],
    ["可比样本订购件数", fmtNumber(details?.units)],
  ];
  return `<strong class="cvr-tooltip-date">${escapeHtml(day.date)}</strong><dl>
    ${rows.map(([label, value]) => `<div><dt>${label}</dt><dd class="number">${value}</dd></div>`).join("")}
  </dl>`;
}

function positionCvrTooltip(plot, tooltip, hit, point) {
  const bounds = plot.getBoundingClientRect();
  const baseline = Number(plot.querySelector("[data-cvr-guide]").getAttribute("y2"));
  const x = bounds.left + Number(hit.dataset.cvrX);
  const y = bounds.top + (point ? Number(point.getAttribute("cy")) : 19);
  // Keep the percentage and date axes outside the tooltip's placement area.
  let area = {
    left: Math.max(bounds.left + CVR_AXIS_LEFT, 0) + 4,
    right: Math.min(bounds.right, document.documentElement.clientWidth) - 4,
    top: Math.max(bounds.top, topbar.getBoundingClientRect().bottom, 0) + 4,
    bottom: Math.min(bounds.top + baseline, document.documentElement.clientHeight) - 4,
  };
  const widthOf = box => box.right - box.left;
  const heightOf = box => box.bottom - box.top;
  tooltip.hidden = widthOf(area) <= 0 || heightOf(area) <= 0;
  if (tooltip.hidden) return;
  tooltip.style.maxWidth = `${widthOf(area)}px`;
  tooltip.style.maxHeight = "none";
  const naturalWidth = tooltip.offsetWidth, naturalHeight = tooltip.offsetHeight;
  const place = (box, width, height) => ({
    left: Math.min(Math.max(box.left, x + width + 11 <= box.right ? x + 11 : x - width - 11), box.right - width),
    top: Math.min(Math.max(box.top, y - height / 2), box.bottom - height),
  });
  const label = plot.querySelector(".cvr-latest-label").getBoundingClientRect();
  const first = place(area, naturalWidth, Math.min(naturalHeight, heightOf(area)));
  if (first.left < label.right + 5 && first.left + naturalWidth > label.left - 5
      && first.top < label.bottom + 5 && Math.min(first.top + naturalHeight, area.bottom) > label.top - 5) {
    const aroundLabel = [
      {...area, right: Math.min(area.right, label.left - 5)},
      {...area, left: Math.max(area.left, label.right + 5)},
      {...area, bottom: Math.min(area.bottom, label.top - 5)},
      {...area, top: Math.max(area.top, label.bottom + 5)},
    ].filter(box => widthOf(box) >= Math.min(naturalWidth, 180) && heightOf(box) >= 48);
    area = aroundLabel.find(box => widthOf(box) >= naturalWidth && heightOf(box) >= naturalHeight)
      || aroundLabel.sort((a, b) => heightOf(b) - heightOf(a))[0] || area;
  }
  tooltip.style.maxWidth = `${widthOf(area)}px`;
  tooltip.style.maxHeight = `${heightOf(area)}px`;
  const pos = place(area, tooltip.offsetWidth, tooltip.offsetHeight);
  tooltip.style.left = `${pos.left - bounds.left}px`;
  tooltip.style.top = `${pos.top - bounds.top}px`;
}

function mountCvrChart() {
  cvrChartView?.observer.disconnect();
  cvrChartView = null;
  const chart = main.querySelector("[data-cvr-chart]");
  if (!chart) return;

  const plot = chart.querySelector("[data-cvr-plot]");
  const surface = chart.querySelector("[data-cvr-surface]");
  const tooltip = chart.querySelector("[data-cvr-tooltip]");
  const dayTime = date => Date.parse(`${date}T00:00:00Z`);
  const all = listOf(view.state.trend);
  const days = all.slice(-12);
  const byDay = new Map(all.map(day => [dayTime(day.date), day]));
  const cycle = view.state.cycle;
  const scan = view.state.scan;
  const current = {
    comparable_products: Array.isArray(scan?.rows) ? scan.rows.filter(row => Number.isFinite(row.cvr)).length : undefined,
    comparable_sessions: scan?.summary?.comparable_sessions,
    units: scan?.summary?.units,
  };
  let details = new Map();
  let active = null, point = null, width = 0;

  function positionTooltip() {
    if (active) positionCvrTooltip(plot, tooltip, active, point);
  }
  function hideTooltip() {
    active?.removeAttribute("aria-describedby");
    point?.classList.remove("is-active");
    surface.querySelector("[data-cvr-guide]")?.setAttribute("visibility", "hidden");
    tooltip.hidden = true;
    active = point = null;
  }
  function showTooltip(hit) {
    if (!hit) return;
    if (active !== hit) hideTooltip();
    active = hit;
    const index = Number(hit.dataset.cvrDay);
    const day = days[index];
    point = surface.querySelector(`[data-cvr-point="${index}"]`);
    point?.classList.add("is-active");
    const guide = surface.querySelector("[data-cvr-guide]");
    guide.setAttribute("x1", hit.dataset.cvrX);
    guide.setAttribute("x2", hit.dataset.cvrX);
    guide.setAttribute("visibility", "visible");
    hit.setAttribute("aria-describedby", tooltip.id);
    const previous = byDay.get(dayTime(day.date) - DAY_MILLISECONDS);
    tooltip.innerHTML = cvrTooltipContent(day, previous, details.get(day.date) || (day.cycle === cycle ? current : null));
    positionTooltip();
  }
  function draw() {
    if (plot.clientWidth <= 0 || plot.clientWidth === width) return;
    const selected = active?.dataset.cvrDay;
    const focused = active === document.activeElement;
    hideTooltip();
    width = plot.clientWidth;
    surface.innerHTML = cvrPlot(days, width);
    if (selected != null) {
      const hit = surface.querySelector(`[data-cvr-day="${selected}"]`);
      if (focused) hit?.focus({preventScroll: true});
      else showTooltip(hit);
    }
  }

  draw();
  const observer = new ResizeObserver(draw);
  observer.observe(plot);
  cvrChartView = {observer, positionTooltip};
  plot.addEventListener("pointerover", event => {
    const hit = event.target.closest("[data-cvr-day]");
    if (hit) showTooltip(hit);
    else hideTooltip();
  });
  plot.addEventListener("pointerleave", hideTooltip);
  plot.addEventListener("focusin", event => showTooltip(event.target.closest("[data-cvr-day]")));
  plot.addEventListener("focusout", hideTooltip);
  plot.addEventListener("keydown", event => {
    if (event.key === "Escape") hideTooltip();
    if (!tooltip.hidden && tooltip.scrollHeight > tooltip.clientHeight && ["ArrowUp", "ArrowDown"].includes(event.key)) {
      event.preventDefault();
      tooltip.scrollTop += event.key === "ArrowUp" ? -24 : 24;
    }
  });
  plot.addEventListener("wheel", event => {
    if (tooltip.hidden || tooltip.scrollHeight <= tooltip.clientHeight) return;
    const box = tooltip.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) return;
    const before = tooltip.scrollTop;
    tooltip.scrollTop += event.deltaY;
    if (tooltip.scrollTop !== before) event.preventDefault();
  }, {passive: false});
  getCvrTrendDetails(cycle).then(periods => {
    if (!chart.isConnected) return;
    details = periods;
    showTooltip(active);
  });
}

function priorityItems() {
  const items = ranked().slice(0, 4);
  return items.length ? `<ol class="priority-list">${items.map((row, index) => `<li><span class="rank">${fmtNumber(row.priority ?? index + 1)}</span>${productWithPhoto(row.asin, `<a class="priority-name text-link" href="#anomalies/${encodeURIComponent(row.asin)}">${escapeHtml(product(row.asin).name || row.asin)}</a><span class="priority-id">${escapeHtml(row.asin)}</span>`)}<div class="priority-value number">${points(row.contribution, 3)}<small>潜在贡献</small></div></li>`).join("")}</ol>` : empty("当前周期未识别到转化异常");
}

function overview() {
  const totals = summary();
  const prior = listOf(view.state.trend).at(-2);
  const delta = Number.isFinite(prior?.cvr) && Number.isFinite(totals.cvr) ? totals.cvr - prior.cvr : null;
  const comparison = delta == null ? "当前可比样本" : `<span class="${delta >= 0 ? "positive" : "negative"}">${points(delta)}</span> 较上一周期`;
  const top = [kpi("监控商品", fmtNumber(totals.total), `${fmtNumber(totals.normal)} 个正常 · ${fmtNumber(totals.insufficient)} 个数据不足`, "boxes", "neutral"),
    kpi("商品池 CVR", fmtRate(totals.cvr), comparison, "chart"),
    kpi("转化异常", fmtNumber(totals.anomaly), `${fmtNumber(totals.pending)} 个待诊断`, "alert", "warn"),
    kpi("商品池 Sessions", fmtNumber(totals.total_sessions), `${fmtNumber(totals.units)} 件可比样本订购量`, "people", "neutral")].join("");
  return `${heading("经营监控中心", "监控商品池转化表现，按潜在整体 CVR 改善贡献处理异常。", modelTag(view.state.model_mode))}
    <div class="kpi-grid">${top}</div>
    <div class="dashboard-grid">${panel("商品池 CVR 趋势", chart(),
      "可比样本订购件数 ÷ 可比样本 Sessions<br>按日统计 · 纳入美国站详情页 Sessions 大于 0、订购件数有效且口径一致的商品。",
      tag(`最近 ${Math.min(listOf(view.state.trend).length, 12)} 天`, "good"), false)}
    ${panel("优先诊断", priorityItems(), "按潜在整体 CVR 改善贡献排序", '<a class="text-link nowrap" href="#anomalies">查看全部 →</a>', false)}</div>
    ${panel("商品池状态", '<div id="product-table">' + renderProducts() + '</div>', "在商品行发起人工诊断或查看当期结果。", productFilters(), false)}`;
}

function productFilters() {
  return `<div class="filters"><label class="sr-only" for="product-search">查找商品</label><input id="product-search" class="input" type="search" value="${escapeHtml(view.query)}" placeholder="搜索 ASIN 或商品名称" autocomplete="off">
    <label class="sr-only" for="product-filter">筛选状态</label><select id="product-filter" class="select"><option value="">全部状态</option>${Object.entries(monitorStatuses).map(([key, [title]]) => `<option value="${key}" ${view.status === key ? "selected" : ""}>${title}</option>`).join("")}</select></div>`;
}

function resultFor(row) {
  return allHistory().find(result => result.asin === row.asin && result.cycle === row.cycle);
}
function rowAction(row) {
  const result = resultFor(row);
  const diagnose = `<button type="button" class="link-button" data-diagnose="${escapeHtml(row.asin)}" ${disableWhileBusy()}>主动诊断</button>`;
  if (view.state.vision_enabled && row.main_images) {
    return `<div class="actions"><a class="text-link nowrap" href="#anomalies/${encodeURIComponent(row.asin)}">查看主图</a>${result ? `<a class="text-link nowrap" href="#agent/${encodeURIComponent(result.id)}">查看诊断</a>` : ""}${diagnose}</div>`;
  }
  return result ? `<div class="actions"><a class="text-link nowrap" href="#agent/${encodeURIComponent(result.id)}">查看诊断</a>${diagnose}</div>` : diagnose;
}

function renderProducts() {
  const query = view.query.trim().toLowerCase();
  const rows = asins().filter(row => (!view.status || view.status === row.status) && (!query || `${row.asin} ${product(row.asin).name || ""}`.toLowerCase().includes(query)))
    .sort((a, b) => ((a.priority ?? Infinity) - (b.priority ?? Infinity)) || a.asin.localeCompare(b.asin));
  if (!rows.length) return empty("没有符合筛选条件的商品");
  const pageCount = Math.ceil(rows.length / view.size);
  view.page = Math.max(1, Math.min(view.page, pageCount));
  const start = (view.page - 1) * view.size;
  const subset = rows.slice(start, start + view.size);
  const body = subset.map(row => `<tr><td class="product-cell">${productWithPhoto(row.asin, `<strong>${escapeHtml(product(row.asin).name || row.asin)}</strong><small>${escapeHtml(row.asin)}${product(row.asin).category ? ` · ${escapeHtml(product(row.asin).category)}` : ""}</small>`)}</td>
    <td>${stateTag(monitorStatuses, row.status)}${row.status === "insufficient" && row.quality ? `<small class="skip-reason">${escapeHtml(row.quality)}</small>` : ""}</td><td class="number">${fmtNumber(row.sessions)}</td><td class="number">${fmtNumber(row.units)}</td><td class="number ${row.status === "anomaly" ? "negative" : ""}">${fmtRate(row.cvr)}</td>
    <td class="number">${fmtRate(row.baseline)}</td><td class="number">${fmtRate(row.lcl)}</td><td>${rowAction(row)}</td></tr>`).join("");
  return `<div class="table-scroll"><table aria-label="商品池状态"><thead><tr><th>商品 / ASIN</th><th>监控状态</th><th>Sessions</th><th>订购件数</th><th>当前 CVR</th><th>历史基准</th><th>异常下限</th><th>操作</th></tr></thead><tbody>${body}</tbody></table></div>
    <div class="table-footer between"><span>显示 ${fmtNumber(start + 1)}–${fmtNumber(start + subset.length)}，共 ${fmtNumber(rows.length)} 个商品</span><div class="actions"><button type="button" class="button small" data-page="${view.page - 1}" ${view.page <= 1 ? "disabled" : ""}>上一页</button><span class="number">${view.page} / ${pageCount}</span><button type="button" class="button small" data-page="${view.page + 1}" ${view.page >= pageCount ? "disabled" : ""}>下一页</button></div></div>`;
}

function anomalies(id) {
  const rows = ranked();
  const pending = summary().pending;
  const target = id ? asins().find(row => encodeURIComponent(row.asin) === id) : null;
  const body = rows.map(row => {
    const status = row.diagnostic_status || (hasDiagnosis(row) ? "diagnosed" : "pending");
    const episode = row.episode;
    return `<tr ${row === target ? 'class="selected-row"' : ""}><td><span class="rank">${fmtNumber(row.priority)}</span></td><td class="product-cell">${productWithPhoto(row.asin, `<strong>${escapeHtml(product(row.asin).name || row.asin)}</strong><small>${escapeHtml(row.asin)}${episode?.status === "open" ? ` · 持续 ${fmtNumber(episode.duration_cycles)} 期` : ""}</small>`)}</td>
      <td class="number negative">${fmtRate(row.cvr)}</td><td class="number">${fmtRate(row.baseline)}</td><td class="number">${fmtRate(row.lcl)}</td><td class="number">${fmtNumber(row.sessions)}</td><td class="number positive">${points(row.contribution, 3)}</td>
      <td>${stateTag(diagnosticStatuses, status)}${row.auto_skip_reason ? `<small class="skip-reason">${escapeHtml(row.auto_skip_reason)}</small>` : ""}</td><td>${rowAction(row)}</td></tr>`;
  }).join("");
  const table = rows.length ? `<div class="table-scroll"><table aria-label="异常诊断队列"><thead><tr><th>优先级</th><th>商品 / ASIN</th><th>当前 CVR</th><th>历史基准</th><th>异常下限</th><th>Sessions</th><th>改善贡献</th><th>诊断状态</th><th>操作</th></tr></thead><tbody>${body}</tbody></table></div>` : empty("当前周期未发现转化异常");
  const options = asins().map(row => `<option value="${escapeHtml(row.asin)}">${escapeHtml(product(row.asin).name || row.asin)}</option>`).join("");
  const manual = `<form id="manual-form" class="inline-form"><label class="field"><span>商品 ASIN</span><input class="input" name="asin" required list="asin-options" placeholder="输入或选择 ASIN" value="${escapeHtml(view.manualAsin || target?.asin)}" autocomplete="off"></label><datalist id="asin-options">${options}</datalist><button type="submit" class="button primary" ${disableWhileBusy()}>发起诊断</button></form>`;
  const pictures = view.state.vision_enabled && target?.main_images
    ? panel("商品主图", `${imagePair(target.main_images)}${target.main_images.reason ? `<p class="quiet">${escapeHtml(visualReason(target.main_images.reason))}</p>` : ""}`,
            `${escapeHtml(product(target.asin).name || target.asin)} · ${escapeHtml(target.asin)}`) : "";
  return `${heading("异常管理中心", "按改善贡献查看当期异常和待诊断原因。", tag(`${pending} 个待诊断`, "warn"))}${pictures}${panel("当期异常清单", table, "改善贡献以商品池 CVR 的百分点表示。贡献相同的商品按异常持续期优先。", tag(`${rows.length} 个异常`), false)}${panel("主动诊断", manual, "可选择任意商品。主动诊断仍需通过数据检查并使用当前周期预算。")}`;
}

function recordFor(id) {
  const records = allHistory();
  return records.find(result => encodeURIComponent(result.id) === id) || records.find(result => result.id === view.selected) || records[0] || null;
}

function recordList(page, selected, records = allHistory()) {
  if (!records.length) return empty("暂无诊断记录");
  const recordLinks = records.map(result => {
    const link = `<a class="record" href="#${page}/${encodeURIComponent(result.id)}" aria-current="${result.id === selected?.id}"><div class="between"><strong>${escapeHtml(product(result.asin).name || result.asin)}</strong>${stateTag(resultStatuses, result.status)}</div><small>${escapeHtml(result.asin)} · 周期 ${fmtNumber(result.cycle)} · ${result.trigger === "manual" ? "人工" : "自动"}</small></a>`;
    return page === "agent" || page === "history"
      ? `<div class="record-photo-row">${productThumbnail(result.asin)}${link}</div>`
      : link;
  });
  return `<div class="listbox" aria-label="诊断记录">${recordLinks.join("")}</div>`;
}

function stickyRecordSplit(page, title, selected, detail, description = "") {
  return `<div class="split"><div class="sticky-records" data-sticky-records="${page}">
    ${panel(title, recordList(page, selected), description, "", false)}
  </div>${detail}</div>`;
}

function updateStickyRecordPosition() {
  const records = main.querySelector("[data-sticky-records]");
  if (!records || !stickyRecordBreakpoint.matches) return;
  // The split starts below the page heading. Account for the space it uses before the list sticks.
  const top = `${Math.max(0, Math.ceil(records.parentElement.getBoundingClientRect().top))}px`;
  if (records.style.getPropertyValue("--record-split-top") !== top) {
    records.style.setProperty("--record-split-top", top);
  }
}

function restoreStickyRecordList(previous, scrollTop, focused) {
  const records = main.querySelector("[data-sticky-records]");
  if (!records) return;
  updateStickyRecordPosition();
  const list = records.querySelector(".listbox");
  if (!list) return;
  const sameList = previous?.dataset.stickyRecords === records.dataset.stickyRecords;
  if (sameList && Number.isFinite(scrollTop)) list.scrollTop = scrollTop;

  const selected = list.querySelector('.record[aria-current="true"]');
  if (selected && (!sameList || selected.hash !== previous.querySelector('.record[aria-current="true"]')?.hash)) {
    const row = selected.getBoundingClientRect();
    const visible = list.getBoundingClientRect();
    if (row.top < visible.top) list.scrollTop += row.top - visible.top;
    else if (row.bottom > visible.bottom) list.scrollTop += row.bottom - visible.bottom;
  }
  if (sameList && previous.contains(focused) && focused.matches("a.record")) {
    Array.from(list.querySelectorAll("a.record")).find(link => link.hash === focused.hash)?.focus({preventScroll: true});
  }
}

function resultHeader(result) {
  const a = result.anomaly || {};
  const episode = a.episode;
  const stop = result.stop_validation;
  const stopLabels = {full: "调查覆盖已核验", justified_early: "有依据提前停止", budget_limited: "预算限制覆盖", interrupted: "调查中断"};
  return `<div class="detail-stack"><div class="tags">${stateTag(resultStatuses, result.status)}${modelTag(result.model_mode)}${tag(result.trigger === "manual" ? "人工发起" : "自动诊断")}${tag(`周期 ${fmtNumber(result.cycle)}`)}${result.diagnosis_scope === "exploratory" ? tag("探索性诊断", "info") : ""}</div>
    <div class="diagnosis-grid"><div><small>当前 CVR</small><strong>${fmtRate(a.cvr)}</strong></div><div><small>历史基准</small><strong>${fmtRate(a.baseline)}</strong></div><div><small>异常下限</small><strong>${fmtRate(a.lcl)}</strong></div><div><small>Sessions</small><strong>${fmtNumber(a.sessions)}</strong></div></div>
    ${episode ? `<p class="muted">异常始于第 ${fmtNumber(episode.opened_cycle)} 期，已持续 ${fmtNumber(episode.duration_cycles)} 期。事前基准 ${fmtRate(episode.reference_cvr)}，冻结恢复阈值 ${fmtRate(episode.recovery_threshold_cvr)}。</p>` : ""}
    ${stop && Object.hasOwn(stopLabels, stop.state) ? `<p class="muted">${stopLabels[stop.state]}。已查询 ${listOf(stop.covered).length} 个维度，已验证跳过 ${listOf(stop.deferred).length} 个维度。${listOf(stop.required).length ? `仍待核验 ${escapeHtml(stop.required.map(key => dimensions[key] || key).join("、"))}。` : ""}</p>` : ""}
    ${a.quality ? `<p class="muted">${escapeHtml(a.quality)}</p>` : ""}</div>`;
}

function trace(events) {
  if (!listOf(events).length) return empty("暂无执行事件");
  return `<ol class="timeline">${events.map((event, index) => {
    const type = event.type || event.event || "event";
    const payload = event.payload ?? event.details;
    const time = event.timestamp || event.time || event.at;
    const elapsed = Number.isFinite(event.elapsed_seconds) ? `+${event.elapsed_seconds.toFixed(3)} 秒` : null;
    return `<li>${tag(eventKinds[type] || type, /error|failed/.test(type) ? "bad" : "info")}<small class="event-index">${time ? escapeHtml(fmtTime(time)) : (elapsed || index + 1)}${event.asin ? ` · ${escapeHtml(event.asin)}` : ""}</small><p>${escapeHtml(event.message || event.summary || "")}</p>
      ${payload !== undefined && payload !== null ? `<details><summary>事件数据</summary><pre class="evidence-facts">${escapeHtml(JSON.stringify(payload, null, 2))}</pre></details>` : ""}</li>`;
  }).join("")}</ol>`;
}

function traceButtonLabel(expanded) {
  return `${expanded ? "收起" : "展开"} ${icon(expanded ? "chevronUp" : "chevronDown", 14)}`;
}

function agentTracePanel({key, events, detail, status, elapsed, inProgress = false, error}) {
  if (view.agentTrace?.key !== key || view.agentTrace.inProgress !== inProgress) {
    view.agentTrace = {key, inProgress, expanded: inProgress};
  }
  const {expanded} = view.agentTrace;
  const duration = Number.isFinite(elapsed) && elapsed >= 0 ? `${elapsed.toFixed(2)} 秒` : "—";
  return `<section class="panel agent-trace" data-agent-trace="${escapeHtml(key)}">
    <div class="panel-head"><div><h2>执行轨迹</h2><p>${escapeHtml(detail)}</p></div>
      <button type="button" class="button small" data-command="toggle-agent-trace" aria-expanded="${expanded}" aria-controls="agent-trace-timeline">${traceButtonLabel(expanded)}</button></div>
    <div class="panel-content">
      <div class="agent-trace-summary tags" data-agent-trace-summary>
        <span>事件 <strong class="number">${fmtNumber(listOf(events).length)} 条</strong></span>
        <span>耗时 <strong class="number">${duration}</strong></span>${status}
      </div>
      ${error ? callout(error, "error") : ""}
      <div class="agent-trace-timeline" id="agent-trace-timeline" data-agent-trace-timeline${expanded ? "" : " inert"}>
        <div class="agent-trace-clip"><div class="agent-trace-events">${trace(events)}</div></div>
      </div>
    </div></section>`;
}

function toggleAgentTrace(button) {
  const timeline = document.getElementById(button.getAttribute("aria-controls"));
  const expanded = !view.agentTrace.expanded;
  view.agentTrace.expanded = expanded;
  button.setAttribute("aria-expanded", expanded);
  button.innerHTML = traceButtonLabel(expanded);
  timeline.inert = !expanded;
}

function restoreTraceInteraction(previous, current, focused) {
  if (!current) return;
  const previousEvents = Array.from(previous.querySelectorAll("[data-agent-trace-timeline] details"));
  const currentEvents = current.querySelectorAll("[data-agent-trace-timeline] details");
  const sameTrace = previous.dataset.agentTrace === current.dataset.agentTrace;
  if (sameTrace) previousEvents.forEach((event, index) => {
    if (event.open && currentEvents[index]) currentEvents[index].open = true;
  });
  if (previous.contains(focused)) {
    const index = previousEvents.findIndex(event => event.querySelector("summary") === focused);
    const eventSummary = sameTrace && view.agentTrace.expanded ? currentEvents[index]?.querySelector("summary") : null;
    (eventSummary || current.querySelector('[data-command="toggle-agent-trace"]')).focus({preventScroll: true});
  }
}

function jobTracePanel(job, inProgress) {
  const events = listOf(job.events);
  const start = events.find(event => (event.type || event.event) === "job_start");
  const started = Date.parse(start?.at || job.created_at);
  const ended = inProgress ? Date.now() : Date.parse(job.ended_at || events.at(-1)?.at);
  const task = jobKinds[job.kind] || job.kind || "系统任务";
  return agentTracePanel({
    key: `job:${job.id}`, events, inProgress, error: job.error,
    detail: job.asin ? `${task} · 商品 ${job.asin}` : task,
    status: stateTag(jobStates, job.status),
    elapsed: Math.max(0, (ended - started) / 1000),
  });
}

function diagnosisTraceDuration(result, job) {
  const recorded = result.usage?.elapsed_seconds ?? result.usage?.seconds;
  if (Number.isFinite(recorded)) return recorded;
  const saved = listOf(job?.events).find(event => event.type === "diagnosis_saved" && event.payload?.diagnosis_id === result.id);
  return (Date.parse(saved?.at) - Date.parse(result.created_at)) / 1000;
}

function evidenceList(items) {
  if (!listOf(items).length) return `<p class="quiet">暂无证据</p>`;
  return `<div class="evidence-grid">${items.map(item => {
    if (typeof item !== "object" || item === null) return `<div class="detail-card">${escapeHtml(item)}</div>`;
    return `<article class="detail-card"><div class="between"><h3>${escapeHtml(dimensions[item.dimension] || item.source || "调查证据")}</h3>${item.comparable === false ? tag("不可比", "warn") : ""}</div>
      <p>${escapeHtml(item.summary)}</p><p class="quiet"><small>${escapeHtml(item.source || "来源未提供")} · ${escapeHtml(item.observed_at || "时间未提供")}${item.id ? ` · ${escapeHtml(item.id)}` : ""}</small></p>
      ${item.facts && Object.keys(item.facts).length ? `<details><summary>观测明细</summary><pre class="evidence-facts">${escapeHtml(JSON.stringify(item.facts, null, 2))}</pre></details>` : ""}</article>`;
  }).join("")}</div>`;
}

function usage(used) {
  if (!used) return "";
  const values = [
    ["工具调用", fmtNumber(used.tool_calls ?? used.tools)], ["模型调用", fmtNumber(used.model_calls)], ["耗时", Number.isFinite(used.seconds ?? used.elapsed_seconds) ? `${(used.seconds ?? used.elapsed_seconds).toFixed(2)} 秒` : "—"], ["成本", fmtMoney(used.cost_usd ?? used.cost)],
  ];
  const modelRows = Object.entries(used.models || {}).map(([role, entry]) => {
    const duration = Number.isFinite(entry.elapsed_seconds) ? `${entry.elapsed_seconds.toFixed(3)} 秒` : "—";
    return `<div class="usage" aria-label="${role === "vision" ? "视觉模型用量" : "主模型用量"}">
      ${tag(entry.model || (role === "vision" ? "视觉模型" : "主模型"), "info")}
      ${tag(`调用 ${fmtNumber(entry.calls)}`)}
      ${tag(`输入 Token ${fmtNumber(entry.input_tokens)}`)}
      ${tag(`输出 Token ${fmtNumber(entry.output_tokens)}`)}
      ${tag(`总 Token ${fmtNumber(entry.total_tokens)}`)}
      ${tag(`耗时 ${duration}`)}
      ${tag(`估算费用 ${fmtMoney(entry.cost_usd, 8)}`)}
    </div>`;
  }).join("");
  return `<div class="usage">${values.filter(([, value]) => value !== "—").map(([label, value]) => tag(`${label} ${value}`)).join("")}</div>${modelRows}`;
}

function debugValue(label, value, missing = "没有记录") {
  const text = typeof value === "string" ? value : JSON.stringify(value, null, 2);
  return `<div class="debug-field"><div class="debug-field-heading"><h4>${escapeHtml(label)}</h4>
    ${value == null ? "" : `<button type="button" class="button small" data-command="copy-debug" aria-label="复制${escapeHtml(label)}">复制</button>`}</div>
    ${value == null ? `<p class="quiet">${escapeHtml(missing)}</p>` : `<pre class="evidence-facts debug-value" tabindex="0"><code>${escapeHtml(text)}</code></pre>`}</div>`;
}

function previewUrl(image) {
  const value = image?.preview_url;
  if (typeof value !== "string") return "";
  return /^\/vision-assets\/[\w-]+\.(png|jpe?g)$|^\/api\/vision\/comparisons\/[\w-]+\/images\/(historical|current)$/.test(value) ? value : "";
}

function imageCard(image, label) {
  const src = previewUrl(image);
  const provenance = [image?.source, image?.date, image?.id].filter(value => typeof value === "string" && value);
  if (Number.isFinite(image?.cycle)) provenance.unshift(`第 ${fmtNumber(image.cycle)} 期`);
  return `<figure class="vision-image">
    ${src ? `<img src="${escapeHtml(src)}" alt="${escapeHtml(label)}" loading="lazy" decoding="async">` : '<div class="vision-image-missing">无可用预览</div>'}
    <figcaption><strong>${escapeHtml(label)}</strong>${provenance.length ? `<small>${escapeHtml(provenance.join(" · "))}</small>` : ""}</figcaption>
  </figure>`;
}

function imagePair(pair) {
  return `<div class="vision-images">${imageCard(pair?.historical, "历史主图")}${imageCard(pair?.current, "当前主图")}</div>`;
}

const visualStatuses = {
  available: ["图片可用", "good"], completed: ["已完成对比", "good"], compared: ["已完成对比", "good"],
  unavailable: ["视觉证据不可用", "warn"], missing: ["图片缺失", "warn"], invalid: ["图片不可比", "warn"],
  failed: ["对比失败", "bad"], limited: ["预算受限", "warn"], not_requested: ["本次未调用", "info"],
  not_investigated: ["本次未调查", "info"], skipped: ["本次未调用", "info"],
};
const visualReasons = {
  missing_images: "历史或当前主图缺失。", image_missing: "历史或当前主图缺失。",
  incomparable: "图片的商品、经营周期或角色不可比。", invalid_pair: "图片的商品、经营周期或角色不可比。",
  budget: "剩余诊断预算不足。", budget_limited: "剩余诊断预算不足。",
  model_failed: "视觉模型调用未成功。", not_requested: "主模型未发起主图对比。",
};

function visualReason(reason) {
  return visualReasons[reason] || reason;
}

function visualDetails(visual, showImages = true) {
  const observations = visual.observation;
  const display = [
    ["图片变化", observations?.visual_changes],
    ["明显视觉问题", observations?.visual_issues],
    ["优化建议", observations?.suggestions],
  ];
  return `<div class="detail-stack">
    ${showImages ? imagePair(visual.images) : ""}
    ${visual.reason ? `<p class="muted">${escapeHtml(visualReason(visual.reason))}</p>` : ""}
    ${observations ? `<dl class="vision-findings">${display.map(([label, value]) => `<div><dt>${label}</dt><dd>${escapeHtml(value || "未提供")}</dd></div>`).join("")}</dl>` : ""}
    ${visual.review?.label ? `<div><h3>主模型综合判断</h3><p>${escapeHtml(visual.review.label)}</p></div>` : ""}
    ${showImages && observations ? '<p class="quiet">视觉观察用于辅助人工检查商品内容。CVR 变化的原因需结合经营证据判断。</p>' : ""}
  </div>`;
}

function diagnosisVision(result, linkToDebug = false) {
  if (!view.state.vision_enabled || !result.visual) return "";
  const visual = result.visual;
  const debugLink = linkToDebug && view.state.llm_debug_enabled && result.debug_available
    ? `<a class="button small" href="#agent/${encodeURIComponent(result.id)}">查看模型调试</a>` : "";
  return panel("主图对比", visualDetails(visual), escapeHtml(visual.model || ""), `${stateTag(visualStatuses, visual.status)}${debugLink}`);
}

function debugPromptContent(content) {
  if (!Array.isArray(content)) return content;
  return content.map(part => {
    if (typeof part === "string") return part;
    return typeof part?.text === "string" ? part.text : `[图片输入 ${part?.image_id || part?.id || ""}]`;
  }).join("\n");
}

const modelPurposes = {
  diagnosis: "经营诊断", investigation: "经营诊断", vision: "主图对比",
  main_image_comparison: "主图对比", visual_comparison: "主图对比", standalone_vision: "独立图片对比",
};

function debugRound(round) {
  const measured = round.usage || {};
  const labels = {system: "完整 System Prompt", user: "User Prompt 与业务上下文"};
  const expense = fmtMoney(measured.accounted_cost_usd, 8);
  const duration = Number.isFinite(measured.request_elapsed_seconds) ? `${measured.request_elapsed_seconds.toFixed(3)} 秒` : "—";
  const schema = round.validation?.schema;
  const checked = listOf(round.validation?.business);
  const name = round.model || measured.request_model;
  const purpose = modelPurposes[round.purpose] || round.purpose || round.stage;
  const images = listOf(round.images).filter(image => image && typeof image === "object");
  const retry = round.retry_of == null ? "" : ` · 重试第 ${fmtNumber(round.retry_of)} 轮`;
  return `<details class="detail-card"><summary>第 ${fmtNumber(round.call)} 轮 · ${escapeHtml([name, purpose].filter(Boolean).join(" · "))}${retry}</summary>
    <div class="detail-stack debug-content">
      <div class="usage" aria-label="模型调用计量">
        ${round.stage && round.stage !== purpose ? tag(`阶段 ${round.stage}`) : ""}
        ${measured.response_model ? tag(`响应模型 ${measured.response_model}`) : ""}
        ${tag(`输入 Token ${fmtNumber(measured.input_tokens)}`)}
        ${tag(`输出 Token ${fmtNumber(measured.output_tokens)}`)}
        ${tag(`总 Token ${fmtNumber(measured.total_tokens)}`)}
        ${tag(`耗时 ${duration}`)}${tag(`记账费用 ${expense}`)}
        ${tag(`finish_reason ${measured.finish_reason ?? "—"}`)}
      </div>
      <section class="debug-layer"><h3>模型输入</h3>
        ${listOf(round.messages).map(message => debugValue(Object.hasOwn(labels, message.role) ? labels[message.role] : message.role, debugPromptContent(message.content))).join("") || "<p class='quiet'>没有记录模型输入。</p>"}
        ${images.length ? `<div class="vision-images">${images.map((image, index) => imageCard(image,
          (image.role || (index === 0 ? "historical" : "current")) === "historical" ? "历史主图" : "当前主图")).join("")}</div>` : ""}
      </section>
      <section class="debug-layer"><h3>大模型原始输出</h3>
        ${debugValue("响应原文", round.raw_response, "没有收到可记录的响应。")}
        ${round.raw_response_kind ? `<p class="quiet">响应类型 ${escapeHtml(round.raw_response_kind)}</p>` : ""}
      </section>
      <section class="debug-layer"><h3>系统校验与执行</h3>
        ${debugValue("JSON 解析结果", round.parsed_response)}
        ${debugValue("结构校验与拒绝原因", schema)}
        <h4>业务校验与拒绝原因</h4>
        ${checked.length ? trace(checked) : '<p class="quiet">这一轮没有业务校验事件。</p>'}
        ${debugValue("系统实际执行的决策", round.executed_decision, "这一轮没有执行决策。")}
        ${debugValue("本轮工具返回的原始证据", round.tool_evidence, "这一轮没有工具结果。")}
      </section>
    </div>
  </details>`;
}

function debugPanel(result) {
  if (view.state.llm_debug_enabled !== true || result.debug_available !== true) return "";
  return panel("LLM 调试", `<details class="detail-card" data-llm-debug-id="${encodeURIComponent(result.id)}">
    <summary>展开逐轮调试记录</summary>
    <div class="detail-stack debug-content" data-debug-content aria-live="polite"></div>
  </details>`);
}

function debugBody(record, path) {
  const rounds = listOf(record.rounds);
  return `<div class="actions"><a class="button small" href="/api/${path}?download=1" download>导出 JSON</a></div>
    ${rounds.map(debugRound).join("") || '<p class="quiet">本次没有调用模型。</p>'}
    <details class="detail-card"><summary>最终用户可见诊断报告</summary>
      ${debugValue("报告", record.final_report)}
    </details>`;
}

async function loadDebug(details) {
  const contents = details.querySelector("[data-debug-content]");
  const id = details.dataset.llmDebugId;
  const path = details.dataset.debugKind === "vision" ? `vision/comparisons/${id}/debug` : `diagnoses/${id}/debug`;
  details.dataset.debugStatus = "loading";
  contents.textContent = "正在读取本地调试记录…";
  contents.setAttribute("aria-busy", "true");
  try {
    const record = await api(path);
    contents.innerHTML = debugBody(record, path);
    details.dataset.debugStatus = "loaded";
  } catch (error) {
    contents.innerHTML = `${callout(error.message, "error")}<div><button type="button" class="button small" data-command="reload-debug">重试读取</button></div>`;
    details.dataset.debugStatus = "failed";
  } finally {
    contents.removeAttribute("aria-busy");
  }
}

function agent(id) {
  const active = view.state.active_job;
  const jobs = listOf(view.state.jobs);
  const job = !id ? active || jobs.find(entry => entry.id === view.job)
    || jobs.find(entry => `job:${entry.id}` === view.agentTrace?.key) : null;
  const inProgress = job?.status === "running" || job?.status === "queued";
  const result = job && !inProgress ? allHistory().find(record => record.job_id === job.id) : recordFor(id);
  let detail = "";
  if (inProgress) {
    detail = jobTracePanel(job, true);
  } else if (result) {
    detail = `<div class="detail-stack">${panel(productWithPhoto(result.asin, escapeHtml(product(result.asin).name || result.asin)), `${resultHeader(result)}${usage(result.usage)}`, escapeHtml(result.asin), `<a class="button small" href="#decisions/${encodeURIComponent(result.id)}">查看决策建议 ${icon("next", 14)}</a>`)}
      ${diagnosisVision(result)}
      ${debugPanel(result)}
      ${agentTracePanel({
        key: `diagnosis:${result.id}`, events: result.trace,
        detail: "调查计划、工具调用、证据提取和停止事件。",
        status: stateTag(resultStatuses, result.status),
        elapsed: diagnosisTraceDuration(result, jobs.find(entry => entry.id === result.job_id)),
      })}
      ${panel("调查证据", evidenceList(result.evidence))}</div>`;
  } else if (job) {
    detail = jobTracePanel(job, false);
  } else {
    view.agentTrace = null;
    detail = panel("调查详情", empty("在异常管理中心发起诊断，或扫描商品池以触发自动诊断。"));
  }
  return `${heading("Agent 诊断中心", "跟踪调查进度，检查每次工具调用和取得的证据。", active && id ? '<a class="button" href="#agent">查看进行中任务</a>' : modelTag(view.state.model_mode))}
    ${stickyRecordSplit("agent", "诊断记录", result, detail, "选择商品查看单次调查。")}`;
}

function bulletList(items, fallback) {
  return listOf(items).length ? `<ul class="bullet-list">${items.map(item => `<li>${escapeHtml(item)}</li>`).join("")}</ul>` : `<p class="quiet">${escapeHtml(fallback)}</p>`;
}

function candidateList(candidates) {
  if (!listOf(candidates).length) return empty("此次诊断未形成候选原因");
  return candidates.map(item => `<article class="detail-card"><div class="between"><h3>${escapeHtml(item.label || dimensions[item.dimension] || "候选原因")}</h3>${tag(assessmentLabels[item.assessment] || item.assessment || "待验证", /mixed|insuff|unresolved/.test(item.assessment || "") ? "warn" : "info")}</div>
    ${listOf(item.claims).some(claim => claim?.statement) ? `<div><h4>已校验的观测</h4>${bulletList(item.claims.map(claim => claim?.statement).filter(Boolean))}</div>` : ""}
    ${item.hypothesis ? `<p class="muted">待验证假设 · ${escapeHtml(item.hypothesis)}</p>` : ""}<div class="group-title positive">支持证据</div>${evidenceList(item.support)}<div class="group-title negative">反对证据</div>${evidenceList(item.oppose)}</article>`).join("");
}

const rankingFactorLabels = {
  business_impact: "业务影响", evidence_reliability: "证据可靠性", intervenability: "可干预性",
  urgency: "紧迫性", execution_cost: "执行成本", risk: "风险",
};

function actionList(actions) {
  if (!listOf(actions).length) return empty("暂无行动建议");
  const origins = {llm: "模型建议", fixture: "模拟策略建议", fallback: "规则建议"};
  return actions.map(item => {
    const factors = Object.entries(item.ranking_factors || {}).filter(([key, value]) => Object.hasOwn(rankingFactorLabels, key) && (typeof value === "string" || Number.isFinite(value)));
    const evidence = listOf(item.evidence_ids);
    const order = Number.isInteger(item.rank) ? `处理顺序 ${item.rank}` : item.priority ? `优先级 ${item.priority}` : "";
    return `<article class="detail-card"><div class="between"><h3>${escapeHtml(item.title)}</h3>${order ? tag(order, "info") : ""}</div>
      ${item.detail ? `<p>${escapeHtml(item.detail)}</p>` : ""}${item.reason ? `<p>建议依据 ${escapeHtml(item.reason)}</p>` : ""}
      ${item.ranking_reason ? `<p>排序依据 ${escapeHtml(item.ranking_reason)}</p>` : ""}
      ${origins[item.source] ? tag(origins[item.source]) : ""}${evidence.length ? `<p class="quiet"><small>关联证据 ${escapeHtml(evidence.join("、"))}</small></p>` : ""}
      ${factors.length ? `<details><summary>查看各项权衡</summary>${bulletList(factors.map(([key, value]) => `${rankingFactorLabels[key]} ${value}${Number.isFinite(value) ? "/3" : ""}`))}</details>` : ""}</article>`;
  }).join("");
}

function decisionPage(id) {
  const result = recordFor(id);
  const prior = typeof result?.decision === "object" ? result?.decision : null;
  let detail = panel("决策详情", empty("完成一次诊断后，可在这里查看候选原因和行动建议。"));
  if (result) {
    const draft = view.decisionDrafts[result.id] || prior;
    const form = `<form id="decision-form" class="detail-stack"><input type="hidden" name="id" value="${escapeHtml(result.id)}"><label class="field"><span>处理决定</span><select class="select" name="choice" required><option value="">请选择</option>${Object.entries(decisions).map(([value, [label]]) => `<option value="${value}" ${draft?.choice === value ? "selected" : ""}>${label}</option>`).join("")}</select></label><label class="field"><span>决策备注</span><textarea name="note" placeholder="记录安排、复核依据或暂缓原因" maxlength="1000">${escapeHtml(draft?.note)}</textarea></label><div class="actions"><button class="button primary" type="submit" ${disableWhileBusy()}>保存决策</button>${prior?.saved_at ? `<small class="muted">上次保存 ${escapeHtml(fmtTime(prior.saved_at))}</small>` : ""}</div></form>`;
    detail = `<div class="detail-stack">${panel(escapeHtml(product(result.asin).name || result.asin), resultHeader(result), escapeHtml(result.asin), prior ? stateTag(decisions, prior.choice) : tag("待人工决策", "warn"))}
      ${panel("候选原因与证据", candidateList(result.candidates), "结合支持证据、反对证据和证据充分性判断候选原因。", `${result.evidence_sufficiency ? stateTag(sufficiencyLabels, result.evidence_sufficiency) : ""}${result.causal_status === "not_established" ? tag("因果关系待验证") : ""}`)}
      ${diagnosisVision(result, true)}
      ${panel("行动建议", actionList(result.actions))}
      ${panel("未解决问题与局限", `<div class="detail-stack">${result.stop_reason ? callout(`停止原因：${result.stop_reason}`) : ""}<div><h3>未解决问题</h3>${bulletList(result.open_questions, "此次诊断未记录待调查问题")}</div><div><h3>能力局限</h3>${bulletList(result.limitations, "此次诊断未记录额外局限")}</div></div>`)}
      ${panel("人工决策", form, "保存经营判断，以便后续周期复诊时查阅。")}</div>`;
  }
  return `${heading("决策辅助中心", "核对候选原因与证据，记录对行动建议的处理决定。")}
    ${stickyRecordSplit("decisions", "可审阅诊断", result, detail)}`;
}

function historyPage(id) {
  const result = recordFor(id);
  const recovered = listOf(view.state.recovery).slice().sort((a, b) => b.cycle - a.cycle);
  const records = recovered.length ? `<div class="table-scroll"><table aria-label="指标恢复记录"><thead><tr><th>商品 / ASIN</th><th>恢复周期</th><th>日期</th><th>之前异常周期</th><th>异常开始周期</th><th>冻结恢复阈值</th></tr></thead><tbody>${recovered.map(row => `<tr><td class="product-cell">${productWithPhoto(row.asin, `<strong>${escapeHtml(product(row.asin).name || row.asin)}</strong><small>${escapeHtml(row.asin)}${row.lifecycle_source === "legacy" ? " · 旧版记录" : ""}</small>`)}</td><td>${fmtNumber(row.cycle)}</td><td>${escapeHtml(row.date)}</td><td>${fmtNumber(row.previous_cycle)}</td><td>${fmtNumber(row.opened_cycle)}</td><td>${fmtRate(row.recovery_threshold_cvr)}</td></tr>`).join("")}</tbody></table></div>` : empty("暂无指标恢复记录");
  let detail = panel("复诊详情", empty("暂无历史诊断可比较"));
  if (result) {
    const changes = listOf(result.revisions).map(item => `<article class="detail-card"><div class="between"><h3>${escapeHtml(item.label || dimensions[item.dimension] || "候选原因")}</h3>${stateTag(revisions, item.change)}</div>${item.reason ? `<p>${escapeHtml(item.reason)}</p>` : ""}</article>`).join("");
    const same = allHistory().filter(item => item.asin === result.asin && item.id !== result.id);
    detail = `<div class="detail-stack">${panel(productWithPhoto(result.asin, escapeHtml(product(result.asin).name || result.asin)), resultHeader(result), `${escapeHtml(result.asin)} · ${escapeHtml(fmtTime(result.created_at))}`, `<a class="button small" href="#decisions/${encodeURIComponent(result.id)}">查看完整结论 ${icon("next", 14)}</a>`)}
      ${panel("结论变化", changes || empty("该记录没有可比较的结论变化。"), "根据本次调查取得的可比证据，保留、修正或推翻历史判断。")}
      ${panel("同商品诊断记录", recordList("history", result, same), "按周期查看同一 ASIN 的其他诊断。", "", false)}</div>`;
  }
  return `${heading("历史诊断中心", "回看各周期的调查记录、复诊结论变化和指标恢复。")}
    <div class="split">${panel("历史诊断记录", recordList("history", result), "", "", false)}${detail}</div>
    ${panel("指标恢复记录", records, "异常事件在数据可比且 CVR 达到事前冻结的恢复阈值时关闭。", tag(`${recovered.length} 条`, "good"), false)}`;
}

const settingsFields = [
  ["history_window", "历史窗口（期）", "最多采纳当前周期之前的多少个周期", "1", 2],
  ["min_history", "最少历史样本（期）", "计算均值和移动极差所需的历史周期数", "1", 2],
  ["min_sessions", "最少 Sessions", "商品每周期可参与计算的最小会话数", "1", 1],
  ["min_contribution", "最小自动诊断贡献（pp）", "潜在商品池 CVR 改善贡献门槛", "any"],
  ["min_impact_sessions", "自动诊断 Sessions 门槛", "自动调度要求的最少商品 Sessions", "1"],
  ["auto_limit", "每期自动诊断上限", "每个周期自动启动的诊断数量", "1"],
  ["cycle_tool_limit", "每期工具调用上限", "人工及自动诊断共享的维度工具次数", "1"],
  ["cycle_model_limit", "每期模型调用上限", "人工及自动诊断共享的模型次数", "1"],
  ["cycle_cost_limit", "每期成本上限（USD）", "人工及自动诊断共享的成本预算", "any"],
  ["max_tool_calls", "单次工具调用上限", "每个维度最多调用一次", "1"],
  ["max_model_calls", "单次模型调用上限", "单次诊断最多请求模型的次数", "1"],
  ["max_seconds", "单次时限（秒）", "从开始到预算停机的最长时间", "1", 1],
  ["max_cost_usd", "单次成本上限（USD）", "单次诊断允许使用的模型成本预算", "any"],
  ["max_output_tokens", "每次请求输出 Token 上限", "限制单次模型请求的输出长度", "1", 128],
];

const IMAGE_BYTES_LIMIT = 2 * 1024 * 1024;
const visionFileLabels = [["historical", "历史主图"], ["current", "当前主图"]];

function visionComparePanel() {
  if (!view.state.vision_enabled) return "";
  const fields = visionFileLabels.map(([role, label]) => `<div class="detail-stack">
      <label class="field"><span>${label}</span><input class="input" name="${role}" type="file" accept="image/png,image/jpeg" required data-vision-input aria-describedby="vision-file-limit"></label>
      <div class="vision-local-preview" data-vision-local-preview hidden></div>
    </div>`).join("");
  return panel("独立图片对比", `<div class="detail-stack" data-vision-compare>
    <form id="vision-compare-form" class="detail-stack">
      <p class="muted" id="vision-file-limit">请选择同一商品的两张主图。支持 PNG 或 JPEG，单张最大 2 MB。</p>
      <div class="vision-images">${fields}</div>
      <div class="actions"><button type="submit" class="button primary">对比两张图</button></div>
    </form>
    <div class="detail-stack" data-vision-output role="status" aria-live="polite"></div>
  </div>`, `${escapeHtml(view.state.vision_model || "视觉模型")} · 单次真实调用`);
}

function systemPage() {
  const settings = view.state.settings || {};
  const fields = settingsFields.filter(([key]) => typeof settings[key] === "number").map(([key, label, detail, step, min = 0]) => {
    const original = settings[key];
    const value = view.settingsDraft[key] ?? (key === "min_contribution" ? Number((original * 100).toFixed(10)) : original);
    return `<label class="field"><span>${label}</span><input class="input" required name="${key}" type="number" min="${min}" ${key === "max_tool_calls" ? 'max="5"' : ""} step="${step}" value="${escapeHtml(value)}"><small>${detail}</small></label>`;
  }).join("");
  const recentJobs = listOf(view.state.jobs).filter(job => job.id !== view.state.active_job?.id).slice(0, 10);
  const jobs = [view.state.active_job, ...recentJobs].filter(Boolean);
  const execution = jobs.length ? jobs.map(job => `<article class="detail-card"><div class="between"><h3>${escapeHtml(jobKinds[job.kind] || job.kind || "后台任务")}${job.asin ? ` · ${escapeHtml(job.asin)}` : ""}</h3>${stateTag(jobStates, job.status)}</div>
    ${job.error ? callout(job.error, "error") : ""}${job.created_at ? `<p class="quiet"><small>${escapeHtml(fmtTime(job.created_at))}</small></p>` : ""}<details><summary>查看执行事件</summary>${trace(job.events)}</details></article>`).join("") : empty("暂无监控或诊断任务记录");
  const cycleUsage = view.state.cycle_usage || view.state.scan?.summary?.cycle_usage;
  const date = view.state.date;
  const onModel = view.state.model_mode === "fixture" ? "当前由确定性模拟 Agent 执行，用于验证工作流程。" : view.state.model_mode === "llm" ? "当前配置使用真实模型 API。调用状态可在执行轨迹中核对。" : "当前真实模型配置不完整。请核对服务端环境变量。";
  const cycle = `<div class="detail-stack"><div class="between"><p>周期 <strong class="number">${fmtNumber(view.state.cycle)}</strong> · ${escapeHtml(date)}</p>${modelTag(view.state.model_mode)}</div>
    <p class="muted">${onModel}</p>${view.state.model_error ? callout(view.state.model_error, "error") : ""}${cycleUsage ? `<div><h3>当期预算用量</h3>${usage(cycleUsage)}${Number.isFinite(cycleUsage.auto_count) ? tag(`自动诊断 ${cycleUsage.auto_count} 次`) : ""}</div>` : ""}
    <div class="actions"><button class="button" data-command="monitor" ${disableWhileBusy()}>${icon("scan", 15)} 扫描商品池</button><button class="button primary" data-command="advance" ${disableWhileBusy()}>推进周期 ${icon("next", 15)}</button></div></div>`;
  return `${heading("系统管理", "控制模拟经营周期、诊断预算和执行任务。")}${panel("模拟环境与周期", cycle, "推进周期后生成新一轮经营数据，并自动执行监控。")}
    ${visionComparePanel()}
    ${panel("监控与诊断设置", fields ? `<form id="settings-form"><div class="settings-grid">${fields}</div><div class="actions settings-actions"><button type="submit" class="button primary" ${disableWhileBusy()}>保存设置</button></div></form>` : empty("尚未取得可编辑的设置"), view.state.scan?.monitoring_settings ? "已扫描周期保留当时的监控口径。监控参数从下一期起生效，诊断预算立即生效。" : "")}${panel("系统执行轨迹", execution, "最近的模拟周期、监控扫描和诊断任务。")}`;
}

async function api(path, payload) {
  const response = await fetch(`/api/${path}`, payload === undefined
    ? {cache: "no-store"}
    : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)});
  let body;
  try { body = await response.json(); }
  catch { throw new Error(`服务器未返回可读取的数据（${response.status}）`); }
  if (!response.ok || body?.error) throw new Error(body?.error || `请求失败（${response.status}）`);
  return body;
}

function notify(message, tone) {
  const aside = document.createElement("div");
  aside.className = `callout ${tone || ""}`;
  aside.textContent = message;
  document.querySelector("#notices").append(aside);
  setTimeout(() => aside.remove(), 6200);
}

function chooseCompletedResult(next, finished) {
  if (!finished) return;
  if (finished.status === "failed") notify(finished.error || "任务执行失败，可查看执行轨迹。", "error");
  const result = listOf(next.history).find(item => item.id === finished.result_id || item.id === finished.diagnosis_id)
    || listOf(next.history).find(item => finished.asin && item.asin === finished.asin && item.cycle === next.cycle && item.trigger === "manual");
  if (result) view.selected = result.id;
}

async function refresh(initial = false) {
  clearTimeout(view.timer);
  try {
    const next = await api("state");
    const lastingJob = view.state?.active_job?.id || view.job;
    if (lastingJob && next.active_job?.id !== lastingJob) {
      const finished = listOf(next.jobs).find(item => item.id === lastingJob);
      chooseCompletedResult(next, finished);
      view.job = null;
    }
    view.state = next;
    view.error = null;
    const focused = document.activeElement;
    if (initial || !focused?.matches("input, select, textarea, summary") || focused.closest("[data-agent-trace]")) render();
    else renderChrome();
  } catch (error) {
    if (!view.state) {
      view.error = error.message;
      render();
    } else {
      if (!view.error) notify(`暂未更新状态。${error.message}`, "error");
      view.error = error.message;
    }
  } finally {
    if (view.state?.active_job || view.job) view.timer = setTimeout(refresh, 750);
  }
}

async function mutate(path, payload, done) {
  if (view.busy || view.state?.active_job) return;
  view.busy = true;
  render();
  try {
    const response = await api(path, payload);
    if (response.job?.id) {
      view.job = response.job.id;
      if (path === "diagnose") {
        view.selected = null;
        if (location.hash !== "#agent") location.hash = "agent";
      }
    }
    if (done) done();
  } catch (error) {
    notify(error.message, "error");
  } finally {
    view.busy = false;
    await refresh(true);
  }
}

function diagnose(asin) {
  const normalized = String(asin ?? "").trim().toUpperCase();
  if (!Object.hasOwn(view.state.catalog || {}, normalized)) {
    notify("未找到该 ASIN。请选择商品池中的商品。", "error");
    return;
  }
  mutate("diagnose", {asin: normalized});
}

function updateProducts() {
  const table = document.querySelector("#product-table");
  if (table) table.innerHTML = renderProducts();
}

function validateVisionFile(file) {
  if (!file?.size) return "请选择一张图片。";
  if (!["image/png", "image/jpeg"].includes(file.type)) return "仅支持 PNG 或 JPEG 图片。";
  if (file.size > IMAGE_BYTES_LIMIT) return "单张图片不能超过 2 MB。";
  return "";
}

function localVisionPreview(input) {
  const file = input.files[0];
  const error = validateVisionFile(file);
  const preview = input.closest(".detail-stack").querySelector("[data-vision-local-preview]");
  const previous = preview.querySelector("img");
  if (previous) URL.revokeObjectURL(previous.src);
  input.setCustomValidity(file ? error : "");
  const output = input.closest("[data-vision-compare]").querySelector("[data-vision-output]");
  output.textContent = "";
  preview.replaceChildren();
  preview.hidden = !!error;
  if (error) return;
  const img = document.createElement("img");
  img.src = URL.createObjectURL(file);
  img.alt = visionFileLabels.find(([role]) => role === input.name)?.[1] || "本地图片";
  preview.append(img);
}

function encodeVisionFile(file) {
  const problem = validateVisionFile(file);
  if (problem) return Promise.reject(new Error(problem));
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve({mime: file.type, data: reader.result.split(",", 2)[1]});
    reader.onerror = () => reject(new Error("无法读取本地图片。"));
    reader.onabort = () => reject(new Error("已取消读取本地图片。"));
    reader.readAsDataURL(file);
  });
}

async function compareVision(form, files) {
  if (form.dataset.busy) return;
  const output = form.closest("[data-vision-compare]").querySelector("[data-vision-output]");
  form.dataset.busy = "true";
  const controls = [...form.elements];
  controls.forEach(control => { control.disabled = true; });
  output.textContent = "正在对比图片…";
  try {
    const [historical, current] = await Promise.all([encodeVisionFile(files.historical), encodeVisionFile(files.current)]);
    const result = await api("vision/compare", {historical, current});
    if (!form.isConnected) return;
    if (!result.visual) throw new Error("服务未返回图片对比结果。");
    const debug = view.state.llm_debug_enabled && result.debug_id
      ? `<details class="detail-card" data-debug-kind="vision" data-llm-debug-id="${encodeURIComponent(result.debug_id)}">
          <summary>展开模型调试记录</summary><div class="detail-stack debug-content" data-debug-content></div>
        </details>` : "";
    output.innerHTML = `${stateTag(visualStatuses, result.visual.status)}${visualDetails(result.visual, false)}${usage(result.usage)}${debug}`;
  } catch (error) {
    output.innerHTML = callout(error.message, "error");
  } finally {
    delete form.dataset.busy;
    controls.forEach(control => { control.disabled = false; });
  }
}

function copyDebug(snippet) {
  const select = () => {
    const range = document.createRange();
    range.selectNodeContents(snippet);
    const selection = window.getSelection();
    snippet.parentElement.focus();
    selection.removeAllRanges();
    selection.addRange(range);
    notify("已选中文字，可按 Ctrl+C 复制");
  };
  if (navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(snippet.textContent).then(() => notify("已复制"), select);
  } else select();
}

document.addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button || button.disabled) return;
  if (button.dataset.command === "reload") refresh(true);
  if (button.dataset.command === "reload-debug") loadDebug(button.closest("[data-llm-debug-id]"));
  if (button.dataset.command === "copy-debug") copyDebug(button.closest(".debug-field").querySelector("code"));
  if (button.dataset.command === "monitor") mutate("monitor", {});
  if (button.dataset.command === "advance") mutate("advance", {});
  if (button.dataset.productPhoto) openProductPhoto(button.dataset.productPhoto);
  if (button.dataset.command === "close-product-photo") productPhotoDialog.close();
  if (button.dataset.command === "toggle-agent-trace") toggleAgentTrace(button);
  if (button.dataset.diagnose) diagnose(button.dataset.diagnose);
  if (button.dataset.page) { view.page = Number(button.dataset.page); updateProducts(); }
});

document.addEventListener("load", event => {
  if (event.target.matches?.("[data-product-photo-image]") && event.target.naturalWidth) {
    event.target.parentElement.classList.add("has-photo");
  }
}, true);
productPhotoDialog.addEventListener("click", event => {
  if (event.target === productPhotoDialog) productPhotoDialog.close();
});
productPhotoDialog.addEventListener("close", () => productPhotoPreview.replaceChildren());

document.addEventListener("toggle", event => {
  const details = event.target;
  if (details.matches("[data-llm-debug-id]") && details.open && !details.dataset.debugStatus) loadDebug(details);
}, true);

function storeDraft(event) {
  const field = event.target;
  if (field.id === "product-search" && view.query !== field.value) { view.query = field.value; view.page = 1; updateProducts(); }
  if (field.id === "product-filter") { view.status = field.value; view.page = 1; updateProducts(); }
  const formId = field.form?.getAttribute("id");
  if (formId === "manual-form" && field.name === "asin") view.manualAsin = field.value;
  if (formId === "decision-form") {
    const draft = Object.fromEntries(new FormData(field.form));
    view.decisionDrafts[draft.id] = draft;
  }
  if (formId === "settings-form") view.settingsDraft[field.name] = field.value;
}
document.addEventListener("input", storeDraft);
document.addEventListener("change", event => {
  if (event.target.matches("[data-vision-input]")) localVisionPreview(event.target);
  else storeDraft(event);
});

document.addEventListener("submit", event => {
  const form = event.target;
  const formId = form.getAttribute("id");
  const data = Object.fromEntries(new FormData(form));
  event.preventDefault();
  if (formId === "manual-form") diagnose(data.asin);
  if (formId === "decision-form") mutate("decision", {...data, id: Number(data.id)}, () => {
    delete view.decisionDrafts[data.id];
    notify("人工决策已保存");
  });
  if (formId === "settings-form") {
    const settings = Object.fromEntries(Object.entries(data).map(([key, value]) => [key, key === "min_contribution" ? Number(value) / 100 : Number(value)]));
    mutate("settings", settings, () => { view.settingsDraft = {}; notify("监控与诊断设置已保存"); });
  }
  if (formId === "vision-compare-form") compareVision(form, data);
});

new ResizeObserver(() => {
  main.style.setProperty("--topbar-height", `${Math.ceil(topbar.getBoundingClientRect().height)}px`);
  updateStickyRecordPosition();
}).observe(topbar);
window.addEventListener("scroll", updateStickyRecordPosition, {passive: true});
window.addEventListener("resize", updateStickyRecordPosition);
window.addEventListener("scroll", () => cvrChartView?.positionTooltip(), {passive: true});
window.addEventListener("resize", () => cvrChartView?.positionTooltip());
window.addEventListener("hashchange", render);
render();
refresh(true);
