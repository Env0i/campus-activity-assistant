import { setResult } from "./features/shell/view-result.js";
import { tourVisible } from "./features/shell/view-tour.js";
import { tourShouldAutoStart, requestAutoTour, maybeStartTour, tourTrapTab, tourPauseNow, tourResumeNow } from "./features/shell/actions-tour.js";
import { restoreUpdate, receiveUpdate } from "./features/update/actions.js";
import { render, setBusy } from "./features/shell/actions-render.js";
import { ingestBusinessClock, resyncClock, pollClockNow, startClockPolling } from "./features/clock/actions.js";
import { paintClockStatus } from "./features/clock/view.js";
import { clearSelection, handleAutoJoinBannerClick, tipGoSigned, toggleSelection } from "./features/list/actions-selection.js";
import { paintChips } from "./features/list/view-chips.js";
import { newRoundId, cacheRoundPayload, takeRoundPayload, bumpRoundGeneration, markRoundApplied, firstNotice, loginPresent } from "./features/list/state-rounds.js";
import { listErrorCopy } from "./features/list/state-errors.js";
import { isSoonCountdown } from "./features/list/state-timeline.js";
import { matchesTypeFilter, normalizeTypeFilter } from "./features/list/state-types.js";
import { paintDescIfOpen } from "./features/list/view-desc.js";
import { buildCardHtml, buildGroupBodyHtml, cardStateHtml, clashOfItem } from "./features/list/view-timeline.js";
import { skeletonHtml, paintRefreshBarAndFail, flashRefreshDone } from "./features/list/view-refresh.js";
import { paintTypeFilters } from "./features/list/view-types.js";
/* 过渡期清单（ESM 地基批）：把模块里的名字挂回 window，给还没迁的普通脚本用。
 * 模块里的名字不进全局作用域，普通脚本只能经 window 拿到；清单里的每个名字必须真的
 * 有普通脚本在用（tools/code_shape/ui_modules.mjs 守着，没人用就红），一旦没有就要从
 * 这里删掉；全部脚本迁成模块、清单清空后，整个文件连同 main.js 里的调用一起删除。 */
import { termsAccepted, termsLocked } from "./features/terms/state.js";
import { PhonePanel, phoneLinkedNow } from "./features/phone-access/state.js";
import { phoneLinkView } from "./features/phone-access/state-link.js";

import { loginEstimateText } from "./features/login/state.js";
import { paintLogin } from "./features/login/view.js";
import { receiveAutoState, setLogin, syncLoginDependentView } from "./features/login/actions.js";
import { loginEntry, receiveReloginState } from "./features/login/actions-relogin.js";
import { PLAN_TERMINAL, planOutcome, syncResultSelection, unknownLabel } from "./features/plan/state.js";
import { handlePlan, handleTask, verifyTask } from "./features/plan/actions.js";
import { RUNNING_STATUSES, executionView, taskDisplayDetail, taskDisplayLabel, taskModePrefix, verifiedSigned } from "./features/plan/state-task.js";
import { runHeadKey } from "./features/plan/state-board.js";
import { paintEditNote, paintRunPanel, paintSelected } from "./features/plan/view.js";
import { startPlan } from "./features/plan/actions-start.js";
import { cancelTask, closeStopAsk, stopAskKey, stopAskOpen } from "./features/plan/actions-run.js";
import { handlePlanDone } from "./features/plan/actions-events.js";
import { handleDone } from "./features/login/actions-browser.js";
import { paintChecks } from "./features/plan/view-draft.js";
import { paintRoute, paintCountdown, paintLed } from "./features/plan/view-led.js";
import { updateControls } from "./features/plan/view-controls.js";
import { paintBanners } from "./features/shell/view-banners.js";
import { applyBand, setPlanOpen } from "./features/shell/view-band.js";
import { RUNTIME_ERRORS } from "./features/shell/state-runtime.js";
import { openWindowCloseDialog } from "./features/shell/actions-window-close.js";
import { setLogOpen } from "./features/shell/actions-log-panel.js";
import { fillHelp, helpStatus, revealHelpStatus } from "./features/shell/view-help.js";
import { showHelp } from "./features/shell/actions-help.js";

import { openSettings, openSettingsSection, closeSettings } from "./features/shell/actions-settings.js";
import { receiveAutoJoin } from "./features/shell/actions-auto-join.js";
import { tourSkip } from "./features/shell/actions-tour-exit.js";

/* 计划栏（features/plan）挂回：普通脚本里还有 app.js、controllers/refresh.js、
 * controllers/tick.js、views/list.js、state/filters.js、state/labels.js、
 * state/store.js 在用这些名字。 */
