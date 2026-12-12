#!/usr/bin/env python3
"""Payanda lisans kapısı (v1.0).

Bir CycloneDX SBOM'unu (syft çıktısı) lisans politikasına ve bileşen
envanterine karşı denetler. CI'da her imaj için çalışır; hata varsa imaj
yayımlanmaz.

Kullanım:
    python3 license_gate.py sbom.cdx.json [sbom2.cdx.json ...]
    python3 license_gate.py --inventory     # envanterin kendisini denetle
    python3 license_gate.py --selftest      # examples/ altındaki SBOM'lar

Gerekenler: pip install pyyaml
Çıkış kodu: 0 = geçti, 1 = hata var.
"""
import json
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
POLICY = yaml.safe_load((HERE / "policy.yaml").read_text(encoding="utf-8"))
INVENTORY = {c["name"]: c for c in
             yaml.safe_load((HERE / "components.yaml").read_text(encoding="utf-8"))["components"]}
ORDER = ["permissive", "weak-copyleft", "strong-copyleft", "network-copyleft", "forbidden"]


# --- SPDX ifadesi -----------------------------------------------------------

def _tokens(expr):
    return re.findall(r"\(|\)|[A-Za-z0-9.+:-]+", expr)


def _parse(tokens):
    """OR en zayıf, AND daha güçlü, WITH en güçlü bağ. (kategori, [lisanslar], [istisnalar]) döner."""
    def atom():
        t = tokens.pop(0)
        if t == "(":
            r = or_expr()
            tokens.pop(0)  # ")"
            return r
        lic = t.rstrip("+")
        cat = POLICY["licenses"].get(lic) or POLICY["licenses"].get(t)
        exc = []
        if tokens and tokens[0] == "WITH":
            tokens.pop(0)
            exc.append(tokens.pop(0))
        return (cat or "unknown", [t], exc)

    def and_expr():
        left = atom()
        while tokens and tokens[0] == "AND":
            tokens.pop(0)
            right = atom()
            left = (_strictest(left[0], right[0]), left[1] + right[1], left[2] + right[2])
        return left

    def or_expr():
        left = and_expr()
        while tokens and tokens[0] == "OR":
            tokens.pop(0)
            right = and_expr()
            # OR: alıcı seçer; en izin vereni seçeriz (bilinmeyen dal seçilmez)
            options = [x for x in (left, right) if x[0] != "unknown"] or [left]
            left = min(options, key=lambda x: ORDER.index(x[0]) if x[0] in ORDER else 99)
        return left

    return or_expr()


def _strictest(a, b):
    if "unknown" in (a, b):
        return "unknown"
    return a if ORDER.index(a) >= ORDER.index(b) else b


def classify(expr):
    if not expr:
        return "unknown", ["NOASSERTION"], []
    return _parse(_tokens(expr))


# --- SBOM -------------------------------------------------------------------

def _license_expr(comp):
    parts = []
    for l in comp.get("licenses", []):
        if "expression" in l:
            parts.append(l["expression"])
        elif "license" in l:
            parts.append(l["license"].get("id") or l["license"].get("name", "NOASSERTION"))
    if not parts:
        return None
    return " AND ".join(f"({p})" if " " in p else p for p in parts)


def _props(obj):
    return {p["name"]: p["value"] for p in obj.get("properties", [])}


