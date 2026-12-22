#!/usr/bin/env python3
"""印刷直前の PDF preflight — 「画面で見えた」 を印刷の保証にしない機械 gate (office-automation.md#print-preflight)。

検査 (1 つでも 🔴 なら exit 1):
  1. page 数     : --template <雛形.pdf> または --expect-pages N と一致するか (= 様式が 2 頁にはみ出す事故)。
                   ⚠️ 一致は「はみ出していない」 しか言わない。 どの頁を刷るかは 5.
  2. font        : PyMuPDF が描いた文字 (組み込み helv/tiro/japan/china-* 等 = 非埋め込み、 および
                   PyMuPDF 埋め込みの Type0/CFF) が残っていないか (= printer 側で文字化け、 OTF 埋め込みでも化けた実績)
  3. 色          : 画像 (認印等) が載っている PDF を raster 化するなら RGB で、 の注意 (情報)
  4. 用紙        : 頁の寸法と名前 (A4 等) を表示 (情報)。 ⚠️ lp の media 指定は本体の用紙設定を上書きしない
                   (実測) ので、 刷る前に本体の用紙サイズとトレイの紙を確認する。 --printer を付けると本体に IPP で聞き、
                   本体が報告するトレイの用紙が PDF の寸法と合わなければ 🔴 (lib/printer_media.py、 答えが無ければ ⚪ で通す。
                   問い合わせが失敗し port にも届かなければ 🔴 本体に届いていない = lp を止める)
  5. 頁の役割    : 全頁が「窓口に出す頁」 か (office-automation.md#print-submission-pages-only、 lib/print_pages.py)。
                   file に宣言 (作った道具が書く) があればそれを読み、 提出でない頁 (説明書き・記載例・控え・マスタ・白紙)
                   が入っていれば 🔴。 宣言が無ければ見出しから推定し、 記載例・控え・注意事項・白紙に見える頁と、
                   宣言の無い 2 頁以上の file は 🔴 (= どの頁を出すかを --pages で決めてから刷る)。 頁の一覧を毎回出す
  6. 雛形との照合: 宣言に fidelity (作った道具が書く) があれば、 雛形の図形の字が PDF に在るか (form-case-pipeline.md#fidelity)
  7. 様式の案件の出力の受け入れ (form-case-pipeline.md#regate): PDF (または宣言の origin が指す元の file) が様式の案件
                   (formcase の manifest) の出力なら、 その案件の CLI の ``admit`` に渡し、 **今の**関門で見直す。 前の issue の出力
                   (作り直しで置き換え済み)・今の関門に落ちる出力・元が作り直された派生物は 🔴。 6. は宣言を持つ出力しか見ない
                   (= 照合が入る前に作られた出力ほど検査が薄い) ので、 formcase の出力なのに fidelity の宣言が無く、 案件にも
                   辿れない PDF は 🔴 (= 今の関門を通ったと言えない)。 CLI の所在 = 環境変数 FORMCASE_CLI、 無ければ PDF の上の
                   dir の manifest の頭の案内行。 formcase の出力でない PDF には何も言わない
  8. 片面か両面か : 2 頁以上の PDF には、 刷る物で両面か片面かを選ぶ 1 行を出す (情報)。 --hook は、 2 頁以上の PDF が片面で出る
                   lp (-o の片面の指定、 または片面が既定の queue) を、 理由が command に無ければ止める
                   (office-automation.md#duplex-by-use、 判定 = lib/printer_media.py の sidedness)
  ※ 2. は PyMuPDF 製に限らない: headless browser の print-to-PDF が書く Type3 font も非埋め込み扱いで FAIL になる (実測)

オプション:
  --rasterize OUT.pdf [--dpi 600]  : 検査後に RGB raster 版を書き出す (font 問題を原理的に消す印刷用)
  --fit-paper NAME                 : --rasterize の各頁を用紙 NAME (a4 / a3 / b5 / letter …) に縮め (拡げ) て中央に置く。
                                     本体が PDF の用紙を扱えない (A3 の掲示物を A4 機で刷る等) ときに、 刷る file 自体を
                                     本体の用紙にする = lp の fit-to-page に縮小を任せず、 --printer と lp の hook がそのまま通る。
                                     向きは頁に合わせる。 --dpi は出来上がった紙の上での解像度
  --extract OUT.pdf                : 頁を選んだ vector 版を書き出す (Word / Excel が直接吐いた PDF 等、 raster が要らない時)
  --pages SPEC                     : OUT に入れる頁 (all / 1-2,4 / changed)。 入れた頁を「提出」 と宣言して OUT に書く。
                                     ⚠️ lp -o page-ranges は無視される queue がある (実測) = 刷る頁だけの file を作る
  --include-flagged REASON         : 説明書き・記載例等に見える頁を、 理由つきで OUT に残す (理由は宣言に記録)
  --changed-from OLD.pdf           : 前に刷った版と頁ごとに比べ、 変わった頁を出す (--pages changed = その頁だけ刷り直す)
  --printer [QUEUE]                : 本体にトレイの用紙を IPP で聞いて PDF と比べる (QUEUE 省略 = 既定の送信先)。
                                     queue の既定が両面ならそれも出す (本体の sides-default とは別物 = 実測で食い違った)
  --hook                           : PreToolUse(Bash) の hook として動く (入力 JSON を stdin から。 `lp`/`lpr` に渡す PDF を
                                     検査し、 FAIL なら exit 2 + 理由を stderr = 実行前に止まり理由が model に届く)。
                                     見るのは lp / lpr の引数の PDF だけ (同じ command の別の段 = 作る元の PDF は見ない)。
                                     同じ command で代入した変数と cd は追う。 追えない引数 ($f 等) があれば command 中の
                                     全 .pdf を見る (取りこぼさない側)。 PDF が通ったら -d の queue の本体に用紙を聞き、
                                     合わなければ止める (PRINT_PREFLIGHT_PRINTER=0 で聞かない)。
                                     2 頁以上の PDF が片面で出る lp は止める。 片面が求められる物なら command の頭に
                                     PRINT_PREFLIGHT_ONE_SIDED='<片面にする理由>' を付ける (環境変数では読まない = 刷るたびに書く)。
                                     配線例 = hook の command を `python3 <この script> --hook` に (個人層の shim でもよい)
  --selftest                       : 合成 PDF で FAIL/PASS の両方を確認

使い方:
  python3 pdf-print-preflight.py form_print.pdf --template blank.pdf
  python3 pdf-print-preflight.py form.pdf --rasterize form_print.pdf --pages 1-2      # 窓口に出す 2 頁だけ刷る
  python3 pdf-print-preflight.py new.pdf --changed-from printed.pdf --rasterize re.pdf --pages changed
  python3 pdf-print-preflight.py print.pdf --printer Office_Printer                    # 本体のトレイの用紙と比べる
  python3 pdf-print-preflight.py a3-poster.pdf --rasterize /tmp/x/a4.pdf --fit-paper a4 --printer Office_Printer  # A3 を A4 機で刷る

設計: 同じ 1 枚の様式の刷り直しが続いた実測の RCA (2 頁はみ出し → 組み込み font 文字化け →
raster を gray にして認印が黒 → 値の位置ずれ) から。 各失敗は個別には既知だったが印刷前に**機械で**
確認する段が無かった。 本 script はその段。 視覚確認 (crop 画像) は別途必須 (= 位置ずれは font/頁数では出ない)。
5. は、 頁数の検査が様式付属の説明書きの頁まで「期待どおり」 と通した実測から (頁数は刷る頁の集合を問わない)。
"""
import argparse
import glob
import os
import re
import shlex
import sys
import tempfile

try:
    import fitz  # PyMuPDF
except ImportError:  # pragma: no cover
    print("pdf-print-preflight: PyMuPDF (fitz) が必要: pip install pymupdf", file=sys.stderr)
    sys.exit(2)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
from print_pages import ROLES, changed_pages, classify, file_origin, parse_pages, problems, read_record, write_record  # noqa: E402
from seal_artifact import MARKER, copy_marker, mark_doc  # noqa: E402
import printer_media  # noqa: E402

# PyMuPDF の組み込み font (非埋め込み)。 get_fonts() の basefont / ref 名に現れる。
BUILTIN_FONT_NAMES = {
    "helv", "heit", "hebo", "hebi", "tiro", "tibo", "tiit", "tibi", "cour", "cobo", "coit", "cobi",
    "symb", "zadb", "japan", "china-s", "china-t", "korea",
}
BUILTIN_BASEFONTS = {
    "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique",
    "Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic",
    "Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique",
    "Symbol", "ZapfDingbats", "Gothic", "Mincho", "Song", "Ming", "Dotum", "Batang",
}


# 寸法 (mm を丸めた短辺・長辺) → 名前
# 数式・記号の font (TeX の CM/AMS/TX/PX 記号 font と OpenType math)。 正しく埋め込まれていても laser queue の RIP が
# 記号だけ落とした実測 (office-automation.md#raster-scope-beyond-processed-pdf) → 見つけたら vector 版を刷らせず raster へ
MATH_FONT_RE = re.compile(r"(?i)^(?:CM(?:SY|MI|EX|BSY|MIB)|MSAM|MSBM|RSFS|STMARY|WASY|EU[FS][MB]|[TP]X(?:SY|MI|EX)|LMMath|LatinModernMath|"
                          r"XITSMath|STIX.*Math|TeXGyre.*Math|Asana.*Math|CambriaMath|Cambria Math)")


def is_math_font(basefont: str) -> bool:
    return bool(MATH_FONT_RE.match(basefont.split("+")[-1].replace(" ", "")))


