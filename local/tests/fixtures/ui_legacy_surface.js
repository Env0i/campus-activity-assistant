import { applyPrefs, clearFilters, handleCheck, applyActivities, refresh } from "./features/list/actions-refresh.js";
import { startAutoRefresh, autoRefreshTick } from "./features/list/actions-auto-refresh.js";
import { ingestBootstrapPlan, planSyncContext, planSyncContextCurrent, notePlanGeneration } from "./features/plan/actions-sync.js";
import { noteSignedTasks, scheduleSignedRefresh } from "./features/plan/actions-confirmed.js";
import { wireStatusCards, paintStatusCards, openStatusCard, closeStatusCards, statusCardOpen, paintPhoneBadge } from "./features/shell/view-status-cards.js";
import { $ } from "./shared/dom.js";
import { api, hasBridge, waitForBridge } from "./features/shell/actions-bridge.js";
import { DEFAULT_HELP, RELEASES_LATEST_URL, S, findItem, msg } from "./features/shell/state-store.js";
import { _monoMs, bnowS, businessNowMs, clockPopOpenNow } from "./features/clock/state.js";
import { esc, hm, toTs } from "./features/shell/state-time.js";
import { normalize } from "./features/list/state-filters.js";
import { addLog, copyLog } from "./features/shell/view-log.js";
import { nextOpen } from "./features/list/state-filters.js";
import { setResult } from "./features/shell/view-result.js";
import { tourVisible } from "./features/shell/view-tour.js";
import { tourShouldAutoStart, requestAutoTour, tourTrapTab } from "./features/shell/actions-tour.js";
import { restoreUpdate, receiveUpdate } from "./features/update/actions.js";
import { render } from "./features/shell/actions-render.js";
import { ingestBusinessClock, resyncClock, pollClockNow, startClockPolling } from "./features/clock/actions.js";
import { paintClockStatus } from "./features/clock/view.js";
import { clearSelection, handleAutoJoinBannerClick, tipGoSigned, toggleSelection } from "./features/list/actions-selection.js";
import { loginPresent } from "./features/list/state-rounds.js";
/* 过渡期清单（ESM 地基批）：把模块里的名字挂回 window，给还没迁的普通脚本用。
 * 模块里的名字不进全局作用域，普通脚本只能经 window 拿到；清单里的每个名字必须真的
 * 有普通脚本在用（tools/code_shape/ui_modules.mjs 守着，没人用就红），一旦没有就要从
 * 这里删掉；全部脚本迁成模块、清单清空后，整个文件连同 main.js 里的调用一起删除。 */
import { termsLocked } from "./features/terms/state.js";
import { PhonePanel, phoneLinkedNow } from "./features/phone-access/state.js";
import { phoneLinkView } from "./features/phone-access/state-link.js";

import { loginEstimateText } from "./features/login/state.js";
import { paintLogin } from "./features/login/view.js";
import { receiveAutoState, setLogin } from "./features/login/actions.js";
import { loginEntry, receiveReloginState } from "./features/login/actions-relogin.js";
import { handlePlan, handleTask, verifyTask } from "./features/plan/actions.js";
import { startPlan } from "./features/plan/actions-start.js";
import { cancelTask, closeStopAsk, stopAskKey, stopAskOpen } from "./features/plan/actions-run.js";
import { handlePlanDone } from "./features/plan/actions-events.js";
import { handleDone } from "./features/login/actions-browser.js";
import { paintChecks } from "./features/plan/view-draft.js";
import { paintBanners } from "./features/shell/view-banners.js";
import { applyBand, setPlanOpen } from "./features/shell/view-band.js";
import { openWindowCloseDialog } from "./features/shell/actions-window-close.js";
import { fillHelp, helpStatus } from "./features/shell/view-help.js";
import { showHelp } from "./features/shell/actions-help.js";

