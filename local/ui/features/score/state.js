/* 我的二课状态层：按学期读「学校要求」与「我的目标」，算每类的结论与「还差多少」
 * （不碰 DOM、不发桥接请求）。学校接口不提供任何线，本文件只把 prefs.score_goals
 * 当输入，从不把分数写回任何地方（决策 020：只在这次运行里显示）。 */

export const SCORE_LINE_MAX = 200;
export const SCORE_LINE_ERROR = "填 0 到 200 之间的数，最多一位小数";

/* 分值统一写法：默认一位小数（83.0、+2.0、0.0）；学校给的八类分数整就写整数（8、21）。
 * 读不出的按既有口径落到 0 / 0.0，界面不写 NaN 或空。 */
export function fmt(value, integerIfWhole) {
  const n = Number(value);
  if (!isFinite(n)) return integerIfWhole ? "0" : "0.0";
  const one = Math.round(n * 10) / 10;
  if (integerIfWhole && Number.isInteger(one)) return String(one);
  return one.toFixed(1);
}

/* 存盘值 → 线：越界、非数字、负数一律当没填（不猜用户想要什么） */
function toLine(value) {
  const text = value == null ? "" : String(value).trim();
  if (!text) return null;                       // 留空就是没填，不能当 0 分线
  const n = typeof value === "number" ? value : Number(text);
  if (!isFinite(n) || n < 0 || n > SCORE_LINE_MAX) return null;
  return Math.round(n * 10) / 10;
}

/* 输入框文字 → 线；空串表示「不填」，非法返回 ok=false */
export function parseLine(text) {
  const raw = String(text == null ? "" : text).trim();
  if (!raw) return { ok: true, value: null };
  if (!/^\d+(\.\d)?$/.test(raw)) return { ok: false, value: null };
  const n = Number(raw);
  if (!(n >= 0 && n <= SCORE_LINE_MAX)) return { ok: false, value: null };
  return { ok: true, value: Math.round(n * 10) / 10 };
}

/* 一个学期的条目：学校要求（总分线 + 八类最低分）与我的目标；都没有就返回 null */
function readEntry(raw) {
  if (!raw || typeof raw !== "object") return null;
  const school = readSchool(raw.school);
  const target = toLine(raw.target);
  if (!school && target === null) return null;
  return { school: school, target: target };
}

function readSchool(raw) {
  const total = toLine(raw && raw.total);
  const categories = {};
  const block = raw && raw.categories && typeof raw.categories === "object" ? raw.categories : {};
  Object.keys(block).forEach((key) => {
    const value = toLine(block[key]);
    if (value !== null) categories[key] = value;
  });
  if (total === null && !Object.keys(categories).length) return null;
  return { total: total, categories: categories };
}

/* prefs.score_goals → {byTerm: {学期键: {school, target}}}；形状不对按「都没填」处理 */
export function scoreGoals(prefs) {
  const raw = (prefs && prefs.score_goals) || {};
  const block = raw.by_term && typeof raw.by_term === "object" ? raw.by_term : {};
  const byTerm = {};
  Object.keys(block).forEach((key) => {
    const entry = readEntry(block[key]);
    if (entry) byTerm[key] = entry;
  });
  return { byTerm: byTerm };
}

/* 学期先后：先比学年开头，再比第几学期；认不出的排最前 */
function termRank(term) {
  const m = /^(\d{4})-(\d{4})\s*(.*)$/.exec(String(term || ""));
  if (!m) return [0, 0];
  const order = { "第一学期": 1, "第二学期": 2, "第三学期": 3 };
  return [Number(m[1]), order[(m[3] || "").trim()] || 0];
}

/* 最近一个填过学校要求的学期（不含当前学期），供「带入」用 */
export function latestSchoolTerm(byTerm, except) {
  let best = "";
  let rank = null;
  Object.keys(byTerm).forEach((term) => {
    if (term === except || !byTerm[term].school) return;
    const next = termRank(term);
    if (!rank || next[0] > rank[0] || (next[0] === rank[0] && next[1] > rank[1])) {
      rank = next;
      best = term;
    }
  });
  return best;
}

