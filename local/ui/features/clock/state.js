import { S } from "../shell/state-store.js";
/* 独立北京时间状态机（决策 012）：快照锚点、误差与业务时刻读数。 */
export const TASK_RUNTIME_FIELDS = ["run_started_at", "worker_spawned_at", "page_opened_at", "watch_started_at",
  "retry_deadline", "retry_started_at", "attempts", "last_reason", "stop_reason"];

/* ---- 独立北京时间（决策 012）----
 * 快照锚点按真实字段推进：epoch_at_sample = epoch_s + sampled_tick_s - tick_s；
 * 页面用 performance.now 外推，桥接往返的一半计入误差与外推起点。
 * 旧代次/旧采样/其他实例的快照一律不落地；businessNowMs 每次校验状态、年龄、
 * 漂移与总误差，无效返回 null——调用方显示待校准，绝不强转 0。 */
export const CLOCK_MAX_AGE_MS = 900000;        /* 锚点超过 900 秒不可用（与后端一致） */
export const CLOCK_HOLDOVER_MS = 300000;       /* 超过 300 秒标「使用上次校准结果」 */
export const CLOCK_MAX_UNCERTAINTY_MS = 500;   /* 总误差超过 0.5 秒不可用 */
export const CLOCK_DRIFT_PPM = 100;            /* holdover 保守漂移 */
export const CLOCK_POLL_MS = 10000;            /* 后台最多每 10 秒读一次本机快照 */

/* 同源单调读数：浏览器用 performance.now；node 测试桩缺 performance 时退回
 * Date.now——锚点与读数必须同一来源，外推才成立（仅测试环境影响）。 */
export const _monoMs = (typeof performance !== "undefined" && typeof performance.now === "function")
  ? () => performance.now() : () => Date.now();

export const CLOCK_ICONS = {
  ready: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35"><circle cx="8" cy="8" r="6"/><path d="m5 8 2 2 4-4"/></svg>',
  holdover: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35"><circle cx="8" cy="8" r="6"/><path d="M8 4v4l3 2"/></svg>',
  syncing: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35"><path d="M13.5 7a5.6 5.6 0 1 0-1 4M13.5 2v5H9"/></svg>',
  unavailable: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35"><path d="M8 2 15 14H1Z"/><path d="M8 6v4m0 2h.01"/></svg>',
  demo: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35"><circle cx="8" cy="8" r="6"/><path d="m6.5 5 4 3-4 3Z"/></svg>',
};

export const CLOCK_COPY = {
  ready: { label: "已校准", explain: "报名按这个时间执行。" },
  syncing: { label: "正在校准…", explain: "正在获取网络时间。报名计划需在校准完成后启动。" },
  retrying: { label: "正在重试校准", explain: "上一轮没得到可信时间，工具会自动重试，最长每 30 秒一次；也可以点「重试校准」立刻再试。" },
  holdover: { label: "使用上次校准结果", explain: "时间仍可用，工具会自动重试校准。" },
  unavailable: { label: "时间校准失败", explain: "还没校准，多半是连不上授时服务。校准前能看活动，不能开始报名。" },
  demo: { label: "演示时间", explain: "使用示例活动和时间，不会提交报名。" },
};
export const CLOCK_SYNC_FAILURE = "本次校准未成功。";

