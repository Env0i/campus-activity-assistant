import { S } from "../shell/state-store.js";
import { toTs } from "../shell/state-time.js";
/* 按规则自动加入的纯状态投影（只读状态与活动数据，不碰 DOM、不发请求）。 */
import { availableTypes, normalizeTypeFilter } from "../list/state-types.js";

export const DEFAULT_AUTO_JOIN_SETTINGS = {
  enabled: false,
  types: [],
  skip_no_cancel: true,
  daily_limit: 0,
  min_points: 0,
  confirmed_at: "",
};

export const PREREQ_ITEMS = [
  { key: "credentials", label: "已保存账号密码", missingText: "账号密码还没保存。", actionLabel: "去保存" },
  { key: "ocr", label: "验证码识别已启用", missingText: "验证码识别还没启用。", actionLabel: "去启用" },
  { key: "clock", label: "北京时间已校准", missingText: "北京时间还没校准。", actionLabel: "去校准" },
  { key: "terms", label: "已同意当前条款", missingText: "还没同意当前版本使用条款。", actionLabel: "看条款" },
];

export function normalizeAutoJoinSettings(raw) {
  const src = raw && typeof raw === "object" ? raw : {};
  const limit = Number(src.daily_limit);
  const pts = Number(src.min_points);
  return {
    enabled: !!src.enabled,
    types: normalizeTypeFilter(src.types),
    skip_no_cancel: src.skip_no_cancel === undefined ? true : !!src.skip_no_cancel,
    daily_limit: isFinite(limit) && limit > 0 ? Math.floor(limit) : 0,
    min_points: isFinite(pts) && pts > 0 ? pts : 0,
    confirmed_at: String(src.confirmed_at || ""),
  };
}

export function mergeAutoJoinState(prev, incoming) {
  const base = prev && typeof prev === "object" ? prev : {};
  const st = incoming && incoming.state && typeof incoming.state === "object"
    ? incoming.state
    : (incoming && typeof incoming === "object" ? incoming : {});
  return {
    ok: st.ok !== undefined ? !!st.ok : !!base.ok,
    demo: st.demo !== undefined ? !!st.demo : !!(base.demo || S.demo),
    settings: normalizeAutoJoinSettings(st.settings !== undefined ? st.settings : base.settings),
    missing: Array.isArray(st.missing) ? st.missing.slice() : (Array.isArray(base.missing) ? base.missing.slice() : []),
    feishu: st.feishu !== undefined ? !!st.feishu : !!base.feishu,
    today: st.today !== undefined ? (Number(st.today) || 0) : (Number(base.today) || 0),
    paused: st.paused !== undefined ? !!st.paused : !!base.paused,
    picked: Array.isArray(st.picked) ? st.picked.slice() : (Array.isArray(base.picked) ? base.picked.slice() : []),
    notices: Array.isArray(st.notices) ? st.notices.slice() : (Array.isArray(base.notices) ? base.notices.slice() : []),
    dismissedBanners: Array.isArray(base.dismissedBanners) ? base.dismissedBanners.slice() : [],
    askDropOpen: !!base.askDropOpen && Array.isArray(st.picked) ? (st.picked.length > 0 && !!st.settings && !!st.settings.enabled && !!base.askDropOpen) : false,
    clashChoice: base.clashChoice && typeof base.clashChoice === "object" ? Object.assign({}, base.clashChoice) : {},
    /* 被规则场次顶掉勾选的卡片：activityId → {ruleId, name}，用户重新勾上才清 */
    ruleReplaced: base.ruleReplaced && typeof base.ruleReplaced === "object" ? Object.assign({}, base.ruleReplaced) : {},
    appendPendingId: String(base.appendPendingId || ""),
    /* 一次加入在途与没加进去的原因只存在界面侧，后端状态推送不带，不能随合并丢掉 */
    appendManyPending: String(base.appendManyPending || ""),
    appendSkipped: base.appendSkipped && typeof base.appendSkipped === "object" ? Object.assign({}, base.appendSkipped) : {},
  };
}

