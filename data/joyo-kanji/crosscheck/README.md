# 照合の記録 (常用漢字表の TSV を別の経路と突き合わせたときの code と出力)

上の [`../README.md`](../README.md) の「別の経路との照合」 の数の根拠。
**記録であって、 この repo からそのまま回せるものではない** = どの code も、 書いた時の作業用の一時 dir の配置 (PDF は `../dl-joyo/`、 作業の file は同じ dir) と、 その時の絶対 path を持ったまま置いてある。 回すなら作業 dir と PDF の path を直す。 TSV そのものを作り直す道具は [`../extract-joyo-kanji.py`](../extract-joyo-kanji.py) (こちらは回せる)。

## 流れと file

| 段 | code | 出力 |
|---|---|---|
| 本表を文字の層から起こした試作 (repo の `extract-joyo-kanji.py` と同じ TSV を出すことを確かめた) | `scripts/extract_prototype.py` | (出力の entries.json は TSV と同じ中身なので置いていない) |
| 字の画像の位置を集める (字 2,136 + 旧字体 363 + 許容字体 5 = 2,504 字、 亀 の旧字体は文字の層に無いので外す) | `recovered/make_items.sh` | `outputs/items.json` (字・役割・頁・bbox) |
| 1 字ずつの画像を Vision で読む (最初の試み) | `recovered/render_crops.sh` → `scripts/ocr.swift` → `recovered/compare_single_crops.sh` | `outputs/ocr.jsonl` / `outputs/ocr_dis.json` (字の欄の一致 1,864 / 2,136) |
| 10 字ずつ横に並べた画像を作る | `recovered/make_rows.sh` | `outputs/rows.json` (251 行) |
| 並べた画像を Vision で読む | `scripts/ocr.swift` → `recovered/compare_rows_vision.sh` | `outputs/ocr_rows.jsonl` / `outputs/vision_rows.json` (一致 2,291・違う字 83・決まらない 130) |
| 並べた画像を手元の LLM (Ollama の qwen2.5vl:7b、 温度 0、 中立の問い) で読む | `scripts/llm_read.py` | `outputs/llm_rows.jsonl` |
| 2 つの読み手を突き合わせる (NFC で同じなら一致) | `scripts/combine.py` | `outputs/look.json` (どちらも一致しない 29 字) |
| 29 字を PDF の画像と並べた図 / 2 字の拡大 | `scripts/sheet.py` / `recovered/zoom2.sh` | `images/look-00.png` / `images/zoom2.png` |
| 文化庁の代表音訓索引と比べる | `scripts/sakuin_fetch.js` (内蔵 browser の頁の文脈で回した) → `recovered/compare_sakuin.sh` | `outputs/sakuin_kanji.txt` (索引の字の列) / `outputs/mine_first_rle.txt` (TSV の最初の音訓) |
| 数え方の確かめ | `recovered/count_onkun.sh` (音 2,352・訓 2,036) / `recovered/list_compat.sh` (互換漢字 62) / `recovered/check_permitted_notes.sh` (備考の「＝許容字体」 5) / `recovered/check_radicals.sh` (本表の字と音訓の欄の康熙部首の符号 0) | (端末に出した数 = 上の README) |
| 文字の層だけでは決まらなかった字の画像 | — | `images/kame.png` (亀 の旧字体 龜) / `images/ben.png` (弁 の 3 字) / `images/mochi.png` (餅) / `images/shitsu.png` (𠮟) |

`recovered/` の file は会話記録の Bash の command を、 そのまま書き出したもの (各 file の 1 行目に実行の時刻)。 `outputs/` と `images/` は code が file に書いた出力 (会話記録の写しではない)。
`recovered/need_rows.sh` は LLM で読む行を絞れるかを数えたもの (251 行中 202 行 = 絞らずに全部読んだ)。
LLM の問いは 2 通り試した (旧字体のまま答えよと書くと新字体を旧字体で答え、 中立に書くと旧字体を新字体で答えた)。 `llm_rows.jsonl` は中立の問いの全 251 行の読み。
