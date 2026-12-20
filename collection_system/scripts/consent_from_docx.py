"""Build app/data/consent.json (the texts shown on the in-system consent page) from the Word files.

  python -m scripts.consent_from_docx 説明文書.docx 同意書.docx --version "2026-11-05 承認版"

Use the final (approved) documents with all tracked changes accepted. The page shows the explanation document and
the consent form in full; the consent form's check items (table rows that start with □) become the check boxes,
and its signature table is replaced by the name field of the page. A paragraph that starts with 〔クライエント役のみ〕 or
〔カウンセラー役のみ〕 is shown only to that role (the tag itself is removed). Every consent records the version and a hash
of this file, so replacing the documents later does not change what earlier participants agreed to.
"""
import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "data" / "consent.json"


def _text(el):
    out = []
    for node in el.iter():
        if node.tag == W + "t":
            out.append(node.text or "")
        elif node.tag in (W + "br", W + "cr"):
            out.append("\n")
        elif node.tag == W + "tab":
            out.append(" ")
    return "".join(out).strip()


def _blocks(path):
    import xml.etree.ElementTree as ET
    with zipfile.ZipFile(path) as z:
        body = ET.fromstring(z.read("word/document.xml")).find(W + "body")
    if any(True for _ in body.iter(W + "ins")) or any(True for _ in body.iter(W + "del")):
        sys.exit(f"{path}: 変更履歴が残っています。すべて承諾してから実行してください")
    blocks = []
    for el in body:
        if el.tag == W + "p":
            t = _text(el)
            m = ROLE_TAG.match(t)
            if m:  # 〔クライエント役のみ〕… / 〔カウンセラー役のみ〕…: shown only to that role
                blocks.append({"t": "p", "text": t[m.end():], "role": ROLE_OF[m.group(1)]})
            elif t:
                blocks.append({"t": "p", "text": t})
        elif el.tag == W + "tbl":
            rows = [[_text(tc) for tc in tr.findall(W + "tc")] for tr in el.findall(W + "tr")]
            rows = [r for r in rows if any(r)]
            if rows:
                blocks.append({"t": "table", "rows": rows})
    return blocks


ROLE_TAG = re.compile(r"^〔(クライエント役|カウンセラー役)のみ〕\s*")
ROLE_OF = {"クライエント役": "client", "カウンセラー役": "counselor"}
HEAD = re.compile(r"^(■|\d+\.\s|\d+．|【|\[)")


def _mark_headings(blocks):
    for b in blocks:
        if b["t"] != "p":
            continue
        t = b["text"]
        if (HEAD.match(t) and len(t) <= 40) or (len(t) <= 12 and not re.search(r"[\d、。：]", t)):
            b["t"] = "h"
    return blocks


BLANK_DATE = re.compile(r"(令和|平成)?[\s　]*年[\s　]*月[\s　]*日")  # an unfilled date line of the template


def build(explanation, consent, version):
    expl = _mark_headings([b for b in _blocks(explanation) if not (b["t"] == "p" and BLANK_DATE.fullmatch(b["text"]))])
    raw = _blocks(consent)
    items, body = [], []
    for b in raw:
        if b["t"] == "table" and all(len(r) == 2 and r[0] == "□" for r in b["rows"]):
            items += [r[1] for r in b["rows"]]
            body.append({"t": "items"})  # the check boxes of the page go here
        elif b["t"] == "table" and any("署名" in c for r in b["rows"] for c in r):
            body.append({"t": "sign"})  # replaced by the form on the page
        elif b["t"] == "table" and len(b["rows"]) == 1 and len(b["rows"][0]) == 1:
            body.append({"t": "box", "text": b["rows"][0][0]})
        else:
            body.append(b)
    if not items:
        sys.exit(f"{consent}: 同意確認の項目（□ で始まる表の行）が見つかりません")
    data = {"version": version, "explanation": expl, "consent": _mark_headings(body), "items": items}
    data["sha256"] = hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("explanation")
    ap.add_argument("consent")
    ap.add_argument("--version", required=True)
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    data = build(a.explanation, a.consent, a.version)
    Path(a.out).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{a.out}: 説明文書 {len(data['explanation'])} 段落、同意書 {len(data['consent'])} 段落、同意項目 {len(data['items'])}")


if __name__ == "__main__":
    main()
