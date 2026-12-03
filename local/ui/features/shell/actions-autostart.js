import { $ } from "../../shared/dom.js";
import { api, hasBridge } from "./actions-bridge.js";
import { bnowS } from "../clock/state.js";
import { S, msg } from "./state-store.js";
import { addLog } from "./view-log.js";
/* 「登录 Windows 后自动启动」与「上次计划没跑完」的编排层。
 * 开关走两次桥接调用：第一次不带 confirmed，后端要确认时回 need_confirm，
 * 用户在确认框里点「打开自动启动」才带 confirmed=true 再调一次。 */
import { closeAutostartConfirmDialog, openAutostartConfirmDialog, paintAutostartRow } from "./view-autostart.js";
import { splitPlanRows } from "./state-autostart.js";
import { paintBanners } from "./view-banners.js";
import { openSettingsSection } from "./actions-settings.js";
import { paintFeishuRow } from "./view-feishu.js";
import { render } from "./actions-render.js";

function applyAutostartState(st) {
  if (!st || typeof st !== "object") return;
  S.autostart = {
    enabled: !!st.enabled,
    status: String(st.status || "off"),
    mode: String(st.mode || "standalone"),
    feishu: !!st.feishu,
  };
  paintAutostartRow();
}

function applyAutostartReply(res, failFallback) {
  if (res && res.ok === false) {
    addLog("[X] " + String(res.text || failFallback));
    paintAutostartRow();
    return false;
  }
  const next = res && res.state && typeof res.state === "object" ? res.state : res;
  applyAutostartState(next);
  return true;
}

export function loadAutostartState() {
  if (!hasBridge()) return Promise.resolve(false);
  return api("autostart_state").then((st) => {
    applyAutostartState(st);
    return true;
  }).catch(() => false);
}

export function handleAutostartSwitchClick() {
  const st = S.autostart || {};
  if (st.status === "unsupported" || st.mode === "source") return Promise.resolve(false);
  if (!hasBridge()) return Promise.resolve(false);
  const next = !st.enabled;
  /* 关掉不需要确认；打开先问一次，后端要确认就把确认框交给用户 */
  return api("set_autostart", next, !next).then((res) => {
    if (next && res && res.need_confirm) {
      openAutostartConfirmDialog();
      return false;
    }
    return applyAutostartReply(res, "自动启动设置失败");
  }).catch((error) => {
    addLog("[X] 自动启动设置失败：" + msg(error));
    paintAutostartRow();
    return false;
  });
}

export function confirmAutostartOn() {
  return api("set_autostart", true, true).then((res) => {
    if (res && res.need_confirm) return false;
    closeAutostartConfirmDialog();
    return applyAutostartReply(res, "自动启动设置失败");
  }).catch((error) => {
    closeAutostartConfirmDialog();
    addLog("[X] 自动启动设置失败：" + msg(error));
    paintAutostartRow();
    return false;
  });
}

export function fixAutostartEntry() {
  if (!hasBridge()) return Promise.resolve(false);
  return api("fix_autostart_entry").then((res) => {
    return applyAutostartReply(res, "修改启动项失败");
  }).catch((error) => {
    addLog("[X] 修改启动项失败：" + msg(error));
    paintAutostartRow();
    return false;
  });
}

export function goAutostartFeishu() {
  openSettingsSection("prog");
  S.feishuOpen = true;
  paintFeishuRow(false);
  const box = $("#feishu-detail");
  if (box) box.scrollIntoView({ block: "center" });
  const input = $("#feishu-url");
  if (input) input.focus();
}

export function loadUnfinishedPlanNotice() {
  if (!hasBridge()) return Promise.resolve(false);
  return api("unfinished_plan_notice").then((res) => {
    const rows = res && Array.isArray(res.rows) ? res.rows : [];
    if (!rows.length) {
      S.unfinishedPlan = null;
      return false;
    }
    S.unfinishedPlan = { rows: rows, count: Number(res.count) || rows.length };
    paintBanners();
    return true;
  }).catch(() => false);
}

function dismissUnfinishedNotice() {
  S.unfinishedPlan = null;
  paintBanners();
  if (!hasBridge()) return;
  api("dismiss_unfinished_plan").catch(() => {});
}

/* 「重新勾上」只放回勾选，绝不开始计划；放不回的场次原样留在横幅里说明 */
function restoreUnfinishedPlans() {
  const notice = S.unfinishedPlan || {};
  const rows = Array.isArray(notice.rows) ? notice.rows : [];
  const split = splitPlanRows(rows, S.items, bnowS());
  split.items.forEach((item) => { S.selected.add(String(item.id)); });
  const missing = split.missing;
  const placed = split.items.length;
  if (hasBridge()) api("dismiss_unfinished_plan").catch(() => {});
  S.unfinishedPlan = missing.length
    ? { rows: missing, count: missing.length, placed: placed, keptBack: missing.length, cleared: true }
    : null;
  if (placed) addLog("把上次没跑完的 " + placed + " 场重新勾上了");
  if (missing.length) addLog("有 " + missing.length + " 场没能放回勾选：可能已经开放、截止或已报名");
  render();
  paintBanners();
}

export function handleAutostartBannerClick(event) {
  const btn = event.target.closest('[data-act="unfinished-ok"], [data-act="unfinished-recheck"]');
  if (!btn) return false;
  if (btn.dataset.act === "unfinished-recheck") restoreUnfinishedPlans();
  else dismissUnfinishedNotice();
  return true;
}

export function wireAutostart() {
  const sw = $("#autostart-switch");
  if (sw) sw.addEventListener("click", () => { handleAutostartSwitchClick(); });
  const fix = $("#btn-autostart-fix");
  if (fix) fix.addEventListener("click", () => { fixAutostartEntry(); });
  const go = $("#btn-autostart-feishu-go");
  if (go) go.addEventListener("click", goAutostartFeishu);
  const cancel = $("#btn-autostart-cancel");
  if (cancel) cancel.addEventListener("click", closeAutostartConfirmDialog);
  const confirm = $("#btn-autostart-confirm");
  if (confirm) confirm.addEventListener("click", () => { confirmAutostartOn(); });
  const banners = $("#banners");
  if (banners) banners.addEventListener("click", (event) => { handleAutostartBannerClick(event); });
}
