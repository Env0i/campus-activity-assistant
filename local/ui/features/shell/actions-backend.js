import { applyActivities, handleCheck } from "../list/actions-refresh.js";
import { handlePlan, handleTask } from "../plan/actions.js";
import { ingestBusinessClock, pollClockNow } from "../clock/actions.js";
import { handleDone } from "../login/actions-browser.js";
import { receiveReloginState } from "../login/actions-relogin.js";
import { receiveAutoState } from "../login/actions.js";
import { handlePlanDone } from "../plan/actions-events.js";
import { receiveAutoJoin } from "./actions-auto-join.js";
import { receiveSecondOpen } from "./actions-tick.js";
import { openWindowCloseDialog } from "./actions-window-close.js";
import { addLog } from "./view-log.js";
import { receiveUpdate } from "../update/actions.js";
window.onBackend = {
  log: (line) => addLog(line),
  /* 点右上角 X：后端取消了关闭，改为让用户选「最小化 / 退出」 */
  window_close_ask: (payload) => openWindowCloseDialog(payload),
  check: (payload) => handleCheck(payload),
  activities: (payload) => applyActivities(payload, false),
  done: (payload) => handleDone(payload),
  business_clock: (payload) => {
    /* 事件只作「重取通知」：先落地推送内容，再向本机取一次带往返测量的权威快照 */
    ingestBusinessClock(payload);
    pollClockNow();
  },
  plan: (payload) => handlePlan(payload),
  task: (payload) => handleTask(payload),
  plan_done: (payload) => handlePlanDone(payload),
  /* GL01 防止开两份：第二份启动时后端切回这个窗口并推此事件，payload { at: 业务时钟秒 | null } */
  second_open: (payload) => receiveSecondOpen(payload),
  update: (payload) => receiveUpdate(payload),
  /* 重新登录这一场的进度（电脑和手机共用的中继流程）：对话框开着时接管画面 */
  phone_relogin: (payload) => receiveReloginState(payload),
  login_auto: (payload) => receiveAutoState(payload),
  auto_join: (payload) => receiveAutoJoin(payload),
};


export const backendEventsInstalled = true;
