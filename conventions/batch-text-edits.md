<!-- doc-meta
when: 同一 file に 3 箇所以上の text 置換をまとめて当てるとき (= Edit tool を N 回叩く代わりに script で一括適用するとき) + 編集 tool で source に `\uXXXX` の escape を書くとき (#tool-arg-unicode-escape) + TeX の数式に macro を正規表現で一括挿入するとき (#regex-into-label-keys) + 新しい file を Write で作るとき (#write-overwrites-unread-file) + 役・用語の名を何本もの repo で一括で言い直すとき (#display-rename-keeps-match-keys)
category: infra
summary: plain-text source への一括置換 script の契約 (= (old, new) pair 列 + 各 old は正確に 1 回 match の assert + read→全 assert→全 replace→単一 write) と、 実測した失敗モードの番号つきの一覧 (主なもの = assert の verdict は下流の compile/commit に伝わらない / count==1 は match の一意性を保証するが span の十分性は保証しない = 複数行段落の先頭行だけ置換して新旧両方が印字 / 目視で同じでも trailing space で不一致 / count==0 は typo でなく並行編集による適用済みでもありうる / 1 回一致は prefix 形の key (path・識別子) を守らない = 長い別物の先頭に 1 回だけ一致して誤置換、 終端の区切りまで含めるか構文解析した単位で置換 / 挿入型の pair (new が old を含む) は再実行しても count==1 のまま通って二重に入る = 適用済み検査を足す / TARGET が symlink だと test 用の写しは link 越しに実体へ書き、 一時 file + os.replace は link を普通の file に置き換える = 先に実体の path へ解決する / macOS 付属の python 3.9 は 1023 byte を超える多バイト行を source として読めず Non-UTF-8 の SyntaxError で落ちる = 長い文面は別 file に置いて読む / 計算で作った old 〔slice〕 は終点の anchor が前にも在ると空になり `replace('', new)` が全文字の間に挿入して file が数百倍に膨れる = 終点は始点より後ろで探し、 計算した old にも assert old and count==1、 書いた後に行数の桁を見る、 commit gate = scripts/check-degenerate-text.py。 数式の鍵・目印の名・期待の数・表示の名の言い直し・同じ位置の足しと消しは本文)。 機械化 = scripts/apply-text-pairs.py)
-->
# Batch text surgery — 一括置換 script の契約と失敗モード

同じ file の複数箇所を `(old, new)` の pair 列で一括置換するときの規約。 対象は plain-text source (`.tex` / `.md` / `.py` / `.yaml` 等) 全般。 核心 = **各 old は file 中に正確に 1 回だけ match する**という契約を、 適用前に全件検査してから初めて書く。

## <a id="batch-text-contract"></a>pattern と契約

```python
txt = open(path, encoding="utf-8").read()
for old, new in pairs:
    n = txt.count(old)
    assert n == 1, f"MATCH {n}: {old[:60]!r}"
    txt = txt.replace(old, new)
open(path, "w", encoding="utf-8").write(txt)
```