PAPER_NAMES = {(210, 297): "A4", (148, 210): "A5", (297, 420): "A3", (182, 257): "B5 JIS", (176, 250): "B5 ISO",
               (257, 364): "B4 JIS", (216, 279): "Letter", (100, 148): "はがき"}

PAGE_FIX = ("→ 窓口に出す頁だけの file を作って刷る: pdf-print-preflight.py <元の PDF> --extract <刷る.pdf> --pages <頁> "
            "(頁の一覧を見て全頁とも出す物だと確かめたなら --pages all。 "
            "⚠️ font が 🔴 のとき / 記号・数式の多い文書 / その queue で化けた実績があるときは "
            "--extract でなく --rasterize = font ✓ は raster 不要の判定ではない。 "
            "説明書き等に見える頁を残すなら --include-flagged '<理由>')")


def inspect(path, expect_pages=None, template=None, pages_check=True, fidelity=None, env=None):
    """return (findings:list[str], infos:list[str])。 fidelity = 雛形との照合の指定 (無ければ PDF の宣言から読む)。
    env = 様式の案件の受け入れ (7.) が CLI の所在を読む環境 (既定 os.environ)。"""
    findings, infos = [], []
    doc = fitz.open(path)
    n = doc.page_count
    if template:
        tn = fitz.open(template).page_count
        if n != tn:
            findings.append(f"🔴 page 数 {n} ≠ 雛形 {tn} ({os.path.basename(template)}) — 様式がはみ出している")
        else:
            infos.append(f"page 数 {n} = 雛形 ✓ (= はみ出していない。 どの頁を刷るかは下の頁の一覧)")
    if expect_pages is not None:
        if n != expect_pages:
            findings.append(f"🔴 page 数 {n} ≠ 期待 {expect_pages}")
        else:
            infos.append(f"page 数 {n} = 期待 ✓ (= はみ出していない。 どの頁を刷るかは下の頁の一覧)")

    risky = []
    math_fonts = set()
    has_image = False
    for page in doc:
        for f in page.get_fonts(full=True):
            # (xref, ext, type, basefont, name, encoding, referencer)
            xref, ext, ftype, basefont, name = f[0], f[1], f[2], f[3], f[4]
            base = basefont.split("+")[-1]
            nonembedded = (ext == "n/a")
            if is_math_font(base):
                math_fonts.add(base)
            if name in BUILTIN_FONT_NAMES or base in BUILTIN_BASEFONTS or nonembedded:
                risky.append(f"{basefont} ({ftype}, ref={name}, ext={ext})")
            elif ftype == "Type0" and "+" not in basefont:
                # PyMuPDF の insert_font(fontfile=) は subset prefix 無しの Type0 で埋め込む
                risky.append(f"{basefont} ({ftype}, PyMuPDF 埋め込みの疑い = printer で化けた実績あり)")
        if page.get_images():
            has_image = True
    if risky:
        uniq = sorted(set(risky))
        shown = "; ".join(uniq[:5]) + (f"; … 他 {len(uniq) - 5} 個" if len(uniq) > 5 else "")
        findings.append(f"🔴 printer で化けうる font が {len(uniq)} 個残っている (PyMuPDF 描画 / 非埋め込み): " + shown
                        + " → 印刷用は --rasterize で RGB raster 版を作って刷る")
    else:
        infos.append("font: PyMuPDF 描画 / 非埋め込み font なし ✓ "
                     "(= 既知の壊れ方が無いだけ。 printer の RIP が全 glyph を出す保証ではない "
                     "= 正しく subset 埋め込みされた CM Type1 でも laser queue が記号を落とした実測あり)")
    if math_fonts:
        shown = ", ".join(sorted(math_fonts)[:6]) + (f", … 他 {len(math_fonts) - 6}" if len(math_fonts) > 6 else "")
        findings.append(f"🟠 数式・記号の font が {len(math_fonts)} 個 ({shown}): 正しく埋め込まれていても laser の RIP が記号だけ落とした実測あり "
                        "→ vector 版は刷らず --rasterize で RGB raster 版を作って刷る (font ✓ は raster 不要の判定ではない)")
    if has_image:
        infos.append("画像あり (認印等) — raster 化するなら RGB (gray にすると朱が黒になる)")
    sizes = sorted({(round(pg.rect.width * 25.4 / 72), round(pg.rect.height * 25.4 / 72)) for pg in doc})
    labels = []
    for w, h in sizes:
        nm = PAPER_NAMES.get((min(w, h), max(w, h)))
        labels.append(f"{w}×{h} mm" + (f" ({nm})" if nm else ""))
    infos.append("用紙: " + ", ".join(labels)
                 + " — lp の media 指定は本体の用紙設定を上書きしない = 本体の用紙サイズとトレイの紙を確認"
                 + " (本体に聞く = --printer <queue>)")
    if n >= 2:
        infos.append(f"両面か片面か: {n} 頁 = 読む物は長辺綴じの両面、 片面が求められる物 (窓口の様式など) だけ片面 "
                     "(前の印刷の lp の引数を写さない。 office-automation.md#duplex-by-use)")
    if pages_check:
        blocking, lines = problems(doc)
        rec = read_record(doc)
        infos.append(f"頁の一覧 ({n} 頁" + (f"、 宣言 = {rec.get('src', '?')}" if rec else "、 宣言なし") + "):")
        infos.extend("   " + x for x in lines)
        for b in blocking:
            findings.append(f"🔴 頁: {b}")
        if blocking:
            findings.append("   " + PAGE_FIX)
        fid = (rec or {}).get("fidelity") if rec else None
        if fidelity:
            fid = fidelity
        if fid:
            f2, i2 = fidelity_check(path, fid)
            findings.extend(f2)
            infos.extend(i2)
        f3, i3 = formcase_admission(path, rec, env=env, explicit_fidelity=bool(fidelity))
        findings.extend(f3)
        infos.extend(i3)
    return findings, infos


STATIC_TEXT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-form-static-text.py")


def _pdf_has_text(path) -> bool:
    """PDF に字の層があるか (raster 版 = 全頁が画像だけなら False)。 読めなければ True (= 照合を省かない側)。"""
    try:
        with fitz.open(path) as d:
            return any(p.get_text("text").strip() for p in d)
    except Exception:
        return True


def fidelity_check(path, fid: dict) -> tuple:
    """6. 雛形との照合 (K3): 宣言 (formcase の build が書く {template, targets, drop, blank}) か --template-xlsx から雛形を引き、
    check-form-static-text.py を回す。 図形の字が無い = 🔴 (build と同じ = 止める) / 見出し・画像 = 情報 / 雛形が無い = ⚪ (照合できない、
    止めない = 別の機械で刷るとき)。 雛形が在るのに検査器が異常終了・JSON 破損・対象 0 件なら 🔴。
    機械向け stdout は JSON だけとし、依存 library の警告が混ざっても照合成功にしない。
    正本 = conventions/form-case-pipeline.md#fidelity。"""
    import json
    import subprocess

    findings, infos = [], []
    tpl = fid.get("template")
    if not tpl or not os.path.exists(tpl):
        infos.append(f"⚪ 雛形との照合: 雛形が無い ({tpl}) = 照合できない (作った機械で刷るか、 --template-xlsx で雛形を渡す)")
        return findings, infos
    args = [sys.executable, STATIC_TEXT, tpl, path, "--json"]
    for t in fid.get("targets") or []:
        args += ["--target", t]
    for dr in fid.get("drop") or []:
        args += ["--drop", dr]
    if fid.get("blank") and os.path.exists(fid["blank"]):
        args += ["--blank", fid["blank"]]
    rc = None
    try:
        r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=300)
        rc = r.returncode
        rep = json.loads(r.stdout) if r.stdout.strip() else None
    except (OSError, subprocess.SubprocessError, ValueError):
        rep = None
    if rc not in (0, 1) or not isinstance(rep, dict) or not isinstance(rep.get("targets"), list) or not rep["targets"]:
        findings.append(f"🔴 雛形との照合が走らなかった ({os.path.basename(tpl)}) — 検査器の出力を確認する")
        return findings, infos
    no_text = rep.get("kind") == "docx" and not _pdf_has_text(path)
    for t in rep.get("targets") or []:
        where = f"{str(t['sheet']).strip()}!{t['range']}" if rep.get("kind") != "docx" else "docx"
        if rep.get("kind") != "docx" and "page" in t and t.get("page") is None and (t.get("checked") or t.get("labels_checked")):
            infos.append(f"⚪ 雛形との照合 {where}: この範囲の頁が PDF に見つからない (raster・頁の抜き出し等) = 照合できていない")
            continue
        if no_text and (t.get("checked") or t.get("labels_checked")):
            # Word 様式の raster 版: 字の層が無いので図形の字も見出しも「無い」 と出る (xlsx の頁が見つからない時と同じ扱い)。
            # 照合は字の層を持つ print 版で build が済ませている
            infos.append(f"⚪ 雛形との照合 {where}: PDF に字の層が無い (raster) = 照合できていない")
            continue
        if t["missing"]:
            ms = ", ".join(f"{m['name']}「{m['text'][:16]}」" for m in t["missing"][:4])
            findings.append(f"🔴 雛形の図形の字が無い {where}: {len(t['missing'])}/{t['checked']} — {ms} "
                            "(紙から見出し・区分の枠・様式番号が消える = 作り直す)")
        elif t["checked"]:
            infos.append(f"雛形の図形の字 {where}: {t['checked']} 段落 ✓")
        b = t.get("blank")
        if b and b.get("images") is not None and b["images"][1] < b["images"][0]:
            infos.append(f"⚠️ {where}: 素刷りより画像が少ない {b['images'][0]} → {b['images'][1]} (checkbox の箱・図)")
        if t.get("missing_labels"):
            infos.append(f"⚠️ {where}: 雛形の見出しが無い {len(t['missing_labels'])}/{t['labels_checked']}")
    return findings, infos