export function autoJoinStatusText(aj) {
  const cur = aj && typeof aj === "object" ? aj : {};
  if (cur.demo || S.demo) return "演示模式不会自动加入";
  const cfg = normalizeAutoJoinSettings(cur.settings);
  if (!cfg.enabled) return "没开";
  const pickedLen = Array.isArray(cur.picked) ? cur.picked.length : 0;
  if (pickedLen > 0) return "已开启 · 规则已选 " + pickedLen + " 场，到点自动报";
  return "已开启 · 今天选中 " + (Number(cur.today) || 0) + " 场";
}

export function autoJoinTypeChoices(items, selectedTypes) {
  return availableTypes(items, selectedTypes);
}

export function autoJoinPrereqRows(missing) {
  const miss = new Set(Array.isArray(missing) ? missing : []);
  return PREREQ_ITEMS.slice(0, 3).map((item) => ({
    key: item.key, label: item.label, ok: !miss.has(item.key),
  }));
}

export function autoJoinPrereqBanner(missing) {
  const list = Array.isArray(missing) ? missing : [];
  if (!list.length) return null;
  const first = PREREQ_ITEMS.find((p) => p.key === list[0]) || {
    key: String(list[0]), missingText: "前提条件还没完成。", actionLabel: "去处理",
  };
  return { key: first.key, text: "还差一步：" + first.missingText, actionLabel: first.actionLabel };
}

export function autoJoinConfirmTypesText(types) {
  const list = normalizeTypeFilter(types);
  return list.length ? list.map((t) => "「" + t + "」").join("") : "（还没选类型）";
}

export function pickedById(aj) {
  const map = new Map();
  ((aj && aj.picked) || []).forEach((row) => {
    if (row && row.id) map.set(String(row.id), row);
  });
  return map;
}

/* 举办时段是否重叠：和已报名冲突、计划冲突同一套半开区间比较 */
function timesOverlap(left, right) {
  const ls = toTs(left && left.act_start);
  const le = toTs(left && left.act_end);
  const rs = toTs(right && right.act_start);
  const re = toTs(right && right.act_end);
  return !!(ls && le && rs && re && ls < re && rs < le);
}

export function clashWithPicked(item, aj) {
  if (!item || !item.id) return null;
  const picked = (aj && aj.picked) || [];
  const aid = String(item.id);
  for (let i = 0; i < picked.length; i += 1) {
    const row = picked[i];
    if (!row || String(row.id) === aid) continue;
    const target = S.byId.get(String(row.id)) || row;
    if (timesOverlap(item, target)) return Object.assign({}, row, { name: String(row.name || target.name || row.id) });
  }
  return null;
}

export function unresolvedSelectedPickedClashes(aj) {
  const out = [];
  S.selected.forEach((aid) => {
    const item = S.byId.get(aid);
    if (item && clashWithPicked(item, aj)) out.push(aid);
  });
  return out;
}

/* 草稿里和这条规则通知的活动撞时间的场次：口径与 clashWithPicked 相同（半开区间重叠），
 * 取第一场。横幅正文与「已按规则报」提示共用这一处判断 */
export function selectedClashWithNotice(aj, notice) {
  if (!notice || !notice.activity_id) return null;
  const target = S.byId.get(String(notice.activity_id));
  if (!target) return null;
  const clashes = selectedClashesWith(target);
  return clashes.length ? clashes[0] : null;
}

/* 草稿里和给定活动撞时间的全部场次（id 列表，按 S.selected 顺序） */
export function selectedClashesWith(target) {
  const out = [];
  if (!target) return out;
  S.selected.forEach((aid) => {
    const item = S.byId.get(String(aid));
    if (item && timesOverlap(item, target)) out.push(item);
  });
  return out;
}
