import { $ } from "../../shared/dom.js";
import { S } from "./state-store.js";
import { esc } from "./state-time.js";
/* 结果条与操作按钮。 */
let resultTimer = null;

export function setResult(result) {
  const el = $("#result");
  clearTimeout(resultTimer);
  resultTimer = null;
  if (!result) {
    el.hidden = true;
    el.textContent = "";
    el.className = "result";
    delete el.dataset.kind;
    return;
  }
  el.hidden = false;
  const cls = result.ok === true ? "is-ok" : (result.ok === "partial" ? "is-partial"
    : (result.ok === "neutral" ? "is-neutral" : "is-bad"));
  el.className = "result " + cls;
  if (result.kind) el.dataset.kind = String(result.kind);
  else delete el.dataset.kind;
  el.innerHTML = "<strong>" + esc(result.title || "") + "</strong><span>" + esc(result.text || "") + "</span>" +
    (result.action ? "<button class=\"result-action\" type=\"button\" id=\"result-action\">" + esc(result.action.label) + "</button>" : "");
  if (result.action) {
    const btn = el.querySelector("#result-action");
    btn.addEventListener("click", result.action.run);
  }
  /* 登录成功的结论 6 秒后自动收起；其他结论留到用户确认 */
  if (result.autoClose) resultTimer = setTimeout(() => { if (!S.busy) setResult(null); }, Math.max(0, result.autoClose - Date.now()));
}
