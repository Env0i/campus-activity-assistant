import { businessNowMs } from "../clock/state.js";
import { WEEK } from "./state-store.js";
/* 学校时间（UTC+8）文本与换算纯函数。 */
export const SCHOOL_TZ = "Asia/Shanghai";
export const SCHOOL_OFFSET_S = 8 * 3600;
export const SCHOOL_FMT = new Intl.DateTimeFormat("zh-CN", {
  timeZone: SCHOOL_TZ, year: "numeric", month: "2-digit", day: "2-digit",
  hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
});

/* 学校时区的年月日时分秒（整数字段，避免 toLocaleString 的本地化文本） */
export function schoolParts(ms) {
  const out = {};
  SCHOOL_FMT.formatToParts(new Date(ms)).forEach((part) => {
    if (part.type !== "literal") out[part.type] = part.value;
  });
  return { y: Number(out.year), mo: Number(out.month), d: Number(out.day),
           h: Number(out.hour), mi: Number(out.minute), s: Number(out.second) };
}

/* 学校时间文本 → epoch 秒；非法返回 null，绝不滚成另一个日期（R14）。
 * new Date(y, m, d, ...) 会把 2026-02-30 悄悄变成 3 月 2 日——那等于替用户
 * 编了一个不存在的报名时间。这里用 Date.UTC 算，再逐字段回验。 */
export function toTs(value) {
  if (!value) return null;
  const match = String(value).match(/^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})$/);
  if (!match) return null;
  const [y, mo, d, h, mi, s] = match.slice(1).map(Number);
  if (mo < 1 || mo > 12 || d < 1 || d > 31 || h > 23 || mi > 59 || s > 59) return null;
  const utc = Date.UTC(y, mo - 1, d, h, mi, s);
  const check = new Date(utc);
  if (check.getUTCFullYear() !== y || check.getUTCMonth() !== mo - 1 ||
      check.getUTCDate() !== d || check.getUTCHours() !== h ||
      check.getUTCMinutes() !== mi || check.getUTCSeconds() !== s) return null;
  return utc / 1000 - SCHOOL_OFFSET_S;
}

export function fmtDur(seconds) {
  let value = Math.max(0, Math.floor(seconds));
  const days = Math.floor(value / 86400);
  const hours = Math.floor((value % 86400) / 3600);
  const minutes = Math.floor((value % 3600) / 60);
  const secs = value % 60;
  const pad = (number) => String(number).padStart(2, "0");
  if (days > 0) return days + "天 " + pad(hours) + ":" + pad(minutes);
  return pad(hours) + ":" + pad(minutes) + ":" + pad(secs);
}

/* 行内距开放：7 分 16 秒 / 2 时 53 分 / 1 天 3 时 */
export function durText(seconds) {
  const value = Math.max(0, Math.floor(seconds));
  const days = Math.floor(value / 86400);
  const hours = Math.floor((value % 86400) / 3600);
  const minutes = Math.floor((value % 3600) / 60);
  const secs = value % 60;
  if (days) return days + " 天 " + hours + " 时";
  if (hours) return hours + " 时 " + String(minutes).padStart(2, "0") + " 分";
  if (minutes) return minutes + " 分 " + String(secs).padStart(2, "0") + " 秒";
  return secs + " 秒";
}

export function shortTime(value) {
  const match = String(value || "").match(/^\d{4}-(\d{2})-(\d{2}) (\d{2}):(\d{2})/);
  return match ? match[1] + "-" + match[2] + " " + match[3] + ":" + match[4] : "";
}

/* 同意时间的展示口径：当年内「月-日 时:分」省略年份，跨年保留完整年份；
 * 读不到可信「现在」或原文不合法时保守用原文（不编造日期）。
 * businessNowMs 为空 = 时钟不可用，年份基准不可信，一律完整年份。 */
export function consentTimeText(value) {
  const match = String(value || "").match(/^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})/);
  if (!match) return String(value || "");
  const bnMs = businessNowMs();
  const thisYear = bnMs == null ? null : schoolParts(bnMs).y;
  const full = match[1] + "-" + match[2] + "-" + match[3] + " " + match[4] + ":" + match[5];
  return thisYear === null || Number(match[1]) !== thisYear ? full
    : match[2] + "-" + match[3] + " " + match[4] + ":" + match[5];
}

