#!/usr/bin/env python3
"""回覆送出前檢查：這一輪回覆如果有整句英文，就擋下來要求改用繁體中文重寫。

Claude Code 的 Stop hook。只讀這次對話的紀錄檔，不呼叫任何 AI，不花額度。
不算英文的：程式碼區塊、`行內程式碼`、網址、檔案路徑、表格裡夾著中文的列。
同一輪只擋一次（stop_hook_active），避免一直重寫。
"""
import json
import re
import sys

CJK = re.compile(r'[㐀-鿿豈-﫿　-〿＀-￯]')
WORD = re.compile(r"[A-Za-z][A-Za-z'’-]*")


def turn_text(path):
    """取出最後一則使用者訊息之後，助理說的所有文字。"""
    texts = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            msg = e.get('message') or {}
            content = msg.get('content')
            if e.get('type') == 'user':
                if isinstance(content, str) or (isinstance(content, list) and any(
                        isinstance(c, dict) and c.get('type') == 'text' for c in content)):
                    if not e.get('isMeta') and not e.get('isCompactSummary'):
                        texts = []
            elif e.get('type') == 'assistant' and isinstance(content, list):
                texts += [c.get('text', '') for c in content if isinstance(c, dict) and c.get('type') == 'text']
    return '\n'.join(texts)


def english_lines(text):
    text = re.sub(r'```.*?```', ' ', text, flags=re.S)
    text = re.sub(r'`[^`\n]*`', ' ', text)
    text = re.sub(r'https?://\S+', ' ', text)
    text = re.sub(r'[A-Za-z]:\\\S+|(?:/[\w.\-]+){2,}', ' ', text)
    bad = []
    for line in text.splitlines():
        s = line.strip()
        if not s or CJK.search(s):
            continue
        if len(WORD.findall(s)) >= 6:
            bad.append(s[:80])
    return bad


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return
    if data.get('stop_hook_active') or not data.get('transcript_path'):
        return
    try:
        bad = english_lines(turn_text(data['transcript_path']))
    except OSError:
        return
    if bad:
        print(json.dumps({
            'decision': 'block',
            'reason': '這一輪回覆有整句英文（例如：「' + bad[0] + '」）。使用者規定全程用繁體中文。'
                      '請把剛才的回覆用繁體中文完整重寫一次再送出（專有名詞、程式碼、檔名可保留英文），'
                      '不要解釋這個檢查。',
        }, ensure_ascii=False))


if __name__ == '__main__':
    main()
