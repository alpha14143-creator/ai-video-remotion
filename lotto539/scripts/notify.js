// 今彩539 手機推播：中午更新開獎後，通知昨晚（或上一期）的開獎號碼和下一期參考號碼
// 用法：node lotto539/scripts/notify.js        （DRY_RUN=1 只顯示內容不送出）
// 共用台股助手的手機通知設定（GitHub Secrets 的 PUSH_SUBSCRIPTION）
// 同一期只通知一次：記在 stock-data 分支的 latest/notified.json（和台股助手同一個檔）

const fs = require('fs');
const path = require('path');
const C = require('../core.js');
const W = require('../../stock-journal/scripts/webpush.js');

const TRACK = process.env.TRACK_DIR || path.join(__dirname, '..', '..', 'track');
const SENT_FILE = path.join(TRACK, 'latest', 'notified.json');
const URL = 'https://alpha14143-creator.github.io/ai-video-remotion/lotto539/';
const WEEK = '日一二三四五六';
const two = (n) => String(n).padStart(2, '0');
const md = (ds) => { const d = new Date(`${ds}T12:00:00Z`); return `${+ds.slice(5, 7)}/${+ds.slice(8, 10)}（${WEEK[d.getUTCDay()]}）`; };
const nextDraw = (ds) => { const d = new Date(`${ds}T12:00:00Z`); do d.setUTCDate(d.getUTCDate() + 1); while (d.getUTCDay() === 0); return d.toISOString().slice(0, 10); };
const readJson = (f) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch { return null; } };

function message(draws, todayTpe) {
  const last = draws[draws.length - 1], next = nextDraw(last.date);
  // 方法選出一樣的號碼就合併成一行（例如冷號和遺漏回補常常一樣）
  const lines = [];
  for (const p of C.nextPicks(draws)) {
    const nums = p.picks.map(two).join(' '), short = p.name.replace(/（.*）/, '');
    const same = lines.find((l) => l.nums === nums);
    if (same) same.names.push(short); else lines.push({ names: [short], nums });
  }
  return {
    title: `🎱 539 ${md(last.date)}開獎：${last.n.map(two).join(' ')}`,
    body: `${next === todayTpe ? '今晚' : ''} ${md(next)}參考號碼：\n` + lines.map((l) => `${l.names.join('／')}：${l.nums}`).join('\n') +
      '\n（歷史實測跟隨機選號一樣，僅供參考）',
    key: `${last.date}|lotto539`,
  };
}

async function main() {
  const draws = readJson(path.join(__dirname, '..', 'data', 'draws.json')).draws;
  const today = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10);
  const msg = message(draws, today);
  const sent = readJson(SENT_FILE) || {};
  console.log(`${msg.title}\n${msg.body}`);
  if (sent[msg.key]) { console.log('這一期已經通知過，不再通知'); return; }
  if (process.env.DRY_RUN) return;

  const subs = [];
  for (const name of ['PUSH_SUBSCRIPTION', 'PUSH_SUBSCRIPTION_2', 'PUSH_SUBSCRIPTION_3']) {
    const v = (process.env[name] || '').trim();
    if (!v) continue;
    try { const j = JSON.parse(v); subs.push(...(Array.isArray(j) ? j : [j])); } catch (e) { console.log(`${name} 格式不對：${e.message}`); }
  }
  if (!subs.length) { console.log('還沒設定 PUSH_SUBSCRIPTION，跳過通知'); return; }
  let ok = 0;
  for (const s of subs) {
    try { await W.send(s, { title: msg.title, body: msg.body, url: URL, tag: 'lotto539' }); ok++; } catch (e) { console.log(e.message); }
  }
  console.log(`已送出通知 ${ok}／${subs.length} 支手機`);
  if (!ok) { process.exitCode = 1; return; }
  sent[msg.key] = new Date().toISOString();
  if (fs.existsSync(TRACK)) { fs.mkdirSync(path.dirname(SENT_FILE), { recursive: true }); fs.writeFileSync(SENT_FILE, JSON.stringify(sent, null, 1)); }
}

if (require.main === module) main().catch((e) => { console.error('539 通知失敗（不影響其他功能）：', e.message); process.exitCode = 1; });
module.exports = { message, nextDraw };
