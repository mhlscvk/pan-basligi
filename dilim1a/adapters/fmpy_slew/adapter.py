#!/usr/bin/env python3
"""fmpy-slew: dönüş FMU'sunu (FMI 2.0) FMPy ile koşturur; 90 derece dönüş süresini çıkarır.

Girdiler modelden gelir (birimleri doğrulanır): gearRatio, payloadMass [kg], payloadRadius [mm],
holdingTorque [N m], ratedCurrent [A], phaseResistance [ohm], phaseInductance [mH], rotorTeeth, supplyVoltage [V],
driveFactor, rotorInertia [g cm2], frictionTorque [N m]; firmware STEP profili: microstep, cruiseStepRate,
startStepRate [tam adım/s], accelMs; dampingRatio (varsayım). Çıktılar: slewTime [s], loadAngleMargin [1]
(1 - en büyük yük açısı/90 derece). Birimi adında taşıyan
Real nitelikler işte birim '1' ile gelir; çevirme burada yapılır. FMU'nun özeti işte sabit.
Dönüş süresi yerleşme koşuluna (hedefe ±0,1 derece ve hız ~0) ulaşılan ilk andır; 3 s içinde
yerleşmezse çıktı 3 s'dir (sınırı aşar, hüküm failed olur) ve log'a yazılır.
"""
import platform
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import payanda_sdk as sdk  # noqa: E402

VERSION = "0.1.0"  # sürüm sözleşmedeki ADAPTER_VERSION ile aynı kalır
STOP_S = 3.0
UNIT_CHECK = {"payloadMass": "kg", "payloadRadius": "mm", "ratedCurrent": "A"}


def handler(job, rundir, log):
    import fmpy

    art = next(a for a in job["artifactsIn"] if a["role"] == "fmu")
    fmu = Path(urlparse(art["uri"]).path)
    if sdk.sha256_file(fmu) != art["sha256"]:
        raise ValueError(f"FMU özeti işteki özetle uyuşmuyor: {fmu.name}")
    v = {k: i["value"]["value"] for k, i in job["inputs"].items()}
    for k, u in UNIT_CHECK.items():
        if job["inputs"][k]["value"].get("unit") != u:
            raise ValueError(f"Girdi '{k}' {u} olmalı, {job['inputs'][k]['value'].get('unit')} verilmiş")
    start = {"gearRatio": v["gearRatio"], "payloadMass": v["payloadMass"], "payloadRadius": v["payloadRadius"] * 1e-3,
             "holdingTorque": v["holdingTorque"], "ratedCurrent": v["ratedCurrent"],
             "phaseResistance": v["phaseResistance"], "phaseInductance": v["phaseInductance"] * 1e-3,
             "rotorTeeth": v["rotorTeeth"], "supplyVoltage": v["supplyVoltage"], "driveFactor": v["driveFactor"],
             "rotorInertia": v["rotorInertia"] * 1e-7, "frictionTorque": v["frictionTorque"],
             "openLoop": 1.0, "microstep": v["microstep"], "cruiseStepRate": v["cruiseStepRate"],
             "startStepRate": v["startStepRate"], "accelMs": v["accelMs"], "dampingRatio": v["dampingRatio"]}
    r = fmpy.simulate_fmu(str(fmu), start_values=start, stop_time=STOP_S, output_interval=0.001,
                          output=["angleDeg", "speedRadS", "slewTime", "done", "loadAngleMargin"])
    settled = bool(r["done"][-1])
    t = float(r["slewTime"][-1]) if settled else STOP_S
    log.append(f"girdiler: {start}")
    log.append(f"yerleşti={settled}  dönüş süresi={t:.4f} s  son açı={r['angleDeg'][-1]:.4f} derece  "
               f"en yüksek hız={r['speedRadS'].max() * 60 / 6.2832:.0f} dev/dk")
    if not settled:
        log.append(f"UYARI: {STOP_S} s içinde yerleşmedi; çıktı {STOP_S} s")
    margin = float(r["loadAngleMargin"][-1])
    log.append(f"yük açısı payı={margin:.3f} (en büyük elektriksel yük açısı {(1 - margin) * 90:.0f} derece)")
    vals = {"slewTime": round(t, 4), "loadAngleMargin": round(margin, 4)}
    return {"outputs": {n: {"value": vals[n], "unit": sp["unit"]} for n, sp in job["outputs"].items()}}


def tools():
    import fmpy
    return {"fmpy": fmpy.__version__, "python": platform.python_version(), "fmi": "2.0 co-simulation",
            "outputIntervalS": "0.001"}


if __name__ == "__main__":
    sdk.run(handler, "fmpy-slew", VERSION, tools)
