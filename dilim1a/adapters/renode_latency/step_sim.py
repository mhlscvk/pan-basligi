#!/usr/bin/env python3
"""Renode ile zamanlayıcı tabanlı STEP üretimi ölçümü (PAN-VC-008 adayı).

Sanal zamanda ölçer: adım sayısı, ilk-son adım süresi (TIM2 damgası, 64 MHz) ve CPU yükü
(ana döngü sayacının hareket sırasında boştaki orana düşüşü). Renode platformunda zamanlayıcı saati 10 MHz
varsayılır; burada firmware'in gerçek saatiyle (64 MHz) eşlemek için `Frequency` ayarlanır.
Varsayım: Cortex-M0+ 64 MHz, 48 MIPS (komut sayımı; çevrim doğruluklu değildir).
"""
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from latency_sim import Renode  # noqa: E402

CLK = 64_000_000


def symbols(elf):
    out = subprocess.run(["arm-none-eabi-nm", str(elf)], capture_output=True, text=True, check=True).stdout
    return {n: int(a, 16) for a, _, n in (l.split() for l in out.splitlines() if len(l.split()) == 3) if n.startswith("trace_")}


def rd(r, addr, tag):
    out = r.query(f"sysbus ReadDoubleWord 0x{addr:08X}", tag)
    m = re.findall(r"^0x([0-9A-Fa-f]{8})\s*$", out, re.M)
    if not m:
        raise RuntimeError(f"{tag} okunamadı: {out[-200:]}")
    return int(m[-1], 16)


def run(elf, max_ms=1500):
    sym = symbols(elf)
    r = Renode(elf)
    try:
        r.run_us(5000)                                  # önyükleme
        i0 = rd(r, sym["trace_idle"], "i0")
        r.run_us(20000)                                 # 20 ms boşta
        i1 = rd(r, sym["trace_idle"], "i1")
        idle_rate = (i1 - i0) / 20000.0                 # sayaç / µs
        r.send("sysbus.usart1 WriteChar 0x4D")
        r.run_us(1000)                                  # komut işlensin (SysTick)
        t_run, done = 1000, 0
        mid = None
        while t_run < max_ms * 1000:
            r.run_us(10000)
            t_run += 10000
            if t_run == 101000:                          # seyir sırasında yük ölç
                a = rd(r, sym["trace_idle"], "ma")
                r.run_us(10000)
                t_run += 10000
                b = rd(r, sym["trace_idle"], "mb")
                mid = (b - a) / 10000.0
            done = rd(r, sym["trace_done"], f"d{t_run}")
            if done:
                break
        steps = rd(r, sym["trace_steps"], "st")
        cfg = [rd(r, sym["trace_cfg"] + 4 * i, f"c{i}") for i in range(6)]
        tf, tl = rd(r, sym["trace_t_first"], "tf"), rd(r, sym["trace_t_last"], "tl")
        return {"done": bool(done), "steps": steps, "move_us": ((tl - tf) & 0xFFFFFFFF) / (CLK / 1e6),
                "cfg": dict(zip(("microstep", "cruise", "start", "accelMs", "total", "idealUs"), cfg)), "cpu_load_cruise": None if mid is None else max(0.0, 1.0 - mid / idle_rate), "idle_rate": idle_rate}
    finally:
        r.close()


if __name__ == "__main__":
    res = run(sys.argv[1])
    for k, v in res.items():
        print(f"{k}: {v}")