import { applyClock, closeClockPop, toggleClockPop } from "./features/clock/view-pop.js";
import { applyTermsFooter, closeTermsIntroBox, closeTermsUpdateBox, reopenTermsBox, switchTermsDoc, termsCloseIntent } from "./features/terms/view.js";
import { settingsOpen } from "./features/shell/view-settings.js";
import { placeTip, tipClose, tipLater, tipOpen, tipSoon, tipStay } from "./features/plan/view-conflict-tip.js";
import { cleanReason, receiveSecondOpen, tick } from "./features/shell/actions-tick.js";
import { acceptTerms, declineTerms, ensureLicenseText, ingestTerms, markTermsUnknown, noteTermsRequired, openTerms, openTermsReader, recheckTerms, restoreTermsFocus, resumeTermsTour } from "./features/terms/actions.js";
import { savePrefs } from "./features/shell/actions-prefs.js";
import { bumpRoundGeneration, cacheRoundPayload, firstNotice, markRoundApplied, newRoundId, takeRoundPayload } from "./features/list/state-rounds.js";
import { maybeStartTour } from "./features/shell/actions-tour.js";
import { normalizeTypeFilter } from "./features/list/state-types.js";
import { listErrorCopy } from "./features/list/state-errors.js";
import { paintChips } from "./features/list/view-chips.js";
import { flashRefreshDone } from "./features/list/view-refresh.js";
import { paintTypeFilters } from "./features/list/view-types.js";
import { PLAN_TERMINAL, syncResultSelection } from "./features/plan/state.js";
import { RUNNING_STATUSES } from "./features/plan/state-task.js";
import { RUNTIME_ERRORS } from "./features/shell/state-runtime.js";
import { setBusy } from "./features/shell/actions-render.js";
import { setLogOpen } from "./features/shell/actions-log-panel.js";
import { syncLoginDependentView } from "./features/login/actions.js";
import { updateControls } from "./features/plan/view-controls.js";
import { openSettings, openSettingsSection, closeSettings } from "./features/shell/actions-settings.js";
import { receiveAutoJoin } from "./features/shell/actions-auto-join.js";
import { tourSkip } from "./features/shell/actions-tour-exit.js";

/* 计划栏（features/plan）挂回：普通脚本里 app.js、controllers/refresh.js 还按全局名用。 */
function attachPlanGlobals() {
  window.handlePlan = handlePlan;
  window.handleTask = handleTask;
  window.verifyTask = verifyTask;
  window.startPlan = startPlan;
  window.cancelTask = cancelTask;
  window.stopAskOpen = stopAskOpen;
  window.stopAskKey = stopAskKey;
  window.closeStopAsk = closeStopAsk;
  window.handlePlanDone = handlePlanDone;
  window.paintChecks = paintChecks;
}

/* 横幅、分档与组件错误文案的挂回：这几组由 shell 段搬成模块，普通脚本仍按全局名用。
 * 单独成函数，免得 installLegacyGlobals 超过 60 行。 */
function attachShellGlobals() {
  window.render = render;
  window.paintBanners = paintBanners;
  window.applyBand = applyBand;
  window.setPlanOpen = setPlanOpen;
  window.openWindowCloseDialog = openWindowCloseDialog;
  window.showHelp = showHelp;
  window.fillHelp = fillHelp;
  window.helpStatus = helpStatus;
  window.openSettings = openSettings;
  window.openSettingsSection = openSettingsSection;
  window.closeSettings = closeSettings;
  window.receiveAutoJoin = receiveAutoJoin;
  window.handleAutoJoinBannerClick = handleAutoJoinBannerClick;
  window.setResult = setResult;
  window.tourVisible = tourVisible;
  window.tourShouldAutoStart = tourShouldAutoStart;
  window.requestAutoTour = requestAutoTour;
  window.tourTrapTab = tourTrapTab;
  window.tourSkip = tourSkip;
}

/* C2 迁出的清单页与条款页：普通脚本里 refresh、status-cards、app 还按全局名用。 */
function attachListTermsGlobals() {
  window.closeClockPop = closeClockPop;
  window.toggleClockPop = toggleClockPop;
  window.applyTermsFooter = applyTermsFooter;
  window.closeTermsIntroBox = closeTermsIntroBox;
  window.closeTermsUpdateBox = closeTermsUpdateBox;
  window.reopenTermsBox = reopenTermsBox;
  window.switchTermsDoc = switchTermsDoc;
  window.termsCloseIntent = termsCloseIntent;
  window.settingsOpen = settingsOpen;
  window.placeTip = placeTip;
  window.tipClose = tipClose;
  window.tipLater = tipLater;
  window.tipOpen = tipOpen;
  window.tipSoon = tipSoon;
  window.tipStay = tipStay;
  window.receiveSecondOpen = receiveSecondOpen;
  window.tick = tick;
  window.acceptTerms = acceptTerms;
  window.declineTerms = declineTerms;
  window.ensureLicenseText = ensureLicenseText;
  window.ingestTerms = ingestTerms;
  window.markTermsUnknown = markTermsUnknown;
  window.openTerms = openTerms;
  window.openTermsReader = openTermsReader;
  window.recheckTerms = recheckTerms;
  window.restoreTermsFocus = restoreTermsFocus;
  window.resumeTermsTour = resumeTermsTour;
  window.savePrefs = savePrefs;
}