/* 快照字段校验与换算：任何缺失/非数值都返回 null，不拼接半份快照。 */
export function clockSnapshotFields(snap, rttMs) {
  const s = snap && typeof snap === "object" ? snap : {};
  const epoch = Number(s.epoch_s);
  const tick = Number(s.tick_s);
  const sampled = Number(s.sampled_tick_s);
  const unc = Number(s.uncertainty_s);
  const age = Number(s.age_s);
  if (![epoch, tick, sampled].every(Number.isFinite)) return null;
  if (!Number.isFinite(unc) || unc < 0) return null;
  const bridge = Number.isFinite(rttMs) && rttMs > 0 ? rttMs : 0;
  return {
    owner: String(s.owner_id || ""),
    gen: Number.isFinite(Number(s.generation)) ? Number(s.generation) : 0,
    state: String(s.state || "unavailable"),
    /* epoch_s 只对应 tick_s：采样时刻的业务 epoch 必须补上两者差 */
    epochAtSampleMs: (epoch + (sampled - tick)) * 1000,
    sampleAgeMs: Number.isFinite(age) ? Math.max(0, age * 1000)
      : Math.max(0, (sampled - tick) * 1000),
    uncertaintyMs: unc * 1000 + bridge / 2,
    bridgeMs: bridge,
    source: String(s.source || ""),
    reason: String(s.reason || ""),
    syncStatus: ["pending", "syncing", "succeeded", "failed"].includes(s.sync_status)
      ? s.sync_status : null,
    syncRound: Number.isSafeInteger(s.sync_round) && s.sync_round >= 0 ? s.sync_round : null,
    /* 退避重试：只在自动重试时有值，用来解释「还要等多久」和失败来源 */
    retryAttempt: Number.isSafeInteger(s.retry_attempt) && s.retry_attempt > 0 ? s.retry_attempt : 0,
    retryInS: Number.isFinite(Number(s.retry_in_s)) && Number(s.retry_in_s) > 0
      ? Number(s.retry_in_s) : 0,
    lastFailureSource: String(s.last_failure_source || ""),
    lastFailureReason: String(s.last_failure_reason || ""),
  };
}

/* 采样后经过时长（同一单调域）。快照 age_s 是采样时的锚点年龄；
 * 两者相加才是「距最近校准」的真实年龄（300/900 秒门禁用）。 */
export function clockSampleElapsedMs() {
  const c = S.businessClock || {};
  const elapsed = _monoMs() - c.perfAt;
  return Number.isFinite(elapsed) && elapsed >= 0 ? elapsed : null;
}

export function clockAgeMs() {
  const c = S.businessClock || {};
  if (!c.anchorEpochMs) return null;
  const elapsed = clockSampleElapsedMs();
  if (elapsed === null) return null;
  return (c.sampleAgeMs || 0) + elapsed;
}

/* 同一份只读推导：采样时误差 + 采样后漂移。
 * uncertainty_s 已经包含锚点到采样的漂移，不能再按整段年龄叠加一次；
 * 桥接往返只计一次采样误差，也不参与后续漂移。 */
export function clockReading() {
  const c = S.businessClock || {};
  if (!c.anchorEpochMs) return null;
  if (c.state !== "ready" && c.state !== "holdover") return null;
  const elapsed = clockSampleElapsedMs();
  if (elapsed === null) return null;
  const age = (c.sampleAgeMs || 0) + elapsed;
  const drift = CLOCK_DRIFT_PPM * 1e-6 * elapsed;
  const uncertainty = (c.uncertaintyMs || 0) + drift;
  const valid = age <= CLOCK_MAX_AGE_MS && Number.isFinite(uncertainty)
    && uncertainty <= CLOCK_MAX_UNCERTAINTY_MS;
  return {
    nowMs: c.anchorEpochMs + elapsed,
    ageMs: age,
    uncertaintyMs: uncertainty,
    driftMs: drift,
    valid: valid,
  };
}

/* 业务当前时刻：门禁、顶栏、详情与倒计时共用同一份推导；无效返回 null。 */
export function businessNowMs() {
  const reading = clockReading();
  return reading && reading.valid ? reading.nowMs : null;
}

export function bnowS() {
  const m = businessNowMs();
  return m == null ? null : m / 1000;
}

export function bnLeftSec(targetSec) {
  const n = bnowS();
  return (n == null || !Number.isFinite(targetSec)) ? null : targetSec - n;
}

