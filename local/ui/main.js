import { wireTour } from "./features/shell/actions-tour.js";
import { doCheck } from "./features/shell/actions-tick.js";
import { markTermsUnknown, openTerms } from "./features/terms/actions.js";
import { checkUpdate, startDownload, confirmDownload, launchInstaller, cancelDownload } from "./features/update/actions.js";
import { wireClockActions } from "./features/clock/actions.js";
import { render } from "./features/shell/actions-render.js";
import { clearSelection, wireRowActions } from "./features/list/actions-selection.js";
import { wireDescDialog } from "./features/list/actions-desc.js";
import { wireFilters } from "./features/list/actions-filters.js";
/* 模块入口（ESM 地基批）：普通脚本先跑，这里最后接管。依次——挂回 window 的
 * 过渡名单（legacy-globals.js），app.js 末尾原样搬来的启动调用，置就绪标记，
 * 放出排队期间到达的后端事件（boot-guard.js 存下的），再调手机面板的接线启动
 * （普通脚本阶段模块还没执行，接线只能放在这里，先后与搬之前一致：先放事件、后接线）。
 * 全部脚本迁成模块后，legacy-globals.js 与 boot-guard.js 会先后退场，本文件只剩
 * 功能模块的接线。 */
import { installLegacyGlobals } from "./legacy-globals.js";
import { loginEntry, wireRelogin } from "./features/login/actions-relogin.js";
import { startPhonePanel } from "./features/phone-access/actions-panel.js";
import { restoreEditedPlan, startPlan } from "./features/plan/actions-start.js";
import { confirmStopPlan, finishResult, modifyPlan, reselectFailed, stopPlan } from "./features/plan/actions-run.js";
import { bindPlaceToggle } from "./features/plan/actions-draft.js";
import { applyBand } from "./features/shell/view-band.js";
import { wireWindowClose } from "./features/shell/actions-window-close.js";
import { wireLogPanel } from "./features/shell/actions-log-panel.js";
import { wireHelp, wireDiagExport } from "./features/shell/actions-help.js";

import { wireSettings } from "./features/shell/actions-settings.js";
import { wireScore } from "./features/score/actions.js";
import { loadAutoJoinState, wireAutoJoinSettings } from "./features/shell/actions-auto-join.js";
import { loadAutostartState, loadUnfinishedPlanNotice, wireAutostart } from "./features/shell/actions-autostart.js";
import { wireTourExit } from "./features/shell/actions-tour-exit.js";

installLegacyGlobals();
wireFilters();
wireRowActions();
wireDescDialog();
wireClockActions();
$("#btn-login-check").addEventListener("click", () => { doCheck(); });
/* 条款门下的登录卡只留这一条路：先收起详情卡，再走统一的条款入口；
 * 条款框关掉后焦点回到登录胶囊（closeStatusCards 不抢焦点，交给 openTerms 的焦点归还）。 */
$("#btn-login-terms").addEventListener("click", () => {
  closeStatusCards(false);
  openTerms("banner", $("#pill"));
});
$("#btn-clear-plan").addEventListener("click", clearSelection);
wireSettings();
/* 我的二课：设置之后再接，点设置时由它的监听器先收起成绩单；两个抽屉同时只开一个。 */
wireScore();
wireAutoJoinSettings();
wireAutostart();
wireTourExit();
wireTour();
wireHelp();
wireDiagExport();
$("#btn-update-check").addEventListener("click", checkUpdate);
$("#btn-update-install").addEventListener("click", startDownload);
$("#btn-update-confirm").addEventListener("click", confirmDownload);
$("#btn-update-launch").addEventListener("click", launchInstaller);
$("#btn-update-cancel").addEventListener("click", cancelDownload);
/* 启动安装程序以后：「关闭本工具…」接到关窗对话框，由用户自己决定怎么退 */
$("#btn-update-close").addEventListener("click", () => api("ask_window_close").catch(() => {}));

/* 关闭事件可能在启动时已排队；先接好各按钮，再放出后端事件。 */
wireWindowClose();

/* 日志按钮先挂回状态入口再接线；偏好恢复仍由原有启动流程静默执行。 */
wireLogPanel();

/* 地点展开的点击绑定原来在 app.js 顶层，bindPlaceToggle 搬成模块后普通脚本阶段拿不到，
 * 原样挪到这里——先挂回再绑，宽窄档一致。 */
bindPlaceToggle();

/* 「登录 / 重新登录」先走重新登录对话框（三种情况）；对话框里保留「改用浏览器登录」。
 * 这两行原来在 app.js 顶层，搬到登录块之后它们是模块里的名字，普通脚本阶段还找不到，
 * 只能放到 installLegacyGlobals() 之后再接。 */
$("#btn-login").addEventListener("click", loginEntry);
wireRelogin();
/* 计划栏的八个按钮：原来在 app.js 顶层直接传函数名，搬进模块后普通脚本阶段还找不到这些名字，
 * 原样挪到这里——先挂回名字再接线。同一元素上各只有一个监听器，先后不变。 */
$("#btn-dock-start").addEventListener("click", startPlan);
$("#btn-modify").addEventListener("click", modifyPlan);
$("#btn-edit-restore").addEventListener("click", restoreEditedPlan);
$("#btn-reselect").addEventListener("click", reselectFailed);
$("#btn-finish").addEventListener("click", finishResult);
$("#btn-plan").addEventListener("click", startPlan);
$("#btn-stop").addEventListener("click", stopPlan);
$("#btn-stop-yes").addEventListener("click", confirmStopPlan);
/* 按窗口宽度分档的首次绘制（原来在 app.js 顶层，与其它顶层绑定同一批执行）。
 * 它会一路走到 paintDock -> startBlocker -> termsLocked()，而那个名字要等上面
 * installLegacyGlobals() 才挂回 window：中、窄档下计划栏可见，普通脚本阶段就调
 * 会抛 ReferenceError，把 app.js 后面那 40 余处绑定整批带走。放到这里之后，
 * 先挂回名字再绘制，宽档（不画计划栏）行为不变。 */
applyBand();
/* 启动时要读的状态一律等桥接就绪：WebView 先注入 api 容器再注册方法，
 * 模块加载那一刻 window.pywebview 还不存在，这几处早读会静默落空、之后不再补，
 * 于是自动加入开关、自动启动行、上次没跑完的横幅都停在初始态（前面几处曾经如此）。
 * 条款没同意也照读：它们只读本机状态，不做学校动作。15 秒没等到桥接就不读，
 * 与 boot() 自己的失败口径一致。 */
function loadStartupState() {
  loadAutoJoinState();
  loadAutostartState();
  loadUnfinishedPlanNotice();
}

boot().then((bridgeReady) => {
  if (!bridgeReady) return;
  loadStartupState();
}).catch((error) => {
  /* 启动链路整体失败同样没有条款依据：先按未知拦住学校动作再报错 */
  markTermsUnknown();
  addLog("[X] 界面初始化失败：" + msg(error));
  render();
});

/* 窗口从托盘叫回不一定发 visibilitychange：可见或拿到焦点都清掉后端隐藏标记并补一拍。
 * 隐藏期间不向后端轮询，自动启动因此没有新增对外通信。 */
function resumeWindow() {
  if (!window.S || !window.S.windowHidden) return;
  window.S.windowHidden = false;
  window.tick();
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) resumeWindow(); });
window.addEventListener("focus", resumeWindow);
window.__modulesReady = true;
window.__replayBackendQueue();
startPhonePanel();
