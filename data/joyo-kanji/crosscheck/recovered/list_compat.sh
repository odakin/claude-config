# 会話記録の Bash の command そのまま (実行 2026-11-29T00:15:05.461Z UTC)。 path は当時のもの = 回す前に読む。 (公開のため home の絶対 path を ~ に書き換えた = python の open に渡る所は expanduser が要る)
cd ~/Claude/claude-config/data/joyo-kanji && python3 - <<'EOF'
import csv, unicodedata
rows=list(csv.DictReader(open('joyo-kanji-2010.tsv',encoding='utf-8'),delimiter='\t'))
compat=[(r['number'],r['kanji'],c) for r in rows for c in r['traditional'].split(';') if c and 0xF900<=ord(c)<=0xFAFF]
print(len(compat))
print(' '.join(f"{k}({c} U+{ord(c):04X})" for n,k,c in compat))
nonbmp=[(r['number'],r['kanji']) for r in rows if ord(r['kanji'])>0xFFFF]
print('non-BMP heads',nonbmp)
ext=[(r['kanji'],c,hex(ord(c))) for r in rows for c in r['traditional'].split(';') if c and (0x3400<=ord(c)<=0x4DBF or ord(c)>0xFFFF)]
print('ext traditional',ext)
EOF
