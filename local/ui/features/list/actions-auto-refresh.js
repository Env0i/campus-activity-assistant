import { _monoMs, bnowS } from "../clock/state.js";
import { refresh } from "./actions-refresh.js";
import { AUTO_REFRESH_CHECK_MS, AUTO_REFRESH_GUARD_S, AUTO_REFRESH_INTERVAL_MS, autoRefreshState } from "./state-refresh.js";
import { RUNNING_STATUSES } from "../plan/state-task.js";
import { PLAN_TERMINAL } from "../plan/state.js";
import { api, hasBridge } from "../shell/actions-bridge.js";
import { S } from "../shell/state-store.js";
import { toTs } from "../shell/state-time.js";
import { termsLocked } from "../terms/state.js";
import { $ } from "../../shared/dom.js";
export let autoRefreshTimer = null;

/* 计划里有场次不适合此刻打扰学校：还没终态的场次，离开放不到 5 分钟，或已过开放时刻。
 * 临近和刚过开放时刻正是报名链路最忙的时候，列表刷新既不急也不该和它抢网络与登录态。 */
export function planTaskBlocksAutoRefresh() {
  if (!S.plan || !S.plan.tasks || !S.plan.tasks.size) return false;
  /* 计划已经有终态，worker 都收了，残留的任务行不再算「还在跑」 */
  if (PLAN_TERMINAL.indexOf(String(S.plan.status)) >= 0) return false;
  const now = bnowS();   /* 业务钟，不读本机墙钟 */
  let blocked = false;
  S.plan.tasks.forEach((task) => {
    if (RUNNING_STATUSES.indexOf(String(task && task.status)) < 0) return;   /* 已有终态的场次不拦 */
    const open = toTs(task.sign_start);
    /* 时钟不可用或开放时间读不出来：判断不了离开放多久，宁可这一拍不刷 */
    if (now === null || open === null || open - now < AUTO_REFRESH_GUARD_S) blocked = true;
  });
  return blocked;
}

/* 这一拍该不该后台刷新（不含窗口是否可见，那一项要问后端，见 autoRefreshTick）。
 * 任一跳过条件成立就返回 false，下一拍（30 秒后）再看。 */
export function autoRefreshDue() {
  if (S.demo) return false;                    /* 演示模式没有真实学校请求 */
  if (!hasBridge()) return false;              /* 没连上本机程序，refresh 也发不出去 */
  if (termsLocked()) return false;             /* 条款未同意：学校动作一律不发 */
  if (!S.online) return false;                 /* 已知断网：结果只会是失败 */
  if (S.login.result !== "valid") return false;   /* 登录结论不是 valid：该由登录流程处理，不是列表刷新 */
  if (S.login.loginPending) return false;      /* 登录窗口开着，别和它抢 */
  /* 刷新按钮当前不可用 = 手动刷新也点不了。这里复用 plan-panel.js updateControls 里同一条规则
   * （加载中、条款门、取消报名中），并直接读按钮本身，那条规则以后改了这里自动跟着走。
   * 注意计划运行中按钮仍可用，所以计划运行不在这里拦，由下面按场次时间判断。 */
  if (S.listState === "loading" || S.cancel.busyId) return false;
  if ($("#btn-refresh").disabled) return false;
  if (S.starting) return false;                /* 开始请求正在提交 */
  /* 正在检查登录或正在拉列表（前台轮看可见状态，后台轮看内部 pending 标志） */
  if (S.login.checking) return false;
  if (S.round.background && (S.runtime.checkPending || S.runtime.listPending)) return false;
  /* 满 10 分钟：以上一次列表成功与上一次刷新尝试中较晚者为准；从没锚定过就不刷 */
  const last = Math.max(Number(S.listAtMono) || 0, autoRefreshState.attemptMono);
  if (!last || _monoMs() - last < AUTO_REFRESH_INTERVAL_MS) return false;
  if (planTaskBlocksAutoRefresh()) return false;
  return true;
}

/* 每 30 秒一拍（以及窗口从不可见变可见时）：条件满足就发一轮后台刷新，返回是否发了。
 * 窗口不可见时不刷新，恢复可见后若已满 10 分钟，下一拍（或可见事件里的这一拍）立即补刷。
 * 可见性有两个来源：document.hidden，以及后端的 _window_hidden（pywebview 隐藏窗口时
 * WebView2 是否把 document.hidden 置真无法离线验证，所以两个都问）。 */
export function autoRefreshTick() {
  if (!autoRefreshDue()) return Promise.resolve(false);
  if (document.hidden) return Promise.resolve(false);
  const go = (hiddenByBackend) => {
    if (hiddenByBackend) return false;
    /* 等后端回答的这一小会儿，状态可能变了（用户点了刷新、窗口又被隐藏）：再判一次 */
    if (document.hidden || !autoRefreshDue()) return false;
    autoRefreshState.attemptMono = _monoMs();   /* 先记下尝试时刻：同一刻不会被第二个 tick 连发 */
    refresh(true, { background: true });
    return true;
  };
  /* 老后端没有 window_visibility：问不到就当可见，只看 document.hidden */
  return api("window_visibility").then((res) => go(!!(res && res.hidden)), () => go(false));
}

export function startAutoRefresh() {
  if (autoRefreshTimer !== null) return;   /* 只起一个 */
  /* 开机后第一次刷新从此刻算起；启动时的 refresh(true) 也会再记一次 */
  autoRefreshState.attemptMono = autoRefreshState.attemptMono || _monoMs();
  autoRefreshTimer = setInterval(() => { autoRefreshTick().catch(() => {}); }, AUTO_REFRESH_CHECK_MS);
}
