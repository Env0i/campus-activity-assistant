import { S } from "./state-store.js";
import { $ } from "../../shared/dom.js";
/* 状态详情卡共用件：卡片顶边三角与页脚提示（北京时间 / 登录 / 手机三张卡同一条规则）。
 * 单独成模块，免得时间卡与状态卡互相 import。 */
/* 卡片顶边的小三角（样式 .pop-card::before 画）：对准触发按钮中心，横向夹在 [18, 卡宽−18]。
 * 卡片自己是滚动容器，负坐标的绝对定位子元素会被裁掉，所以三角用 position:fixed 画、
 * --caret-x/--caret-y 都是视口坐标：先在卡内夹好横向落点，再加上卡片左边写进去
 * （fixed 元素的 left 按视口消费，写卡内坐标会整体左移一个卡片左边距）；
 * 纵坐标 = 卡顶 − 6（方片转 45° 后中心正好压在卡顶边上，下半片藏在深色头后面）。
 * 沙箱的 style 是普通对象，没有 setProperty，退回按名赋值；宽度不足 720 画不画由样式管。 */
function paintCardCaret(pop, button) {
  if (!pop.getBoundingClientRect || !button.getBoundingClientRect) return;
  const b = button.getBoundingClientRect();
  const p = pop.getBoundingClientRect();
  const inCard = Math.max(18, Math.min(pop.offsetWidth - 18, (b.left + b.width / 2) - p.left));
  const top = parseFloat(pop.style.top) || p.top;
  const write = (name, value) => {
    if (typeof pop.style.setProperty === "function") pop.style.setProperty(name, value);
    else pop.style[name] = value;
  };
  write("--caret-x", Math.round(p.left + inCard) + "px");
  write("--caret-y", Math.round(top - 6) + "px");
}

/* 页脚提示随开合方式换词：悬停打开提醒「点一下可以固定」，固定后提醒「Esc 关闭」。
 * 三张卡同一来源（S.statusCard.pinned，时间卡也挂在它上面），收着时全部清空。 */
function paintStatusCardHint() {
  const text = S.statusCard ? (S.statusCard.pinned ? "Esc 关闭" : "点一下可以固定") : "";
  ["#clock-pop-hint", "#login-pop-hint", "#phone-pop-hint"].forEach((sel) => {
    const cell = $(sel);
    if (cell) cell.textContent = text;
  });
}

export { paintCardCaret, paintStatusCardHint };
