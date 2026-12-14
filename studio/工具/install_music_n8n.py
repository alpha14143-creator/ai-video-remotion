"""把「AI 影片工作室｜配樂／唱跳｜ToAPIs」流程裝進本機 n8n。

只引用 n8n 裡既有認證的編號（ToAPIs 的 Header Auth account、工作室 webhook 密碼），
不讀取、不匯出、不解密任何金鑰。
用法：python install_music_n8n.py [--update]
"""
import json, sqlite3, subprocess, sys, uuid
from pathlib import Path

BASE = Path(__file__).resolve().parent
WF = 'studioMusicV1'
HEADER = {'id': 'studioWebhookHeaderV1', 'name': 'Studio local webhook header'}
TOAPIS = {'id': '7ihWCTYejYMqQjgY', 'name': 'Header Auth account'}
PY = r'C:\Users\User\AppData\Local\Programs\Python\Python311\python.exe'

ENCODE_JS = r"""
const raw = $json.body || $json;
const urls = []; const seen = new Set();
(function walk(o, d) {
  if (d > 7 || !o) return;
  if (Array.isArray(o)) { o.forEach(x => walk(x, d + 1)); return; }
  if (typeof o !== 'object') return;
  for (const [k, v] of Object.entries(o)) {
    if (typeof v === 'string' && /^https:\/\//.test(v) && (k === 'audio_url' || (k === 'url' && !/\.(png|jpe?g|webp|mp4)(\?|$)/i.test(v)) || /\.mp3(\?|$)/i.test(v))) {
      if (!seen.has(v)) { seen.add(v); urls.push(v); }
    } else walk(v, d + 1);
  }
})(raw, 0);
const d = raw.data; const first = Array.isArray(d) ? d[0] : (d || {});
const err = raw.error ? String(raw.error.message || raw.error).slice(0, 200) : '';
const safe = { status: raw.status || first.status || '', task_id: first.task_id || raw.task_id || first.id || raw.id || '', urls: urls.slice(0, 8), error: err };
return [{ json: { job_id: $('ParseJob').first().json.job_id, data_b64: Buffer.from(JSON.stringify(safe)).toString('base64') } }];
"""