/* 当前学期要用的学校要求：自己填过就用自己，没填过就带入最近一个填过的；
 * 「我的目标」不带入（这学期没填就是不画）。carriedFrom 是带入来源的学期键。 */
export function goalsFor(prefs, term) {
  const goals = scoreGoals(prefs);
  const key = String(term || "");
  const own = goals.byTerm[key] || null;
  const from = own && own.school ? "" : latestSchoolTerm(goals.byTerm, key);
  return {
    term: key,
    school: own && own.school ? own.school : (from ? goals.byTerm[from].school : null),
    target: own ? own.target : null,
    carriedFrom: from,
  };
}

/* 要保存的值 → 当前学期条目；两样都没填就不写这个键（不存空壳） */
export function goalsPatch(prefs, term, goals) {
  const byTerm = {};
  const existing = scoreGoals(prefs).byTerm;
  Object.keys(existing).forEach((key) => { byTerm[key] = existing[key]; });
  const key = String(term || "");
  const target = goals && goals.target !== undefined ? goals.target : null;
  const school = goals ? goals.school : null;
  if (!school && target === null) delete byTerm[key];
  else byTerm[key] = { school: school, target: target };
  return { by_term: byTerm };
}

/* 学校要求与目标 → 就地编辑用的输入框草稿（一律字符串，空串表示没填） */
export function draftFrom(goals) {
  const school = (goals && goals.school) || { total: null, categories: {} };
  const categories = school.categories || {};
  const draft = { total: school.total === null || school.total === undefined ? "" : fmt(school.total, true),
                  target: goals && goals.target !== null && goals.target !== undefined ? fmt(goals.target, true) : "",
                  cats: {} };
  Object.keys(categories).forEach((key) => { draft.cats[key] = fmt(categories[key], true); });
  return draft;
}

/* 草稿里的学校要求（只读展示用：非法项当没填，不拦预览） */
export function draftSchool(draft) {
  const categories = {};
  const block = (draft && draft.cats) || {};
  Object.keys(block).forEach((key) => {
    const parsed = parseLine(block[key]);
    if (parsed.ok && parsed.value !== null) categories[key] = parsed.value;
  });
  const total = parseLine(draft && draft.total);
  return { total: total.ok ? total.value : null, categories: categories };
}

/* 草稿 → 预览用的目标（编组与已存数据同形） */
export function draftGoals(draft) {
  const school = draftSchool(draft);
  const target = parseLine(draft && draft.target);
  return { school: school, target: target.ok ? target.value : null, carriedFrom: "" };
}

/* 草稿校验：problems 是没填对的输入框名（total / target / 分类 key），ok=false 时保存置灰 */
export function checkDraft(draft) {
  const problems = [];
  const block = (draft && draft.cats) || {};
  Object.keys(block).forEach((key) => { if (!parseLine(block[key]).ok) problems.push(key); });
  if (!parseLine(draft && draft.total).ok) problems.push("total");
  if (!parseLine(draft && draft.target).ok) problems.push("target");
  return { ok: problems.length === 0, problems: problems };
}

/* 草稿 → 要存的值：没填的分类不写键，学校要求与目标都没填就不落这个学期 */
export function goalsFromDraft(draft) {
  const check = checkDraft(draft);
  const school = draftSchool(draft);
  const hasSchool = school.total !== null || Object.keys(school.categories).length > 0;
  return { ok: check.ok, problems: check.problems,
           goals: { school: hasSchool ? school : null, target: parseLine(draft && draft.target).value } };
}

