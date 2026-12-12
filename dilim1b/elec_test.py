#!/usr/bin/env python3
"""Dilim 1b: kart-model-firmware tutarlılığı (PAN-VC-010). Üç durum: tutarlı, pin uyumsuz, kart ölçüsü uyumsuz."""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "dilim1a"))
import modelio  # noqa: E402
from orchestrator import Orchestrator  # noqa: E402

D = HERE.parent / "dilim1a"
W = HERE / "work_elec"
shutil.rmtree(W, ignore_errors=True)
W.mkdir()
shutil.copytree(D / "pan-yazilim", W / "fw")
shutil.copytree(HERE / "pan-elektronik", W / "el")
o = Orchestrator(W / "o", D / "pan-mekanik", sim_repo_dir=D / "pan-simulasyon", fw_repo_dir=W / "fw", elec_repo_dir=W / "el")
s0 = (D.parent / "models/PanBasligi.sysml").read_text()


def verdict(steps):
    for st in steps:
        if st["adım"].endswith("kart"):
            return st["durum"], st["hükümler"], st["değer"]


ok = True
out, steps = o.cycle(s0)
r = verdict(steps); print("tutarlı          ", r); ok &= r[1][0][1] == "passed" and r[2] == 0
(W / "fw/pins.yaml").write_text("pins:\n  STEP: PA4\n  DIR: PA1\n  EN: PA2\n")
out, steps = o.cycle(out)
r = verdict(steps); print("pin uyumsuz      ", r); ok &= r[1][0][1] == "failed" and r[2] == 1
shutil.copy(D / "pan-yazilim/pins.yaml", W / "fw/pins.yaml")
out, steps = o.cycle(out)
r = verdict(steps); print("pin düzeltildi   ", r); ok &= r[1][0][1] == "passed"
out2 = modelio.set_attribute_value(out, "SurucuKart", "envelopeLength", 70)
out2, steps = o.cycle(out2)
r = verdict(steps); print("zarf 60->70      ", r); ok &= r[1][0][1] == "failed"
shutil.rmtree(W, ignore_errors=True)
print("TAMAM" if ok else "HATA")
sys.exit(0 if ok else 1)
