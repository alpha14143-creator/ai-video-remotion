// 時間工具：資料庫一律存 UTC ISO 字串；優惠券有效日期以台灣日期（UTC+8）判斷。

export function isoNow(now) {
  return (now ? new Date(now) : new Date()).toISOString();
}

export function taipeiDate(now) {
  const d = new Date((now ? new Date(now) : new Date()).getTime() + 8 * 3600 * 1000);
  return d.toISOString().slice(0, 10);
}

export function minutesBetween(a, b) {
  return Math.abs(new Date(a).getTime() - new Date(b).getTime()) / 60000;
}
