"""AI 影片工作室：ToAPIs（Suno）配樂／唱跳工單。

兩種用途：
1. 總監使用（建立工單、交給 n8n、看狀態）：
     python music_job.py create --kind 配樂 --project <專案id> --prompt "..." [--mode validate|production --approval <App事件id>]
     python music_job.py create --kind 唱跳 --project <專案id> --title "..." --style "..." --lyrics-file 歌詞.txt --vocal f
     python music_job.py send <job_id>      # 交給 n8n（同一張工單只會被接受一次）
     python music_job.py status <job_id>
     python music_job.py ping | price        # 測試 n8n 連線／查 ToAPIs 價格（不花錢）
2. n8n Execute Command 使用：validate / submission / poll（--job <id> --data <base64 JSON>）。

安全：本程式不讀 ToAPIs 金鑰（金鑰只在 n8n 認證裡）；n8n webhook 密碼由程式從加密檔自行讀取，不印出。
付費生成只在 manifest 為 production、且附上老闆在 App 按「同意」的事件編號時才會送出；每張工單只送一次，不自動重送。
"""
from __future__ import annotations
import argparse, base64, datetime, json, os, re, secrets, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path.home() / '.n8n-files' / 'StudioMusicJobs'
SUBMIT_URL = 'https://api.toapis.com/v1/music/generations'
POLL_URL = 'https://api.toapis.com/v1/music/tasks/'
WEBHOOK = 'http://127.0.0.1:5678/webhook/studio-music-v1'
TOKEN_FILE = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'ScriptMaterialStudio' / 'n8n_token.dpapi'
BRIDGE_DIR = Path.home() / 'Desktop' / '自動化製作影片' / '工具' / '腳本素材工作台'
ASSET_MUSIC = Path.home() / 'Desktop' / '自動化製作影片' / '資產庫' / '02_背景音樂'
DEFAULT_OUT = {'bgm': ASSET_MUSIC / 'AI配樂', 'song': ASSET_MUSIC / 'AI唱跳'}
KINDS = {'配樂': 'bgm', '唱跳': 'song', 'bgm': 'bgm', 'song': 'song'}
MAX_POLLS = 60          # 15 秒一次，約 15 分鐘
MAX_DOWNLOAD = 60 * 1024 * 1024


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def atomic_json(path: Path, data):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, path)


def folder(job_id: str, root: Path = None) -> Path:
    if not isinstance(job_id, str) or not re.fullmatch('[a-f0-9]{32}', job_id):
        raise ValueError('Invalid job identifier')
    p = (root or ROOT) / job_id
    if not p.is_dir():
        raise ValueError('Unknown job')
    return p


def load_status(p: Path):
    f = p / 'status.json'
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}


def state(p: Path, **changes):
    data = load_status(p)
    data.update(changes, updated_at=now())
    atomic_json(p / 'status.json', data)
    return data


# ---------- 工單內容檢查與付費請求內容 ----------

def build_payload(m: dict) -> dict:
    kind = m.get('kind')
    if kind == 'bgm':
        prompt = (m.get('prompt') or '').strip()
        if not prompt or len(prompt) > 500:
            raise ValueError('配樂描述需 1～500 字')
        payload = {'model': 'suno', 'custom': False, 'instrumental': True, 'prompt': prompt}
    elif kind == 'song':
        lyrics = (m.get('lyrics') or '').strip()
        title = (m.get('title') or '').strip()
        style = (m.get('style') or '').strip()
        if not lyrics or len(lyrics) > 3000:
            raise ValueError('歌詞需 1～3000 字')
        if not title or len(title) > 80:
            raise ValueError('歌名需 1～80 字')
        if not style or len(style) > 1000:
            raise ValueError('曲風需 1～1000 字')
        payload = {'model': 'suno', 'custom': True, 'instrumental': False,
                   'prompt': lyrics, 'title': title, 'style': style}
        if m.get('vocal_gender') in ('m', 'f'):
            payload['vocal_gender'] = m['vocal_gender']
    else:
        raise ValueError('Invalid kind')
    neg = (m.get('negative_tags') or '').strip()
    if neg:
        if len(neg) > 200:
            raise ValueError('排除風格最多 200 字')
        payload['negative_tags'] = neg
    if m.get('version'):
        if not re.fullmatch('v[0-9.]{1,4}', m['version']):
            raise ValueError('Invalid version')
        payload['version'] = m['version']
    return payload


