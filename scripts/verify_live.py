"""Exercise an explicitly disposable local offline demo through real HTTP."""
import json
import time
import uuid
from pathlib import Path

import httpx

base = 'http://127.0.0.1:5173'
client = httpx.Client(base_url=base, timeout=30)
results = []

def check(name, condition):
    results.append({'check': name, 'passed': bool(condition)})
    assert condition, name

check('disposable offline server required', client.get('/version').json().get('version') == 'offline-verification-demo')
check('frontend served', client.get('/').status_code == 200)
check('health proxy JSON', client.get('/health').json()['status'] == 'ok')
check('offline readiness remains honest', client.get('/ready').status_code == 503)
check('legacy chat proxy enforces auth', client.post('/chat', json={'query': 'probe'}).status_code == 401)
check('protected collections reject missing token', client.get('/api/collections').status_code == 401)
client.headers['Authorization'] = 'Bearer local-demo-only-not-a-production-secret'
scope = 'live-' + uuid.uuid4().hex[:8]
other = scope + '-other'
for name in (scope, other):
    check('create ' + name, client.post('/api/collections', json={'id': name}).status_code == 201)
check('immutable config rejects duplicate', client.post('/api/collections', json={'id': scope}).status_code == 409)
check('invalid overlap rejected', client.post('/api/collections', json={'id': 'invalid', 'config': {'chunk_size': 64, 'chunk_overlap': 64}}).status_code == 422)
path = f'/api/collections/{scope}/documents'
content = Path('benchmarks/example-corpus.txt').read_bytes()
upload = client.post(path, files={'file': ('reference.txt', content)})
check('upload and index', upload.status_code == 200 and upload.json()['chunks_stored'] > 0)
doc = upload.json()['document_id']
check('duplicate upload idempotent', client.post(path, files={'file': ('reference.txt', content)}).json()['chunks_stored'] == 0)
for name, data, code in [('../bad.txt', b'text', 400), ('bad.pdf', b'not a pdf', 400), ('bad.exe', b'x', 415)]:
    check('reject ' + name, client.post(path, files={'file': (name, data)}).status_code == code)
stream = client.post('/api/chat/stream', json={'collection_id': scope, 'messages': [{'role': 'user', 'content': 'What is the retention policy?'}]})
events = [json.loads(line[6:]) for line in stream.text.splitlines() if line.startswith('data: ')]
check('stream emits sources, token, done', {e['type'] for e in events} >= {'sources', 'token', 'done'})
check('stream scoped sources', all(s['collection_id'] == scope for e in events if e['type'] == 'sources' for s in e['sources']))
empty = client.post('/api/chat/stream', json={'collection_id': other, 'messages': [{'role': 'user', 'content': 'retention'}]})
check('empty collection cannot retrieve other corpus', 'No evidence in the selected collection' in empty.text)
job = client.post('/api/evaluation/run', json={'collection_id': scope})
check('evaluation accepted', job.status_code == 202)
url = job.json()['status_url']
for _ in range(100):
    state = client.get(url).json()
    if state['status'] not in ('queued', 'running'):
        break
    time.sleep(.1)
check('missing judge scores reported partial', state['status'] == 'partial')
check('missing quality never fabricated', all(v is None for v in state['result']['summary'].values()))
manifest = client.get(url + '/artifacts/manifest.json').json()
check('manifest records selected collection', manifest['collection']['id'] == scope)
check('CSV downloadable', client.get(url + '/artifacts/results.csv').status_code == 200)
check('artifact traversal rejected', client.get(url + '/artifacts/private.env').status_code == 422)
new = client.put(path + '/' + doc, files={'file': ('updated.txt', b'Replacement evidence for verification.')})
check('replace succeeds', new.status_code == 200)
docs = client.get(path).json()['documents']
check('replacement removes stale document', len(docs) == 1 and docs[0]['document_id'] != doc)
check('cross collection deletion rejected', client.delete(f'/api/collections/{other}/documents/' + docs[0]['document_id']).status_code == 404)
check('delete succeeds', client.delete(path + '/' + docs[0]['document_id']).status_code == 200)
check('deleted collection is empty', client.get(path).json()['documents'] == [])
# Leave useful public synthetic data in the default collection for the visible demo.
client.post('/api/collections/default/documents', files={'file': ('example-corpus.txt', content)}).raise_for_status()
Path('.local').mkdir(exist_ok=True)
Path('.local/live-verification.json').write_text(json.dumps({'mode': 'offline workflow verification; no quality scores', 'checks': results, 'run_id': state['run_id']}, indent=2))
print(json.dumps({'passed': len(results), 'run_id': state['run_id'], 'scope': scope}, indent=2))
