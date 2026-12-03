import { S, findItem } from "../shell/state-store.js";
import { toTs } from "../shell/state-time.js";
/* 电脑睡眠期间到点、没提交过的场次判定（行级「错过了」、睡眠横幅与结果页共用）。
 * 睡眠窗口 S.sleepWindow 由心跳按间隔记账（features/shell/actions-tick.js）。 */
function missedBySleep(item) {
  const win = S.sleepWindow;
  if (!win || !item || item.signed) return false;
  const open = toTs(item.sign_start);
  if (open === null || open < win.from || open > win.to) return false;
  let missed = false;
  S.plan.tasks.forEach((task) => {
    if (String(task.activity_id) !== String(item.id)) return;
    const status = String(task.status || "");
    if (status !== "success" && status !== "already_signed" && !(Number(task.attempts) > 0)) missed = true;
  });
  return missed;
}

/* LS21 睡眠横幅点名的场次：计划里、开放时刻落在睡眠窗口内、没成功也没提交过的那几场。
 * 判据就是 missedBySleep（行级「错过了」同一条）：列表里已经没有这一场时，用任务自带的名字和开放时刻顶上。 */
function sleepMissedNames() {
  const names = [];
  const seen = new Set();
  S.plan.tasks.forEach((task) => {
    const id = String(task.activity_id);
    if (seen.has(id)) return;
    seen.add(id);
    const item = findItem(id) || { id: id, name: task.name, sign_start: task.sign_start, signed: false };
    if (missedBySleep(item)) names.push(String(item.name || task.name || "这一场活动"));
  });
  return names;
}

export { missedBySleep, sleepMissedNames };