/* controllers/refresh.js 还没迁：它调用的模块名逐个挂回。 */
function attachRefreshGlobals() {
  window.applyClock = applyClock;
  window.bumpRoundGeneration = bumpRoundGeneration;
  window.cacheRoundPayload = cacheRoundPayload;
  window.firstNotice = firstNotice;
  window.markRoundApplied = markRoundApplied;
  window.newRoundId = newRoundId;
  window.takeRoundPayload = takeRoundPayload;
  window.cleanReason = cleanReason;
  window.maybeStartTour = maybeStartTour;
  window.normalizeTypeFilter = normalizeTypeFilter;
  window.listErrorCopy = listErrorCopy;
  window.noteTermsRequired = noteTermsRequired;
  window.paintChips = paintChips;
  window.flashRefreshDone = flashRefreshDone;
  window.paintTypeFilters = paintTypeFilters;
  window.PLAN_TERMINAL = PLAN_TERMINAL;
  window.syncResultSelection = syncResultSelection;
  window.RUNNING_STATUSES = RUNNING_STATUSES;
  window.RUNTIME_ERRORS = RUNTIME_ERRORS;
  window.setBusy = setBusy;
  window.setLogOpen = setLogOpen;
  window.syncLoginDependentView = syncLoginDependentView;
  window.updateControls = updateControls;
}

function attachRoundAndViewGlobals() {
  window.paintClockStatus = paintClockStatus;
  window.loginPresent = loginPresent;
}

/* C3a 迁出的状态与日志：普通脚本里 controllers/refresh.js、views/status-cards.js、
 * app.js 还按全局名用。 */
function attachStateLogGlobals() {
  window.S = S;
  window.DEFAULT_HELP = DEFAULT_HELP;
  window.RELEASES_LATEST_URL = RELEASES_LATEST_URL;
  window.findItem = findItem;
  window.msg = msg;
  window._monoMs = _monoMs;
  window.bnowS = bnowS;
  window.businessNowMs = businessNowMs;
  window.clockPopOpenNow = clockPopOpenNow;
  window.esc = esc;
  window.hm = hm;
  window.toTs = toTs;
  window.normalize = normalize;
  window.nextOpen = nextOpen;
  window.addLog = addLog;
  window.copyLog = copyLog;
  window.api = api;
  window.hasBridge = hasBridge;
  window.waitForBridge = waitForBridge;
}

export function installLegacyGlobals() {
  window.$ = $;
  window.applyPrefs = applyPrefs;
  window.clearFilters = clearFilters;
  window.handleCheck = handleCheck;
  window.applyActivities = applyActivities;
  window.refresh = refresh;
  window.startAutoRefresh = startAutoRefresh;
  window.autoRefreshTick = autoRefreshTick;
  window.ingestBootstrapPlan = ingestBootstrapPlan;
  window.planSyncContext = planSyncContext;
  window.planSyncContextCurrent = planSyncContextCurrent;
  window.notePlanGeneration = notePlanGeneration;
  window.noteSignedTasks = noteSignedTasks;
  window.scheduleSignedRefresh = scheduleSignedRefresh;
  window.wireStatusCards = wireStatusCards;
  window.paintStatusCards = paintStatusCards;
  window.openStatusCard = openStatusCard;
  window.closeStatusCards = closeStatusCards;
  window.statusCardOpen = statusCardOpen;
  window.paintPhoneBadge = paintPhoneBadge;
  window.restoreUpdate = restoreUpdate;
  window.receiveUpdate = receiveUpdate;
  window.resyncClock = resyncClock;
  window.pollClockNow = pollClockNow;
  window.startClockPolling = startClockPolling;
  window.ingestBusinessClock = ingestBusinessClock;
  window.clearSelection = clearSelection;
  window.tipGoSigned = tipGoSigned;
  window.toggleSelection = toggleSelection;
  window.termsLocked = termsLocked;
  /* app.js 的 check 事件要顺手刷新这张卡片（重新登录成功会走 check）。跨文件只能靠
   * 一个显式挂载点：顶层 const 不会自动变成 window 属性。 */
  if (typeof window !== "undefined") window.PhonePanel = PhonePanel;
    /* 顶栏标识与手机详情卡（views/status-cards.js，还是普通脚本）：连接状态读后端 link，
   * 详情卡的「配对」那一行问配过对没有。 */
  window.phoneLinkView = phoneLinkView;
  window.phoneLinkedNow = phoneLinkedNow;
  /* 登录块（features/login）：普通脚本里还有 app.js、controllers/refresh.js、
   * views/status-cards.js 在用这几个名字。 */
  window.setLogin = setLogin;
  window.receiveAutoState = receiveAutoState;
  window.loginEstimateText = loginEstimateText;
  window.paintLogin = paintLogin;
  window.loginEntry = loginEntry;
  window.receiveReloginState = receiveReloginState;
  window.handleDone = handleDone;
  attachPlanGlobals();
  attachShellGlobals();
  attachRoundAndViewGlobals();
  attachListTermsGlobals();
  attachRefreshGlobals();
  attachStateLogGlobals();
}
