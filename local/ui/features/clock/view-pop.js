import { $ } from "../../shared/dom.js";
import { paintCardCaret, paintStatusCardHint } from "../shell/view-status-common.js";
import { CLOCK_COPY, CLOCK_SYNC_FAILURE, _monoMs, businessNowMs, clockFailureReasonText, clockFailureSourceText, clockLastSyncText, clockParts, clockPopOpenNow, clockReading, clockRetryDueText, clockUiState, clockUncertaintyText } from "./state.js";
import { S, numOrNull } from "../shell/state-store.js";
import { durText, esc } from "../shell/state-time.js";
/* 学校粗测偏差与时钟详情浮层。 */
function applyClock(payload) {
  const data = payload && typeof payload === "object" ? payload : null;
  const state = data && ["ok", "warn", "unknown"].indexOf(data.state) >= 0 ? data.state : "unknown";
  S.clock = {
    state: state,
    offset: numOrNull(data && data.offset_s),
    uncertainty: numOrNull(data && data.uncertainty_s),
    checkedAt: numOrNull(data && data.checked_at),
    detail: String((data && data.detail) || (data ? "" : "本轮没有结构化验时结论")),
  };
  paintClockSkew();
}

function clockCheckedText() {
  const at = S.clock.checkedAt;
  if (at === null) return "";
  return new Date(at * 1000).toLocaleString("zh-CN", {
    month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit",
  });
}

/* HTTP Date 只是学校诊断：只进详情，不占用顶栏、不参与业务时间。 */
function paintClockSkew() {
  if (S.clockPopOpen) renderClockPop();
}

/* ---------------------------------------------------------------- 时间详情 */

function closeClockPop(restoreFocus) {
  const pop = $("#clock-pop");
  if (pop) pop.hidden = true;
  S.clockPopOpen = false;
  $("#clock").setAttribute("aria-expanded", "false");
  if (restoreFocus) $("#clock").focus();
}

/* quiet=true：悬停打开，不把焦点挪进卡片（views/status-cards.js） */
function toggleClockPop(quiet) {
  const pop = $("#clock-pop");
  if (!pop) return;
  if (clockPopOpenNow()) { closeClockPop(true); return; }
  S.clockPopOpen = true;
  renderClockPop();
  pop.hidden = false;
  $("#clock").setAttribute("aria-expanded", "true");
  placeClockPop();
  /* 点击固定打开才把焦点给卡片容器（容器 tabindex=-1，样式不画焦点框）；悬停不打断 */
  if (!quiet) pop.focus();
}

function placeClockPop() {
  const pop = $("#clock-pop");
  const clock = $("#clock");
  if (!pop || !clock) return;
  const rect = clock.getBoundingClientRect();
  pop.style.top = Math.round(rect.bottom + 8) + "px";
  pop.style.left = Math.round(Math.max(12,
    Math.min(window.innerWidth - pop.offsetWidth - 12, rect.right - pop.offsetWidth))) + "px";
  paintCardCaret(pop, clock);
}

/* 深色头小标签的语气：ready 成功色、demo 中性、其余警告色（与顶栏同一状态） */
function clockCardTone(ui) {
  return ui === "ready" ? "ok" : (ui === "demo" ? "" : "warn");
}

/* 每秒走字（tick 调用）：文本与点阵共用同一份时间与色调，两处不会各算各的。
 * 色调照原型 popclock：可用琥珀、校准中暗、取不到时间灭；演示态照旧用本机演示戳。 */
function paintClockPopTime() {
  const led = $("#clock-pop-led");
  const text = $("#clock-pop-time");
  if (!led && !text) return;
  const ui = clockUiState();
  const reading = clockReading();
  const nowMs = ui === "demo" ? Date.now() : (reading && reading.valid ? reading.nowMs : null);
  const time = nowMs === null ? "--:--:--" : clockParts(nowMs).time;
  const tone = nowMs !== null ? "amber" : (ui === "syncing" ? "dim" : "off");
  if (text) text.textContent = time;
  if (!led) return;
  if (window.LED_UI && typeof window.LED_UI.renderLed === "function") {
    window.LED_UI.renderLed(led, time, tone);
  } else {
    /* led.js 缺席：不画点阵也不报错，容器没有 data-tone 时回退文本保持可见 */
    delete led.dataset.tone;
  }
}

/* 主明细键值行：恒有校准与误差两行；失败三行只在各自函数给出记录时出现（演示态不画）。 */
function clockCardFactsRows(ui, uncNow) {
  const rows = [
    ["最近校准", ui === "demo" ? "离线示例" : clockLastSyncText()],
    ["估计误差", ui === "demo" ? "不适用" : clockUncertaintyText(uncNow)],
  ];
  if (ui === "demo") return rows;
  if (clockRetryDueText()) rows.push(["下一次重试", clockRetryDueText()]);
  if (clockFailureSourceText()) rows.push(["最近失败来源", clockFailureSourceText()]);
  if (clockFailureReasonText()) rows.push(["最近失败原因", clockFailureReasonText()]);
  return rows;
}

/* 键值行 → dl 内部结构：与登录、手机两张卡同一套左对齐行。
 * 行直接是 dt/dd，不能再包 div——.sc-rows 是两列网格，包一层 div 就成了网格项，
 * 键值会被拆成「标签一行、数值一行」（登录卡的 cardRows 就是不包的写法）。 */
function factsRowsHtml(rows) {
  return rows.map((row) => "<dt>" + row[0] + "</dt><dd>" + esc(row[1]) + "</dd>").join("");
}

