import { $ } from "../../shared/dom.js";
import { S } from "./state-store.js";
import { esc, schoolParts, shortTime } from "./state-time.js";
/* 「登录 Windows 后自动启动」设置行与「上次计划没跑完」横幅的呈现层。
 * 状态句、按钮可用性与横幅文案由 state-autostart.js 算好；这里只写 DOM。 */
import { autostartRowView, unfinishedPlanView } from "./state-autostart.js";
import { pad2 } from "../../shared/state-format.js";

/* 后端给的是 ISO 时刻（带时区）。带时区的按学校时区换算，不带时区的按学校本地
 * 时间直接取字符串——前者走 Date.parse，后者沿用界面既有的 MM-DD HH:MM 口径。 */
function signOpenText(value) {
  const raw = String(value == null ? "" : value).trim();
  if (!raw) return "";
  if (/(?:Z|[+-]\d{2}:?\d{2})$/.test(raw)) {
    const ms = Date.parse(raw);
    if (!Number.isNaN(ms)) {
      const p = schoolParts(ms);
      return pad2(p.mo) + "-" + pad2(p.d) + " " + pad2(p.h) + ":" + pad2(p.mi);
    }
  }
  return shortTime(raw.replace("T", " ")) || "";
}

export function paintAutostartRow() {
  const view = autostartRowView(S.autostart);
  const status = $("#autostart-status");
  if (status) status.className = "adv-s" + (view.tone ? " " + view.tone : "");
  const text = $("#autostart-status-text");
  if (text) text.textContent = view.text;
  const sw = $("#autostart-switch");
  if (sw) {
    sw.className = "aj-sw" + (view.enabled ? "" : " off");
    sw.setAttribute("aria-checked", view.enabled ? "true" : "false");
    sw.disabled = view.disabled;
    sw.setAttribute("aria-disabled", view.disabled ? "true" : "false");
  }
  const movedTip = $("#autostart-moved");
  if (movedTip) movedTip.hidden = !view.showMoved;
  const feishuTip = $("#autostart-feishu-tip");
  if (feishuTip) feishuTip.hidden = !view.showFeishuTip;
}

export function unfinishedPlanBannerCandidate() {
  const view = unfinishedPlanView(S.unfinishedPlan);
  if (!view) return null;
  const items = view.rows.map((row) =>
    "<li>" + esc(String(row.name)) + "<span>" + esc(signOpenText(row.sign_start)) + " 开放</span></li>").join("");
  const list = items ? '<ul class="banner-list">' + items + "</ul>" : "";
  /* 「重新勾上」是原型里的实心主按钮；点过之后只剩「知道了」，避免重复放回 */
  const recheck = view.showRecheck
    ? '<button class="btn btn-solid" type="button" data-act="unfinished-recheck">' + view.label + "</button>"
    : "";
  return {
    key: "unfinished-plan",
    canCollapse: false,
    html: '<div class="banner banner-stack" data-tone="warn" role="status">' +
      '<span class="grow"><b>上次的报名计划没跑完。</b>' + view.body + list + "</span>" +
      '<span class="banner-acts">' +
      '<button class="btn btn-ghost" type="button" data-act="unfinished-ok">知道了</button>' + recheck +
      "</span></div>",
  };
}

export function openAutostartConfirmDialog() {
  const dlg = $("#dlg-autostart");
  if (!dlg) return;
  if (typeof dlg.showModal === "function" && !dlg.open) dlg.showModal();
  else dlg.setAttribute("open", "");
}

export function closeAutostartConfirmDialog() {
  const dlg = $("#dlg-autostart");
  if (!dlg) return;
  if (typeof dlg.close === "function" && dlg.open) dlg.close();
  else if (typeof dlg.removeAttribute === "function") dlg.removeAttribute("open");
}
