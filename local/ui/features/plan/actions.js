import { refresh } from "../list/actions-refresh.js";
import { noteSignedTasks, scheduleSignedRefresh } from "./actions-confirmed.js";
import { S } from "../shell/state-store.js";
import { setHandlePlanPort } from "../../shared/ports.js";
import { setBusy } from "../shell/actions-render.js";
import { render } from "../shell/actions-render.js";
/* 计划栏的编排层：写完状态统一重画、发起刷新。 */

import { PLAN_TERMINAL, admitPlanEvent, closeResultPage, mergeTask, planEventOwns } from "./state.js";
import { selectedClashesWith } from "./state-auto-join.js";
import { addLog } from "../shell/view-log.js";
import { noteStartedFromPhone, noteStartedFromRule } from "./actions-run.js";
import { presentPlanDone, showTaskResult } from "./actions-events.js";
/* 刷新回的 bootstrap 计划要复用 handlePlan，但刷新模块又被计划的事件处理引用；
 * 走端口注册，运行时才调用，避免模块环。 */
setHandlePlanPort(handlePlan);

/* 同计划状态推进：已定终态不回退，运行态照常更新（P1） */
export function advancePlanStatus(incoming) {
  if (PLAN_TERMINAL.indexOf(S.plan.status) >= 0) return;
  S.plan.status = String(incoming || "ready");
  setBusy(["ready", "running"].indexOf(S.plan.status) >= 0);
}

/* 实时 plan 事件与页面恢复快照共用归属：同一计划已定终态时只补任务详情。
 * 恢复（restore）只回放显示，不重发开始，也不按快照写忙态——忙态由调用方
 * 按请求归属另判。返回快照是否被接纳（调用方可据此拒绝它的 busy）。 */
export function handlePlan(payload, options) {
  const restore = !!(options && options.restore);
  const data = payload || {};
  if (!planEventOwns(data)) return false;      /* 旧计划迟到事件不替换当前计划（P1） */
  const gen = admitPlanEvent(data);
  const id = String(data.plan_id || "");
  const status = String(data.status || (restore ? "running" : "ready"));
  const fromRule = String(data.source || "") === "rule";
  const samePlan = !!S.plan.id && S.plan.id === id;
  /* 同计划已定终态：重复终态与迟到运行快照只补任务详情，不改结论、不复活忙态、不重开结果页（P1）。
   * 只有「恢复快照 + 同一终态」放行调用方按既有请求归属同步全局忙态（后端可另有受管操作在忙）。 */
  if (samePlan && PLAN_TERMINAL.indexOf(S.plan.status) >= 0) {
    if (restore) noteSignedTasks(data.tasks, { restore: true });
    mergePlanTasks(data.tasks);
    render();
    return restore && status === String(S.plan.status);
  }
  if (!samePlan) {
    S.plan = { id: id, gen: gen, status: status, tasks: new Map(), armedAt: Date.now() / 1000 };
    /* 规则计划不改用户的草稿：正在修改计划时收到规则计划，S.editing 与原勾选都保留 */
    if (!fromRule) {
      S.editing = null;   /* 新计划已接纳：修改流程和上一轮的结果页到此结束 */
      closeResultPage();
    }
    setBusy(["ready", "running"].indexOf(S.plan.status) >= 0);
  } else {
    if (gen > (Number(S.plan.gen) || 0)) S.plan.gen = gen;
    advancePlanStatus(status);
  }
  /* 计划来源（desktop / phone）由后端写进计划事件：从手机开始的计划在计划栏底部注明 */
  if (data.source) S.plan.source = String(data.source);
  /* 晚到 plan 事件与恢复快照经 mergeTask 合并，不抹已收到的提交次数等 telemetry */
  const beforeArrival = new Set(S.plan.tasks.keys());
  mergePlanTasks(data.tasks);
  /* 规则场次新进计划：撞时间的勾选自动撤掉（决策 019 的 2026-12-05 修订）。
   * 恢复快照只回放显示，不能拿历史快照改当前草稿 */
  if (!restore) applyRuleArrival(data.tasks, beforeArrival);
  /* PB11：从手机开始的计划只记一句「开始了」。startNoted 记在计划对象上：同计划的后续 plan 事件不再写；
   * 恢复快照跳过这一步（重载前早写过了），页面重载后由 bootstrap 快照恢复的计划也不重写。
   * 恢复的成功场次只登记已消费身份：不以恢复时刻造 120 秒窗口，也不改列表与选择。 */
  if (restore) {
    S.plan.startNoted = true;
    noteSignedTasks(data.tasks, { restore: true });
  }
  if (S.plan.source === "phone" && !S.plan.startNoted) {
    S.plan.startNoted = true;
    noteStartedFromPhone(data.tasks);
  } else if (S.plan.source === "rule" && !S.plan.startNoted) {
    S.plan.startNoted = true;
    noteStartedFromRule(data.tasks);
  }
  render();
  /* 首次恢复终态走与 plan_done 相同的呈现入口：不置忙、不重发开始、不重复写失败日志 */
  if (restore && PLAN_TERMINAL.indexOf(S.plan.status) >= 0) {
    presentPlanDone({ plan_id: id, status: S.plan.status, summary: data.summary || {} },
                    { restore: true, autoRefresh: false });
  }
  return true;
}