/* 上一周期离线间隔：abnormal 必须带「约」，按最后存活时刻估算。 */
function clockLifeText() {
  const life = S.lifecycle || {};
  if (typeof life.closed_for_s === "number") {
    return (life.close_quality === "abnormal" ? "约 " : "") + durText(life.closed_for_s)
      + (life.close_quality === "abnormal" ? "（按最后存活时刻估算，上次未正常退出）"
        : "（从上次正常关闭到本次启动）");
  }
  return life.close_quality === "unknown" ? "未知（上次没有可信的关闭记录）" : "未知";
}

function renderClockPop() {
  const pop = $("#clock-pop");
  if (!pop) return;
  /* 校时轮询会更新浮层内容，但不能把用户已经展开的原生 details 收回去。 */
  const detailsState = Array.from(pop.querySelectorAll("details.records") || [])
    .map((details) => !!details.open);
  const scrollTop = Number(pop.scrollTop) || 0;
  const ui = clockUiState();
  const copy = CLOCK_COPY[ui] || CLOCK_COPY.unavailable;
  const reading = clockReading();
  const nowMs = reading && reading.valid ? reading.nowMs : null;
  const parts = ui === "demo"
    ? clockParts(Date.now())
    : (nowMs === null ? { time: "--:--:--", date: "日期待确认" } : clockParts(nowMs));
  const cap = ui === "demo" ? "演示时间" : "北京时间";
  const c = S.businessClock || {};
  /* 详情与门禁同一份误差：采样时误差 + 采样后漂移，不再重复叠加采样前漂移 */
  const uncNow = reading && reading.valid ? reading.uncertaintyMs : null;
  const httpClock = S.clock || {};
  const httpText = httpClock.state === "ok" ? "粗测通过（学校 HTTP 时间，仅诊断）"
    : httpClock.state === "warn" ? "粗测有偏差约 " + Math.round(Math.abs(httpClock.offset || 0)) + " 秒（仅诊断）"
      : "本轮没有学校时间粗测结论";
  const syncing = c.syncState === "syncing";
  /* 重画前先清旧容器上的点阵实例：innerHTML 一换，旧实例就再也够不着了 */
  const oldLed = $("#clock-pop-led");
  if (oldLed && window.LED_UI) window.LED_UI.clearLed(oldLed);
  pop.innerHTML =
    '<div class="sc-h"><div class="sc-top">' +
    '<span class="sc-chip" data-tone="' + clockCardTone(ui) + '"><i></i>' +
    '<span id="clock-pop-chip-text">' + esc(copy.label) + '</span></span>' +
    '<span class="sc-cap">' + cap + '</span></div>' +
    '<div class="led-wrap" id="clock-pop-led"><span class="pop-led-fallback" id="clock-pop-time">' +
    esc(parts.time) + '</span></div>' +
    '<p class="sc-sub sc-date">' + esc(parts.date) + '</p></div>' +
    '<dl class="sc-rows">' + factsRowsHtml(clockCardFactsRows(ui, uncNow)) + '</dl>' +
    '<p class="sc-note" id="clock-pop-note">' + esc(ui === "demo" ? copy.explain
      : copy.explain + "不会修改电脑时间。") + '</p>' +
    '<p class="pop-feedback" id="clock-pop-feedback" role="status"></p>' +
    '<details class="records"><summary>时间来源</summary><dl class="sc-rows">' +
    '<dt>校准来源</dt><dd>' + esc(ui === "demo" ? "演示模式" : (c.source || "网络时间服务")) + '</dd>' +
    '<dt>学校 HTTP 时间</dt><dd>' + esc(httpText) + '</dd>' +
    '<dt>上次退出</dt><dd>' + esc(clockLifeText()) + '</dd>' +
    '</dl><p>差值只用于诊断，报名按北京时间执行。</p></details>' +
    '<div class="sc-f"><span class="sc-hint" id="clock-pop-hint"></span>' +
    '<button class="btn btn-line" id="clock-pop-sync" type="button"' +
    (syncing || ui === "demo" ? " disabled" : "") + '>' +
    (syncing ? "正在校准…"
      : ((ui === "unavailable" || ui === "retrying") ? "重试校准" : "重新校准时间")) +
    '</button></div>';
  Array.from(pop.querySelectorAll("details.records") || []).forEach((details, index) => {
    details.open = detailsState[index] === true;
  });
  pop.scrollTop = scrollTop;
  paintClockPopTime();
  paintClockPopFeedback();
  /* 页脚是重建出来的，提示词跟着开合方式重写（views/status-cards.js 的同一个小函数） */
  if (typeof paintStatusCardHint === "function") paintStatusCardHint();
}

function paintClockPopFeedback() {
  const cell = document.querySelector("#clock-pop-feedback");
  if (!cell) return;
  const c = S.businessClock || {};
  if (c.syncState === "syncing") cell.textContent = "正在向时间服务核对，完成后这里会更新。";
  else if (c.syncError === CLOCK_SYNC_FAILURE) {
    /* 旧时间是否仍可用随年龄变化，不能把失败当时的结论永久存成文案。 */
    cell.textContent = businessNowMs() === null ? "本次校准未成功，请检查网络后重试。"
      : "本次校准未成功，仍使用上次校准结果。";
  }
  else if (c.syncError) cell.textContent = c.syncError;
  else if (c.syncNotice && Number(c.syncNoticeExpiresAt) > _monoMs()) cell.textContent = c.syncNotice;
  else if (c.reason && c.state === "unavailable") cell.textContent = String(c.reason);
  else cell.textContent = "";
}

export { applyClock, clockCheckedText, paintClockSkew, closeClockPop, toggleClockPop, placeClockPop, clockCardTone, paintClockPopTime, clockCardFactsRows, factsRowsHtml, clockLifeText, renderClockPop, paintClockPopFeedback };