ADMIT_PREFIX = "🔴 様式の案件:"
_CLI_HINT = re.compile(r"^#\s+python3\s+(\S+)\s+freeze\|", re.M)
MANIFEST_NAME = "submission.yaml"


def _formcase_cli(path, rec, env):
    """様式の案件の instance CLI (formcase.py の shim) の所在。 環境変数 FORMCASE_CLI → PDF (と宣言の origin が指す元の file) の
    上の dir に在る manifest の頭の案内行 (engine が書く 「python3 <cli> freeze|…」)。 無ければ None。"""
    cli = (env.get("FORMCASE_CLI") or "").strip()
    if cli:
        cli = os.path.expanduser(cli)
        return cli if os.path.isfile(cli) else None
    starts = [os.path.abspath(path)]
    org = ((rec or {}).get("origin") or {}).get("path")
    if org:
        starts.append(org)
    for st in starts:
        d = os.path.dirname(st)
        for _ in range(4):
            mf = os.path.join(d, MANIFEST_NAME)
            if os.path.isfile(mf):
                try:
                    with open(mf, "rb") as fh:
                        head = fh.read(2000).decode("utf-8", "replace")
                except OSError:
                    head = ""
                m = _CLI_HINT.search(head)
                if m:
                    c = os.path.expanduser(m.group(1))
                    if os.path.isfile(c):
                        return c
            nd = os.path.dirname(d)
            if nd == d:
                break
            d = nd
    return None


def formcase_admission(path, rec=None, env=None, explicit_fidelity=False) -> tuple:
    """7. 様式の案件 (formcase) の出力の受け入れ → (findings, infos)。 判定の実体 = 案件の CLI の ``admit`` (今の engine・spec・雛形で
    見直す = 作った時の合格を持ち越さない)。 止めるのは admit が block と答えた時と、 formcase の出力なのに雛形との照合の宣言も
    案件への道も無い時 (= 今の関門を通ったと言えない)。 CLI が走らない・照合できないだけなら ⚪ で通す (故障を違反にしない)。"""
    import json
    import subprocess

    env = os.environ if env is None else env
    findings, infos = [], []
    if env.get("PRINT_PREFLIGHT_ADMIT") == "0":
        return findings, infos
    if rec is None:
        try:
            rec = read_record(fitz.open(path))
        except Exception:  # noqa: BLE001
            rec = None
    rec = rec or {}
    labelled = str(rec.get("src") or "").startswith("formcase")
    declared = bool(rec.get("fidelity")) or explicit_fidelity
    orphan = (f"{ADMIT_PREFIX} formcase の出力 (宣言 = {rec.get('src')}) だが、 雛形との照合の宣言を持たない世代で、 案件にも辿れない "
              "= 今の関門を通ったと言えない。 案件 dir の中の今の出力を刷る / 作り直す (formcase.py reopen → build) / "
              "雛形を渡して照合する (--template-xlsx)")
    cli = _formcase_cli(path, rec, env)
    if not cli:
        if labelled and not declared:
            findings.append(orphan)
        return findings, infos
    res = None
    try:
        r = subprocess.run([sys.executable, cli, "admit", os.path.abspath(path), "--json"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=300)
        last = [x for x in r.stdout.splitlines() if x.strip().startswith("{")]
        res = json.loads(last[-1]) if last and r.returncode in (0, 1, 3) else None
    except (OSError, subprocess.SubprocessError, ValueError):
        res = None
    if not isinstance(res, dict) or res.get("status") not in ("ok", "block", "unknown", "not-formcase"):
        infos.append("⚪ 様式の案件の受け入れが走らなかった (formcase admit の出力を読めない) = 今の関門では見ていない")
        if labelled and not declared:
            findings.append(orphan)
        return findings, infos
    lines = [str(x) for x in res.get("lines") or []]
    if res["status"] == "block":
        head = next((x for x in lines if x.startswith("🔴")), "🔴 今の関門に落ちる")
        findings.append(f"{ADMIT_PREFIX} " + head[1:].strip())
        findings.extend("   " + x.strip() for x in lines if x is not head)
    elif res["status"] == "unknown":
        infos.extend(lines)
        if labelled and not declared:
            findings.append(orphan)
    else:
        infos.extend(lines)
    return findings, infos


def _select(doc, spec, changed=None):
    """(頁番号 list, 入れた頁で推定が疑わしいもの, 宣言上は提出でない頁)"""
    if (spec or "").strip().lower() == "changed":
        if changed is None:
            raise ValueError("--pages changed には --changed-from が要る")
        if not changed:
            raise ValueError("変わった頁が無い = 刷り直す頁は無い")
        sel = list(changed)
    else:
        sel = parse_pages(spec, doc.page_count)
    rec = read_record(doc)
    decl = rec["pages"] if rec and len(rec["pages"]) == doc.page_count else None
    flagged, declared_off = [], []
    for k in sel:
        if decl and decl[k - 1]["role"] != "submit":
            declared_off.append(f"p.{k} {ROLES.get(decl[k - 1]['role'])} (宣言)")
            continue
        g = classify(doc[k - 1])
        if g["role"] and not decl:
            flagged.append(f"p.{k} {ROLES[g['role']]}? ({g['why']})")
    return sel, flagged, declared_off


def fit_size(paper):
    """--fit-paper の用紙名 (a4 / a3 / letter …) → (幅, 高さ) pt。 知らない名前は ValueError。"""
    w, h = fitz.paper_size(paper)
    if w <= 0 or h <= 0:
        raise ValueError(f"用紙名が分からない: {paper} (例 = a4 / a3 / b5 / letter)")
    return w, h


def raster_page(o, page, dpi, fit=None):
    """page を RGB raster にして o に 1 頁足す。 fit = (幅, 高さ) pt なら、 縦横比を保ってその用紙に縮め (拡げ) 中央に置く
    (頁の向きに用紙の向きを合わせる)。 dpi は出来上がった紙の上での解像度。"""
    pw, ph = page.rect.width, page.rect.height
    if fit:
        tw, th = fit
        if (pw > ph) != (tw > th):
            tw, th = th, tw
        s = min(tw / pw, th / ph)
        pix = page.get_pixmap(matrix=fitz.Matrix(s * dpi / 72, s * dpi / 72), colorspace=fitz.csRGB)
        np_ = o.new_page(width=tw, height=th)
        x0, y0 = (tw - pw * s) / 2, (th - ph * s) / 2
        np_.insert_image(fitz.Rect(x0, y0, x0 + pw * s, y0 + ph * s), pixmap=pix)
        return
    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csRGB)
    np_ = o.new_page(width=pw, height=ph)
    np_.insert_image(np_.rect, pixmap=pix)


def write_selected(src, out, sel, raster, dpi=600, src_label="", include_flagged=None, fit=None):
    """src の sel 頁 (1 始まり) だけを out に書き、 「提出」 と宣言する。 raster = RGB で描き直す (fit = 用紙に合わせる)。"""
    doc = fitz.open(src)
    rec = read_record(doc)
    decl = rec["pages"] if rec and len(rec["pages"]) == doc.page_count else None
    o = fitz.open()
    labels = []
    for k in sel:
        page = doc[k - 1]
        g = classify(page)
        labels.append((decl[k - 1].get("label") if decl else "") or g["heading"])
        if raster:
            raster_page(o, page, dpi, fit)
        else:
            o.insert_pdf(doc, from_page=k - 1, to_page=k - 1)
    copy_marker(doc, o)  # 紙専用の印 (lib/seal_artifact.py) を引き継ぐ
    dropped = []
    for k in range(1, doc.page_count + 1):
        if k in sel:
            continue
        role = decl[k - 1]["role"] if decl else (classify(doc[k - 1])["role"] or "unselected")
        label = (decl[k - 1].get("label") if decl else "") or classify(doc[k - 1])["heading"]
        dropped.append({"from": k, "role": role, "label": label[:40]})
    src_name = os.path.basename(src)
    by = src_label or f"pdf-print-preflight --pages {','.join(map(str, sel))} ({src_name})"
    # 派生物の元 (origin) を書く = 刷る直前の gate が元の file の検査を引ける。 元も派生物ならその origin を引き継ぐ。
    # 雛形との照合の宣言 (fidelity) は字の残る vector 版にだけ写す (raster は字が無く照合できない = 元で照合する)
    origin = (rec or {}).get("origin") or file_origin(src)
    write_record(o, [{"role": "submit", "label": lb} for lb in labels], by, dropped=dropped,
                 include_flagged=include_flagged, origin=origin,
                 fidelity=None if raster else (rec or {}).get("fidelity"))
    o.save(out, garbage=3, deflate=True)
    return out


def rasterize(src, out, dpi=600, fit=None):
    """全頁を RGB raster に (頁を選ばない従来の経路)。 src の頁の宣言と紙専用の印を引き継ぐ。 fit = 用紙に合わせる。"""
    doc = fitz.open(src)
    o = fitz.open()
    for page in doc:
        raster_page(o, page, dpi, fit)
    copy_marker(doc, o)  # 紙専用の印 (lib/seal_artifact.py) を raster 版へ引き継ぐ (印影が画素に焼かれて見分けられなくなるため)
    rec = read_record(doc)
    if rec is not None and len(rec["pages"]) == doc.page_count:
        write_record(o, rec["pages"], rec.get("src", ""), rec.get("dropped"), rec.get("include_flagged"),
                     origin=rec.get("origin") or file_origin(src))
    o.save(out, deflate=True)
    return out