def validate(job_id, root=None):
    p = folder(job_id, root)
    m = json.loads((p / 'manifest.json').read_text(encoding='utf-8'))
    if m.get('job_id') != job_id or m.get('mode') not in ('validate', 'production'):
        raise ValueError('Invalid manifest')
    if not re.fullmatch(r'[0-9A-Za-z_-]{3,60}', m.get('project', '')):
        raise ValueError('Invalid project')
    if m['mode'] == 'production' and not (m.get('approved') is True and re.fullmatch(r'[0-9]{1,12}', str(m.get('approval_event', '')))):
        raise ValueError('Production job needs boss approval event')
    payload = build_payload(m)
    try:
        with (p / 'n8n.lock').open('x') as f:
            f.write(now())
    except FileExistsError:
        raise ValueError('Job already accepted; do not resubmit') from None
    atomic_json(p / 'provider_request.json', payload)
    status = 'validated' if m['mode'] == 'validate' else 'submission_started'
    state(p, job_id=job_id, status=status, mode=m['mode'], kind=m['kind'])
    return {'job_id': job_id, 'mode': m['mode'], 'can_submit': m['mode'] == 'production', 'payload': payload}


def record_submission(job_id, data, root=None):
    p = folder(job_id, root)
    task = data.get('task_id') if isinstance(data, dict) else None
    if not isinstance(task, str) or not re.fullmatch('[A-Za-z0-9_-]{3,160}', task):
        state(p, status='submission_unknown', error=str(data.get('error', ''))[:200] if isinstance(data, dict) else '',
              message='未取得任務編號，請到 ToAPIs 後台核對；不會自動重送。')
        return {'job_id': job_id, 'poll': False}
    state(p, status='submitted', task_id=task, poll_count=0)
    return {'job_id': job_id, 'poll': True, 'poll_url': POLL_URL + task}


def download(url: str, dest: Path):
    req = urllib.request.Request(url, headers={'User-Agent': 'studio-music/1.0'})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, 'wb') as f:
        total = 0
        while chunk := r.read(1024 * 256):
            total += len(chunk)
            if total > MAX_DOWNLOAD:
                raise ValueError('File too large')
            f.write(chunk)
    if total < 10_000:
        raise ValueError('File too small')
    return total


def safe_name(text: str) -> str:
    text = re.sub(r'[\\/:*?"<>|\r\n\t]+', '_', text or '').strip(' ._')
    return text[:40] or 'music'


def record_poll(job_id, data, root=None, fetch=download):
    p = folder(job_id, root)
    s = load_status(p)
    count = int(s.get('poll_count', 0)) + 1
    status = str(data.get('status', '')).lower() if isinstance(data, dict) else ''
    if status in ('failed', 'cancelled', 'canceled', 'expired', 'error'):
        state(p, status='generation_failed', poll_count=count, error=str(data.get('error', ''))[:200],
              message='音樂平台回報生成失敗；不會自動重做。')
        return {'job_id': job_id, 'poll': False}
    if status in ('completed', 'succeeded', 'success'):
        urls = [u for u in (data.get('urls') or []) if isinstance(u, str) and urllib.parse.urlsplit(u).scheme == 'https']
        if not urls:
            state(p, status='needs_attention', poll_count=count, message='已完成但沒有音檔網址；請到 ToAPIs 後台下載，勿重送。')
            return {'job_id': job_id, 'poll': False}
        m = json.loads((p / 'manifest.json').read_text(encoding='utf-8'))
        out = Path(m.get('output_dir') or DEFAULT_OUT[m['kind']])
        out.mkdir(parents=True, exist_ok=True)
        base = f"{m['project']}_{'配樂' if m['kind'] == 'bgm' else '唱跳'}_{safe_name(m.get('title') or m.get('label') or '')}"
        files, errors = [], []
        for i, url in enumerate(urls[:4], 1):
            dest = p / f'candidate_{i}.mp3'
            try:
                fetch(url, dest)
            except Exception as e:  # 單一候選下載失敗不影響其他
                errors.append(type(e).__name__)
                continue
            final = out / f'{base}_{job_id[:6]}_{i}.mp3'
            final.write_bytes(dest.read_bytes())
            files.append(str(final))
        atomic_json(p / 'download_source.json', {'urls': urls})
        if not files:
            state(p, status='download_failed', poll_count=count, message='音樂已生成但下載失敗；可重試下載，不需重新生成。')
            return {'job_id': job_id, 'poll': False}
        state(p, status='succeeded', poll_count=count, files=files, download_errors=errors, message='')
        return {'job_id': job_id, 'poll': False, 'status': 'succeeded', 'files': files}
    if count >= MAX_POLLS:
        state(p, status='polling_stopped', poll_count=count, message='已達查詢上限；任務可能仍在平台執行，請勿重送。')
        return {'job_id': job_id, 'poll': False}
    state(p, status='generating', poll_count=count, provider_status=status)
    return {'job_id': job_id, 'poll': True, 'poll_url': POLL_URL + s['task_id']}