function attachPlanGlobals() {
  window.handlePlan = handlePlan;
  window.handleTask = handleTask;
  window.syncResultSelection = syncResultSelection;
  window.planOutcome = planOutcome;
  window.unknownLabel = unknownLabel;
  window.PLAN_TERMINAL = PLAN_TERMINAL;
  window.RUNNING_STATUSES = RUNNING_STATUSES;
  window.executionView = executionView;
    window.taskDisplayLabel = taskDisplayLabel;
  window.taskDisplayDetail = taskDisplayDetail;
  window.taskModePrefix = taskModePrefix;
    window.verifiedSigned = verifiedSigned;
    window.runHeadKey = runHeadKey;
      window.verifyTask = verifyTask;
  window.paintSelected = paintSelected;
    window.paintEditNote = paintEditNote;
  window.paintRunPanel = paintRunPanel;
  window.startPlan = startPlan;
  window.cancelTask = cancelTask;
  window.stopAskOpen = stopAskOpen;
  window.stopAskKey = stopAskKey;
  window.closeStopAsk = closeStopAsk;
  window.handlePlanDone = handlePlanDone;
  window.paintChecks = paintChecks;
  window.paintRoute = paintRoute;
  window.paintCountdown = paintCountdown;
  window.paintLed = paintLed;
  window.updateControls = updateControls;
}

/* 横幅、分档与组件错误文案的挂回：这几组由 shell 段搬成模块，普通脚本仍按全局名用。
 * 单独成函数，免得 installLegacyGlobals 超过 60 行。 */
function attachShellGlobals() {
  window.render = render;
  window.paintBanners = paintBanners;
  window.applyBand = applyBand;
  window.setPlanOpen = setPlanOpen;
  window.RUNTIME_ERRORS = RUNTIME_ERRORS;
  window.openWindowCloseDialog = openWindowCloseDialog;
  window.setLogOpen = setLogOpen;
  window.showHelp = showHelp;
  window.fillHelp = fillHelp;
  window.helpStatus = helpStatus;
  window.revealHelpStatus = revealHelpStatus;
  window.openSettings = openSettings;
  window.openSettingsSection = openSettingsSection;
  window.closeSettings = closeSettings;
  window.receiveAutoJoin = receiveAutoJoin;
  window.handleAutoJoinBannerClick = handleAutoJoinBannerClick;
  window.setBusy = setBusy;
  window.setResult = setResult;
  window.tourVisible = tourVisible;
  window.tourShouldAutoStart = tourShouldAutoStart;
  window.requestAutoTour = requestAutoTour;
  window.maybeStartTour = maybeStartTour;
  window.tourTrapTab = tourTrapTab;
  window.tourPauseNow = tourPauseNow;
  window.tourResumeNow = tourResumeNow;
  window.tourSkip = tourSkip;
}

function attachRoundAndViewGlobals() {
  window.paintClockStatus = paintClockStatus;
  window.paintChips = paintChips;
  window.newRoundId = newRoundId;
  window.cacheRoundPayload = cacheRoundPayload;
  window.takeRoundPayload = takeRoundPayload;
  window.bumpRoundGeneration = bumpRoundGeneration;
  window.markRoundApplied = markRoundApplied;
  window.firstNotice = firstNotice;
  window.loginPresent = loginPresent;
}

export function installLegacyGlobals() {
  window.restoreUpdate = restoreUpdate;
  window.receiveUpdate = receiveUpdate;
  window.resyncClock = resyncClock;
  window.pollClockNow = pollClockNow;
  window.startClockPolling = startClockPolling;
  window.ingestBusinessClock = ingestBusinessClock;
  window.clearSelection = clearSelection;
  window.tipGoSigned = tipGoSigned;
  window.toggleSelection = toggleSelection;
  window.listErrorCopy = listErrorCopy;
  window.isSoonCountdown = isSoonCountdown;
  window.buildCardHtml = buildCardHtml;
  window.buildGroupBodyHtml = buildGroupBodyHtml;
  window.cardStateHtml = cardStateHtml;
  window.clashOfItem = clashOfItem;
  window.matchesTypeFilter = matchesTypeFilter;
  window.normalizeTypeFilter = normalizeTypeFilter;
  window.paintTypeFilters = paintTypeFilters;
  window.paintDescIfOpen = paintDescIfOpen;
  window.skeletonHtml = skeletonHtml;
  window.paintRefreshBarAndFail = paintRefreshBarAndFail;
  window.flashRefreshDone = flashRefreshDone;
  window.termsAccepted = termsAccepted;
  window.termsLocked = termsLocked;
  /* app.js 的 check 事件要顺手刷新这张卡片（重新登录成功会走 check）。跨文件只能靠
   * 一个显式挂载点：顶层 const 不会自动变成 window 属性。 */
  if (typeof window !== "undefined") window.PhonePanel = PhonePanel;
    /* 顶栏标识与手机详情卡（views/status-cards.js，还是普通脚本）：连接状态读后端 link，
   * 详情卡的「配对」那一行问配过对没有。 */
  window.phoneLinkView = phoneLinkView;
  window.phoneLinkedNow = phoneLinkedNow;
  /* 登录块（features/login）：普通脚本里还有 app.js、controllers/refresh.js、controllers/tick.js、
   * views/result.js、views/status-cards.js 在用这几个名字。 */
  window.setLogin = setLogin;
  window.receiveAutoState = receiveAutoState;
    window.syncLoginDependentView = syncLoginDependentView;
  window.loginEstimateText = loginEstimateText;
  window.paintLogin = paintLogin;
  window.loginEntry = loginEntry;
  window.receiveReloginState = receiveReloginState;
  window.handleDone = handleDone;
  attachPlanGlobals();
  attachShellGlobals();
  attachRoundAndViewGlobals();
}