export function hm(ms) {
  const p = schoolParts(ms);
  const pad = (n) => String(n).padStart(2, "0");
  return pad(p.h) + ":" + pad(p.mi);
}

/* 学校口径的「当天零点」：只用来算跨天差，不做本地时区换算 */
export function startOfDay(ms) {
  const p = schoolParts(ms);
  return Date.UTC(p.y, p.mo - 1, p.d);
}

export function relDayText(ms) {
  const bnMs = businessNowMs();
  const diff = bnMs == null ? NaN : Math.round((startOfDay(ms) - startOfDay(bnMs)) / 86400000);
  if (diff === 0) return "今天";
  if (diff === 1) return "明天";
  if (diff === 2) return "后天";
  if (diff === -1) return "昨天";
  const p = schoolParts(ms);
  const weekday = WEEK[new Date(Date.UTC(p.y, p.mo - 1, p.d)).getUTCDay()];
  return p.mo + "月" + p.d + "日 " + weekday;
}

/* 时刻表分组标题（决策 014 第 4 条）：今天 / 明天 / 后天 / N 天后；行内日期仍用 relDayText */
export function dayLabel(ms) {
  const bnMs = businessNowMs();
  const diff = bnMs == null ? NaN : Math.round((startOfDay(ms) - startOfDay(bnMs)) / 86400000);
  if (diff > 2) return diff + " 天后";
  return relDayText(ms);
}

/* 完整时刻：今天只写时分，别的天带日期星期（一律学校时区） */
export function whenText(ms) {
  const bnMs = businessNowMs();
  const diff = bnMs == null ? NaN : Math.round((startOfDay(ms) - startOfDay(bnMs)) / 86400000);
  const p = schoolParts(ms);
  const pad = (n) => String(n).padStart(2, "0");
  const time = pad(p.h) + ":" + pad(p.mi) + (p.s ? ":" + pad(p.s) : "");
  if (diff === 0) return "今天 " + time;
  if (diff === 1) return "明天 " + time;
  if (diff === 2) return "后天 " + time;
  return p.mo + "月" + p.d + "日 " + time;
}

export function esc(value) {
  return String(value == null ? "" : value).replace(/[&<>\"]/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;" }[character]));
}

export function cssEscape(value) {
  return String(value).replace(/(["\\])/g, "\\$1");
}

/* 活动起止时间是否合法：两端都读得出且结束晚于开始。 */
export function validActivityTime(item) {
  const start = toTs(item && item.act_start);
  const end = toTs(item && item.act_end);
  return start !== null && end !== null && end > start;
}

/* ---------------------------------------------------------------- 五步可重播引导 */
/* 引导「可见」= 遮罩在场且没被计划运行暂停：只有可见时才约束键盘焦点 */

/* 从 views/plan-panel.js 搬来：学校时刻的纯投影与格式化，只读 S、不写 S、不碰 DOM。 */

/* 原型 hms()：HH:MM:SS，跨天时前面加「明天 / 后天 / N 天后」（学校时区）。
 * 读不到可信的现在时只给时刻，不猜是哪一天。 */
export function hmsDay(ts) {
  if (ts === null || ts === undefined || !Number.isFinite(Number(ts))) return "—";
  const clock = fmtClock(ts);
  const bnMs = businessNowMs();
  if (bnMs == null) return clock;
  const diff = Math.round((startOfDay(ts * 1000) - startOfDay(bnMs)) / 86400000);
  if (diff <= 0) return clock;
  return (diff === 1 ? "明天 " : (diff === 2 ? "后天 " : diff + " 天后 ")) + clock;
}

/* 秒级时间戳 → 学校时区 HH:MM:SS（LED 标注与点阵同款数字口径） */
export function fmtClock(ts) {
  if (ts === null || ts === undefined) return "—";
  const p = schoolParts(ts * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return pad(p.h) + ":" + pad(p.mi) + ":" + pad(p.s);
}
