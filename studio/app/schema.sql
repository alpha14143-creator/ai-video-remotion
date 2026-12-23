-- AI 影片工作室 App 資料表
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY,               -- 例：20261214-xmoto-天冷洗車
  series TEXT NOT NULL,              -- 小玥小則 / XMOTO
  title TEXT NOT NULL,
  stage INTEGER NOT NULL DEFAULT 0,  -- 0 需求 1 企劃 2 分鏡 3 美術 4 配音 5 剪輯 6 品管 7 驗收 8 完成
  status TEXT NOT NULL DEFAULT '待接單', -- 待接單 / 進行中 / 等你決定 / 暫停 / 完成 / 取消 / 已刪除（回收桶）
  request_json TEXT,                 -- 需求單內容
  credits TEXT,                      -- 花費摘要（文字）
  created_by TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id TEXT NOT NULL,
  at TEXT NOT NULL,
  actor TEXT NOT NULL,               -- 總監 / 企劃部 … / 老闆
  stage INTEGER,
  kind TEXT NOT NULL,                -- 進度 / 估價 / 問題 / 驗收 / 決定 / 需求
  message TEXT NOT NULL,
  media_json TEXT,                   -- ["projects/<id>/xxx.jpg", ...]
  options_json TEXT,                 -- 需要決定時的選項，例：["同意","不同意"]
  needs_decision INTEGER NOT NULL DEFAULT 0,
  decision TEXT,
  decision_note TEXT,
  decided_by TEXT,
  decided_at TEXT,
  handled INTEGER NOT NULL DEFAULT 0, -- 總監是否已處理老闆的決定
  notified INTEGER NOT NULL DEFAULT 0 -- 是否已寄 Email 通知老闆
);
CREATE INDEX IF NOT EXISTS idx_events_project ON events(project_id, id);
CREATE INDEX IF NOT EXISTS idx_events_pending ON events(needs_decision, decision);
CREATE TABLE IF NOT EXISTS wake_state (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  fired_keys TEXT NOT NULL DEFAULT '[]',
  fired_at TEXT,
  last_result TEXT
);
