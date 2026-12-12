#!/usr/bin/env python3
"""SysML v2 modelinden StrictDoc görünümü (Dilim 1b): gereksinimler .sdoc olarak üretilir; HTML ve ReqIF çıktısı
`strictdoc export` ile alınır. Model tek kaynaktır; bu dosya yalnız türetilmiş bir görünümdür (elle düzenlenmez).
Kullanım: strictdoc_export.py MODEL.sysml ÇIKIŞ_DİZİNİ
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dilim1a"))
import modelio  # noqa: E402

REQ = re.compile(r"requirement\s+def\s+<'([^']+)'>\s*(\w+)\s*\{(.*?)\n    \}", re.S)
DOC = re.compile(r"doc\s*/\*\s*(.*?)\s*\*/", re.S)
VER = re.compile(r"verification\s+def\s+<'([^']+)'>\s*(\w+)\s*\{(.*?)\n    \}", re.S)


def export(src):
    m = modelio.read(src)
    usage_of = {d: u for u, d in m.requsages.items()}                     # def -> kullanım adı
    verifs = {}                                                            # kullanım adı -> [vaka kısa adı]
    for _, d in m.verdefs.items():
        if d["verifies"]:
            verifs.setdefault(d["verifies"], []).append(d["short"])
    satisfy = dict(re.findall(r"satisfy\s+(\w+)\s+by\s+([\w.]+);", src))   # kullanım -> tahsis edilen eleman
    lines = ["[DOCUMENT]", f"TITLE: Pan başlığı gereksinimleri ({m.package})", "OPTIONS:", "  ENABLE_MID: False", "",
             "[TEXT]", "STATEMENT: >>>",
             "Bu belge SysML v2 modelinden otomatik üretilmiştir; düzenlemeyi modelde yapın.", "<<<", ""]
    for short, name, body in REQ.findall(src):
        doc = DOC.search(body).group(1).strip()
        use = usage_of.get(name)
        c = m.reqdefs[name]["constraint"]
        crit = f"{c['attr']} {c['op']} {c['limit']:g}" + (f" [{c['unit']}]" if c["unit"] else "") if c else "-"
        lines += ["[REQUIREMENT]", f"UID: {short}", f"TITLE: {name}", f"STATEMENT: >>>", doc, "<<<",
                  "COMMENT: >>>",
                  f"Ölçüt: {crit}. Tahsis: {satisfy.get(use, '-')}. Doğrulama: {', '.join(verifs.get(use, [])) or '-'}.",
                  "<<<", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    (out / "gereksinimler.sdoc").write_text(export(Path(sys.argv[1]).read_text(encoding="utf-8")), encoding="utf-8")
    print("yazıldı:", out / "gereksinimler.sdoc")
