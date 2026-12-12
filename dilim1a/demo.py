#!/usr/bin/env python3
"""Dilim 1a demosu: pan başlığı gövde duvarı 3 mm -> 4 mm -> 3 mm.

Her turda orkestratör işleri üretir, adaptörleri koşturur, sözleşmeyi doğrular, sonucu modele yazar.
  1) 3 mm : gövde ve toplam hesaplanır; PAN-007 sağlanır
  2) 4 mm : gövde yeniden hesaplanır, toplam 1,5 kg'ı aşar; PAN-007 kalır
  3) 4 mm, değişiklik yok: iki iş de önbellekten gelir, model aynı kalır
  4) 3 mm : eski girdiler önbellekten gelir, model 1. turdakiyle özdeş
"""
import difflib
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import modelio  # noqa: E402
from orchestrator import Orchestrator  # noqa: E402

WORK = HERE / "work"
shutil.rmtree(WORK, ignore_errors=True)
WORK.mkdir()
orch = Orchestrator(WORK, HERE / "pan-mekanik")
src0 = (HERE.parent / "models/PanBasligi.sysml").read_text(encoding="utf-8")


def show(title, steps):
    print(f"\n=== {title}")
    for s in steps:
        kg = ("%.4f kg" % s["değer"] if s["birim"] == "kg" else "%.3f ms" % (s["değer"] * 1e3) if s["adım"].endswith("gecikme") else "%.3f s" % s["değer"]) if s["değer"] is not None else "-"
        v = "; ".join(f"{c}: {r}" + (f" (pay %{m*100:.1f})" if m is not None else "") for c, r, m in s["hükümler"]) or "-"
        pay = f"  [hesaplanan pay %{s['hesaplanan_pay']*100:.0f}]" if s.get("hesaplanan_pay") is not None else ""
        print(f"  {s['adım']:<16} {s['adaptör']:<15} koşu ...{s['koşu']}  {'ÖNBELLEK' if s['önbellek'] else 'koşuldu '}  {kg:<10} {v}{pay}")


src1, st = orch.cycle(src0)
show("1. tur: duvar 3 mm", st)
(WORK / "model_tur1.sysml").write_text(src1, encoding="utf-8")

src2, st = orch.cycle(modelio.set_attribute_value(src1, "Govde", "wallThickness", 4))
show("2. tur: duvar 4 mm", st)

src3, st = orch.cycle(src2)
show("3. tur: değişiklik yok", st)
print("  model değişti mi:", src3 != src2)

src4, st = orch.cycle(modelio.set_attribute_value(src3, "Govde", "wallThickness", 3))
show("4. tur: duvar tekrar 3 mm", st)
print("  1. turdaki modelle özdeş mi:", src4 == src1)

print("\n=== 1. turda modelde değişen satırlar (başlangıç -> geri yazılmış)")
for l in difflib.unified_diff(src0.splitlines(), src1.splitlines(), lineterm="", n=0):
    if not l.startswith(("---", "+++", "@@")):
        print(" ", l)
