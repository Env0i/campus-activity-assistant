import { $ } from "../../shared/dom.js";
import { S } from "../shell/state-store.js";
import { render } from "../shell/actions-render.js";
import { savePrefs } from "../shell/actions-prefs.js";
import { toggleTypeValue } from "./state-types.js";
import { paintTypeFilters } from "./view-types.js";
import { paintChips } from "./view-chips.js";

/* 筛选入口是常驻胶囊条（原型 FilterBar 画板）：胶囊点开各自小菜单，同一时刻只开一个。
 * 菜单容器沿用旧下拉的 id；开合状态由本模块记账（aria-expanded 与 .open 不交给绘制函数，
 * 免得重画时把开着的菜单描述成关着）。 */
const MENUS = { time: "#time", checkin: "#checkin", checkout: "#checkout", types: "#more-types" };
const CAPSULES = { time: "#fc-time", checkin: "#fc-checkin", checkout: "#fc-checkout", types: "#fc-types" };
const CONDITION_DEFAULTS = { time: "all", checkin: "all", checkout: "all", types: [] };
let openKey = null;

export function setFilter(key, value) {
  S.filter[key] = value;
  savePrefs({ filter: Object.assign({}, S.filter) });
  render();
}

function openMenu(key) {
  closeMenu();
  openKey = key;
  const menu = $(MENUS[key]);
  if (key === "types") paintTypeFilters();   /* 类型选项跟着活动列表走：打开时重画，后台刷新后不挂旧选项 */
  menu.hidden = false;
  fitMenuInList(menu);
  const capsule = $(CAPSULES[key]);
  capsule.setAttribute("aria-expanded", "true");
  capsule.classList.add("open");
}

function closeMenu(refocus) {
  if (!openKey) return;
  const menu = $(MENUS[openKey]);
  const capsule = $(CAPSULES[openKey]);
  menu.hidden = true;
  menu.classList.remove("flip");
  capsule.classList.remove("open");
  capsule.setAttribute("aria-expanded", "false");
  openKey = null;
  if (refocus) capsule.focus();
}

/* 菜单不得超出列表区左右边界：右侧放不下的改为右对齐（挂回胶囊右缘） */
function fitMenuInList(menu) {
  const area = $("#timetable").getBoundingClientRect();
  const rect = menu.getBoundingClientRect();
  menu.classList.toggle("flip", rect.right > area.right);
}

function toggleMenu(key) {
  if (openKey === key) closeMenu();
  else openMenu(key);
}

/* 胶囊上的 ×：只把这一项恢复默认。单选菜单顺手收起；类型 × 只清空，菜单留着继续勾 */
function resetCondition(key) {
  setFilter(key, CONDITION_DEFAULTS[key]);
  if (key !== "types") closeMenu();
}

/* 行尾「全部清除」只重置四个筛选条件并写一次偏好；搜索词、状态分段与排序不是筛选，不动 */
function clearConditions() {
  S.filter.time = "all";
  S.filter.checkin = "all";
  S.filter.checkout = "all";
  S.filter.types = [];
  savePrefs({ filter: Object.assign({}, S.filter) });
  render();
  closeMenu();
}

function pickSingle(key) {
  return (event) => {
    const item = event.target.closest("[data-value]");
    if (!item) return;
    setFilter(key, item.dataset.value);
    closeMenu();
  };
}

/* Esc 的逐层关闭里菜单排在详情卡与对话框之前：捕获阶段先收到按键，开着菜单时
 * 关菜单并拦下事件，后面的冒泡链（详情卡、对话框、设置抽屉）不再走。 */
function onDocKeydown(event) {
  if (!openKey) return;
  if (event.key === "Escape") {
    event.preventDefault();
    event.stopPropagation();
    closeMenu(true);
    return;
  }
  if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
  const items = $(MENUS[openKey]).querySelectorAll('[role="menuitemradio"], [role="menuitemcheckbox"]');
  if (!items.length) return;
  event.preventDefault();
  const current = Array.prototype.indexOf.call(items, document.activeElement);
  const step = event.key === "ArrowDown" ? 1 : -1;
  const next = current < 0 ? (event.key === "ArrowUp" ? items.length - 1 : 0)
    : (current + step + items.length) % items.length;
  items[next].focus();
}

/* 点菜单外收起；胶囊和菜单都在自己的胶囊壳里，点它们不算「外面」 */
function onDocClick(event) {
  if (!openKey) return;
  const target = event && event.target;
  const wrap = target && target.closest && target.closest("[data-menu]");
  if (wrap && wrap.dataset.menu === openKey) return;
  closeMenu();
}

export function wireFilters() {
  $("#q").addEventListener("input", (event) => setFilter("q", event.target.value));
  $("#chips").addEventListener("click", (event) => {
    const chip = event.target.closest(".chip");
    if (chip) { setFilter("status", chip.dataset.status); paintChips(); }
  });
  Object.keys(MENUS).forEach((key) => {
    $(CAPSULES[key]).addEventListener("click", () => toggleMenu(key));
    $("#fc-" + key + "-x").addEventListener("click", () => resetCondition(key));
    $(MENUS[key]).addEventListener("click", key === "types" ? (event) => {
      if (event.target.closest("[data-type-clear]")) { setFilter("types", []); return; }
      const item = event.target.closest("[data-type]");
      if (item) setFilter("types", toggleTypeValue(S.filter.types, item.dataset.type));
    } : pickSingle(key));
  });
  $("#fbar-clear").addEventListener("click", clearConditions);
  $("#sort").addEventListener("click", () => setFilter("sort", S.filter.sort === "name" ? "open" : "name"));
  document.addEventListener("keydown", onDocKeydown, true);
  document.addEventListener("click", onDocClick);
}
