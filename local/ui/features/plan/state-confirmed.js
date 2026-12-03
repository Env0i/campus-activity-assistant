import { businessNowMs } from "../clock/state.js";
export const SIGNED_SYNC_MS = 120000;

export function planConfirmedAt() {
  const ms = businessNowMs();
  return ms == null ? Date.now() : ms;   // 仅用于界面同步窗口；门禁仍由后端裁决
}

