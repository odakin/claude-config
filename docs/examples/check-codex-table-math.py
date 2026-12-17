#!/usr/bin/env python3
"""Check the neighboring chat fixture with Pandoc (measured with 3.10)."""

import re
import subprocess
from pathlib import Path
from xml.etree import ElementTree


def pandoc_html(reader, source, math_output):
    return subprocess.run(
        ["pandoc", "-f", reader, "-t", "html", math_output],
        input=source, encoding="utf-8", stdout=subprocess.PIPE, check=True,
    ).stdout


def check_tables(reader, source, raw_survives):
    html = pandoc_html(reader, source, "--mathjax")
    document = ElementTree.fromstring(f"<fixture>{html}</fixture>")
    raw, fixed = document.findall("table")
    for table in (raw, fixed):
        assert [cell.text for cell in table.findall("thead/tr/th")] == ["項目", "式", "右端"]

    label, content, right = raw.findall("tbody/tr/td")
    assert label.text == "閾値"
    assert right.text == ("保持" if raw_survives else "x")
    assert (content.find("span[@class='math inline']") is not None) == raw_survives

    inline = {
        "縦棒のない式": r"t\ge x",
        "閾値": r"t\ge\lvert x\rvert",
        "ノルム": r"\lVert v\rVert",
        "条件付き確率": r"P(A\mid B)",
        "ブラケット": r"\langle\psi\vert\phi\rangle",
    }
    plain = {"普通の列": "通常の文字", "長い式": "平方和の公式（表の直後）"}
    rows = fixed.findall("tbody/tr")
    assert len(rows) == len(inline) + len(plain)
    assert {row.findtext("td") for row in rows} == inline.keys() | plain.keys()
    for row in rows:
        label, content, right = row.findall("td")
        assert right.text == "保持", (reader, label.text)
        if label.text in inline:
            assert content.findtext("span[@class='math inline']") == rf"\({inline[label.text]}\)"
        else:
            assert content.text == plain[label.text]

    displays = document.findall(".//span[@class='math display']")
    assert len(displays) == 1
    assert r"\sum_{k=1}^{n} k^2" in displays[0].text
    assert r"\frac{n(n+1)(2n+1)}{6}" in displays[0].text
    assert html.index('class="math display"') > html.rindex("</table>")
    print(f"{reader}: raw right cell {'retained' if raw_survives else 'lost'}; "
          f"{len(rows)} intact rows; {len(inline)} inline math spans; 1 display after table")


def main():
    example = Path(__file__).with_name("codex-chat-math.md").read_text(encoding="utf-8")
    _, tables = example.split('## <a id="table-math-in-chat"></a>表の中の数式\n', 1)
    fixture, _ = tables.split("### Markdown パーサーでの補助試験", 1)

    # Pandoc's GFM reader uses dollar delimiters. Keep every other character.
    gfm = re.sub(r"\\\(([^\n]*?)\\\)", r"$\1$", fixture).replace(r"\[", "$$").replace(r"\]", "$$")
    check_tables("gfm", gfm, raw_survives=False)
    mathml = pandoc_html("gfm", gfm, "--mathml")
    assert mathml.count('display="inline"') == 5 and mathml.count('display="block"') == 1
    print("gfm: Pandoc emitted MathML for all corrected and control expressions")
    check_tables("markdown+tex_math_single_backslash", fixture, raw_survives=True)


if __name__ == "__main__":
    main()