def retry_download(job_id, root=None):
    p = folder(job_id, root)
    src = p / 'download_source.json'
    if not src.is_file():
        raise ValueError('沒有已完成的音檔網址，不可重新生成。')
    s = load_status(p)
    state(p, poll_count=max(0, int(s.get('poll_count', 1)) - 1))
    return record_poll(job_id, {'status': 'completed', 'urls': json.loads(src.read_text(encoding='utf-8'))['urls']}, root)


# ---------- 總監用 ----------

def create(args, root=None):
    root = root or ROOT
    kind = KINDS.get(args.kind)
    if not kind:
        raise ValueError('種類只能是 配樂 或 唱跳')
    lyrics = Path(args.lyrics_file).read_text(encoding='utf-8') if args.lyrics_file else (args.lyrics or '')
    m = {'kind': kind, 'project': args.project, 'mode': args.mode, 'prompt': args.prompt or '', 'title': args.title or '',
         'style': args.style or '', 'lyrics': lyrics, 'vocal_gender': args.vocal or '', 'negative_tags': args.negative or '',
         'version': args.version or '', 'label': args.label or '', 'output_dir': args.out or '', 'created_at': now()}
    if args.mode == 'production':
        if not args.approval:
            raise ValueError('正式生成要附上老闆在 App 按同意的事件編號（--approval）')
        m.update(approved=True, approval_event=str(args.approval))
    build_payload(m)  # 先檢查，錯就不建立
    job_id = secrets.token_hex(16)
    p = root / job_id
    p.mkdir(parents=True)
    m['job_id'] = job_id
    atomic_json(p / 'manifest.json', m)
    state(p, job_id=job_id, status='created', mode=args.mode, kind=kind)
    return {'job_id': job_id, 'folder': str(p), 'mode': args.mode, 'kind': args.kind}


def token():
    sys.path.insert(0, str(BRIDGE_DIR))
    from ai_client import secure_blob  # 腳本素材工作台既有的 DPAPI 工具
    return secure_blob(TOKEN_FILE.read_bytes(), True).decode('utf-8')


def call_webhook(body: dict):
    req = urllib.request.Request(WEBHOOK, data=json.dumps(body).encode(), method='POST',
                                 headers={'Content-Type': 'application/json', 'X-Studio-Token': token()})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as e:
        return {'accepted': False, 'http': e.code,
                'message': 'n8n 拒絕這張工單：可能已送過（不會重送）或內容不合格；請看 status 與 n8n 執行紀錄。'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('action', choices=['create', 'send', 'status', 'ping', 'price', 'retry-download',
                                       'validate', 'submission', 'poll'])
    ap.add_argument('job', nargs='?')
    ap.add_argument('--job', dest='job_opt')
    ap.add_argument('--data', default='e30=')
    ap.add_argument('--kind'); ap.add_argument('--project'); ap.add_argument('--mode', default='validate', choices=['validate', 'production'])
    ap.add_argument('--approval'); ap.add_argument('--prompt'); ap.add_argument('--title'); ap.add_argument('--style')
    ap.add_argument('--lyrics'); ap.add_argument('--lyrics-file'); ap.add_argument('--vocal', choices=['m', 'f'])
    ap.add_argument('--negative'); ap.add_argument('--version'); ap.add_argument('--label'); ap.add_argument('--out')
    a = ap.parse_args()
    job = a.job_opt or a.job
    if a.action in ('validate', 'submission', 'poll'):
        try:
            data = json.loads(base64.b64decode(a.data, validate=True))
            r = validate(job) if a.action == 'validate' else {'submission': record_submission, 'poll': record_poll}[a.action](job, data)
            print(json.dumps(r, ensure_ascii=True))
        except Exception as e:
            try:
                if a.action != 'validate':
                    state(folder(job), status='needs_attention', message=type(e).__name__ + '；請看 n8n 執行紀錄，勿重複送出。')
            except Exception:
                pass
            print(json.dumps({'job_id': job, 'error': type(e).__name__, 'can_submit': False, 'poll': False}))
            raise SystemExit(1)
        return
    if a.action == 'create':
        r = create(a)
    elif a.action == 'send':
        folder(job)
        r = call_webhook({'job_id': job})
    elif a.action == 'status':
        r = load_status(folder(job))
    elif a.action == 'retry-download':
        r = retry_download(job)
    else:
        r = call_webhook({'action': a.action})
    print(json.dumps(r, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
