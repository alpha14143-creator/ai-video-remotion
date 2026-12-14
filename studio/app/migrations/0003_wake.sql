-- 2026-12-14 新增：App 有事才叫醒總監（記錄上次叫醒了哪些待辦）
CREATE TABLE IF NOT EXISTS wake_state (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  fired_keys TEXT NOT NULL DEFAULT '[]',
  fired_at TEXT,
  last_result TEXT
);
