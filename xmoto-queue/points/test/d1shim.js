// 用 Node 內建 SQLite 模擬 Cloudflare D1 的 API，只給測試用
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";

export function makeDb() {
  const raw = new DatabaseSync(":memory:");
  raw.exec(readFileSync(new URL("../schema.sql", import.meta.url), "utf8"));
  const prepare = (sql) => {
    let args = [];
    const stmt = {
      bind: (...a) => { args = a.map((v) => (v === undefined ? null : v)); return stmt; },
      first: async () => raw.prepare(sql).get(...args) ?? null,
      all: async () => ({ results: raw.prepare(sql).all(...args) }),
      run: async () => {
        const r = raw.prepare(sql).run(...args);
        return { meta: { changes: Number(r.changes), last_row_id: Number(r.lastInsertRowid) } };
      },
    };
    return stmt;
  };
  return { prepare, raw };
}
