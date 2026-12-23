#!/usr/bin/env python3
"""attachment_record.py — mail の台帳の entry に書く `attachments:` 欄の書式と、 その状態の読み方 (書き手と読み手の単一 home)。

なぜ存在するか (一般形、 実測は下の層の記録):
  本文が「詳細は添付」 の便は、 添付を開かないと当日に要る事実 (服装・集合・担当・提出) が記録のどこにも入らない。
  記録の要約に「添付にある」 と書いただけの entry は、 後で本人が事実を尋ねたとき、 記録を探しても答えが出ない
  (実測 = 添付は暗号化 zip、 パスワードは別便で届いていたのに開いていなかった)。 書き手 (scripts/record-reply.py) は
  添付つきの便の記録を「保存した」 か「保存しない理由」 が無いと止め、 その結果をこの書式で `attachments:` に書く。
  読み手 (scripts/check-unsaved-attachments.py) は同じ述語で「保存していない添付」 を読む。 書式を別々に持つと、
  書き手が書いた値を読み手が「未保存」 と読み続ける (= recorded_ids.py と同じ理由で 1 か所に寄せる)。

書式 (= value_for が書く。 規約 = conventions/mail-thread-ledger.md#attachment-substance):
  保存した:      "保存済み: <名前>, <名前> → <保存先>"
  名前を付け替えて保存した (中身の sha256 で照らした = locate_in_dir):
                 "保存済み: <名前>, <名前> → <保存先> (<届いた名前> は <保存した名前> の名で)"
  暗号化 zip を保存したが、 パスワードが未着で開いていない:
                 "保存済み: <名前> → <保存先> (暗号化 zip・未展開 = パスワードの便を待つ)"
  保存しない:    "保存しない (<理由>): <名前>, <名前>"
  開かずに記録した (無人の書き手):
                 "未保存 (<誰がなぜ開いていないか>): <名前>, <名前>"
                 = 保存すると決めたのでも、 しないと決めたのでもない。 拾った人が開くまで読み手が出し続ける
  添付が無い:    欄を書かない (既存の台帳には "なし" と書いた entry もある = state_of が読む)

state_of (欄の値 → 状態):
  pending = "未保存" で始まる部分がある (= 開いた人がいない。 " / " で継ぎ足した値は、 1 つでも残っていれば pending)
  absent  = 欄が無い (道具が書く前の記録。 添付があったかは他の手がかり = 要約の語・Gmail で見る)
  none    = "なし" / "無し" / "none" / 空
  skipped = "保存しない" で始まる
  locked  = "未展開" を含む (= 開いていない。 読み手は未保存と同じに扱う)
  saved   = "保存済み" で始まる、 または "→" を含む (手で「<名前> → <置き場所>」 と書いた既存の記録)
  noted   = それ以外の文 (手で名前や説明だけを書いた既存の記録 = 人が何かを書いた = 読み手は出さない)

mentions_attachment (要約・件名に添付を示す語があるか): 添付 / 別紙 / 別便 / zip / パスワード / attach / enclosed。
  欄の無い古い entry で「添付があったはず」 を Gmail を引かずに知る手がかり (過去分の洗い出しも同じ語で回す)。
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from pathlib import Path

SAVED = "保存済み"
SKIPPED = "保存しない"
PENDING = "未保存"
JOIN = " / "   # 別の message の添付の値を継ぎ足すときの区切り (書き手 = record-reply.set_attachments_text)
LOCKED_MARK = "暗号化 zip・未展開 = パスワードの便を待つ"
NONE_VALUES = {"", "なし", "無し", "none", "None", "n/a"}
MENTION_RE = re.compile(r"添付|別紙|別便|zip|ZIP|パスワード|パスワ-ド|attach|enclosed|password", re.IGNORECASE)


def _names(atts: list[dict]) -> str:
    return ", ".join(dict.fromkeys(str(a.get("filename") or "?") for a in atts))


def value_for(atts: list[dict], saved_dir: str | None = None, skip_reason: str | None = None, locked: bool = False,
              saved_as: list[str | None] | None = None, pending_reason: str | None = None) -> str:
    """atts (= gmail_read.attachment_parts の dict 列) の記録の値。 saved_dir / skip_reason / pending_reason のどれか 1 つ。
    saved_as (= locate_in_dir の結果) で名前の違う添付は「(<届いた名前> は <保存した名前> の名で)」 を付ける。"""
    if pending_reason is not None:
        return f"{PENDING} ({pending_reason.strip()}): {_names(atts)}"
    if skip_reason is not None:
        return f"{SKIPPED} ({skip_reason.strip()}): {_names(atts)}"
    v = f"{SAVED}: {_names(atts)} → {saved_dir}"
    pairs = renamed(atts, saved_as)
    if pairs:
        v += " (" + "、 ".join(f"{got} は {s} の名で" for got, s in pairs) + ")"
    return v + (f" ({LOCKED_MARK})" if locked else "")


def renamed(atts: list[dict], saved_as: list[str | None] | None) -> list[tuple[str, str]]:
    """名前を付け替えて保存した添付の (届いた名前, 保存した名前) の組 (重ねない)。 saved_as = locate_in_dir の結果。"""
    return list(dict.fromkeys((str(a.get("filename") or "?"), s) for a, s in zip(atts, saved_as or [])
                              if s and _nfc(s) != _nfc(Path(str(a.get("filename") or "?")).name)))


def state_of(value) -> str:
    if value is None:
        return "absent"
    s = str(value).strip()
    if s in NONE_VALUES:
        return "none"
    if any(part.strip().startswith(PENDING) for part in s.split(JOIN)):
        return "pending"   # 継ぎ足した値の一部でも開いていなければ、 ほかが保存済みでも開いていない
    if s.startswith(SKIPPED):
        return "skipped"
    if "未展開" in s:
        return "locked"
    if s.startswith(SAVED) or "→" in s:
        return "saved"
    return "noted"


def mentions_attachment(*texts) -> bool:
    return any(MENTION_RE.search(str(t or "")) for t in texts)


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def locate_in_dir(atts: list[dict], d: Path, fetch=None) -> list[str | None]:
    """各添付が保存先 d の中のどの名前で在るか (atts と同じ並び、 見つからなければ None)。 d が無ければ全部 None。

    まず名前で照らす (macOS の file 名は NFD のことがある = NFC にそろえて比べる)。 名前で見つからない添付は、
    fetch(添付の dict) が返す中身の sha256 を、 d の直下の file (隠し file を除く) の sha256 と照らす (大きさが同じ
    file だけ hash を取る)。 fetch が無い・中身を返さない添付は名前だけで照らす。 名前で別の添付に取られた file とも照らす
    (中身が同じなら、 その添付を保存した file と言える = 同じ中身の添付が 2 つの名前で届き、 1 つだけ保存した場合も受け付ける)。

    なぜ (実測): 添付を分かる名前に付け替えて保存すると (中身の sha256 は一致)、 名前だけで照らす道具が「保存されて
    いない」 と断り、 記録の turn が「保存しない」 の理由欄に「保存済み」 と書いて通した = 欄の状態と文が食い違った。"""
    if not d.is_dir():
        return [None] * len(atts)
    entries = list(d.iterdir())
    have = {_nfc(p.name): p.name for p in entries}
    found: list[str | None] = [have.get(_nfc(Path(str(a.get("filename") or "?")).name)) for a in atts]
    if fetch is None or all(found):
        return found
    cands = [p for p in entries if p.is_file() and not p.name.startswith(".")]
    if not cands:
        return found   # 照らす file が無い = 添付の中身を読みに行かない
    digests: dict[Path, str] = {}
    for i, a in enumerate(atts):
        if found[i] is not None:
            continue
        try:
            data = fetch(a)
        except Exception:
            data = None
        if not data:
            continue
        want = hashlib.sha256(data).hexdigest()
        for p in cands:
            if p.stat().st_size != len(data):
                continue
            if p not in digests:
                digests[p] = _sha256_file(p)
            if digests[p] == want:
                found[i] = p.name
                break
    return found


def missing_in_dir(atts: list[dict], d: Path, fetch=None) -> list[str]:
    """保存先 d に無い添付の名前 (照らし方 = locate_in_dir)。 d が無ければ全部。"""
    return [str(a.get("filename") or "?") for a, s in zip(atts, locate_in_dir(atts, d, fetch)) if s is None]


def extracted_beside(atts: list[dict], d: Path, saved_as: list[str | None] | None = None) -> bool:
    """保存先に添付そのもの以外の file があるか (= 暗号化 zip を開いた中身が隣にある、 と読む)。
    saved_as (= locate_in_dir の結果) を渡すと、 名前を付け替えて保存した添付そのものも「添付」 に数える。"""
    if not d.is_dir():
        return False
    names = {_nfc(Path(str(a.get("filename") or "")).name) for a in atts}
    names |= {_nfc(s) for s in (saved_as or []) if s}
    return any(_nfc(p.name) not in names and not p.name.startswith(".") for p in d.iterdir())


def selftest() -> int:
    import tempfile
    fails = []

    def expect(label, cond):
        print(f"  [{'PASS' if cond else 'FAIL'}] {label}")
        if not cond:
            fails.append(label)

    atts = [{"filename": "案内.zip"}, {"filename": "別紙.pdf"}, {"filename": "案内.zip"}]
    v_saved = value_for(atts, saved_dir="docs/x/")
    v_locked = value_for(atts[:1], saved_dir="docs/x/", locked=True)
    v_skip = value_for(atts, skip_reason="同じ資料を別便で受領済み")
    expect("value_for: 保存した・名前は重ねない", v_saved == "保存済み: 案内.zip, 別紙.pdf → docs/x/")
    expect("value_for: 保存しない", v_skip == "保存しない (同じ資料を別便で受領済み): 案内.zip, 別紙.pdf")
    expect("state_of: 書いた値を書いたとおりに読む (round-trip)",
           (state_of(v_saved), state_of(v_locked), state_of(v_skip)) == ("saved", "locked", "skipped"))
    v_pend = value_for(atts, pending_reason="無人の当番は開いていない")
    expect("value_for: 開かずに記録した (理由・名前)、 state_of は pending",
           v_pend == "未保存 (無人の当番は開いていない): 案内.zip, 別紙.pdf" and state_of(v_pend) == "pending")
    expect("state_of: 継ぎ足した値は、 1 つでも未保存が残っていれば pending (前後どちらでも)・未保存の語が文の中にあるだけなら別",
           (state_of(v_saved + JOIN + v_pend), state_of(v_pend + JOIN + v_saved), state_of(v_skip + JOIN + v_pend),
            state_of(v_saved + JOIN + v_skip), state_of("a.pdf (= 未保存の別紙は無い)"))
           == ("pending", "pending", "pending", "saved", "noted"))
    expect("state_of: 既存の手書きの形 (なし / 名前 → 置き場所 / 名前だけ) と欄が無い",
           (state_of("なし"), state_of("a.zip (2 本) → grant/x/"), state_of("a.xlsx (= 参考)"), state_of(None))
           == ("none", "saved", "noted", "absent"))
    expect("mentions_attachment: 添付・zip・別便・パスワードの語", mentions_attachment("詳細は添付の zip")
           and mentions_attachment(None, "パスワードは別便") and not mentions_attachment("会議の日程", None))
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        (d / unicodedata.normalize("NFD", "案内.zip")).write_bytes(b"x")
        expect("missing_in_dir: NFD の file 名も同じ名前と読む・無い名前を返す", missing_in_dir(atts, d) == ["別紙.pdf"])
        expect("extracted_beside: 添付だけなら False", not extracted_beside(atts, d))
        (d / "中身.pdf").write_bytes(b"y")
        expect("extracted_beside: 隣に別の file があれば True", extracted_beside(atts, d))
        expect("missing_in_dir: 保存先が無ければ全部", missing_in_dir(atts[:2], d / "nope") == ["案内.zip", "別紙.pdf"])
    # 名前を付け替えて保存した添付 = 中身の sha256 で照らす (fetch が中身を返すときだけ)
    blobs = {"z": b"zip-bytes", "p": b"%PDF-1.7 invoice"}
    renamed = [{"filename": "案内.zip", "attachmentId": "z"}, {"filename": "invoice.pdf", "attachmentId": "p"}]
    fetch = lambda a: blobs.get(a.get("attachmentId"))  # noqa: E731
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        (d / "案内.zip").write_bytes(b"zip-bytes")
        (d / unicodedata.normalize("NFD", "請求書_甲野.pdf")).write_bytes(b"%PDF-1.7 invoice")
        (d / "別の資料.pdf").write_bytes(b"%PDF-1.7 other!!")   # 大きさは同じ・中身が違う
        loc = locate_in_dir(renamed, d, fetch)
        expect("locate_in_dir: 名前で在るものは名前、 名前の違うものは中身の sha256 で保存先の名前を返す",
               loc[0] == "案内.zip" and loc[1] is not None and _nfc(loc[1]) == "請求書_甲野.pdf")
        expect("locate_in_dir: fetch が無ければ名前だけ (前の挙動)", locate_in_dir(renamed, d) == ["案内.zip", None]
               and missing_in_dir(renamed, d) == ["invoice.pdf"])
        expect("missing_in_dir: fetch を渡すと付け替えた名前の添付は無いと言わない", missing_in_dir(renamed, d, fetch) == [])
        expect("locate_in_dir: 中身が違えば (大きさが同じでも) 見つからない・中身を返さない fetch は名前だけ",
               locate_in_dir(renamed, d, lambda a: b"%PDF-1.7 nomatch" if a.get("attachmentId") == "p" else None)[1] is None
               and locate_in_dir(renamed, d, lambda a: None)[1] is None)
        expect("locate_in_dir: fetch が例外を出しても止まらない (名前だけで照らす)",
               locate_in_dir(renamed, d, lambda a: 1 / 0) == ["案内.zip", None])
        v_ren = value_for(renamed, saved_dir="docs/y/", saved_as=loc)
        expect("value_for: 付け替えた名前を書く・名前の同じ添付には付けない",
               _nfc(v_ren) == "保存済み: 案内.zip, invoice.pdf → docs/y/ (invoice.pdf は 請求書_甲野.pdf の名で)"
               and state_of(v_ren) == "saved")
        (d / "別の資料.pdf").unlink()
        expect("extracted_beside: 付け替えて保存した添付そのものは中身と数えない (saved_as)",
               not extracted_beside(renamed, d, loc) and extracted_beside(renamed, d))
        calls = []
        (d / "empty").mkdir()
        expect("locate_in_dir: 照らす file の無い保存先では添付の中身を読みに行かない",
               locate_in_dir(renamed, d / "empty", lambda a: calls.append(a) or b"x") == [None, None] and not calls)
    print(f"selftest: {'ALL PASS' if not fails else 'FAIL ' + str(len(fails))}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(selftest())
