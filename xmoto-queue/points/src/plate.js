// 車牌格式整理：全形轉半形、去掉空白與橫線、轉大寫。
// 台灣機車車牌是 5～7 個英數字（例如 ABC-1234、123-ABC、MAB-123），至少要有 2 個數字。

export function normalizePlate(input) {
  if (typeof input !== "string") return null;
  const s = input.normalize("NFKC").toUpperCase().replace(/[\s\-_.・·]/g, "");
  if (!/^[A-Z0-9]{5,7}$/.test(s)) return null;
  if ((s.match(/[0-9]/g) || []).length < 2) return null;
  return s;
}

// 顯示用：在英文和數字交界處加橫線，例如 ABC1234 → ABC-1234
export function displayPlate(plate) {
  const m = /^([A-Z]+)([0-9]+)$/.exec(plate) || /^([0-9]+)([A-Z]+)$/.exec(plate);
  return m ? `${m[1]}-${m[2]}` : plate;
}

// 客人輸入的文字裡找車牌，例如「綁定 abc-1234」「集點ABC1234」
export function findPlateInText(text) {
  if (typeof text !== "string") return null;
  const t = text.normalize("NFKC").toUpperCase();
  const candidates = t.match(/[A-Z0-9][A-Z0-9\s\-]{3,9}[A-Z0-9]/g) || [];
  for (const c of candidates) {
    const p = normalizePlate(c);
    if (p) return p;
  }
  return null;
}
