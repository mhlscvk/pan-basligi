#!/usr/bin/env python3
"""Seçili koşum: yalnızca seçilen test durumlarını kapsayan işler koşar, işlerin vaka listesi seçilenlere süzülür.
Adaptörler çalıştırılmaz (run_job sahtedir); yalnızca hangi işlerin hangi vakalarla kurulduğu denetlenir."""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import impact  # noqa: E402
import modelio  # noqa: E402
from orchestrator import FW_ATTRS, Orchestrator  # noqa: E402

SRC = (HERE.parent / "models/PanBasligi.sysml").read_text(encoding="utf-8")
W = HERE / "work_secim"


class Sahte(Orchestrator):
    def run_job(self, job):
        self.isler.append((job["adapter"]["name"], [v["case"]["shortName"] for v in job["verifications"]]))
        outs = {k: {"value": 1.0, "unit": v["unit"]} for k, v in job["outputs"].items()}
        res = {"status": "succeeded", "jobId": job["jobId"], "finishedAt": "2026-12-16T00:00:00Z", "outputs": outs,
               "verdicts": [{"case": v["case"], "result": "pass"} for v in job["verifications"]]}
        return job, res, False


def kos(vakalar):
    shutil.rmtree(W, ignore_errors=True)
    o = Sahte(W / "o", HERE / "pan-mekanik", fw_repo_dir=HERE / "pan-yazilim",
              elec_repo_dir=HERE.parent / "dilim1b/pan-elektronik", isolate_network=False)
    o.isler = []
    _, steps = o._cycle(SRC, "PanUnit", set(vakalar) if vakalar else None)
    return o.isler, steps


hata = []
m = modelio.read(SRC)
# her bağlı vaka tek bir iş grubuna düşer
gruplar = {"kütle": Orchestrator.case_shorts(m, "PanUnit", {"massBudget"}),
           "kart": Orchestrator.case_shorts(m, "SurucuKart", {impact.ELEC_ATTR}),
           "dönüş": Orchestrator.case_shorts(m, "PanUnit", set(impact.SIM_ATTRS))}
for ad, attrs in FW_ATTRS.items():
    gruplar[ad] = Orchestrator.case_shorts(m, "PanFirmware", attrs)
print("gruplar:", gruplar)
hepsi = [c for g in gruplar.values() for c in g]
if len(hepsi) != len(set(hepsi)):
    hata.append("bir vaka iki gruba düştü")
if not all(gruplar.values()):
    hata.append("boş grup: model ya da bağlama değişmiş")

isler, steps = kos(gruplar["kütle"])
ad = {a for a, _ in isler}
if ad != {"build123d-mass", "mass-rollup"}:
    hata.append(f"kütle seçiminde koşan işler: {sorted(ad)}")
if [c for a, cs in isler for c in cs] != gruplar["kütle"]:
    hata.append(f"kütle seçiminde vakalar: {isler}")

isler, steps = kos(gruplar["kart"])
if [a for a, _ in isler] != ["kicad-check"] or [c for _, cs in isler for c in cs] != gruplar["kart"]:
    hata.append(f"kart seçiminde işler: {isler}")
if any(s["adım"] == "PanFirmware derleme" for s in steps):
    hata.append("kart seçiminde yazılım derlendi")

isler, _ = kos(["PAN-VC-999"])
if isler:
    hata.append(f"modelde olmayan vaka seçilince iş koştu: {isler}")

shutil.rmtree(W, ignore_errors=True)
for h in hata:
    print("HATA:", h)
print("TAMAM" if not hata else "HATA")
sys.exit(1 if hata else 0)