def check_component(name, expr, usage, modified, where):
    errs, warns, obligations = [], [], []
    cat, lics, excs = classify(expr)
    if cat == "unknown":
        errs.append(f"[G1] {where}{name}: lisans politikada tanımlı değil ya da belirsiz ({expr or 'yok'})")
        return errs, warns, obligations
    rule = POLICY["categories"][cat]
    if cat == "forbidden":
        errs.append(f"[G2] {where}{name}: yasak lisans ({expr})")
        return errs, warns, obligations
    if usage not in rule["allowed"]:
        errs.append(f"[G3] {where}{name}: {cat} ({expr}) '{usage}' biçiminde kullanılamaz; izinli: {', '.join(rule['allowed'])}")
    req = rule.get("requires", [])
    if "unmodified" in req and modified is not False:
        errs.append(f"[G4] {where}{name}: AGPL bileşeni için 'değiştirilmedi' kaydı (modified: false) zorunlu")
    for e in excs:
        if e not in POLICY.get("exceptions", {}):
            warns.append(f"[U1] {where}{name}: bilinmeyen SPDX istisnası {e}")
    if cat == "permissive" and not any(l.startswith("LicenseRef-Payanda") for l in lics):
        obligations.append(("notice", name, expr))
    if "source-offer-on-distribution" in req:
        obligations.append(("source-offer", name, expr))
    if "unmodified-or-published" in req:
        obligations.append(("lgpl-replaceable", name, expr))
    return errs, warns, obligations


def check_sbom(sbom):
    meta = sbom.get("metadata", {}).get("component", {})
    image = meta.get("name", "(adsız imaj)")
    default_usage = _props(meta).get("payanda:defaultUsage", "link")
    errs, warns, obls = [], [], []
    if sbom.get("bomFormat") != "CycloneDX":
        errs.append("[S1] bomFormat CycloneDX değil")
    for comp in sbom.get("components", []):
        name = comp.get("name", "?")
        expr = _license_expr(comp)
        p = _props(comp)
        inv = INVENTORY.get(name, {})
        usage = p.get("payanda:usage") or inv.get("usage") or default_usage
        mod_raw = p.get("payanda:modified")
        modified = {"false": False, "true": True}.get(mod_raw, inv.get("modified"))
        if inv and expr and classify(expr)[0] != classify(inv["license"])[0]:
            warns.append(f"[U2] {name}: SBOM lisansı ({expr}) envanterdekinden ({inv['license']}) farklı kategoride; envanteri güncelleyin")
        e, w, o = check_component(name, expr, usage, modified, "")
        errs += e
        warns += w
        obls += o
    return image, errs, warns, obls


def check_inventory():
    errs, warns = [], []
    for name, c in INVENTORY.items():
        e, w, _ = check_component(name, c["license"], c["usage"], c.get("modified"), "envanter: ")
        errs += e
        warns += w
    return errs, warns


def report(title, errs, warns, obls=()):
    print(f"{title}: {'GEÇTİ' if not errs else f'{len(errs)} HATA'}")
    for e in errs:
        print("   -", e)
    for w in warns:
        print("   ~", w)
    groups = {}
    for kind, name, expr in obls:
        groups.setdefault(kind, []).append(f"{name} ({expr})")
    labels = {"notice": "NOTICE'a eklenecek", "source-offer": "Yerinde kurulumda kaynak teklifi",
              "lgpl-replaceable": "Değiştirilebilir bırakılacak (LGPL/MPL/EPL)"}
    for kind, items in groups.items():
        print(f"   · {labels[kind]}: {', '.join(items)}")
    return not errs


def selftest():
    ok = report("components.yaml (envanter)", *check_inventory())
    for f, expect_ok in [("adapter-build123d-mass.cdx.json", True), ("adapter-kibot.cdx.json", True),
                         ("bad-payanda-core.cdx.json", False)]:
        image, e, w, o = check_sbom(json.loads((HERE / "examples" / f).read_text(encoding="utf-8")))
        passed = report(f"{f} [{image}]{'' if expect_ok else ' (reddedilmeli)'}", e, w, o)
        ok &= (passed == expect_ok)
    print("\nÖz test:", "BAŞARILI" if ok else "BAŞARISIZ")
    return ok


def main(argv):
    if argv[:1] == ["--selftest"]:
        return 0 if selftest() else 1
    if argv[:1] == ["--inventory"]:
        return 0 if report("components.yaml", *check_inventory()) else 1
    if not argv:
        print(__doc__)
        return 1
    ok = True
    for f in argv:
        image, e, w, o = check_sbom(json.loads(Path(f).read_text(encoding="utf-8")))
        ok &= report(f"{f} [{image}]", e, w, o)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
