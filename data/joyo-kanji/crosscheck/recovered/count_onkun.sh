# 会話記録の Bash の command そのまま (実行 2026-11-29T00:08:57.581Z UTC)。 path は当時のもの = 回す前に読む。
cd /private/tmp/claude-501/-Users-odakin-Claude/56ca04d0-8159-49e9-aa5a-8e25651c3062/scratchpad/work && python3 - <<'EOF'
import json, unicodedata
E=json.load(open('entries.json'))
on=kun=0; other=[]
for e in E:
    for r in e['readings']:
        t=r['r'].split()[0]
        n=unicodedata.name(t[0])
        if 'KATAKANA' in n: on+=1
        elif 'HIRAGANA' in n: kun+=1
        else: other.append(t)
print('on',on,'kun',kun,'total',on+kun,'other',other)
EOF
