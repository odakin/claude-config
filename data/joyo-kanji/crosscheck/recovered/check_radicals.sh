# 会話記録の Bash の command そのまま (実行 2026-11-29T00:44:19.659Z UTC)。 path は当時のもの = 回す前に読む。
# 公開のため、 同じ command の前半 (別の commit の差分の語の確かめ) を外した。 残りは当時のまま。
S=/private/tmp/claude-501/-Users-odakin-Claude/56ca04d0-8159-49e9-aa5a-8e25651c3062/scratchpad; python3 - <<EOF
import fitz
doc=fitz.open('$S/dl-joyo/joyokanjihyo_20101130.pdf')
n=0
for pi in range(10,161):
    for b in doc[pi].get_text('dict')['blocks']:
        for l in b.get('lines',[]):
            for s in l['spans']:
                if s['bbox'][0]<200 and s['bbox'][1]>=60:
                    n+=sum(1 for c in s['text'] if 0x2E80<=ord(c)<=0x2FDF)
print('radical code points in head+reading columns:',n)
EOF