def selftest():
    assert is_math_font("ABCDEF+CMSY10") and is_math_font("CMEX10") and is_math_font("LatinModernMath-Regular") \
        and is_math_font("XITSMath-Regular") and not is_math_font("CMR10") and not is_math_font("LMRoman10-Regular") \
        and not is_math_font("HiraginoSans-W3"), "math font predicate"
    d = tempfile.mkdtemp()
    # A: PyMuPDF 組み込み japan font で文字 → FAIL
    a = os.path.join(d, "a.pdf")
    doc = fitz.open(); p = doc.new_page(); p.insert_text((72, 72), "テスト", fontname="japan"); doc.save(a)
    fa, _ = inspect(a, expect_pages=1)
    assert any("font" in x for x in fa), fa
    # B: raster 版 → PASS
    b = os.path.join(d, "b.pdf"); rasterize(a, b, dpi=72)
    fb, ib = inspect(b, expect_pages=1)
    assert not fb, fb
    assert any("画像あり" in x for x in ib)
    # C: page 数不一致 → FAIL
    c = os.path.join(d, "c.pdf")
    doc = fitz.open(); doc.new_page(); doc.new_page(); doc.save(c)
    fc, _ = inspect(c, template=b)
    assert any("page 数" in x for x in fc), fc
    # D: 文字なし 1 頁 → 白紙として FAIL (頁の検査)、 頁の検査を外せば PASS
    e = os.path.join(d, "d.pdf"); doc = fitz.open(); doc.new_page(); doc.save(e)
    fd, idd = inspect(e, template=b)
    assert any("白紙" in x for x in fd), fd
    fd2, _ = inspect(e, template=b, pages_check=False)
    assert not fd2, fd2
    # E: PyMuPDF の新規頁 (既定 A4) に用紙名が付く
    assert any(x.startswith("用紙: 210×297 mm (A4)") for x in idd), idd
    # F: 紙専用の印 (seal_artifact.MARKER) は raster 版へ引き継がれ、 印の無い入力には付かない
    f = os.path.join(d, "f.pdf"); doc = fitz.open(); doc.new_page(); mark_doc(doc); doc.save(f)
    g = os.path.join(d, "g.pdf"); rasterize(f, g, dpi=36)
    assert MARKER in (fitz.open(g).metadata.get("keywords") or "")
    h = os.path.join(d, "h.pdf"); rasterize(e, h, dpi=36)
    assert MARKER not in (fitz.open(h).metadata.get("keywords") or "")
    # G: 様式 2 頁 + 説明書き 2 頁 (宣言なし) → 頁の検査が FAIL、 --pages 1-2 で作った file は PASS
    four = os.path.join(d, "four.pdf")
    doc = fitz.open()
    for title in ("甲 申請書", "研究計画書", "本制度について", "【表示例】"):
        p = doc.new_page(); p.insert_text((72, 72), title, fontname="japan", fontsize=16)
        p.insert_text((72, 110), "本文", fontname="japan")
        p.draw_line((60, 200), (500, 200))
    mark_doc(doc)
    doc.save(four)
    f4, i4 = inspect(four)
    assert any("宣言が無い" in x for x in f4) and any("p.4 記載例?" in x for x in f4), f4
    assert any("p.3 ⚠️ 説明書き?" in x for x in i4), i4
    two = os.path.join(d, "two.pdf")
    write_selected(four, two, [1, 2], raster=True, dpi=36)
    f2, i2 = inspect(two, expect_pages=2)
    assert not f2, f2
    rec = read_record(fitz.open(two))
    assert [x["role"] for x in rec["pages"]] == ["submit", "submit"] and len(rec["dropped"]) == 2, rec
    assert MARKER in (fitz.open(two).metadata.get("keywords") or "")
    # H: 疑わしい頁を選ぶと _select が名指しする / 宣言で提出でない頁は宣言側で名指し
    _, flagged, off = _select(fitz.open(four), "3-4")
    assert len(flagged) == 2 and not off, (flagged, off)
    bad = fitz.open(two)
    write_record(bad, [{"role": "submit"}, {"role": "instructions", "label": "説明"}], "selftest")
    _, flagged, off = _select(bad, "all")
    assert off and not flagged, (flagged, off)
    # I: 変わった頁だけ刷り直す
    newer = fitz.open(four)
    newer[1].insert_text((72, 150), "訂正", fontname="japan")
    nf = os.path.join(d, "new.pdf"); newer.save(nf)
    assert changed_pages(fitz.open(nf), fitz.open(four)) == [2]
    # J: 宣言つき raster (頁を選ばない経路) は宣言を引き継ぐ
    r2 = os.path.join(d, "r2.pdf"); rasterize(two, r2, dpi=36)
    assert read_record(fitz.open(r2)) is not None and not inspect(r2)[0]
    # K: --hook (PreToolUse の入力 JSON) = lp + 宣言の無い 4 頁は止める / 宣言つき・lp でない・lpstat・無い file は通す
    ev = lambda cmd: {"tool_name": "Bash", "cwd": d, "tool_input": {"command": cmd}}  # noqa: E731
    rc, msg = hook(ev(f"lp -d Office_Printer -o sides=one-sided {four}"))
    assert rc == 2 and "宣言が無い" in msg and "--pages" in msg, (rc, msg)
    E = {"PRINT_PREFLIGHT_PRINTER": "0"}  # 通る側の test は本体に聞かない (本物の queue に問い合わせない)
    assert hook(ev(f'lp -d X "{os.path.basename(two)}"'), env=E)[0] == 0   # 相対 path + 引用符 = cwd 基準
    assert hook(ev(f"ls {four}"))[0] == 0 and hook(ev(f"lpstat -o; echo {four}"))[0] == 0
    assert hook(ev(f"lp {os.path.join(d, 'nope.pdf')}"))[0] == 0 and hook({"tool_input": {}})[0] == 0
    assert hook(ev(f"lp {four}"), env={"PRINT_PREFLIGHT_DISABLE": "1"})[0] == 0
    # L: 見るのは lp の引数だけ = 同じ command で元の PDF から作って刷るのは通す。 代入・cd は追い、 追えない引数は全 .pdf を見る
    assert hook(ev(f"python3 pre.py {four} --rasterize {two} --pages 1-2 && lp -d Q {two}"), env=E)[0] == 0
    assert hook(ev(f"S={d}; cd / && lp -d Q $S/{os.path.basename(four)}"), env=E)[0] == 2
    assert hook(ev(f"cd {d} && lp -o VendorDuplex=None {os.path.basename(four)}"), env=E)[0] == 2
    assert hook(ev(f"for f in {four}; do lp $f; done"), env=E)[0] == 2
    # M: PDF が通ったら本体の用紙を聞く = 合わなければ止める / 答えが無ければ通す / PRINT_PREFLIGHT_PRINTER=0 で聞かない
    seen = []

    def fake(queue, sizes, opts, names=None):
        seen.append((queue, sizes, opts))
        return ["🔴 本体の用紙: 本体が報告するトレイの用紙 = B5 JIS (182×257 mm) / PDF = A4 (210×297 mm)"], []
    rc, msg = hook(ev(f"lp -d Q -o sides=two-sided-long-edge {two}"), env={}, printer_check=fake)
    assert rc == 2 and "本体の用紙" in msg and seen == [("Q", {(210, 297)}, ["sides=two-sided-long-edge"])], (rc, msg, seen)
    assert hook(ev(f"PRINT_PREFLIGHT_PRINTER=0 lp -d Q {two}"), env={}, printer_check=fake)[0] == 0
    assert hook(ev(f"lp -d Q {two}"), env={}, printer_check=lambda *x, **k: ([], ["⚪ 未確認"]))[0] == 0
    # M2: 本体に届いていない (2026-11-04) = 止めて網につなぐよう言う / 理由つきの PRINT_PREFLIGHT_QUEUE_REASON だけ通す
    unreach = lambda *x, **k: ([printer_media.UNREACHABLE + " (queue Q: ipp://10.0.0.9/ipp/print …)"], [])  # noqa: E731
    rc, msg = hook(ev(f"lp -d Q {two}"), env={}, printer_check=unreach)
    assert rc == 2 and "本体に届いていない" in msg and "printer-unreachable" in msg and "本体の用紙" not in msg, (rc, msg)
    assert hook(ev(f"PRINT_PREFLIGHT_QUEUE_REASON='網が戻ったら刷ってよい控え' lp -d Q {two}"), env={},
                printer_check=unreach)[0] == 0
    assert hook(ev(f"PRINT_PREFLIGHT_QUEUE_REASON= lp -d Q {two}"), env={}, printer_check=unreach)[0] == 2
    # M3: 2 頁以上の片面 = 理由が無ければ止める / 両面・1 頁・理由つき・両面が既定の queue・number-up で 1 面に収まる物は通す
    one = os.path.join(d, "one.pdf"); write_selected(four, one, [1], raster=True, dpi=36)
    vendor = lambda argv, t: ("VendorDuplex/Print Style: None *DuplexFront\nPageSize/Page Size: *A4\n", "")  # noqa: E731
    simplex = lambda argv, t: ("Duplex/2-Sided Printing: *None DuplexNoTumble\n", "")  # noqa: E731
    go = lambda cmd, q=vendor: hook(ev(cmd), env=E, sides=lambda *a: printer_media.sidedness(*a, run=q))  # noqa: E731
    rc, msg = go(f"lp -d Q -o VendorDuplex=None -o PageSize=A4 {two}")
    assert rc == 2 and "片面" in msg and "-o VendorDuplex=DuplexFront" in msg and "duplex-by-use" in msg, (rc, msg)
    assert ONE_SIDED_REASON in msg and "宣言が無い" not in msg, msg
    for cmd in (f"lp -oVendorDuplex=None {two}", f"lp -o 'PageSize=A4 VendorDuplex=None' {two}", f"lpr -P Q -o sides=one-sided {two}",
                f"O='-d Q -o VendorDuplex=None'; lp $O {two}", f"V=None; lp -o VendorDuplex=$V {two}",
                f"for f in {two}; do lp -o VendorDuplex=None $f; done", f"echo {two} | xargs lp -d Q -o VendorDuplex=None",
                f"lp -o VendorDuplex=None {one} && lp -o VendorDuplex=None {two}",
                f"{ONE_SIDED_REASON}= lp -o VendorDuplex=None {two}", f"{ONE_SIDED_REASON}=1 lp -o VendorDuplex=None {two}",
                f"{ONE_SIDED_REASON}='窓口の様式' lp -o VendorDuplex=None {two} && lp -o VendorDuplex=None {two}"):
        assert go(cmd)[0] == 2, cmd
    for cmd in (f"lp -d Q {two}", f"lp -d Q -o VendorDuplex=DuplexFront {two}", f"lp -d Q -o VendorDuplex=None {one}",
                f"lp -o VendorDuplex=None -o number-up=2 {two}", f"lp -o VendorDuplex=None {one}; lp -o VendorDuplex=DuplexFront {two}",
                f"{ONE_SIDED_REASON}='窓口の様式' lp -d Q -o VendorDuplex=None {two}",
                f"{ONE_SIDED_REASON}='窓口の様式'; lp -o VendorDuplex=None {two}"):
        assert go(cmd)[0] == 0, (cmd, go(cmd)[1])
    assert go(f"lp -d Q {two}", simplex)[0] == 2 and go(f"lp -d Q -o Duplex=DuplexNoTumble {two}", simplex)[0] == 0
    rc, msg = go(f"lp -d Q -o VendorDuplex=None {four}")
    assert rc == 2 and "宣言が無い" in msg and "両面にする指定" in msg, msg      # 頁の宣言と一緒に 1 回で言う
    assert any("両面か片面か" in x for x in inspect(two)[1]) and not any("両面か片面か" in x for x in inspect(one)[1])
    # N: 雛形との照合 (K3): 宣言に fidelity を持つ PDF は、 雛形の図形の字が無ければ止め、 在れば通す。 雛形が無ければ ⚪ で通す
    import importlib.util
    import openpyxl

    sp = importlib.util.spec_from_file_location("cfst", STATIC_TEXT)
    cfst = importlib.util.module_from_spec(sp); sp.loader.exec_module(cfst)
    tpl = os.path.join(d, "tpl.xlsx")
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "様式"
    for coord, v in {"B3": "申請者", "B4": "所属", "B5": "用務"}.items():
        ws[coord] = v
    ws.print_area = "A1:J20"; wb.save(tpl)
    cfst._inject_drawing(tpl, "xl/worksheets/sheet1.xml", cfst._anchor("Shape 1", 1, 1, "外部資金"))

    def fpdf(name, words):
        p = os.path.join(d, name); doc = fitz.open(); pg = doc.new_page(); y = 60
        for t in words:
            pg.insert_text((50, y), t, fontname="japan", fontsize=10); y += 16
        write_record(doc, [{"role": "submit", "label": "様式"}], "selftest",
                     fidelity={"template": tpl, "targets": ["様式!A1:J20"], "drop": [], "blank": None})
        doc.save(p); return p
    ok_pdf = fpdf("fid_ok.pdf", ["申請者", "所属", "用務", "外部資金"])
    bad_pdf = fpdf("fid_bad.pdf", ["申請者", "所属", "用務"])
    # (合成 PDF は組み込み font なので font の 🔴 も出る = 雛形の行だけを見る)
    fo, io_ = inspect(ok_pdf)
    fb, _ = inspect(bad_pdf)
    assert not [f for f in fo if "雛形の図形の字" in f] and any("✓" in x for x in io_), (fo, io_)
    assert any("雛形の図形の字が無い" in f for f in fb), fb
    rb, mb = hook(ev(f"lp -d Q {bad_pdf}"), env=E)
    _ro, mo = hook(ev(f"lp -d Q {ok_pdf}"), env=E)
    assert rb == 2 and "雛形の図形の字が無い" in mb and "雛形の図形の字が無い" not in mo, (mb, mo)
    checker = STATIC_TEXT
    try:
        globals()["STATIC_TEXT"] = os.path.join(d, "missing-checker.py")
        assert any("雛形との照合が走らなかった" in f for f in inspect(ok_pdf)[0])
        noisy_checker = os.path.join(d, "noisy-checker.py")
        with open(noisy_checker, "w", encoding="utf-8") as fh:
            fh.write('print("warning: diagnostic on stdout")\nprint(\'{"targets": [{"sheet": "様式", "range": "A1:J20", "missing": [], "checked": 1}]}\')\n')
        globals()["STATIC_TEXT"] = noisy_checker
        assert any("雛形との照合が走らなかった" in f for f in inspect(ok_pdf)[0])
        empty_checker = os.path.join(d, "empty-checker.py")
        with open(empty_checker, "w", encoding="utf-8") as fh:
            fh.write('print(\'{"targets": []}\')\n')
        globals()["STATIC_TEXT"] = empty_checker
        assert any("雛形との照合が走らなかった" in f for f in inspect(ok_pdf)[0])
        assert hook(ev(f"lp -d Q {ok_pdf}"), env=E)[0] == 2
        # Word 様式の raster 版 (字の層なし) は「照合できない ⚪」、 字の層がある版で図形の字が無ければ 🔴 のまま
        docx_checker = os.path.join(d, "docx-checker.py")
        with open(docx_checker, "w", encoding="utf-8") as fh:
            fh.write('print(\'{"kind": "docx", "targets": [{"missing": [{"name": "textbox", "text": "x"}], "checked": 1}]}\')\n')
        globals()["STATIC_TEXT"] = docx_checker
        img_pdf = os.path.join(d, "raster_only.pdf")
        idoc = fitz.open(); ipg = idoc.new_page()
        ipg.insert_image(fitz.Rect(50, 50, 150, 150), pixmap=fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 8, 8), 0))
        idoc.save(img_pdf)
        assert not _pdf_has_text(img_pdf) and _pdf_has_text(ok_pdf)
        fr, ir = fidelity_check(img_pdf, {"template": tpl})
        assert not fr and any("字の層が無い" in x for x in ir), (fr, ir)
        ft, _it = fidelity_check(ok_pdf, {"template": tpl})
        assert any("雛形の図形の字が無い" in f for f in ft), ft
    finally:
        globals()["STATIC_TEXT"] = checker
    gone = fpdf("fid_gone.pdf", ["申請者"])
    doc = fitz.open(gone)
    write_record(doc, [{"role": "submit", "label": "様式"}], "selftest",
                 fidelity={"template": os.path.join(d, "no_such.xlsx"), "targets": [], "drop": [], "blank": None})
    doc.save(gone, incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)
    fg, ig = inspect(gone)
    assert not [f for f in fg if "雛形" in f] and any("雛形が無い" in x for x in ig), (fg, ig)
    # O: --fit-paper = A3 縦 → A4 縦 1 頁 / 横長の頁は A4 を横にして入る / 知らない用紙名は ValueError
    a3 = os.path.join(d, "a3.pdf")
    doc = fitz.open(); w3, h3 = fitz.paper_size("a3"); doc.new_page(width=w3, height=h3)
    doc.new_page(width=h3, height=w3); doc.save(a3)
    fo = os.path.join(d, "fit.pdf"); rasterize(a3, fo, dpi=36, fit=fit_size("a4"))
    w4, h4 = fitz.paper_size("a4"); od = fitz.open(fo)
    assert od.page_count == 2, od.page_count
    assert abs(od[0].rect.width - w4) < 1 and abs(od[0].rect.height - h4) < 1, od[0].rect
    assert abs(od[1].rect.width - h4) < 1 and abs(od[1].rect.height - w4) < 1, od[1].rect
    try:
        fit_size("no-such-paper"); raise AssertionError("unknown paper accepted")
    except ValueError:
        pass
    # P: 様式の案件の出力の受け入れ (7.) — 案件の CLI (admit) の答えで止める / formcase の出力でない PDF には何も言わない /
    #    formcase の宣言はあるのに雛形との照合の宣言が無く案件にも辿れない PDF (照合が入る前の世代) は止める / CLI の故障は違反にしない
    def fake_cli(name, status, lines, rc, raw=None):
        p = os.path.join(d, name)
        with open(p, "w", encoding="utf-8") as fh:
            if raw is not None:
                fh.write(f"import sys\nprint({raw!r})\nsys.exit({rc})\n")
            else:
                fh.write("import json, sys\n"
                         f"print(json.dumps({{'status': {status!r}, 'lines': {lines!r}}}, ensure_ascii=False))\nsys.exit({rc})\n")
        return p

    def relabel(name, src, fidelity=None):
        p = os.path.join(d, name); doc = fitz.open(two)      # two = 提出 2 頁の raster (font の 🔴 が出ない)
        write_record(doc, [{"role": "submit", "label": "様式"}] * 2, src, fidelity=fidelity)
        doc.save(p); return p
    old_gen = relabel("old_gen.pdf", "formcase fx/g1")                       # 宣言はあるが fidelity が無い = 照合が入る前の世代
    new_gen = relabel("new_gen.pdf", "formcase fx/g1", {"template": os.path.join(d, "no_such.xlsx"), "targets": [], "drop": [], "blank": None})
    plain = relabel("plain.pdf", "selftest")                                 # formcase の出力でない
    rc, msg = hook(ev(f"lp -d Q {old_gen}"), env=E)
    assert rc == 2 and ADMIT_PREFIX in msg and "宣言を持たない世代" in msg and "formcase.py reopen" in msg, (rc, msg)
    assert hook(ev(f"lp -d Q {new_gen}"), env=E)[0] == 0 and hook(ev(f"lp -d Q {plain}"), env=E)[0] == 0
    assert hook(ev(f"lp -d Q {old_gen}"), env={**E, "PRINT_PREFLIGHT_ADMIT": "0"})[0] == 0
    blk = fake_cli("cli_block.py", "block", ["🔴 案件 d1/g1: 前の issue の出力 = reopen で置き換え済みの旧版。 今の版 = x_r2.pdf"], 1)
    okc = fake_cli("cli_ok.py", "ok", ["✅ 案件 d1/g1 (printed): 今の関門を通る"], 0)
    unk = fake_cli("cli_unknown.py", "unknown", ["⚪ どの案件の出力か辿れない"], 3)
    nfc = fake_cli("cli_nf.py", "not-formcase", [], 0)
    brk = fake_cli("cli_broken.py", None, None, 5, raw="Traceback (most recent call last): boom")
    rc, msg = hook(ev(f"lp -d Q {plain}"), env={**E, "FORMCASE_CLI": blk})
    assert rc == 2 and ADMIT_PREFIX in msg and "前の issue の出力" in msg and "今の版 = x_r2.pdf" in msg, (rc, msg)
    assert hook(ev(f"lp -d Q {old_gen}"), env={**E, "FORMCASE_CLI": okc})[0] == 0      # 案件が「通る」 と答えれば世代は問わない
    assert hook(ev(f"lp -d Q {plain}"), env={**E, "FORMCASE_CLI": nfc})[0] == 0
    assert hook(ev(f"lp -d Q {plain}"), env={**E, "FORMCASE_CLI": unk})[0] == 0        # 照合できないだけ = 止めない
    assert hook(ev(f"lp -d Q {old_gen}"), env={**E, "FORMCASE_CLI": unk})[0] == 2      # 旧世代で照合もできない = 止める
    assert hook(ev(f"lp -d Q {plain}"), env={**E, "FORMCASE_CLI": brk})[0] == 0        # CLI の故障を違反にしない
    assert hook(ev(f"lp -d Q {old_gen}"), env={**E, "FORMCASE_CLI": brk})[0] == 2
    fi = formcase_admission(plain, env={"FORMCASE_CLI": brk})
    assert not fi[0] and any("受け入れが走らなかった" in x for x in fi[1]), fi
    # 案件 dir の manifest の頭の案内行から CLI を見つける (環境変数が無い時)
    case = os.path.join(d, "repo", "docs", "2026-01-01-case"); os.makedirs(case)
    with open(os.path.join(case, MANIFEST_NAME), "w", encoding="utf-8") as fh:
        fh.write(f"# formcase manifest (schema formcase/1)。 状態を変えるときは手で書き換えず\n#   python3 {blk} freeze|annotate|reopen|status …\nschema: formcase/1\n")
    inside = os.path.join(case, "out.pdf"); fitz.open(plain).save(inside)
    assert _formcase_cli(inside, None, {}) == blk and _formcase_cli(plain, None, {}) is None
    assert any(x.startswith(ADMIT_PREFIX) for x in inspect(inside, env={})[0])
    # 派生物 (raster・頁の抜き出し) は元の file (origin) を宣言に持ち、 派生の派生も最初の元を指す。 origin から案件の CLI を辿れる
    der = os.path.join(d, "der.pdf"); write_selected(inside, der, [1], raster=True, dpi=36)
    r1 = read_record(fitz.open(der))
    assert r1["origin"]["path"] == os.path.abspath(inside) and len(r1["origin"]["sha256"]) == 64, r1
    der2 = os.path.join(d, "der2.pdf"); rasterize(der, der2, dpi=36)
    assert read_record(fitz.open(der2))["origin"]["path"] == os.path.abspath(inside)
    assert _formcase_cli(der2, read_record(fitz.open(der2)), {}) == blk
    assert hook(ev(f"lp -d Q {der2}"), env=E)[0] == 2
    # raster にしても直らない 🔴 (雛形との照合・様式の案件) だけが「刷る版を作らない」 の理由になる (font の 🔴 は raster が直す)
    assert _is_blocker(["🔴 printer で化けうる font が 1 個残っている", f"{ADMIT_PREFIX} x", "🔴 雛形の図形の字が無い y"]) == [
        f"{ADMIT_PREFIX} x", "🔴 雛形の図形の字が無い y"]
    assert _source_blockers(inside) and not _source_blockers(plain)
    # 雛形との照合で頁が見つからなかった対象 (raster 等) を ✓ と言わない
    try:
        none_checker = os.path.join(d, "none-checker.py")
        with open(none_checker, "w", encoding="utf-8") as fh:
            fh.write('print(\'{"targets": [{"sheet": "様式", "range": "A1:J20", "page": null, "missing": [], "checked": 2, "labels_checked": 0}]}\')\n')
        globals()["STATIC_TEXT"] = none_checker
        _f, i_none = fidelity_check(ok_pdf, {"template": tpl, "targets": ["様式!A1:J20"]})
        assert any("照合できていない" in x for x in i_none) and not any("✓" in x for x in i_none), i_none
    finally:
        globals()["STATIC_TEXT"] = checker
    printer_media._selftest()
    print("pdf-print-preflight selftest: 17/17 PASS (printer_media 含む)")