function mergePlanTasks(tasks) {
  (tasks || []).forEach((task) => {
    S.plan.tasks.set(String(task.task_id),
                     mergeTask(S.plan.tasks.get(String(task.task_id)) || null, task));
  });
}

/* 规则场次刚到计划里：把草稿里与它举办时间重叠的勾选撤掉，记下被哪一场顶掉，
 * 再写一行运行记录。口径与卡片第四层的提问相同（半开区间重叠）。 */
function applyRuleArrival(tasks, before) {
  (tasks || []).forEach((task) => {
    const tid = String((task && task.task_id) || "");
    if (!tid || before.has(tid)) return;
    if (String(task.origin || "") !== "rule") return;
    const item = S.byId.get(String(task.activity_id || ""));
    if (!item) return;
    const lost = selectedClashesWith(item);
    if (!lost.length) return;
    if (!S.autoJoin) S.autoJoin = {};
    const replaced = S.autoJoin.ruleReplaced || (S.autoJoin.ruleReplaced = {});
    const ruleName = String(task.name || item.name || task.activity_id || "");
    const ruleId = String(task.activity_id || "");
    lost.forEach((picked) => {
      const id = String(picked.id);
      S.selected.delete(id);
      /* 规则场次自己也在草稿里：它已经进计划了，只移出草稿，不算撞时间 */
      if (id === ruleId) return;
      replaced[id] = { ruleId: ruleId, name: ruleName };
      addLog("你勾的「" + String(picked.name || id) + "」和规则加入的「" + ruleName + "」撞时间，已取消勾选");
    });
  });
}

export function handleTask(payload) {
  const data = payload || {};
  if (!planEventOwns(data)) return;           // 旧计划的场次事件：不改当前计划（P1）
  const gen = admitPlanEvent(data);
  if (!S.plan.id || S.plan.id !== String(data.plan_id)) {
    S.plan = { id: String(data.plan_id || ""), gen: gen, status: "running", tasks: new Map(), armedAt: Date.now() / 1000 };
    closeResultPage();
  } else if (gen > (Number(S.plan.gen) || 0)) {
    S.plan.gen = gen;
  }
  const prev = S.plan.tasks.get(String(data.task_id)) || null;
  const beforeArrival = new Set(S.plan.tasks.keys());
  const task = mergeTask(prev, data);
  S.plan.tasks.set(String(data.task_id), task);
  applyRuleArrival([task], beforeArrival);
  if (["success", "failed", "already_signed", "canceled"].indexOf(task.status) >= 0) {
    /* 报名成功是已确认事实：任务卡、列表、计数、选择门禁和冲突基线同一时刻更新 */
    if (noteSignedTasks([task])) scheduleSignedRefresh();
    showTaskResult(task);
  }
  render();
}

/* 「刷新核对」：只刷新活动列表（不新增学校接口、不重发报名），结果由列表的 signed 决定 */
export function verifyTask(taskId) {
  if (!S.verifyAsked) S.verifyAsked = new Set();
  S.verifyAsked.add(String(taskId));
  refresh(false);
}