/* 界面状态：演示 / 校准中 / 已校准 / 使用上次结果 / 自动重试中 / 待校准 */
export function clockUiState() {
  if (S.demo) return "demo";
  const c = S.businessClock || {};
  const reading = clockReading();
  if (!reading || !reading.valid) {
    if (!c.anchorEpochMs && (c.syncStatus === "pending" || c.syncStatus === "syncing"
        || c.attempted !== true)) return "syncing";
    /* 已经失败并排了重试：告诉用户「会自动再试」，而不是只说失败 */
    if (c.retryAttempt > 0 && c.retryInS > 0) return "retrying";
    return "unavailable";
  }
  return reading.ageMs > CLOCK_HOLDOVER_MS ? "holdover" : "ready";
}

export function clockParts(ms) {
  if (!Number.isFinite(ms)) return { time: "--:--:--", date: "日期待确认" };
  const moment = new Date(ms);
  try {
    return {
      time: new Intl.DateTimeFormat("zh-CN", {
        timeZone: "Asia/Shanghai", hour: "2-digit", minute: "2-digit",
        second: "2-digit", hour12: false,
      }).format(moment),
      date: new Intl.DateTimeFormat("zh-CN", {
        timeZone: "Asia/Shanghai", year: "numeric", month: "long", day: "numeric",
        weekday: "long",
      }).format(moment),
    };
  } catch (err) {
    return { time: moment.toTimeString().slice(0, 8), date: "" };
  }
}

/* 自动重试提示：只在排了退避时给一行「约 N 秒后」，没排就返回空串。 */
export function clockRetryText() {
  const c = S.businessClock || {};
  if (!(Number(c.retryAttempt) > 0) || !(Number(c.retryInS) > 0)) return "";
  return "正在重试（约 " + Math.ceil(Number(c.retryInS)) + " 秒后）";
}

/* 下一次重试的剩余秒数文案；没排队返回空串（详情里显示「暂无记录」）。 */
export function clockRetryDueText() {
  const c = S.businessClock || {};
  if (!(Number(c.retryInS) > 0)) return "";
  return Math.ceil(Number(c.retryInS)) + " 秒后";
}

/* 失败原因白名单 → 人话。原始异常不落到界面，只给粗分类。 */
export const CLOCK_FAILURE_TEXT = {
  timeout: "网络超时",
  dns_error: "域名解析失败",
  bad_packet: "响应包无效",
  peer_mismatch: "响应来源不一致",
  transport_error: "网络连接失败",
};

export function clockFailureSourceText() {
  const c = S.businessClock || {};
  return String(c.lastFailureSource || "");
}

export function clockFailureReasonText() {
  const c = S.businessClock || {};
  const key = String(c.lastFailureReason || "");
  if (!key) return "";
  return CLOCK_FAILURE_TEXT[key] || "其他网络问题";
}

export function clockUncertaintyText(ms) {
  if (!Number.isFinite(ms) || ms <= 0) return "无法确认";
  const seconds = ms / 1000;
  if (seconds >= 1) return "约 ±" + seconds.toFixed(1) + " 秒";
  if (seconds >= 0.01) return "约 ±" + seconds.toFixed(2) + " 秒";
  return "约 ±" + seconds.toFixed(3) + " 秒";   /* 非零绝不显示成 ±0.00 */
}

export function clockLastSyncText() {
  /* 最近校准 = 权威 age_s + 接入后的单调经过时长。
   * F5/bootstrap 重新接入旧锚点不会把「10 分钟前」刷新成「刚刚」。 */
  const ageMs = clockAgeMs();
  if (ageMs === null) return "尚未完成";
  const ago = Math.max(0, ageMs / 1000);
  if (ago < 60) return "刚刚";
  if (ago < 3600) return Math.floor(ago / 60) + " 分钟前";
  return Math.floor(ago / 3600) + " 小时前";
}

/* 顶栏唯一时间入口：正常只显示北京时间 + 时分秒 + 小状态图形。 */

/* 从 views/clock-pop.js 搬来：顶栏时间浮层的纯投影，只读 S、不写 S、不碰 DOM。 */

export function clockPopOpenNow() {
  return !!S.clockPopOpen;
}
