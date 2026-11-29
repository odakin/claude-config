#!/usr/bin/env python3
"""Read composed rows of kanji crops with a local Ollama vision model (scratch tool)."""
import base64
import json
import sys
import time
import urllib.request

W = '/private/tmp/claude-501/-Users-odakin-Claude/56ca04d0-8159-49e9-aa5a-8e25651c3062/scratchpad/work'
PORT = open(f'{W}/ollama.port').read().strip()
MODEL = 'qwen2.5vl:7b'
meta = json.load(open(f'{W}/rows.json'))
start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
stop = int(sys.argv[2]) if len(sys.argv) > 2 else len(meta)
out = open(f'{W}/llm_rows.jsonl', 'a')

SCHEMA = {'type': 'object', 'properties': {'chars': {'type': 'array', 'items': {'type': 'string'}}},
          'required': ['chars']}

for name, s, n in meta[start:stop]:
    img = base64.b64encode(open(f'{W}/{name}', 'rb').read()).decode()
    prompt = (f'この画像には漢字が左から右へ {n} 字、 間をあけて並んでいます。 '
              f'それぞれの字を、 画像に見えるとおりに (別の字体の字に置き換えずに)、 '
              f'左から順に 1 字ずつ答えてください。 chars は {n} 個の要素を持つ配列で、 各要素は漢字 1 字です。')
    body = {'model': MODEL, 'stream': False, 'format': SCHEMA, 'options': {'temperature': 0},
            'messages': [{'role': 'user', 'content': prompt, 'images': [img]}]}
    t0 = time.time()
    req = urllib.request.Request(f'http://127.0.0.1:{PORT}/api/chat', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'})
    try:
        resp = json.load(urllib.request.urlopen(req, timeout=600))
        content = resp['message']['content']
        chars = json.loads(content).get('chars')
    except Exception as e:  # keep going; mark undetermined
        chars, content = None, repr(e)
    out.write(json.dumps({'file': name, 'start': s, 'n': n, 'chars': chars, 'raw': content,
                          'sec': round(time.time() - t0, 1)}, ensure_ascii=False) + '\n')
    out.flush()
