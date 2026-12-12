#!/usr/bin/env python3
"""renode-step: firmware ELF'inin zamanlayıcı tabanlı STEP üretimini Renode'da ölçer (PAN-VC-008).

Ölçülen: üretilen adım sayısı (eksiksiz olmalı), hareket süresi (ideal profile yakın olmalı) ve CPU yükü
(ana döngü sayacının seyir sırasında düşüşü). Çıktı stepCpuLoad = Renode ölçümü x ISR_OVERHEAD: Renode komut
sayar, kesme giriş/çıkış çevrimlerini saymaz; gerçek çekirdek için payı 2 kat varsayarız (VARSAYIM).
Önkoşullar (sağlanmazsa iş `failed` olur, modele kanıt yazılmaz): ELF içindeki yapılandırma (MS, seyir, başlangıç,
rampa süresi) işteki model girdileriyle aynı olmalı; tüm adımlar üretilmeli; süre idealin %5'i içinde olmalı.
"""
import platform
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "renode_latency"))
import latency_sim as sim  # noqa: E402
import payanda_sdk as sdk  # noqa: E402
import step_sim  # noqa: E402

VERSION = "0.1.0"
ISR_OVERHEAD = 2.0
TIME_TOL = 0.05


def handler(job, rundir, log):
    art = next(a for a in job["artifactsIn"] if a["role"] == "firmware-elf")
    elf = Path(urlparse(art["uri"]).path)
    if sdk.sha256_file(elf) != art["sha256"]:
        raise ValueError(f"ELF özeti işteki özetle uyuşmuyor: {elf.name}")
    v = {k: i["value"]["value"] for k, i in job["inputs"].items()}
    r = step_sim.run(str(elf))
    cfg = r["cfg"]
    log.append(f"ELF yapılandırması: {cfg}")
    want = {"microstep": v["microstep"], "cruise": v["cruiseStepRate"], "start": v["startStepRate"],
            "accelMs": v["accelMs"]}
    bad = {k: (cfg[k], want[k]) for k in want if abs(cfg[k] - want[k]) > 0.5}
    if bad:
        raise ValueError("ELF modeldeki STEP profiliyle uyumsuz (ELF, model): " + str(bad)
                         + "; yeniden derleyin: make MS=.. VMAX=.. ACCEL=.. START=..")
    if not r["done"] or r["steps"] != cfg["total"]:
        raise ValueError(f"Adımlar eksik: üretilen {r['steps']} / beklenen {cfg['total']} (bitti={r['done']})")
    err = abs(r["move_us"] - cfg["idealUs"]) / cfg["idealUs"]
    log.append(f"adım {r['steps']}/{cfg['total']}; süre {r['move_us'] / 1e3:.2f} ms (ideal {cfg['idealUs'] / 1e3:.2f} ms, "
               f"sapma %{err * 100:.2f}); Renode CPU yükü %{r['cpu_load_cruise'] * 100:.2f}")
    if err > TIME_TOL:
        raise ValueError(f"Hareket süresi idealden %{err * 100:.1f} sapıyor (sınır %{TIME_TOL * 100:.0f})")
    load = min(1.0, r["cpu_load_cruise"] * ISR_OVERHEAD)
    log.append(f"stepCpuLoad = {load:.4f} (Renode ölçümü x {ISR_OVERHEAD} kesme payı)")
    out_name, out_spec = next(iter(job["outputs"].items()))
    return {"outputs": {out_name: {"value": round(load, 4), "unit": out_spec["unit"]}}}


def tools():
    p = subprocess.run([str(sim.RENODE), "--version"], capture_output=True, text=True, timeout=60)
    ver = next((l.split()[-1] for l in p.stdout.splitlines() if l.startswith("Renode v")), "bilinmiyor")
    return {"renode": ver.lstrip("v"), "python": platform.python_version(), "platform": "stm32g0.repl",
            "cpuMips": "48", "isrOverhead": str(ISR_OVERHEAD), "timerClockHz": "64000000"}


if __name__ == "__main__":
    sdk.run(handler, "renode-step", VERSION, tools)
