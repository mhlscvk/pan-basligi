#!/usr/bin/env python3
"""Orkestratör ELF'i modelden derlerse: profil değişince uyumsuzluk olmaz, STEP işi başarıyla koşar."""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import modelio  # noqa: E402
from orchestrator import Orchestrator  # noqa: E402

W = HERE / "work_build"
shutil.rmtree(W, ignore_errors=True)
W.mkdir()
FW = W / "fw"
shutil.copytree(HERE / "pan-yazilim", FW)
o = Orchestrator(W / "o", HERE / "pan-mekanik", sim_repo_dir=HERE / "pan-simulasyon", fw_repo_dir=FW, build_firmware=True)
s = modelio.set_attribute_value((HERE.parent / "models/PanBasligi.sysml").read_text(), "PanFirmware", "stepCruiseRate", 3300)
out, steps = o.cycle(s)
for st in steps:
    print(st["adım"], st["durum"], st.get("neden", ""), [h for h in st["hükümler"]])
ok = all(st["durum"] in ("succeeded", "atlandı") for st in steps) and any(st["adım"] == "PanFirmware STEP" for st in steps)
shutil.rmtree(W, ignore_errors=True)
print("TAMAM" if ok else "HATA")
sys.exit(0 if ok else 1)