HOOK_LP = re.compile(r"(^|[;&|\s])lpr?\s")
HOOK_PDF = re.compile(r"(\"[^\"]*\.pdf\"|'[^']*\.pdf'|[^\s\"']+\.pdf)")
HOOK_SEG = re.compile(r"&&|\|\||[;|\n]")
HOOK_PREFIX = {"command", "sudo", "env", "nohup", "time", "exec", "do", "then", "else", "{", "(", "!", "export"}
ONE_SIDED_REASON = "PRINT_PREFLIGHT_ONE_SIDED"  # 片面にする理由 (lp の command の頭に書く)
HOOK_VAR = re.compile(r"\$(?:\{([A-Za-z_]\w*)\}|([A-Za-z_]\w*))")


def _expand(tok, vars_):
    """$NAME / ${NAME} / 先頭の ~ を展開。 追えない変数・command 置換が残れば None。"""
    if "$(" in tok or "`" in tok:
        return None
    miss = []

    def rep(m):
        name = m.group(1) or m.group(2)
        if name in vars_:
            return vars_[name]
        if name in os.environ:
            return os.environ[name]
        miss.append(name)
        return ""
    out = HOOK_VAR.sub(rep, tok)
    if miss:
        return None
    return os.path.expanduser(out) if out.startswith("~") else out


