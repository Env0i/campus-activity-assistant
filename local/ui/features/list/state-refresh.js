export const AUTO_REFRESH_INTERVAL_MS = 600000;   /* 距上一次列表刷新满 10 分钟才刷 */
export const AUTO_REFRESH_CHECK_MS = 30000;       /* 每 30 秒看一眼条件 */
export const AUTO_REFRESH_GUARD_S = 300;          /* 计划场次离开放不到 5 分钟，不碰学校接口 */
export const AUTO_REFRESH_NOTE_AFTER = 3;         /* 连续 3 次后台失败才写一条运行记录 */
/* attemptMono：上一次刷新（手动或后台，成功与否）发出的单调时刻；
 * fails：连续后台失败次数；okLabel：最近一次列表成功的北京时间 HH:MM */
export const autoRefreshState = { attemptMono: 0, fails: 0, okLabel: "" };
