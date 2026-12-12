#!/usr/bin/env python3
"""Etki analizi öngörüsü, orkestratörün fiilen koşturduğu işlerle aynı mı? (9 değişiklik senaryosu)"""
import shutil
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import impact  # noqa: E402
import modelio  # noqa: E402
from orchestrator import Orchestrator  # noqa: E402

b = yaml.safe_load((HERE / "pan-mekanik/.payanda/binding.yaml").read_text())
s0 = (HERE.parent / "models/PanBasligi.sysml").read_text()
W = HERE / "work_imp"
shutil.rmtree(W, ignore_errors=True)
W.mkdir()
FW = W / "fw"  # ELF değişimi senaryosu için yazılım deposunun kopyası
shutil.copytree(HERE / "pan-yazilim", FW)
ELF = FW / "pan.elf"
o = Orchestrator(W / "o", HERE / "pan-mekanik", sim_repo_dir=HERE / "pan-simulasyon", fw_repo_dir=FW)
cur, _ = o.cycle(s0)
cases = {"duvar 3->4": ("Govde", "wallThickness", 4), "reduktör bütçe": ("Reduktor", "massBudget", 0.30),
         "dişli oranı": ("Reduktor", "gearRatio", 40), "yük kütlesi": ("PanUnit", "payloadMass", 3.0),
         "motor tutma torku": ("AdimMotoru", "holdingTorqueNm", 0.35), "motor sönüm": ("AdimMotoru", "dampingRatio", 0.2),
         "yok": None, "ELF değişti": "elf", "STEP seyir hızı": ("PanFirmware", "stepCruiseRate", 3300)}
# Not: son senaryoda ELF modeldeki profille uyumsuz olur; renode-step işi `failed` biter (önbelleğe alınmaz)
ok = True
for k, c in cases.items():
    if c == "elf":
        ELF.write_bytes(ELF.read_bytes() + b"\0")  # ELF yükleyicisinin yok saydığı sonek: davranış aynı, özet farklı
    new = cur if c in (None, "elf") else modelio.set_attribute_value(cur, *c)
    r = o.predict(cur, new)  # ELF özetleri depodan otomatik
    out, steps = o.cycle(new)
    ran = [s["adım"] for s in steps if not s["önbellek"]]
    pred = [p for p, _ in r["cad"]] + (["PanUnit toplam"] if r["toplam"] else []) + (["PanUnit dönüş"] if r["sim"] else []) \
        + (["PanFirmware STEP"] if r["step"] or r["elf"] else []) + (["PanFirmware gecikme"] if r["elf"] else [])
    match = sorted(ran) == sorted(pred)
    ok &= match
    print(f"{k:16} öngörü={pred} fiilen koşan={ran} suspect={r['suspect']} {'UYUMLU' if match else 'FARKLI'}")
    cur = out
shutil.rmtree(W, ignore_errors=True)
sys.exit(0 if ok else 1)
