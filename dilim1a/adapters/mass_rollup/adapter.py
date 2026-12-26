#!/usr/bin/env python3
"""mass-rollup: alt parçaların kütlesini çokluklarıyla toplar; ölçüt varsa hüküm SDK'dan gelir.

Girdi adlandırması: <ad>Mass (kg) ve <ad>Qty (adet, birim '1'); her <ad> için bir çift.
Çıktı: işteki tek çıktı (toplam kütle, kg).
"""
import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import payanda_sdk as sdk  # noqa: E402

VERSION = "0.1.0"   # iç içe ağaç orkestratörde düzleştirilir; adaptör satırları toplar


def handler(job, rundir, log):
    missing = job["inputs"].get("kutlesiEksik")
    if missing:
        # Eksik toplamla hüküm verilmez: ağır bir tasarım sınırın altında görünürdü.
        raise ValueError(f"kütlesi bulunamayan parça: {missing['value']['value']}")
    if not any(k.endswith("Mass") for k in job["inputs"]):
        raise ValueError("toplanacak parça kütlesi yok")
    names = sorted(k[:-4] for k in job["inputs"] if k.endswith("Mass"))
    total = 0.0
    for n in names:
        m, q = job["inputs"][n + "Mass"], job["inputs"].get(n + "Qty")
        if q is None:
            raise ValueError(f"'{n}Qty' girdisi yok")
        if m["value"].get("unit") != "kg":
            raise ValueError(f"'{n}Mass' kg olmalı, {m['value'].get('unit')} verilmiş")
        part = m["value"]["value"] * q["value"]["value"]
        total += part
        log.append(f"{n}: {q['value']['value']:g} x {m['value']['value']:g} kg ({m['source']}) = {part:.4f} kg")
    log.append(f"toplam {total:.4f} kg")
    out_name, out_spec = next(iter(job["outputs"].items()))
    return {"outputs": {out_name: {"value": round(total, 6), "unit": out_spec["unit"]}}}


if __name__ == "__main__":
    sdk.run(handler, "mass-rollup", VERSION, lambda: {"python": platform.python_version()})