def build():
    nodes, connections = [], {}

    def add(name, typ, params, version=1, **kw):
        n = {'id': str(uuid.uuid4()), 'name': name, 'type': 'n8n-nodes-base.' + typ, 'typeVersion': version,
             'position': [len(nodes) % 6 * 240, len(nodes) // 6 * 210], 'parameters': params}
        n.update(kw); nodes.append(n); return n

    def link(a, b, output=0):
        entry = connections.setdefault(a, {'main': []})['main']
        while len(entry) <= output:
            entry.append([])
        entry[output].append({'node': b, 'type': 'main', 'index': 0})

    def condition(name, value):
        return add(name, 'if', {'conditions': {'options': {'caseSensitive': True, 'leftValue': '', 'typeValidation': 'strict', 'version': 2},
                                               'conditions': [{'id': str(uuid.uuid4()), 'leftValue': '={{ ' + value + ' }}', 'rightValue': True,
                                                               'operator': {'type': 'boolean', 'operation': 'true', 'singleValue': True}}],
                                               'combinator': 'and'}, 'options': {}}, 2.2)

    helper = BASE / 'music_job.py'

    def command(name, action, source=False):
        prefix = '"' + PY + '" "' + str(helper) + '" ' + action + ' --job '
        cmd = '={{ ' + json.dumps(prefix) + ' + $json.job_id' + (' + " --data " + $json.data_b64' if source else '') + ' }}'
        return add(name, 'executeCommand', {'command': cmd})

    def parse(name):
        return add(name, 'code', {'jsCode': "const j=JSON.parse($json.stdout); if(j.error) throw new Error('Music helper rejected: '+j.error); return [{json:j}];"}, 2)

    def http(name, method, url, body=False, timeout=60000):
        p = {'method': method, 'url': url, 'authentication': 'genericCredentialType', 'genericAuthType': 'httpHeaderAuth', 'options': {'timeout': timeout}}
        if body:
            p.update(sendBody=True, contentType='raw', rawContentType='application/json', body='={{ JSON.stringify($json.payload) }}')
        return add(name, 'httpRequest', p, 4.5, credentials={'httpHeaderAuth': dict(TOAPIS)}, onError='continueRegularOutput', retryOnFail=False)

    add('StudioWebhook', 'webhook', {'httpMethod': 'POST', 'path': 'studio-music-v1', 'authentication': 'headerAuth', 'responseMode': 'responseNode', 'options': {}},
        2, webhookId=str(uuid.uuid4()), credentials={'httpHeaderAuth': dict(HEADER)})
    add('Gate', 'code', {'jsCode': "const b=$json.body||{}; if(b.action==='ping'||b.action==='price') return [{json:{ping:b.action==='ping',price:b.action==='price'}}]; if(typeof b.job_id!=='string'||!/^[a-f0-9]{32}$/.test(b.job_id)) throw new Error('Invalid job id'); return [{json:{ping:false,price:false,job_id:b.job_id}}];"}, 2)
    condition('IsPing', '$json.ping')
    add('RespondPing', 'respondToWebhook', {'respondWith': 'json', 'responseBody': '={{ {ready:true, workflow:"studioMusicV1", provider:"ToAPIs Suno"} }}', 'options': {}}, 1.4)
    condition('IsPrice', '$json.price')
    http('PriceSuno', 'GET', 'https://toapis.com/v1/pricing?model=suno')
    add('RespondPrice', 'respondToWebhook', {'respondWith': 'json', 'responseBody': '={{ JSON.stringify($json) }}', 'options': {}}, 1.4)
    command('ValidateJob', 'validate'); parse('ParseJob')
    add('RespondAccepted', 'respondToWebhook', {'respondWith': 'json', 'responseBody': '={{ {accepted:true, job_id:$json.job_id, mode:$json.mode} }}', 'options': {}}, 1.4)
    condition('CanSubmit', '$json.can_submit')
    http('SubmitMusicOnce', 'POST', 'https://api.toapis.com/v1/music/generations', body=True, timeout=120000)
    add('EncodeSubmit', 'code', {'jsCode': ENCODE_JS}, 2)
    command('RecordSubmit', 'submission', True); parse('ParseSubmit'); condition('HasTask', '$json.poll')
    add('Wait15Seconds', 'wait', {'amount': 15, 'unit': 'seconds'}, 1.1, webhookId=str(uuid.uuid4()))
    http('PollMusic', 'GET', '={{ $json.poll_url }}')
    add('EncodePoll', 'code', {'jsCode': ENCODE_JS}, 2)
    command('RecordPoll', 'poll', True); parse('ParsePoll'); condition('KeepPolling', '$json.poll')

    for a, b in [('StudioWebhook', 'Gate'), ('Gate', 'IsPing'), ('IsPing', 'RespondPing'), ('IsPrice', 'PriceSuno'), ('PriceSuno', 'RespondPrice'),
                 ('ValidateJob', 'ParseJob'), ('ParseJob', 'RespondAccepted'), ('RespondAccepted', 'CanSubmit'), ('CanSubmit', 'SubmitMusicOnce'),
                 ('SubmitMusicOnce', 'EncodeSubmit'), ('EncodeSubmit', 'RecordSubmit'), ('RecordSubmit', 'ParseSubmit'), ('ParseSubmit', 'HasTask'),
                 ('HasTask', 'Wait15Seconds'), ('Wait15Seconds', 'PollMusic'), ('PollMusic', 'EncodePoll'), ('EncodePoll', 'RecordPoll'),
                 ('RecordPoll', 'ParsePoll'), ('ParsePoll', 'KeepPolling'), ('KeepPolling', 'Wait15Seconds')]:
        link(a, b)
    link('IsPing', 'IsPrice', 1); link('IsPrice', 'ValidateJob', 1)
    return {'id': WF, 'name': 'AI 影片工作室｜配樂／唱跳｜ToAPIs', 'active': False, 'versionId': str(uuid.uuid4()), 'nodes': nodes,
            'connections': connections, 'settings': {'executionOrder': 'v1', 'saveDataErrorExecution': 'all', 'saveDataSuccessExecution': 'all', 'executionTimeout': 1800}}


def main():
    home = Path.home()
    c = sqlite3.connect((home / '.n8n' / 'database.sqlite').as_uri() + '?mode=ro', uri=True)
    updating = bool(c.execute('SELECT count(*) FROM workflow_entity WHERE id=?', (WF,)).fetchone()[0])
    creds = {r[0] for r in c.execute('SELECT id FROM credentials_entity')}
    c.close()
    if updating and '--update' not in sys.argv:
        raise SystemExit('已安裝過；要更新請加 --update')
    missing = [x['id'] for x in (HEADER, TOAPIS) if x['id'] not in creds]
    if missing:
        raise SystemExit('n8n 裡找不到需要的認證：' + ','.join(missing))
    target = BASE / 'music_n8n_workflow.json'
    target.write_text(json.dumps(build(), ensure_ascii=False, indent=2), encoding='utf-8')
    cli = home / 'AppData' / 'Roaming' / 'npm' / 'n8n.cmd'
    for args in [('import:workflow', '--input=' + str(target)), ('publish:workflow', '--id=' + WF)]:
        r = subprocess.run(['cmd.exe', '/d', '/c', str(cli), *args], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
        if r.returncode:
            raise SystemExit('n8n CLI 失敗：' + args[0] + '\n' + (r.stdout + r.stderr)[-800:])
    print(json.dumps({'installed': True, 'workflow_id': WF, 'updated': updating, 'restart_required': True}, ensure_ascii=False))


if __name__ == '__main__':
    main()
