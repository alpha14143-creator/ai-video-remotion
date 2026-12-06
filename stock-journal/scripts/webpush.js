// 網頁推播（Web Push）：不用安裝套件，用 Node.js 內建的加密功能
// 規格：RFC 8291（訊息加密 aes128gcm）、RFC 8292（VAPID 身分驗證）
//
// 通知代碼（GitHub Secrets 的 PUSH_SUBSCRIPTION）由手機的網頁產生，內容：
//   { endpoint, keys: { p256dh, auth }, vapid: { publicKey, privateKey } }
// VAPID 金鑰也是手機產生的，只存在手機和 GitHub Secrets，不會放進程式碼。

const crypto = require('crypto');

const b64u = (buf) => Buffer.from(buf).toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const unb64u = (s) => Buffer.from(String(s).replace(/-/g, '+').replace(/_/g, '/'), 'base64');

// 產生一組新的 VAPID 金鑰（只在第一次設定時用）
function generateVapid() {
  const ecdh = crypto.createECDH('prime256v1');
  ecdh.generateKeys();
  return { publicKey: b64u(ecdh.getPublicKey()), privateKey: b64u(ecdh.getPrivateKey()) };
}

// RFC 8291：用手機的公鑰（p256dh）和 auth 加密訊息
function encrypt(payload, p256dh, auth, { salt = crypto.randomBytes(16), asKeys = null } = {}) {
  const uaPublic = unb64u(p256dh), authSecret = unb64u(auth);
  const ecdh = crypto.createECDH('prime256v1');
  if (asKeys) ecdh.setPrivateKey(asKeys.privateKey); else ecdh.generateKeys();
  const asPublic = ecdh.getPublicKey();
  const shared = ecdh.computeSecret(uaPublic);
  const keyInfo = Buffer.concat([Buffer.from('WebPush: info\0'), uaPublic, asPublic]);
  const ikm = Buffer.from(crypto.hkdfSync('sha256', shared, authSecret, keyInfo, 32));
  const cek = Buffer.from(crypto.hkdfSync('sha256', ikm, salt, Buffer.from('Content-Encoding: aes128gcm\0'), 16));
  const nonce = Buffer.from(crypto.hkdfSync('sha256', ikm, salt, Buffer.from('Content-Encoding: nonce\0'), 12));
  const cipher = crypto.createCipheriv('aes-128-gcm', cek, nonce);
  const body = Buffer.concat([cipher.update(Buffer.concat([Buffer.from(payload), Buffer.from([2])])), cipher.final(), cipher.getAuthTag()]);
  const rs = Buffer.alloc(4); rs.writeUInt32BE(4096);
  return Buffer.concat([salt, rs, Buffer.from([asPublic.length]), asPublic, body]);
}

// RFC 8292：VAPID 簽章（ES256 JWT）
function vapidHeader(endpoint, vapid, subject) {
  const aud = new URL(endpoint).origin;
  const enc = (o) => b64u(Buffer.from(JSON.stringify(o)));
  const unsigned = `${enc({ typ: 'JWT', alg: 'ES256' })}.${enc({ aud, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: subject })}`;
  const pub = unb64u(vapid.publicKey);
  const key = crypto.createPrivateKey({ key: { kty: 'EC', crv: 'P-256', d: vapid.privateKey, x: b64u(pub.subarray(1, 33)), y: b64u(pub.subarray(33, 65)) }, format: 'jwk' });
  const sig = crypto.sign('sha256', Buffer.from(unsigned), { key, dsaEncoding: 'ieee-p1363' });
  return `vapid t=${unsigned}.${b64u(sig)}, k=${vapid.publicKey}`;
}

// 送出一則推播。subscription = 網頁產生的通知代碼
async function send(subscription, message, { ttl = 3600, urgency = 'high' } = {}) {
  const vapid = subscription.vapid;
  if (!vapid || !vapid.privateKey) throw new Error('通知代碼裡沒有金鑰，請在網頁「設定」重新複製通知代碼');
  const body = encrypt(JSON.stringify(message), subscription.keys.p256dh, subscription.keys.auth);
  const r = await fetch(subscription.endpoint, {
    method: 'POST',
    headers: {
      TTL: String(ttl), Urgency: urgency, 'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream',
      Authorization: vapidHeader(subscription.endpoint, vapid, 'https://alpha14143-creator.github.io/ai-video-remotion/stock-journal/'),
    },
    body,
    signal: AbortSignal.timeout(15000),
  });
  if (r.status >= 400) throw new Error(`推播失敗 HTTP ${r.status}：${(await r.text()).slice(0, 200)}`);
  return r.status;
}

module.exports = { b64u, unb64u, generateVapid, encrypt, vapidHeader, send };
