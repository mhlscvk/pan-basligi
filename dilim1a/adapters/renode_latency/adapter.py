#!/usr/bin/env python3
"""renode-latency: firmware ELF'ini Renode'da (STM32G0 platformu) koşturur; komut -> STEP pini gecikmesini ölçer.

Girdi: `cad`'e değil `firmware-elf` artifact'ına bağlıdır (özeti işte sabit). Enjeksiyon fazı 1 ms'lik denetim
döngüsü boyunca 10 noktada taranır; çıktı en kötü gecikmedir (adım çözünürlüğüne yukarı yuvarlanmış üst sınır).
Kapsam: yazılım zamanlaması (kesme + denetim döngüsü). Sürücü, motor ve haberleşme hattı gecikmeleri dışındadır.
"""
import platform
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import latency_sim as sim  # noqa: E402
import payanda_sdk as sdk  # noqa: E402

VERSION = "0.1.0"
PHASES_US = [0, 100, 200, 300, 400, 500, 600, 700, 800, 900]


def handler(job, rundir, log):
    art = next(a for a in job["artifactsIn"] if a["role"] == "firmware-elf")
    elf = Path(urlparse(art["uri"]).path)
    if sdk.sha256_file(elf) != art["sha256"]:
        raise ValueError(f"ELF özeti işteki özetle uyuşmuyor: {elf.name}")
    with ThreadPoolExecutor(max_workers=2) as ex:
        res = list(ex.map(lambda o: sim.measure(str(elf), o), PHASES_US))
    for o, v in zip(PHASES_US, res):
        log.append(f"faz {o} us: gecikme <= {v} us")
    if any(v is None for v in res):
        raise ValueError("STEP pini zaman aşımına kadar yükselmedi (komut işlenmedi)")
    worst = max(res) * 1e-6
    log.append(f"en kötü gecikme <= {worst * 1e3:.3f} ms ({len(res)} faz, adım {sim.STEP_US} us, 48 MIPS varsayımı)")
    out_name, out_spec = next(iter(job["outputs"].items()))
    return {"outputs": {out_name: {"value": round(worst, 6), "unit": out_spec["unit"]}}}


def tools():
    p = subprocess.run([str(sim.RENODE), "--version"], capture_output=True, text=True, timeout=60)
    ver = next((l.split()[-1] for l in p.stdout.splitlines() if l.startswith("Renode v")), "bilinmiyor")
    return {"renode": ver.lstrip("v"), "python": platform.python_version(), "platform": "stm32g0.repl",
            "cpuMips": "48", "stepUs": str(sim.STEP_US)}


if __name__ == "__main__":
    sdk.run(handler, "renode-latency", VERSION, tools)