/* 成绩单 + 学校要求与目标 → 八类行、共用刻度与「还差多少」；倍数关系只在这里算 */
export function summarize(report, goals) {
  const categories = (report && report.categories) || [];
  const school = (goals && goals.school) || { total: null, categories: {} };
  const linesOf = school.categories || {};
  const totalLine = school.total === null || school.total === undefined ? null : school.total;
  const target = goals && goals.target !== null && goals.target !== undefined ? goals.target : null;
  const total = Number(report && report.total) || 0;
  /* 满格取总分、学校及格线、我的目标三者最大值再放大一成，和原型的两道刻度对齐 */
  const totalScale = Math.round(Math.max(total, totalLine || 0, target || 0, 1) * 1.1 * 10) / 10;
  const bar = { scale: 30 };
  categories.forEach((row) => { bar.scale = Math.max(bar.scale, Number(row.score) || 0); });
  Object.keys(linesOf).forEach((key) => { bar.scale = Math.max(bar.scale, linesOf[key]); });
  const pct = (value) => Math.min(100, (Number(value) / totalScale) * 100);
  const rows = categories.map((row) => {
    const score = Number(row.score) || 0;
    const key = String(row.key);
    const line = Object.prototype.hasOwnProperty.call(linesOf, key) ? linesOf[key] : null;
    /* 还差截到 0：过线的行不该出现负数，界面只在没过线时写「还差 N」 */
    return { key: key, name: row.name, score: score, line: line, passed: !!row.passed,
             belowLine: line !== null && score < line,
             need: line === null ? 0 : Math.max(0, Math.round((line - score) * 10) / 10),
             pct: bar.scale ? Math.min(100, (score / bar.scale) * 100) : 0,
             tick: line === null ? null : Math.min(100, (line / bar.scale) * 100) };
  });
  const need = (line) => (line === null ? 0 : Math.max(0, Math.round((line - total) * 10) / 10));
  return {
    rows: rows, scale: bar.scale, total: total, totalScale: totalScale,
    totalPct: pct(total), totalLine: totalLine,
    totalTick: totalLine === null ? null : pct(totalLine),
    schoolOver: totalLine === null ? null : total >= totalLine, schoolNeed: need(totalLine),
    target: target, targetTick: target === null ? null : pct(target),
    targetReached: target === null ? null : total >= target, targetNeed: need(target),
    failed: rows.filter((row) => !row.passed).length,
    allPassed: rows.length > 0 && rows.every((row) => row.passed),
  };
}

/* 加减分明细 → 两组条目、各自小计与总数（正负号与分组由视图加） */
export function itemsSummary(items) {
  const bonus = (items && items.bonus) || [];
  const minus = (items && items.minus) || [];
  return { bonus: bonus, minus: minus, bonusSum: sumPoints(bonus), minusSum: sumPoints(minus),
           count: bonus.length + minus.length };
}

function sumPoints(rows) {
  return rows.reduce((acc, row) => acc + (Number(row.points) || 0), 0);
}

/* 可报名四类活动与「我的二课」缺口联动（纯内存投影，不落盘，守决策 020）：
 * 仅在本次运行已查过成绩单时生效；设了最低分按「未达线」算，未设线按学校判定「不合格」算。 */
const SIGNUP_GAP_TYPES = ["思想成长", "实践学习", "就业创业", "宿舍文化"];

export function scoreGaps(scoreState, prefs) {
  const report = scoreState && scoreState.data && scoreState.data.report;
  if (!report || !Array.isArray(report.categories)) {
    return { ready: false, byType: {}, types: [] };
  }
  const term = (scoreState.data && scoreState.data.term) || scoreState.term || "";
  const sum = summarize(report, goalsFor(prefs, term));
  const byName = {};
  sum.rows.forEach((row) => { byName[String(row.name || "").trim()] = row; });
  const byType = {};
  const types = [];
  SIGNUP_GAP_TYPES.forEach((name) => {
    const row = byName[name];
    if (!row) return;
    const short = row.belowLine || (row.line === null && !row.passed);
    if (!short) return;
    byType[name] = {
      name: name,
      need: row.need,
      text: row.need > 0 ? "缺 " + fmt(row.need, true) + " 分" : "补分",
      detail: row.need > 0 ? name + "差 " + fmt(row.need, true) + " 分" : name,
    };
    types.push(name);
  });
  return { ready: true, byType: byType, types: types };
}
