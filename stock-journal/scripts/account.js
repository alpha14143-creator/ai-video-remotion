// 實盤測試的「帳戶」設定：本金、每筆風險、能同時持有幾檔，以及股數和賺賠的算法
// forward.js（收盤評估）、live.js（盤中）、notify.js（通知）都用這裡，網頁顯示的金額和通知一致
//
// 2026-12-11 起重新測試：本金 10 萬
//   - 每筆最多虧 1.5%（1,500 元）：依停損距離算股數
//   - 當沖只能整張（零股不能當沖）：算出來不到 1 張就不做；1 張的錢也要付得起
//   - 短線可以買零股；最多同時持有 5 檔，每檔最多用本金的 1/5（2 萬）；已經持有的股票不重複買
//   - 現金不夠就不進場
// 手續費：國泰證券電子下單 2.8 折、最低 1 元；證交稅：一般 0.3%、當沖 0.15%、ETF 0.1%

const ACCOUNT = {
  START: process.env.TEST_START || '2026-12-11', // 重新開始記錄的第一個交易日（之前的紀錄另外保存，不顯示在網頁上）；TEST_START 只給測試用
  CAPITAL: 100000,
  RISK_PCT: 1.5,
  MAX_SWING: 5,
  FEE_RATE: 0.1425, DISCOUNT: 0.28, MIN_FEE: 1,
  TAX: 0.3, DAY_TAX: 0.15, ETF_TAX: 0.1,
};
ACCOUNT.DAY_MAX_PRICE = ACCOUNT.CAPITAL / 1000; // 當沖要買得起 1 張

const isEtf = (code) => /^00/.test(code);
const riskAmt = () => ACCOUNT.CAPITAL * ACCOUNT.RISK_PCT / 100;
const fee = (amt) => (amt ? Math.max(Math.floor(amt * ACCOUNT.FEE_RATE / 100 * ACCOUNT.DISCOUNT), ACCOUNT.MIN_FEE) : 0);
const taxRate = (type, code) => (isEtf(code) ? ACCOUNT.ETF_TAX : type === 'daytrade' ? ACCOUNT.DAY_TAX : ACCOUNT.TAX);

// 依風險算股數（還沒考慮現金）
function riskQty(type, entry, stop, code) {
  const perShare = Math.abs(entry - stop) + entry * (2 * ACCOUNT.FEE_RATE * ACCOUNT.DISCOUNT + taxRate(type, code)) / 100;
  if (!(perShare > 0) || !(entry > 0)) return 0;
  return Math.floor(riskAmt() / perShare);
}

// 當沖股數：只能整張；cash＝可用的錢
function dayQty(entry, stop, code, cash = ACCOUNT.CAPITAL) {
  const lots = Math.min(Math.floor(riskQty('daytrade', entry, stop, code) / 1000), Math.floor(cash / (entry * 1000)));
  return lots > 0 ? lots * 1000 : 0;
}
// 不能做的原因（給網頁和通知顯示）
function dayQtyReason(entry, stop, code, cash = ACCOUNT.CAPITAL) {
  if (riskQty('daytrade', entry, stop, code) < 1000) return `1 張的風險超過 ${riskAmt().toLocaleString('en-US')} 元`;
  if (cash < entry * 1000) return '現金不夠買 1 張';
  return null;
}

// 短線股數：可以零股；每檔最多用本金的 1/5；1,000 股以上取整張
function swingQty(entry, stop, code, cash = ACCOUNT.CAPITAL) {
  const cap = Math.min(ACCOUNT.CAPITAL / ACCOUNT.MAX_SWING, cash);
  const q = Math.min(riskQty('swing', entry, stop, code), Math.floor(cap / entry));
  return q >= 1000 ? Math.floor(q / 1000) * 1000 : Math.max(q, 0);
}

// 賺賠（元，已扣手續費和證交稅）。exits＝[{px, w}]；還沒出場的部分用 last 估算
function pnl(type, side, code, qty, fill, exits, last) {
  if (!qty || fill == null) return null;
  const done = (exits || []).reduce((s, e) => s + e.px * e.w, 0), w = (exits || []).reduce((s, e) => s + e.w, 0);
  if (w < 1 && last == null) return null;
  const exitPx = done + (1 - w) * (w < 1 ? last : 0);
  const buy = side === 'short' ? exitPx : fill, sell = side === 'short' ? fill : exitPx;
  return Math.round((sell - buy) * qty - fee(fill * qty) - fee(exitPx * qty) - Math.floor(sell * qty * taxRate(type, code) / 100));
}

module.exports = { ACCOUNT, isEtf, riskAmt, fee, riskQty, dayQty, dayQtyReason, swingQty, pnl };
