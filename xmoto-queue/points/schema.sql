-- Xmoto 車牌集點資料庫（Cloudflare D1）
-- 只存車牌文字、LINE 使用者 ID 與洗車時間，不存任何照片。

CREATE TABLE IF NOT EXISTS members (
  line_user_id TEXT PRIMARY KEY,
  created_at   TEXT NOT NULL
);

-- status: active（已綁定）、pending（車牌已被別人綁定，等店家確認）、removed（已解除）
CREATE TABLE IF NOT EXISTS vehicles (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  plate        TEXT NOT NULL,
  line_user_id TEXT NOT NULL,
  status       TEXT NOT NULL,
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS vehicles_one_active ON vehicles(plate) WHERE status = 'active';
CREATE INDEX IF NOT EXISTS vehicles_user ON vehicles(line_user_id, status);

-- 店內電腦回報的每一次洗車。status: counted（已給點）、unbound（車牌沒綁定）、too_soon（間隔太短不重複給點）
CREATE TABLE IF NOT EXISTS washes (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  event_key    TEXT NOT NULL UNIQUE,
  plate        TEXT NOT NULL,
  washed_at    TEXT NOT NULL,
  source       TEXT NOT NULL,
  line_user_id TEXT,
  status       TEXT NOT NULL,
  created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS washes_plate ON washes(plate, washed_at);

-- 點數帳：每次加減點一筆，餘額 = 加總
CREATE TABLE IF NOT EXISTS ledger (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  line_user_id TEXT NOT NULL,
  delta        INTEGER NOT NULL,
  reason       TEXT NOT NULL,
  wash_id      INTEGER,
  reward_id    INTEGER,
  note         TEXT,
  created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ledger_user ON ledger(line_user_id);

-- 優惠券庫存。code 是 QR Code 內容。status: available、issued、void（過期未發）
CREATE TABLE IF NOT EXISTS coupons (
  code         TEXT PRIMARY KEY,
  valid_from   TEXT NOT NULL,
  valid_to     TEXT NOT NULL,
  image_key    TEXT NOT NULL,
  preview_key  TEXT NOT NULL,
  status       TEXT NOT NULL,
  reward_id    INTEGER,
  view_token   TEXT UNIQUE,
  added_at     TEXT NOT NULL,
  issued_at    TEXT
);
CREATE INDEX IF NOT EXISTS coupons_pick ON coupons(status, valid_to);

-- 兌換紀錄：集滿就建一筆。status: issued（已發券）、waiting（暫時沒有可用的券，補券後自動發）
CREATE TABLE IF NOT EXISTS rewards (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  line_user_id TEXT NOT NULL,
  status       TEXT NOT NULL,
  coupon_code  TEXT,
  created_at   TEXT NOT NULL,
  issued_at    TEXT
);

-- 要傳給客人或店家的 LINE 訊息。沒設定 LINE 權杖或未開啟推播時只記錄（dry_run），不會真的傳出去。
CREATE TABLE IF NOT EXISTS outbox (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  to_user      TEXT NOT NULL,
  messages     TEXT NOT NULL,
  status       TEXT NOT NULL,
  error        TEXT,
  created_at   TEXT NOT NULL,
  sent_at      TEXT
);
