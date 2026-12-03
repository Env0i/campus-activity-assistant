import { $ } from "../../shared/dom.js";
import { S } from "./state-store.js";
/* 设置里的「自动加入」组与首次开启确认框（纯 DOM 呈现，不发请求）。 */
import { autoJoinConfirmTypesText, autoJoinPrereqBanner, autoJoinPrereqRows, autoJoinStatusText, autoJoinTypeChoices, normalizeAutoJoinSettings } from "../plan/state-auto-join.js";

function paintAutoJoinTypes(cfg) {
  const box = $("#aj-types");
  if (!box) return;
  const chosen = new Set(cfg.types || []);
  const types = autoJoinTypeChoices(S.items, cfg.types);
  box.innerHTML = "";
  types.forEach((t) => {
    const btn = document.createElement("button");
    btn.type = "button";
    const on = chosen.has(t);
    btn.className = "tchip" + (on ? " on" : "");
    btn.dataset.ajType = t;
    btn.setAttribute("aria-pressed", on ? "true" : "false");
    btn.textContent = t;
    box.appendChild(btn);
  });
}

function paintAutoJoinPrereqs(aj) {
  const wrap = $("#aj-prereqs");
  if (wrap) {
    wrap.innerHTML = "";
    autoJoinPrereqRows(aj.missing).forEach((row) => {
      const span = document.createElement("span");
      span.className = row.ok ? "ok" : "bad";
      span.textContent = (row.ok ? "✓ " : "× ") + row.label;
      wrap.appendChild(span);
    });
  }
  const feishuTip = $("#aj-feishu-tip");
  if (feishuTip) feishuTip.hidden = !!aj.feishu;
  const miss = autoJoinPrereqBanner(aj.missing);
  const missTip = $("#aj-missing-tip");
  if (missTip) {
    missTip.hidden = !miss;
    if (miss) {
      const txt = $("#aj-missing-text");
      const btn = $("#btn-aj-missing-go");
      if (txt) txt.textContent = miss.text;
      if (btn) {
        btn.textContent = miss.actionLabel;
        btn.dataset.missKey = miss.key;
      }
    }
  }
}

export function paintAutoJoinSettings() {
  const aj = S.autoJoin || {};
  const cfg = normalizeAutoJoinSettings(aj.settings);
  const isDemo = !!(aj.demo || S.demo);
  const sw = $("#aj-switch");
  if (sw) {
    if (sw.classList) sw.classList.toggle("off", !cfg.enabled);
    sw.setAttribute("aria-checked", cfg.enabled ? "true" : "false");
    sw.disabled = isDemo || (!cfg.enabled && Array.isArray(aj.missing) && aj.missing.length > 0);
  }
  const statusEl = $("#aj-status");
  if (statusEl) {
    statusEl.className = cfg.enabled && !isDemo ? "adv-s green" : "adv-s grey";
    const txtEl = $("#aj-status-text");
    if (txtEl) txtEl.textContent = autoJoinStatusText(aj);
  }
  paintAutoJoinTypes(cfg);
  const noCancel = $("#aj-skip-no-cancel");
  if (noCancel) noCancel.checked = !!cfg.skip_no_cancel;
  const limitSel = $("#aj-daily-limit");
  if (limitSel) limitSel.value = String(cfg.daily_limit || 0);
  const ptsSel = $("#aj-min-points");
  if (ptsSel) ptsSel.value = String(cfg.min_points || 0);
  paintAutoJoinPrereqs(aj);
  const dropBox = $("#aj-drop-confirm");
  if (dropBox) {
    const pickedLen = Array.isArray(aj.picked) ? aj.picked.length : 0;
    dropBox.hidden = !(aj.askDropOpen && cfg.enabled && pickedLen > 0);
    const dropTxt = $("#aj-drop-text");
    if (dropTxt) dropTxt.textContent = "还有 " + pickedLen + " 场规则已选的活动没进计划，关掉后不会再自动报它。";
  }
}

export function openAutoJoinConfirmDialog(types) {
  const dlg = $("#dlg-auto-join");
  if (!dlg) return;
  const typesEl = $("#dlg-aj-types");
  if (typesEl) typesEl.textContent = autoJoinConfirmTypesText(types);
  if (typeof dlg.showModal === "function" && !dlg.open) dlg.showModal();
  else dlg.setAttribute("open", "");
}

export function closeAutoJoinConfirmDialog() {
  const dlg = $("#dlg-auto-join");
  if (!dlg) return;
  if (typeof dlg.close === "function" && dlg.open) dlg.close();
  else dlg.removeAttribute("open");
}