- **契約**: 各 `old` は file 中に**正確に 1 回** match する。 0 件 (= typo / 既適用 / 別 file) も 2 件以上 (= 誤爆) も abort。 これは Edit tool の「唯一 match 保証」を N 件へ拡張したもの。 ⚠️ 「既適用なら 0 件」 は置換型の pair でしか成り立たない (挿入型 = [モード 6](#insertion-pair-rerun))。
- **順序が本質**: read → **全 assert** → 全 replace → **単一 write**。 loop 内で write したり `sed -i` を逐次実行すると、 途中で失敗したとき「半分だけ当たった file」が disk に残る。
- **機械化** = [`scripts/apply-text-pairs.py`](../scripts/apply-text-pairs.py) `TARGET PAIRS.py`: 本契約 + [モード 5](#prefix-shaped-key) (old の端が長い token の途中) + [モード 6](#insertion-pair-rerun) (挿入型 pair の再実行) を検査し、 `--test CMD` なら patch 後の写しで test を通してから原子的に書く。 TARGET は必須引数 (既定の path を持たない) で、 最初に実体の path へ解決する ([モード 7](#symlink-target))。 本人に見せた提案の note (組ごとに `now <ID>` と `new <ID>` の印の行の直後に fenced block を置いた形、 書式 = 道具の冒頭) から当てるなら `TARGET --note NOTE.md [--ids A,B]` (案の文を写し直さない = 見せた文と当てた文が食い違わない)。
- <a id="pairs-from-spec-blocks"></a>**指定書の文・TeX をそのまま当てるときは、 PAIRS.py が指定書から読む**: PAIRS.py は python なので、 指定書の fenced block を順に取り出し (塊の数と各塊の頭を assert)、 塊をそのまま `new` に使う = 書き写さない (写すと、 見せた文と当てた文が食い違いうる。 `--note` の now / new の組と同じ考え)。 `old` が長い既存の塊 (消す式の全体など) なら、 対象の file から始まりと終わりの目印で切り出して `old` にし、 切り出した塊の形 (括弧・行の数) を assert する。 PAIRS.py を共有の repo に記録として置くなら、 指定書と対象の path は環境変数で受け取り、 個人の path を file に書かない。 置いた PAIRS.py を基準の版に当て、 当てた後の commit と byte まで同じになるかを確かめる (実測)。

**使い分け**:

| 規模 | 手段 | 理由 |
|---|---|---|
| 1-2 箇所 | Edit tool | 差分がそのまま可視になり人間 review が効く |
| 3 箇所以上 / 長い string / 系統的 sweep | 本 pattern | 手数と転記ミスが線形に増えるのを止める |

## <a id="batch-text-failure-modes"></a>16 の失敗モード

### <a id="assert-does-not-gate-downstream"></a>1. assert の verdict は下流に伝わらない

**症状**: script が assert で abort したのに後続の compile と commit がそのまま走り、 **変更を主張する message を持つが実体のない commit** が生まれた。

**なぜ起きるか**: shell の**行分離は gate ではない**。 別 statement (agent 環境では別 Bash 呼び出しも) は前段の exit status を見ない。

⚠️ **契約との関係 — 2 つの保証は独立で、片方が他方を代替しない**。 上の atomic write は **file を守る**が、**下流を守らない**。 被害の重さはこう分岐する:

- atomic write **あり** → file は無傷、 被害は「実体のない変更を主張する記録」 (= false record) に限定
- atomic write **なし** (loop 内 write / 逐次 `sed -i`) → 半端に編集された file がそのまま compile を通り commit される

つまり `&&` chain は atomic write の上に重ねる冗長な belt ではなく、 **assert の verdict を下流の行動に接続する唯一の線**。

**対策**: `python3 apply.py && <build> && git commit …` を**単一の `&&` chain** にする。 chain が Bash 呼び出しを跨ぐと切れるので、 1 呼び出しに収めるか exit status を明示的に確認してから次へ進む。

### <a id="span-not-line"></a>2. 置換単位は「行」でなく意味単位

**症状**: 複数行に跨る段落の**先頭行だけ**を置換し、 後半の行が残骸として生き残って、 **新旧両方が出力 (PDF) に印字**された。 発見したのは機械でなく人間の読者。

**なぜ契約が守ってくれないか** (= 本質): `count == 1` が保証するのは **match の一意性**であって **span の十分性**ではない。 先頭行は実際に 1 回しか出現しないので assert は正常に通る。 この失敗モードは契約の**外側**にある。

**対策**: `old` には置き換えたい**意味単位の全域**を入れる (段落なら段落全体)。 加えて適用後に**旧断片を grep して 0 件**を確認する — assert が原理的に cover しない側なので、 検証 sweep から外さない。

### <a id="invisible-whitespace-mismatch"></a>3. 目視で同じ ≠ byte で同じ

**症状**: trailing space 1 個の差で match 失敗 (同一 session 中に 2 回)。

**対策 (予防 — こちらが上流)**: `old` を**手で打ち直さず file から機械的に取る** (= 読み込んだ内容を slice して pair へ渡す)。 目視転記は trailing space・全角空白・NBSP・改行位置を静かに落とす。

**対策 (診断)**: 不一致したら byte を見る (`od -c` / python の `repr()` / `grep -n` で前後を出す)。 **「同じに見える」は証拠にならない**。

<a id="tool-arg-unicode-escape"></a>**書く側の同じ罠 — 編集 tool の引数に書いた `\uXXXX` は実文字になる** (実測): Edit / Write の引数は JSON の文字列なので、 `\u0300` と書くと JSON の escape として解釈され、 file には**結合文字そのもの**が入る (backslash を 2 つ重ねた時だけ escape 表記が残る)。 source の正規表現の文字 class に結合文字や不可視の文字が実文字で入ると、 動作は同じでも、 読めない・diff で見えない・次の `old` の照合が byte で外れる (実測: 後から「その行を 1 回だけ含むはず」 の検査が 0 回になって気づいた)。 escape 表記を file に残したいときは、 **script で行を組み立てて書く** (escape を文字列の連結で作る) か、 書いた後に**その行の非 ASCII を検査する** (`grep -nP '[^\x00-\x7F]' <file>` を正規表現の行に当てる)。

<a id="tool-arg-escape-reverse"></a>**逆向きの罠 — 同じ編集の引数に `\uXXXX` の表記があると、 日本語が `\uXXXX` で書かれることがある** (実測 1 回): Edit の old と new の両方に正規表現の文字 class (`[\u3040-\u30ff…]`) を含めた編集で、 new に書いた日本語の docstring とコメントが `\u5148\u982d…` の escape 表記で file に入った (Python の docstring は実行時の値が同じなので試験は通り、 source だけが読めなくなった。 別 context の検品が見つけた)。 同じ session の、 その表記を含まない編集の日本語は正しく入っていた。 **escape 表記の行と日本語を 1 つの編集に混ぜない** — escape の行は元の file の行を script で残し (置換の境目を escape の手前に置く)、 日本語は別の編集で書く。 書いた後に、 足した行の escape を数える: `git diff | grep -n '^+.*\\u[0-9a-f]\{4\}'` (元からある escape の行だけが出れば正しい)。

<a id="edit-new-trailing-space-dropped"></a>**編集 tool の置換後の末尾の空白は落ちることがある** (実測 1 回): `old_string` と `new_string` がどちらも空白で終わる組 (「…(X): 」 → 「…(X・Y): 」) で、 置換後の file から new の末尾の空白が消え、 「…(X・Y):出力」 になった。 置換の境目は空白でない文字で終える (空白の次の文字まで含めて取る) か、 当てた後の行を読み直す。

<a id="edit-empty-new-eats-newline"></a>**編集 tool で置換後を空にすると、 直後の改行も消えることがある** (実測): Edit の `new_string` を空にし、 `old_string` が行の途中から行末までだったとき、 次の行が前の行につながった。 行の一部を消すときは、 前後の文字を `old_string` に含めて空でない `new_string` で置き換え、 置換後の file を期待した全文と `cmp` で照合する。 規則保護の gate は、 Edit のこの削除の扱いを再現して結果を判定する (実物と同じ結果を承認済みの候補と照らす)。 commit 時の gate も、 候補と末尾の改行 1 つでもずれた staged を止める (selftest で実測)。

<a id="edit-old-from-truncated-display"></a>**編集 tool の `old_string` を、 表示を切った出力 (`cut -c`・`head -c`・道具が「…」 で切った行) から写さない** (実測): 長い 1 行を `cut -c1-220` で切って表示した出力から `old_string` を作ると、 その文字列は行の先頭の部分として file に正確に 1 回あるので Edit は成功し、 `new_string` の後ろに元の行の残り (表示で切れた部分) が残る (実測: 置き換えた注記の後ろに、 元の行の末尾の数文字がつながって残った)。 `old_string` は Read か切らない `grep -n` の出力から取り、 行を丸ごと替えるなら行末まで含める。 置き換えた後に、 その行を切らずに 1 回読む。

<a id="write-overwrites-unread-file"></a>**新しい file のつもりで Write した path に、 読んでいない既存の file があっても止まらないことがある** (実測): 道具の説明は「読んでいない既存の file への上書きは失敗する」 と言うが、 隣の file の名前から「まだ無い」 と思い込んで書いた先の既存の file (検査の定義) が、 そのまま全文で置き換わった。 結果の文が手がかり = 新しい file なら `File created successfully`、 既存の file なら `has been updated successfully` と出る。 新しい file を書く前に `git ls-files <path>` か `ls <path>` で在るかを見る。 書いた後なら結果の文を読み、 「updated」 なら `git diff -- <path>` で消えた中身を見て `git show HEAD:<path>` から戻し、 足す分を合わせ直す。

### <a id="zero-count-is-ambiguous"></a>4. count==0 は「typo」とは限らない

**症状**: assert fail を「`old` の typo」と解釈して pattern を書き直したが、 実際は**同じ file を人間がエディタで直接編集していて既に適用済み**だった。

**0 と 2 以上は別の病気**なので、 診断を分ける:

| count | 意味 | 次の手 |
|---|---|---|
| `0` | その形では file に存在しない | typo / whitespace (= モード 3) / **既に適用済み** / そもそも別 file、 を grep で切り分ける |
| `≥2` | anchor が非特異 | 周辺 context を足して一意化する (件数指定で誤魔化さない) |

🚫 **anti-pattern**: fail を「緩めて」通すこと (`replace(old, new, 1)` に変える / 全置換に切り替える / regex を広げる)。 **loud failure を silent な誤置換に変換する**のが最悪の手で、 モード 2 の残骸もこの経路で生まれる。

**対策**: fail したら機械的に retry せず、 まず grep で現物を確認する。 並行編集がありうる環境 (= 人間が同じ file を開いている / 並列 session) では適用直前に `git fetch` と working tree の確認を挟む。

### <a id="prefix-shaped-key"></a>5. 「正確に 1 回」 は prefix 形の key を守らない (2026-09-13)

**症状**: link の path を直す一括置換で `old = "](DESIGN.md"` とした。 本物の `](DESIGN.md)` は file に無く、 別の正しい link `](DESIGN.md.local)` だけが在った。 count は 1 なので契約の assert を**通り**、 正しい link を壊した。 count ≥ 1 で走らせていた版では、 短い key の置換が長い key の link まで書き換え、 後続の assert が 0 件で落ちた (= 途中の file だけ書かれていた)。

**なぜ起きるか**: 契約が数えるのは部分文字列の出現で、 `old` が**トークンの終わり**まで含むことは保証しない。 path・識別子・URL のように「長い別物の先頭」 になりうる key では、 1 回一致が正しい 1 回とは限らない。

**対処**: `old` に**終端の区切り**まで含める (`](DESIGN.md)` / `](DESIGN.md#`)、 正規表現なら先読みで終端を要求する (`\]\(DESIGN\.md(?=[)#])`)。 構造を持つ対象 (markdown の link、 LaTeX の命令) は、 文字列置換でなく**構文解析した単位が完全一致した時だけ**書き換える道具を使う (link なら [`scripts/fix-md-links.py`](../scripts/fix-md-links.py)、 selftest に「素朴な `str.replace` が正しい sibling link を壊す」 foil)。 文字列置換のまま進めるなら、 old の両端が識別子・path の途中でないことを検査する ([`scripts/apply-text-pairs.py`](../scripts/apply-text-pairs.py) は既定で拒否)。 **先頭の側も同じ**: YAML や設定の key `ask: ` は `task: ` の末尾と一致する = `s.index("ask: ")` は別の key の途中を指す (実測: 間の field をまとめて消した)。 key は行頭の改行から含めて探す (`"\nask: "`)。 台帳の field の置き換え・削除は道具でやる = [`scripts/yaml-set-top-keys.py`](../scripts/yaml-set-top-keys.py) (行頭の top-level key とその字下げ行だけを置き換え、 読み直して「ほかの key の値はすべて同じ」 を確かめてから書く。 この罠は実測 2 回)。

### <a id="insertion-pair-rerun"></a>6. 挿入型の pair は再実行しても「正確に 1 回」 を通る (2026-09-13)

**症状**: 関数を足す patch を `old = "def selftest() -> int:\n"`、 `new = <足す関数> + old` の形で書いた。 同じ patch script を写しに当てるつもりで再実行し、 target の引数を付け忘れて本物の file に当てた。 **全 assert を通って 2 回目が入り**、 argparse の option が二重登録になって、 その CLI は起動時に落ちた。 同じ file を module として import する側は動き続けたので、 CLI を叩くまで気づけない形だった (約 1 分で写しから戻した)。

**なぜ起きるか**: 置換型の pair は適用後に `old` が消えるので、 再実行は count==0 で止まる (契約の「0 件 = 既適用」)。 挿入型の pair は `new` の中に `old` が残るので、 適用後も count==1 のまま。 契約は 2 回目を区別できない。 さらに patch script が live な file を**既定の target** にしていると、 引数の付け忘れがそのまま本物への再適用になる。

**対処**: (1) `old` が `new` に含まれる pair は、 **`new` が既に在れば拒否**する (適用済み検査)。 (2) patch script は target を必須引数にし、 既定値を持たせない。 (3) 書く前に patch 後の写しで test を通す ([hook-authoring.md#engine-edit-is-deploy](hook-authoring.md#engine-edit-is-deploy))。 3 つとも [`scripts/apply-text-pairs.py`](../scripts/apply-text-pairs.py) が実装し、 selftest に「素朴な契約は再実行を通す」 foil がある。

### <a id="symlink-target"></a>7. TARGET が symlink だと、 test 用の写しも原子的な書込みも実体を外す (2026-09-14)

**症状**: 絶対 path の symlink を TARGET にして、 構文を壊す patch を「写しで test を通してから書く」 道具で当てた。 道具は test の失敗を検出して「何も書いていない」 と表示したが、 **link 先の実体には壊れた版が入っていた**。 test が通る patch では逆に、 link が普通の file に置き換わり、 実体は変わらなかった。 どちらも error は出ない。

**なぜ起きるか**: 2 つの操作が link を別々に扱う。 (1) test 用に dir を写すとき link を link のまま写す (`shutil.copytree(..., symlinks=True)` など) と、 絶対 path の link は写しの中でも元の実体を指すので、 「写しの TARGET」 への書込みがそのまま実体に届く。 (2) 一時 file + `os.replace(tmp, target)` の原子的な書込みは、 target の path に在る**link そのもの**を置き換え、 link 先には書かない。 使う側の path が symlink で実体は repo の中、 という配置 (install 済みの hook など) で踏む。

**対処**: 読む・写す・書く前に TARGET を 1 回だけ実体の path へ解決する (`os.path.realpath`)。 写しの dir の中の他の link は link のまま写してよい (辿って写すと、 repo root に在る共有 folder への dir link まで丸ごと複製する)。 ただしその場合に守られるのは TARGET だけで、 test command が絶対 link や絶対 path を通して書く副作用は写しでは隔離されない。 [`scripts/apply-text-pairs.py`](../scripts/apply-text-pairs.py) が実装し、 selftest に「絶対 link 越しの壊れた patch が実体に届かない」「link 越しに書いても link が残る」 foil がある。 **道具の「書いていない」 という報告は、 書き先の実体を読むまで証拠にならない** (この事例は実体を読み直して初めて見えた)。 同じ一手で、 相対 path の不具合も片付く: 写し先を「一時 dir / 親 dir の name」 で作ると、 `Path("tool.py").parent.name` は空文字なので一時 dir そのもの、 `Path("../tool.py").parent.name` は `..` なので一時 dir の親を指す (前者は複製が `FileExistsError` で落ち、 後者は一時 dir の外へ写そうとする。 同日実測)。

### <a id="system-python-long-multibyte-line"></a>8. macOS 付属の python は、 長い多バイト行を source として読めない (2026-09-17)

**症状**: 置換 script の中に日本語の長い文字列を 1 行で書いて `/usr/bin/python3` (Xcode 付属の 3.9.6) で直接走らせる (`python3 file.py`) と、 `SyntaxError: Non-UTF-8 code starting with '\xe3' in file …, but no encoding declared` で落ちる。 file は正しい UTF-8。 heredoc (`python3 - <<'EOF'` = 標準入力) に書いても同じ。 同じ file でも `import` するか `exec(open(path, encoding='utf-8').read())` で読むと通り、 新しい python (Homebrew の 3.14) で走らせても通る。 CPython の既知の不具合 (bpo-14811 / bpo-34979)。

**なぜ起きるか**: encoding 宣言の無い source を file か標準入力から読むとき、 この版は 1 行を 1023 byte ずつ読み、 区切りが多バイト文字の途中に落ちると、 残りの断片を不正な UTF-8 として拒否する。 実測: `x = "` の後に 3 byte の文字を並べた 1 行は、 300 字 (906 byte) では通り、 341 字 (1028 byte) では落ちた。 行頭を 5 → 6 → 7 byte と変えると、 落ちる・通る・落ちると入れ替わった (1023 byte 目が文字の境界に当たるかどうかで決まる = 同じ行の手前を 1 字直すだけで、 通っていた script が落ちるようになる)。 1 行が 1023 byte 以下なら起きない。

**対処**: (0) **一番安いのは encoding 宣言** — 1 行目か 2 行目に `# -*- coding: utf-8 -*-` を書く (`# coding: utf-8` の形も同じく効く)。 宣言があると source を別の読み方 (codec 経由) で読むので起きない。 実測: 宣言なしは切れ目 6 通り中 4 通りで落ち、 1・2 行目の宣言ありは書き方・行の長さ (1.2〜4.5 KB)・標準入力に依らず 0。 ⚠️ **3 行目以降の宣言は効かない** (Python の規則で宣言を読むのは 1・2 行目だけ = shebang と docstring の後に書くと落ちたまま)。 その場で書く使い捨ての script に長い日本語を入れるなら、 先頭に宣言を書いておく。 (1) 文面は別の text file に置き、 script は `io.open(path, encoding='utf-8')` で読む (pair 列なら 1 件 1 file か、 tab 区切りの 1 行 1 件)。 (2) source に書くなら、 隣り合う文字列 literal に割って 1 行を短く保つ。 (3) 走らせる python を固定できるなら新しい版にする ([shell-env.md#bound-command-runtime](shell-env.md#bound-command-runtime))。 見分け方: error 文は file が UTF-8 でないように読めるが、 `open(path, 'rb').read().decode('utf-8')` が通るのに落ちるならこれ。

### <a id="computed-old-empty"></a>9. 計算で作った old は空になりうる — `replace('', new)` は全文字の間に挿入する (2026-09-22)

**症状**: 節を差し替える script が `old = s[s.index('### lint'):s.index('### 理由')]` と切り出した。 `### 理由` はその file でもっと前の 4 節にも在ったので終点が始点より前になり、 slice は**空文字列**。 続く `s.replace(old, new)` は Python の仕様どおり「先頭・各文字の間・末尾」 に new を差し込み、 数百行の doc が十数万行 (数 MB) になった。 error は出ない。 同じ heredoc の他の pair には `assert s.count(old)==1` が付いていたが、 計算で作ったこの old だけ検査が無かった。 直後の確認 grep は (文字が分断されて) 0 件だったが読まれず、 `git commit -q … | tail -3` で stat も見えないまま push された。 見つかったのは別 session が別件でその file を開いたときで、 それまでどの検出器も鳴らなかった (肥大検出器は CLAUDE/SESSION.md 限定、 切り詰め検出器は縮小しか見ない、 pre-commit にサイズの門が無かった)。

**なぜ契約が守ってくれないか**: 契約 (各 old は正確に 1 回) は **literal の old** を前提にしている。 old を file から slice で作ると、 (1) 終点の anchor が始点より前にも一致すれば空、 (2) 終点が別の節に一致すれば意図より長い span、 のどちらも**それ自身は正しい 1 回一致に見える**。 空文字列は `count` が len+1 なので assert が在れば落ちるが、 計算で作った old には assert を付け忘れやすい。 `str.replace` は空の old を error にしない。 復元できたのは、 壊れた file の block と block の間に元の本文が 1 文字ずつ残っていたから (= 挿入型の壊れは元を保存する。 上書き型なら git の直前の版だけが頼り)。 その再構成は [`scripts/check-degenerate-text.py`](../scripts/check-degenerate-text.py) `--recover PATH` が機械でやる (最頻行の 2 回目の出現までを block と推定し、 split した断片が全部 1 文字であることを検証してから連結。 意図した block は別途 1 回だけ当て直す)。

**対処**: (1) 終点は始点より後ろで探す — `s.index(B, s.index(A) + 1)` (2 引数目で範囲を絞る)。 anchor は見出しの**行頭からの一意な形** (`\n### lint\n`) にする。 (2) 計算で作った old にも同じ assert を当てる = `assert old and s.count(old) == 1` ([`scripts/apply-text-pairs.py`](../scripts/apply-text-pairs.py) は空の old を拒否する)。 (3) **書いた後に形を測る**: `wc -l` の前後差か `git diff --stat` を同じ command 行で出し、 意図した箇所数と桁が合うことを見る (下の検証 5)。 (4) commit の stat を捨てない — `git commit -q` の後に `git show --stat HEAD | tail -1` を同じ行に置く。 (5) 機械の門 = [`scripts/check-degenerate-text.py`](../scripts/check-degenerate-text.py) `--staged` が全 repo の pre-commit (pre-commit-bib と public stub) で「1 行の異常な繰り返し」「HEAD 比 10 倍以上かつ +1,000 行以上」 を止め、 既定の fleet scan が commit をすり抜けた壊れを見つける (閾値は fleet の実測から、 SoT = その docstring)。 門は形しか見ないので (1)-(4) の代わりにはならないが、 (1)-(4) は多 commit・並行 session の圧力下で skip されるので門も外さない。

<a id="fetched-tool-log-at-gate"></a>**外から取った道具の実行記録も、 この門で止まる** (実測): 公開された結合の道具の fit の記録 (`.txt`) は、 40 字以上の同じ行 (相関の係数の印字) を数百回並べるので、 新しい file として commit すると (5) の門が置換の暴走の形として止める。 中身は取得したままの bytes で、 壊れてはいない。 門を切る環境変数を agent が使うのは本人の明示の指示があるときだけ ([`agent-rule-ownership.md#guard-escape-hatch`](agent-rule-ownership.md#guard-escape-hatch))。 拡張子を門の対象の外 (`.log`) に替える操作は、 auto mode の classifier が監督を弱める操作として止めた (実測。 名前・経路を変えて写し直さない = [`tool-call-robustness.md#classifier-blocks-guard-approval-cli`](tool-call-robustness.md#classifier-blocks-guard-approval-cli) と同じ扱い)。 通った形 = 記録は repo に入れずに cache に置き、 取り込みの記録 (データの README) に URL・bytes・sha256 と取り直しの command を書き、 記録を読む道具は読む前に sha256 を照らす (合わなければ止まり、 試験は飛ぶ)。 取り直した file は読む前に [`downloaded-file-scan.md`](downloaded-file-scan.md) の検査を通す (sha256 が取り込みの時と同じなら、 検査した bytes と同じ)。

### <a id="span-by-first-terminator"></a>10. 入れ子の範囲を「最初の終端」 で取ると、 途中で切れる

**症状** (実測): LaTeX の display 環境の中だけで記号を置き換えるため、 範囲を「開始の印から、 最初の『改行 + 閉じ中括弧』 まで」 の正規表現で取った。 ある display は途中の行が閉じ中括弧で始まっていたので範囲がそこで切れ、 その後ろの行の記号が置換から漏れた。 置換の件数の assert は漏れた分を含まない件数で通る。

**なぜ契約が守ってくれないか**: 契約が見るのは old の一意性であって、 置換を当てる**範囲**の正しさではない。 範囲の判定は置換の前段にあり、 そこで短く切れても error にならない。

**対処**: (1) 入れ子の構造 (中括弧・環境) は、 開き括弧からの対応を数えて閉じ位置を決める (escape された括弧は飛ばす)。 (2) 置換の後に、 範囲の判定を使わない全文走査で「置換対象が範囲の外に残っていないか」 を数える。 範囲の判定と検証に同じ関数を使うと、 同じ穴を 2 回通るだけになる。

### <a id="line-number-target-check"></a>11. 行番号で指した行が、 意図した行とは限らない

**症状** (実測): 「段落の 1 行目の末尾に 1 文を足す」 を行番号で書いたら、 その番号は見出しの直後の空行だった。 足した文は段落の外に 1 文だけの段落として入った。 build は通り、 見た目の異常は「段落の前に孤立した 1 文」 だけなので、 後の作業で読み返すまで気づかなかった。

**なぜ契約が守ってくれないか**: 行番号の指定は old を持たないので、 一意性の契約そのものが働かない。 番号がずれていても、 空行でも、 書き込みは成功する。

**対処**: 行番号で読み書きするときは、 その行の中身 (先頭の文字列) を assert してから書く。 「段落の末尾」 は番号でなく、 段落の最後の文の中身で指す。 空行に追記しない。

### <a id="regex-into-label-keys"></a>12. 数式に macro を足す正規表現は、 `\label` と `\ref` の鍵にも入る

**症状** (実測): TeX の source で演算子の記号に印の macro (`\h` など) を付ける正規表現を一括で当てたら、 `\label{eq:pair-H1}` の中の `H` にも当たって `\label{eq:pair-\h H1}` になり、 lualatex が `! Missing \endcsname inserted.` で止まった。 error は `.aux` 由来の行 (目次・相互参照) を指すので、 置換との関係が見えにくい。

**なぜ契約が守ってくれないか**: 置換の回数の assert は、 当たった場所が数式か鍵かを見ない。 鍵 (label・ref・cite・環境名) は数式と同じ文字の並びを含む。

**対処**: 当てる前に鍵の引数 (`\label{…}` `\ref{…}` `\eqref{…}` `\cite{…}` `\begin{…}` `\end{…}`) を退避して戻すか、 正規表現から除外する。 当てた後に `grep -nE '\\(label|ref|eqref|cite)\{[^}]*\\'` で鍵に制御綴が入っていないかを見る。

### <a id="placeholder-substring-names"></a>13. pair の new に埋めた目印の名前が互いの部分文字列だと、 順に置き換えたときに長い方が壊れる

**症状** (実測): pair 列の new に後で埋める 2 つの式を目印で置き、 `n.replace('A_RHS', a).replace('CON_A_RHS', b)` の順で埋めた (目印の一方が他方を含む形 = 例 `TORSION_RHS` と `CONTORSION_RHS`)。 1 つ目の置換が長い目印の中の短い名前にも当たり、 2 つ目の式の位置に `CON` + 1 つ目の式が入った。 dry-run の差分の 1 行で見つかった。 error は出ず、 契約 (各 old は正確に 1 回) も TARGET に当てる old の側しか見ないので通る。

**なぜ契約が守ってくれないか**: 契約が数えるのは TARGET の中の old の出現で、 pair 列を組み立てる段 (new の中の目印を埋める replace) は契約の外にある。 目印の名前は人が付ける識別子なので、 片方が他方を含んでいても見た目では気づきにくい。

**対処**: (1) 目印を区切りの印で囲む (`@@T@@` と `@@K@@`) = 囲んだ目印はどれも他の目印の部分文字列にならない。 (2) 囲めないなら長い目印から先に埋める。 (3) 埋めた後に目印の残りと、 埋めた式の出現の数を数える。 (4) `--dry-run` の差分を当てる前に読む (今回はこれで止まった)。

### <a id="global-replace-expected-count"></a>14. 何か所も当てる置き換えの期待の数を `grep -c` で数えると、 行の数になる

**症状** (実測): file の名を付け替える一括置換 (1 つの old を全 file の全部の出現に当てる形) で、 old ごとの期待の数を `grep -c` の和で決めた。 script が数える `str.count` (出現の数) と 4 種で合わず、 止まった (書く前の assert なので、 file は無傷)。 原因は 2 つ = 1 行に同じ名が 2 回出る行 (path と file 名が並ぶ行)、 と、 先に当てた長い名 (`prefix-<名>`) がその後に当てる短い名 (`<名>`) の出現を減らす順の効果。

**なぜ契約が守ってくれないか**: 契約 (各 old は正確に 1 回) は 1 か所の直しのためのもので、 全部の出現に当てる置き換えには期待の数を別に持たせる。 その数を人が別の道具で数えると、 数え方 (行か出現か、 当てる前の text か、 前の置き換えを当てた後の text か) が script と違う。

**対処**: (1) 期待の数は script 自身に数えさせる = 当てる順に、 その時点の text の `str.count` を dry-run で出し、 当たる行を一覧して読んでから期待の数に書く (変えてはいけない語 〔データの file の名など〕 が混じっていないかもここで見る)。 (2) 長い名から先に当てる (短い名から当てると、 長い名の中も書き換わる = [#placeholder-substring-names](#placeholder-substring-names) と同じ形)。 (3) 何回かに分けて直すときは、 回ごとの script を当て済みの組を飛ばす形にし (置換型の pair は old が無く new があれば当て済み = [#zero-count-is-ambiguous](#zero-count-is-ambiguous))、 最初の版から全部を順に当て直した結果が今の版と 1 字も違わない (`diff -r` が空) ことを確かめる = 回ごとの手直しが script の外に漏れていないことの確かめになる。

### <a id="display-rename-keeps-match-keys"></a>15. 表示の名を一括で言い直すと、 道具が書いて後で照らす文も書き換わる

**症状** (実測): 役の名を何本もの repo で言い直す pass で、 旧名が道具の書く文にも入っていた = 道具が commit の件名の頭や記録の欄に書き、 後で同じ文字列で照らす文 (未 push の commit を件名の頭で数える、 記録の欄の値で自分の記録を見分ける)。 全部の出現に当てると、 言い直した後に書く commit と記録だけが新しい名になり、 前の commit と記録が照合から黙って落ちる。 同じ pass で道具の断りの文を言い直したら、 その文の一部を照らす試験が落ちた (候補を置いた写しで試験の全体を回して見つかった)。

**なぜ契約が守ってくれないか**: 契約が数えるのは old の出現で、 その出現が人に見せる文か照合の鍵かは見ない。 鍵の文は表示の文と同じ語で書かれるので、 見た目では分からない。

**対処**: (1) 当てる前に出現を 3 つに分ける = 人に見せる文 (comment・docstring・画面に出る行・規則の文書) / 道具が file・commit に書いて後で照らす文 (commit の件名・記録の欄の値・台帳に書く文) / 引用と日付つきの記録。 書く側の文字列ごとに、 同じ文字列を読む側 (`startswith`・`in`・`==`) が在るかを grep する。 (2) 当てるのは 1 つめだけにする。 2 つめは鍵として残し、 鍵の隣の comment に「名は変えたが、 前の記録と照らす鍵なので残す」 と書く = 次の言い直しの pass が鍵を直さない。 鍵まで変えるなら、 読む側が古い文字列と新しい文字列の両方を受ける形に先に直す。 (3) 人に見せる文を変えた file は、 その文の一部を照らす試験を探して一緒に直し、 変える前の版と変えた後の版で試験の全体を回して失敗の一覧が同じかを比べる (変える前から落ちている試験と分ける)。 (4) 言い直した後に旧名の残りを全部拾い、 file ごとに 3 つのどれかを書いた表を残す (残りが鍵・引用・記録だけになったことの証拠)。

### <a id="insert-then-delete-same-spot"></a>16. 同じ位置に「足す」 と「消す」 を並べて位置で当てると、 消す範囲が足したばかりの文を消す

**症状** (実測): 編集を行や文字の位置で並べ、 位置がずれないように後ろから当てた。 同じ位置に挿入と削除が 1 つずつ在り、 先に入れた挿入の文が、 続く削除の範囲に入って消えた。 error は出ず、 差し込んだ段の頭の 2 文が抜けたまま組めて、 頁を見て気づいた。

**なぜ契約が守ってくれないか**: 位置で当てる形は old の文字列を持たないので、 「正確に 1 回」 の照合が掛からない。 後ろから当てる順は、 違う位置どうしのずれだけを防ぐ。

**対処**: 同じ位置の挿入と削除は、 1 つの置換 (消す文 → 入れる文) にまとめる。 位置で当てるしかないときは、 範囲の重なり (同じ始点を含む) を当てる前に調べて止まる。 当てた後は、 差し込んだ段の**頭と末尾の文**が出力 (組んだ頁の文字の層) に在るかを引く = 真ん中の文だけを見ても、 端の欠けは見えない。

## <a id="batch-text-verification"></a>適用後の検証

1. **再 build が通る** (LaTeX なら error 0 と未定義参照 0。 頁数の一致を見るのは、 本文が同じはずの組み直しのときだけ = 文を直せば頁数は動く、 [`edit-intent-record.md#page-count-not-a-gate`](../../ai-collaboration/conventions/edit-intent-record.md#page-count-not-a-gate))
2. **旧断片の grep が 0 件** (= モード 2 の後段、 assert では代替できない)。 TeX の用語の置き換えは素の grep でなく `scripts/tex-printed-grep.py -i --no-keys '<古い語>' <file>` で見る: 段落を 1 行に書く source では `grep -c` は出現数でなく行数で、 comment 環境の中と `\label` の鍵の中も数える ([`latex.md#commented-out-not-present`](latex.md#commented-out-not-present))。 display の式に触っていないことは、 検査を書く前に原稿の guard の `scan` を見る ([`manuscript-claim-ownership.md`](manuscript-claim-ownership.md))
3. **意図した箇所数と実 diff が一致** (`git diff --stat` の hunk 数を目で突き合わせる)
4. **戻したら、 戻した箇所の `git diff` が空になることを確かめる**。 戻す pair は、 当てた pair の old と new を入れ替えたものにする (手で書いた削除の pair は、 隣の改行まで削りうる)。 実例 (2026-09-14): 別 session が足した 1 文を取り消した後、 直後の空行も消えていて、 次の段落が箇条書きの続きとして描画される形になっていた (取り消しに使った手段は未確認)。
5. **形を測る** (= モード 9 の後段): 書いた直後に `wc -l` の前後差か `git diff --stat` を**同じ command 行**で出し、 意図した箇所数と桁が合うか見る。 数百行の file の差分が数千行なら、 old が空か二重挿入。 commit の後も `git show --stat HEAD | tail -1` を同じ行に置く (`-q` と `| tail` で捨てない)。

## <a id="batch-text-adjacent"></a>隣接 kernel (別 domain、 混同しない)

- **Edit tool との関係**: 本 pattern は「Edit の唯一 match 契約を**尊重したまま**量産する」ためのもので、 契約を外した全置換の免罪符ではない (= モード 4 の anti-pattern)。
- **並行編集の race** = [multi-session-coordination.md](multi-session-coordination.md) (= モード 4 の上流予防)。
- **byte 単位の文字列切り詰め** = [shell-multibyte-truncation.md](shell-multibyte-truncation.md)。 同じ「byte で見ろ」でも kernel は truncation であって matching ではない。
- **docx / xlsx の中身を XML 文字列で置換する場合** = [office-automation.md#docx-fill-xml-edit](office-automation.md#docx-fill-xml-edit)。 binary container 固有の罠 (run 分割・宣言・rels 整合) が別途あるので、 本 doc の契約だけでは足りない。

origin: 2026-07 の LaTeX 原稿改訂 session で本 pattern を約 10 回実戦投入 (最大 66 箇所を 1 pass) し、 上記 4 モードすべてを同日中に実測した。 モード 5・6 は 2026-09-13 (fleet の link 修正と script の hoist) で実測して追加。 モード 7 は 2026-09-14 (相対 path の不具合を直す途中で symlink の TARGET を試して) 実測して追加。 モード 9 は 2026-09-22 (設計 doc の節の差し替えで終点の見出しが前の節にも在り、 file が全文字の間に膨れた) に実測して追加、 同時に commit gate と fleet scan を機械化。 モード 10・11 は実測して追加。 モード 15 も実測して追加。
