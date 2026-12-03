import { startAutoRefresh } from "../list/actions-auto-refresh.js";
import { applyPrefs, refresh } from "../list/actions-refresh.js";
import { ingestBootstrapPlan, planSyncContext, planSyncContextCurrent } from "../plan/actions-sync.js";
import { ingestBusinessClock, pollClockNow, startClockPolling } from "../clock/actions.js";
import { _monoMs } from "../clock/state.js";
import { loginPresent } from "../list/state-rounds.js";
import { setLogin } from "../login/actions.js";
import { api, hasBridge, waitForBridge } from "./actions-bridge.js";
import { showHelp } from "./actions-help.js";
import { savePrefs } from "./actions-prefs.js";
import { render } from "./actions-render.js";
import { requestAutoTour, tourShouldAutoStart } from "./actions-tour.js";
import { DEFAULT_HELP, S } from "./state-store.js";
import { fillHelp } from "./view-help.js";
import { addLog } from "./view-log.js";
import { ingestTerms, markTermsUnknown } from "../terms/actions.js";
import { termsLocked } from "../terms/state.js";
import { restoreUpdate } from "../update/actions.js";
import { $ } from "../../shared/dom.js";
async function boot() {
  const bridgeReady = await waitForBridge();
  const bootStarted = _monoMs();
  const bootSync = planSyncContext();   /* 回包可能晚于最早的计划事件：先记归属上下文 */
  const info = bridgeReady ? await api("bootstrap").catch(() => null) : null;
  fillHelp((info && info.help) || DEFAULT_HELP);
  /* 当前版本唯一显示位，来自后端；打开帮助不代表已查询GitHub。 */
  $("#help-version").textContent = info && info.version ? String(info.version) : "—";
  restoreUpdate(info && info.update_check);
  if (info) {
    /* demo 标记由后端 bootstrap 带来：演示模式绕过「登录校验 valid」的开始门禁 */
    S.demo = !!info.demo;
    S.feishuWebhook = String(info.feishu_webhook || "");   /* 设置里回显已保存的飞书提醒地址 */
    /* 生命周期快照（上次关闭时长/质量、登录估算）：只进时钟浮层当提示，
     * 不参与登录四态判定，也不影响开始门禁 */
    S.lifecycle = info.lifecycle || null;
    /* MG01/MG02：本次进程真发生过旧数据迁移才有 bootstrap.migration；
     * 运行记录照原型 Main:1182/1183，null 不写（N 用后端真实的 moved） */
    S.migration = info.migration || null;
    if (S.migration) {
      /* 按实际结果分四种：全成功 / 只登录失败 / 登录和其他都失败 / 只其他失败 */
      const mg = S.migration;
      addLog(mg.login_failed && mg.other_failed
        ? "[!] 旧版本的数据没能搬过来，旧文件还在原来的位置"
        : mg.login_failed
          ? "[!] 旧版本的登录信息没能搬过来，其他数据已搬好"
          : mg.other_failed
            ? "[!] 旧版本的设置或运行记录没能搬过来，登录信息已搬好"
            : "已把 " + (Number(mg.moved) || 0) + " 个旧数据文件搬到新的数据目录");
    }
    /* 三种重试模式的权威选项：桌面/手机共用 bootstrap 口径，覆盖 store.js 的离线兜底 */
    if (info.retry_options && info.retry_options.choices) S.retryOptions = info.retry_options;
    /* 高级功能快照（含保存的账号、验证码识别）：开始前提醒据此判断「自动登录开没开」 */
    S.advanced = info.advanced_features || null;
    applyPrefs(info.prefs || {});
    /* 条款快照（bootstrap.terms）：未同意时拦下后面的首轮自动加载；
     * 首次（且本版本从未拒绝过）弹一次条款，之后只留横幅入口不强弹 */
    ingestTerms(info.terms);
    /* 独立北京时间：bootstrap 权威快照建立锚点（决策 012），
     * 桥接往返计入误差；随后由后台轮询接管后续快照 */
    ingestBusinessClock(info.business_clock, { authoritative: true, rttMs: _monoMs() - bootStarted });
    S.businessClock.attempted = true;
    setLogin(info.login && info.login.hours_left, null,
             loginPresent(info.login, !!info.demo), info.login);
    ingestBootstrapPlan(info, planSyncContextCurrent(bootSync));
    /* 首次使用：五步引导代替一次性静态弹窗——但条款决定更早：未同意/未知
     * 时欢迎与引导都延后到同意后只继续一次；「暂不使用」过（declined）本
     * 会话不再自动开引导；绝不写 tour_version（看过与否只由引导自己落盘）。 */
    const tourWillAuto = tourShouldAutoStart();
    const firstRun = !S.prefs.welcome_seen;
    if (firstRun) savePrefs({ welcome_seen: true });
    if (termsLocked()) {
      S.terms.deferredIntro = {
        tour: !S.terms.declined && tourWillAuto,
        welcome: firstRun && !tourWillAuto,
      };
    } else {
      if (firstRun && !tourWillAuto) showHelp();
      if (tourWillAuto) requestAutoTour();
    }
  } else {
    /* 拿不到 bootstrap：条款状态未知（fail closed），学校动作交给后端门禁 + 前端横幅 */
    markTermsUnknown();
    setLogin(null, null);
    S.listState = "idle";
    render();
  }
  if (hasBridge()) {
    api("front_ready").catch(() => {});
    startClockPolling();
    pollClockNow();
    refresh(true);
    startAutoRefresh();   /* 活动列表每 10 分钟后台自动刷新（条件见 controllers/refresh.js） */
  }
  /* 桥接是否等到：main.js 据此决定要不要读那几处启动状态（见那里的注释） */
  return bridgeReady;
}


export { boot };