def lp_targets(cmd, cwd=""):
    """command の中の lp / lpr の段 → (lp が見えたか, PDF の path, queue, -o の値, 追えない引数があったか, 代入された変数, 段ごとの job)。
    段は && || ; | 改行で切る。 同じ command の中の代入と cd を順に追う (= `S=...; cd dir && lp $S/x.pdf` を解決する)。
    job = {queue, opts, pdfs, unresolved, one_sided} (片面か両面かは lp ごとに違う = 様式と読む物を 1 つの command で刷れる)。
    one_sided = その lp の頭 (か、 それより前の代入だけの段) に書いた片面にする理由。"""
    vars_, pdfs, opts, jobs, reason = {}, [], [], [], ""
    queue, found, unresolved = None, False, False
    for seg in HOOK_SEG.split(cmd):
        try:
            words = shlex.split(seg, comments=True)
        except ValueError:
            words = seg.split()
        i, here = 0, None
        while i < len(words):
            m = re.match(r"^([A-Za-z_]\w*)=(.*)$", words[i])
            if m:
                val = _expand(m.group(2), vars_)
                if val is not None:
                    vars_[m.group(1)] = val
                if m.group(1) == ONE_SIDED_REASON:
                    here = m.group(2).strip()
            elif words[i] not in HOOK_PREFIX:
                break
            i += 1
        rest = words[i:]
        if not rest:
            reason = reason if here is None else here
            continue
        head = os.path.basename(rest[0])
        if head == "cd":
            dest = _expand(rest[1], vars_) if len(rest) > 1 else os.path.expanduser("~")
            if dest is not None:
                cwd = os.path.normpath(dest if os.path.isabs(dest) or not cwd else os.path.join(cwd, dest))
            continue
        if head not in ("lp", "lpr"):
            continue
        found = True
        qflag = "-d" if head == "lp" else "-P"
        job = {"queue": None, "opts": [], "pdfs": [], "unresolved": False, "one_sided": reason if here is None else here}
        jobs.append(job)
        args, j = [], 0
        for a in rest[1:]:  # `OPTS="-o …"; lp $OPTS x.pdf` の option を開く
            val = _expand(a, vars_) if a.startswith("$") else None
            args.extend(val.split() if (val or "").startswith("-") else [a])
        while j < len(args):
            a = args[j]
            if a in (qflag, "-o") and j + 1 < len(args):
                job_val = _expand(args[j + 1], vars_) or args[j + 1]
                if a == "-o":
                    job["opts"].append(job_val)
                else:
                    job["queue"] = job_val
                j += 2
                continue
            if a.startswith(qflag) and len(a) > 2:
                job["queue"] = a[2:]
            elif a.startswith("-o") and len(a) > 2:
                job["opts"].append(a[2:])
            elif a.lower().endswith(".pdf") or "$" in a or any(c in a for c in "*?["):
                path = _expand(a, vars_)
                if path is None:
                    unresolved = job["unresolved"] = True
                else:
                    if not os.path.isabs(path) and cwd:
                        path = os.path.join(cwd, path)
                    hits = sorted(glob.glob(path)) if any(c in path for c in "*?[") else [path]
                    job["pdfs"].extend(h for h in hits if h.lower().endswith(".pdf"))
            j += 1
        pdfs.extend(job["pdfs"])
        opts.extend(job["opts"])
        queue = job["queue"] or queue
    return found, pdfs, queue, opts, unresolved, vars_, jobs


