import { setBusy } from "../shell/actions-render.js";
import { S } from "../shell/state-store.js";
import { getHandlePlanPort } from "../../shared/ports.js";

/* 接纳代次并入会话记录（bootstrap/终态/ack 共用）：返回可用于 S.plan.gen 的值 */
export function notePlanGeneration(value) {
  const gen = Number(value);
  if (!Number.isFinite(gen)) return Number(S.plan.gen) || 0;
  S.maxPlanGen = Math.max(S.maxPlanGen || 0, gen);
  return gen;
}

/* 窗口请求的归属上下文：发出 bootstrap 前记下当前计划对象与关键标记；
 * 回复到达时只有这份上下文没变，空闲快照的忙态和停止位才允许同步。 */
export function planSyncContext() {
  return { plan: S.plan, status: String(S.plan.status || ""),
           gen: Number(S.maxPlanGen) || 0,
           starting: !!S.starting, stopping: !!S.stopping };
}

export function planSyncContextCurrent(ctx) {
  return !!ctx && S.plan === ctx.plan && String(S.plan.status || "") === ctx.status
    && (Number(S.maxPlanGen) || 0) === ctx.gen
    && !!S.starting === ctx.starting && !!S.stopping === ctx.stopping;
}

export function ingestBootstrapPlan(info, syncBusy = false) {
  /* 计划快照与实时事件共用同一条归属与合并路径（restore：只回放显示，不重发）；
   * 空闲快照的 busy 与停止位只在请求仍未过期时同步，已定终态或旧归属一律拒绝。 */
  const plan = info && info.plan;
  const explicitBusy = typeof (info && info.busy) === "boolean";
  if (plan && plan.plan_id) {
    const accepted = getHandlePlanPort()(plan, { restore: true });
    if (!accepted || !syncBusy || !explicitBusy) return false;
  } else if (!syncBusy || !explicitBusy) {
    return false;   /* 缺 plan 时只接受调用方已核对归属且带显式布尔 busy 的回复 */
  }
  if (!info.busy) S.stopping = false;
  setBusy(info.busy);
  return true;
}