def pdf_sizes(path):
    """PDF の頁の寸法 → {(短辺 mm, 長辺 mm)} (本体の用紙と比べる用)。"""
    out = set()
    for pg in fitz.open(path):
        w, h = pg.rect.width * 25.4 / 72, pg.rect.height * 25.4 / 72
        out.add((round(min(w, h)), round(max(w, h))))
    return out


def one_sided_jobs(jobs, pages, sides=None) -> list:
    """2 頁以上の PDF が、 理由の無いまま片面で出る lp → 1 本ずつの行。 pages = {path: 頁数}。 追えない引数のある lp は、
    command に見えた PDF 全部を見る。 number-up (1 面に何頁も) で 1 面に収まる物は数えない。"""
    out = []
    for job in jobs:
        if len(job["one_sided"]) >= 2:
            continue
        up = printer_media.lp_option(job["opts"], "number-up")
        up = int(up) if up.isdigit() and int(up) else 1
        faces = {p: -(-pages[p] // up) for p in (pages if job["unresolved"] else job["pdfs"]) if p in pages}
        if not any(n >= 2 for n in faces.values()):
            continue
        side, why, two_sided = (sides or printer_media.sidedness)(job["queue"], job["opts"])
        if side != "one":
            continue
        out.extend(f"🔴 片面: {p} = {n} 面 → 片面だと紙 {n} 枚、 両面なら {(n + 1) // 2} 枚 ({why})。 両面にする指定 = -o {two_sided}"
                   for p, n in faces.items() if n >= 2)
    return list(dict.fromkeys(out))


ONE_SIDED_FIX = [
    "  - 片面: 何を刷るかで選び直す (前の印刷の lp の引数を写さない)。 読む物 (自分用の資料・講義のノート・原稿・配る資料) = 長辺綴じの両面",
    "        = 片面の指定を上の「両面にする指定」 に替えて打ち直す。 片面が求められる物 (窓口に出す様式・コピー機に掛ける原稿・",
    "        貼り出す物・1 頁ずつ分けて使う物) だけ、 command の頭に " + ONE_SIDED_REASON + "='<片面にする理由>' を付ける。",
]


def hook(payload: dict, env=None, printer_check=None, sides=None) -> tuple:
    """PreToolUse(Bash) の入力 → (exit code, stderr の文)。 `lp` / `lpr` に .pdf を渡す command だけを見て、 PDF ごとに
    inspect を回す。 1 本でも FAIL なら 2 (= 実行前に止め、 理由を model に返す)。 それ以外・読めない入力は 0 (fail-open)。
    2 頁以上の PDF が理由の無いまま片面で出る lp も 2 (one_sided_jobs、 conventions/office-automation.md#duplex-by-use)。
    PDF が通ったら、 lp の queue の本体にトレイの用紙を聞き (lib/printer_media.py)、 PDF の寸法と合わなければ 2。

    見るのは lp / lpr の引数の PDF だけ: 以前は command 中の全 .pdf を見ていたので、 `preflight 元.pdf --rasterize 刷る.pdf
    && lp 刷る.pdf` のように同じ command で作ってから刷ると、 作る元の (宣言の無い) PDF で止まった (実測)。 追えない引数
    ($f・command 置換) や lp が段の先頭に無い形 (xargs lp 等) では、 取りこぼさないよう従来どおり全 .pdf を見る。

    止め方を確認 (ask) にしないのは、 確認の dialog に理由が出ない build がある (conventions/hook-authoring.md
    #build-dependent-docs-drift) = user は理由を見ずに承認し、 model も直し方を知らないまま刷るため。"""
    env = os.environ if env is None else env
    if env.get("PRINT_PREFLIGHT_DISABLE") == "1":
        return 0, ""
    cmd = ((payload or {}).get("tool_input") or {}).get("command") or ""
    if ".pdf" not in cmd or not HOOK_LP.search(cmd):
        return 0, ""
    cwd = (payload or {}).get("cwd") or ""
    found, paths, queue, opts, unresolved, vars_, jobs = lp_targets(cmd, cwd)
    if not found or unresolved:
        for m in HOOK_PDF.finditer(cmd):
            tok = m.group(1).strip("\"'")
            path = os.path.expanduser(tok) if tok.startswith("~/") else tok
            if not os.path.isabs(path) and cwd:
                path = os.path.join(cwd, path)
            paths.append(path)
    if not found:  # lp が段の先頭に無い形 (xargs lp・sh -c 'lp …') = command の字から queue と -o を拾う
        q = re.search(r"\s-[dP]\s*([\w.-]+)", cmd)
        why = re.search(ONE_SIDED_REASON + r"=(\S+)", cmd)
        jobs = [{"queue": q.group(1) if q else None, "opts": re.findall(r"\s-o\s*([\w.-]+=[\w.-]+)", cmd), "pdfs": [],
                 "unresolved": True, "one_sided": why.group(1).strip("\"'") if why else ""}]
    fails, sizes, seen, pages = [], set(), set(), {}
    for path in paths:
        if path in seen or not os.path.isfile(path):
            continue
        seen.add(path)
        try:
            findings, infos = inspect(path, env=env)
            sizes |= pdf_sizes(path)
            pages[path] = fitz.open(path).page_count
        except Exception as e:  # noqa: BLE001 - 読めない PDF は止めずに知らせない (fail-open、 lp 側が失敗を出す)
            print(f"pdf-print-preflight --hook: {path} を読めない ({type(e).__name__})", file=sys.stderr)
            continue
        if findings:
            fails.append(f"── {path}\n" + "\n".join(["  · " + i for i in infos] + ["  " + f for f in findings]))
    one_sided = one_sided_jobs(jobs, pages, sides)
    if one_sided and not fails:
        return 2, "\n".join([
            "[print-preflight] 2 頁以上の PDF を片面で刷ろうとしている (片面にする理由が command に無い):",
            *["  " + x for x in one_sided], "",
            "対処 (直してから lp を打ち直す):", *ONE_SIDED_FIX,
            "正本: conventions/office-automation.md#duplex-by-use",
        ])
    if not fails:
        if not (found and sizes) or "0" in (env.get("PRINT_PREFLIGHT_PRINTER"), vars_.get("PRINT_PREFLIGHT_PRINTER")):
            return 0, ""
        pf, _ = (printer_check or printer_media.check)(queue, sizes, opts, names=PAPER_NAMES)
        if not pf:
            return 0, ""
        if any(f.startswith(printer_media.UNREACHABLE) for f in pf):
            why = (vars_.get("PRINT_PREFLIGHT_QUEUE_REASON") or env.get("PRINT_PREFLIGHT_QUEUE_REASON") or "").strip()
            if len(why) >= 2:
                return 0, ""   # 網が戻ってから刷られるのを承知で queue に積む (理由つき)
            return 2, "\n".join([
                "[print-preflight] 本体に届いていない — このまま lp に渡すと、 網が戻ったときに無人で遅れて刷られる:",
                *["  " + f for f in pf], "",
                "対処: この機械をプリンタの網につないでから lp を打ち直す (本人に頼む)。 送ってしまった job は lpstat -o で見て cancel する。",
                "      遅れて刷られるのを承知で queue に積むときだけ、 command の頭に PRINT_PREFLIGHT_QUEUE_REASON='<理由>' を付ける。",
                "正本: conventions/office-automation.md#printer-unreachable",
            ])
        return 2, "\n".join([
            "[print-preflight] 本体の用紙が PDF と合わない — このまま刷ると本体の設定どおりの紙に出る:",
            *["  " + f for f in pf], "",
            "対処: 本体 (操作パネル) の用紙サイズ設定とトレイの紙を PDF に合わせてから lp を打ち直す (user に頼む)。",
            "      意図して別の紙に刷る (縮小・拡大) 時と、 本体の報告が誤っていると現物で確かめた時だけ、 command の頭に PRINT_PREFLIGHT_PRINTER=0 を付ける (本体に聞かない)。",
            "正本: conventions/office-automation.md#printer-media-ipp",
        ])
    msg = "\n".join([
        "[print-preflight] 印刷前 preflight FAIL — この PDF はそのまま lp に渡さない (文字化け / 窓口に出さない頁 / どの頁を出すかの宣言なし / 様式の案件の出力が今の関門に落ちる):",
        *fails, *["  " + x for x in one_sided], "",
        "対処 (直してから lp を打ち直す):",
        "  - 頁: 窓口に出す頁だけの file を作る = pdf-print-preflight.py <元の PDF> --extract <刷る.pdf> --pages <頁>",
        "        (lp -o page-ranges は無視される queue がある = 頁は file で選ぶ。 説明書き・記載例・控え・マスタ・白紙は刷らない。",
        "         本当に要る頁なら --include-flagged '<理由>'。 様式の記入 map を持つ生成道具なら、 提出頁だけを出力するよう直す。",
        "         配布物のように全頁とも出す物だと頁の一覧で確かめたなら --pages all で『全頁を提出頁』 と宣言する)",
        "  - font: 🔴 のとき / 記号・数式の多い文書 / その queue で化けた実績があるときは --rasterize で",
        "        RGB 600dpi raster 版を作って刷る (認印は RGB でしか朱が残らない)。 ⚠️ font の ✓ は「既知の壊れ方が",
        "        無い」 であって RIP が全 glyph を出す保証ではない = 正しく subset 埋め込みされた CM Type1 でも",
        "        laser queue が記号 (slash・Greek) を落とした実測がある。 化けは 1 部目の現物でしか分からない。",
        "  - 様式の案件: 前の issue の出力 = 今の issue の出力 (上の行に名前) を刷る。 今の関門に落ちる出力 = formcase.py reopen → build で",
        "        作り直す (作った後に検査が強くなった出力は、 作った時の合格を持ち越さない)。 そのまま出すと人が決めたなら、 その言葉を",
        "        formcase.py annotate --gate-waiver に記録する (規約 = conventions/form-case-pipeline.md#regate)。",
        *(ONE_SIDED_FIX if one_sided else []),
        "  - 刷る頁の一覧 (上) を user に 1 行で伝えてから刷る。 crop 目視 + remote の user には全頁 PNG。",
        "正本: conventions/office-automation.md#print-preflight / #print-submission-pages-only",
    ])
    return 2, msg


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", nargs="?")
    ap.add_argument("--template", help="雛形 PDF (page 数比較)")
    ap.add_argument("--expect-pages", type=int)
    ap.add_argument("--rasterize", metavar="OUT_PDF", help="検査後に RGB raster 版を書き出す")
    ap.add_argument("--extract", metavar="OUT_PDF", help="頁を選んだ vector 版を書き出す (--pages と使う)")
    ap.add_argument("--pages", help="OUT に入れる頁 = 窓口に出す頁 (all / 1-2,4 / changed)")
    ap.add_argument("--include-flagged", metavar="REASON", help="説明書き等に見える頁を理由つきで残す")
    ap.add_argument("--changed-from", metavar="OLD_PDF", help="前に刷った版と頁ごとに比べる")
    ap.add_argument("--dpi", type=int, default=600)
    ap.add_argument("--fit-paper", metavar="NAME",
                    help="--rasterize の各頁を用紙 NAME (a4 / a3 …) に縮め (拡げ) て中央に置く (本体が PDF の用紙を扱えないとき)")
    ap.add_argument("--printer", nargs="?", const="", metavar="QUEUE",
                    help="本体にトレイの用紙を IPP で聞いて PDF と比べる (QUEUE 省略 = 既定の送信先)")
    ap.add_argument("--template-xlsx", metavar="雛形.xlsx", help="雛形との照合 (図形の字・見出し) を手で指定 (宣言が無い PDF 用)")
    ap.add_argument("--target", action="append", help="--template-xlsx の対象 'sheet' / 'sheet!A1:AH60' (繰り返し可)")
    ap.add_argument("--hook", action="store_true",
                    help="PreToolUse(Bash) hook として動く: 入力 JSON を stdin から読み、 lp に渡す PDF が FAIL なら exit 2")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest(); return 0
    if a.hook:
        import json
        try:
            payload = json.loads(sys.stdin.read() or "{}")
        except ValueError:
            return 0
        rc, msg = hook(payload)
        if msg:
            print(msg, file=sys.stderr)
        return rc
    if not a.pdf:
        ap.error("pdf を指定 (or --selftest)")
    rc = run_checks(a, ap)
    if a.printer is not None:
        # --fit-paper で書き出したときは、 刷る file (書き出した方) の用紙を本体と比べる
        printed = a.rasterize if (a.fit_paper and a.rasterize and os.path.exists(a.rasterize)) else a.pdf
        if printed != a.pdf:
            print(f"  · 本体と比べるのは書き出した file ({os.path.basename(printed)}) の用紙")
        pf, pi = printer_media.check(a.printer or None, pdf_sizes(printed), names=PAPER_NAMES)
        for i in pi:
            print("  ·", i)
        for f in pf:
            print(" ", f)
        rc = rc or (1 if pf else 0)
    return rc


def _is_blocker(findings) -> list:
    """raster にしても直らない 🔴 (雛形との照合・様式の案件の受け入れ)。 font の 🔴 は raster が直すので含めない。"""
    return [f for f in findings if f.startswith(ADMIT_PREFIX) or f.startswith("🔴 雛形の図形の字が無い")]


def _source_blockers(path) -> list:
    """--pages で刷る版を作る前に、 元の PDF の雛形との照合と様式の案件の受け入れだけを見る (頁・font は作った版で見る)。"""
    try:
        rec = read_record(fitz.open(path))
    except Exception:  # noqa: BLE001
        return []
    out = []
    if rec and rec.get("fidelity"):
        out += fidelity_check(path, rec["fidelity"])[0]
    out += formcase_admission(path, rec)[0]
    return _is_blocker(out) + [f for f in out if f.startswith("   ")]


def run_checks(a, ap):
    """--printer 以外の CLI の検査 (頁・font・用紙の寸法・書き出し) → exit code。"""
    if a.rasterize and a.extract:
        ap.error("--rasterize と --extract はどちらか 1 つ")
    out = a.rasterize or a.extract
    if a.pages and not out:
        ap.error("--pages は --rasterize か --extract と使う (刷る頁だけの file を作る)")
    fit = None
    if a.fit_paper:
        if not a.rasterize:
            ap.error("--fit-paper は --rasterize と使う (縮めるのは raster 版)")
        try:
            fit = fit_size(a.fit_paper)
        except ValueError as e:
            ap.error(str(e))

    changed = None
    if a.changed_from:
        changed = changed_pages(fitz.open(a.pdf), fitz.open(a.changed_from))
        same = [k for k in range(1, fitz.open(a.pdf).page_count + 1) if k not in changed]
        print(f"  · 前に刷った版 ({os.path.basename(a.changed_from)}) と比べて変わった頁: "
              + (", ".join(f"p.{k}" for k in changed) or "なし") + " / 同じ頁: " + (", ".join(f"p.{k}" for k in same) or "なし"))
        if changed and same:
            print("    → 刷り直すのは変わった頁だけでよい: --pages changed")

    if a.pages:
        src_doc = fitz.open(a.pdf)
        try:
            sel, flagged, off = _select(src_doc, a.pages, changed)
        except ValueError as e:
            print(f"  🔴 {e}")
            return 1
        if off:
            print("  🔴 宣言で窓口に出さないとされた頁を選んでいる: " + ", ".join(off))
            if not a.include_flagged:
                print("  ✗ 書かない。 本当に刷るなら --include-flagged '<理由>'")
                return 1
        if flagged and not a.include_flagged:
            print("  🔴 窓口に出さない頁に見える頁を選んでいる: " + ", ".join(flagged))
            print("  ✗ 書かない。 --pages から外す。 本当に窓口に出す (or 読むために刷る) なら --include-flagged '<理由>'")
            return 1
        sf = _source_blockers(a.pdf)
        if sf:
            for f in sf:
                print(" ", f)
            print("  ✗ 書かない (元の PDF が雛形との照合・様式の案件の受け入れに落ちる = 刷る版を作らない)")
            return 1
        write_selected(a.pdf, out, sel, raster=bool(a.rasterize), dpi=a.dpi, include_flagged=a.include_flagged, fit=fit)
        kind = f"raster 版 ({a.dpi} dpi RGB)" if a.rasterize else "vector 版"
        print(f"  ✅ {kind}: {out} ({os.path.getsize(out)//1024} KB、 元の {src_doc.page_count} 頁から "
              + ", ".join(f"p.{k}" for k in sel) + " を提出頁として宣言) — 印刷はこちらを lp に渡す")
        findings, infos = inspect(out, a.expect_pages, a.template)
        for i in infos:
            print("  ·", i)
        for f in findings:
            print(" ", f)
        return 1 if findings else 0

    fid = {"template": a.template_xlsx, "targets": a.target or [], "drop": [], "blank": None} if a.template_xlsx else None
    findings, infos = inspect(a.pdf, a.expect_pages, a.template, fidelity=fid)
    for i in infos:
        print("  ·", i)
    for f in findings:
        print(" ", f)
    if a.rasterize:
        if _is_blocker(findings):
            print("  ✗ raster 版を書かない (元の PDF が雛形との照合・様式の案件の受け入れに落ちる = 刷る版を作らない)")
            return 1
        out = rasterize(a.pdf, a.rasterize, a.dpi, fit=fit)
        print(f"  ✅ raster 版: {out} ({os.path.getsize(out)//1024} KB, {a.dpi} dpi RGB) — 印刷はこちらを lp に渡す")
        of, _ = inspect(out, a.expect_pages, a.template)
        page_bad = [f for f in of if f.startswith("🔴 頁:") or "page 数" in f]
        if page_bad:
            print("  ⚠️ この raster は頁の検査で止まる (lp の前の gate も同じ判定):")
            for f in page_bad:
                print("   ", f)
            print("   ", PAGE_FIX)
        return 0 if not any("page 数" in f or f.startswith("🔴 頁:") for f in of) else 1
    if a.extract:
        print("  🔴 --extract は --pages と使う")
        return 1
    if findings:
        print("  ✗ preflight FAIL — このまま lp に渡さない")
        return 1
    print("  ✓ preflight PASS (位置ずれは別途 crop 画像で目視)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
