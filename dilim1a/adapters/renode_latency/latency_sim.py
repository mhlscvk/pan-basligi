#!/usr/bin/env python3
"""Renode ile komut gecikmesi ölçümü (PAN-006): komut baytı -> STEP pini (PA0) yükselişi.

Sanal zamanda (emülasyon saati) ölçer; adım çözünürlüğü STEP_US. Enjeksiyon fazı 1 ms'lik denetim
döngüsü boyunca taranır, en kötü durum raporlanır. Varsayım: Cortex-M0+ 64 MHz, 48 MIPS
(Renode komut sayımı; çevrim doğruluklu değildir).
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

RENODE = Path(os.environ.get("PAYANDA_RENODE", "/tmp/rn/renode_1.15.3_portable/renode"))
STEP_US = 50
BOOT_MS = 5.0


class Renode:
    def __init__(self, elf):
        self.p = subprocess.Popen([str(RENODE), "--disable-xwt", "--console", "--hide-log", "--plain"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        for c in ["mach create", 'machine LoadPlatformDescription @platforms/cpus/stm32g0.repl',
                  f"sysbus LoadELF @{elf}", "sysbus.cpu PerformanceInMips 48",
                  # Renode platformu zamanlayıcı saatini 10 MHz varsayar; firmware 64 MHz çekirdek saatiyle kurar
                  "sysbus.timer2 Frequency 64000000", "sysbus.timer3 Frequency 64000000"]:
            self.send(c)

    def send(self, cmd):
        self.p.stdin.write(cmd + "\n")

    def query(self, cmd, tag):
        self.p.stdin.write(f"echo \"<{tag}>\"\n{cmd}\necho \"</{tag}>\"\n")
        self.p.stdin.flush()
        buf = []
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("Renode kapandı: " + "".join(buf)[-300:])
            if f"</{tag}>" in line:
                break
            buf.append(line)
        return "".join(buf)

    def run_us(self, us):
        self.send(f'emulation RunFor "{us / 1e6:.6f}"')

    def step_pin(self, n):
        out = self.query("sysbus ReadDoubleWord 0x50000014", f"r{n}")
        m = re.findall(r"^0x([0-9A-Fa-f]{8})\s*$", out, re.M)
        if not m:
            raise RuntimeError("ODR okunamadı: " + out[-200:])
        return int(m[-1], 16) & 1

    def close(self):
        self.send("quit")
        try:
            self.p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.p.kill()


def measure(elf, offset_us):
    r = Renode(elf)
    try:
        r.run_us(BOOT_MS * 1000 + offset_us)
        r.send("sysbus.usart1 WriteChar 0x4D")
        t, n = 0, 0
        while t < 4000:  # en çok 4 ms
            r.run_us(STEP_US)
            t += STEP_US
            n += 1
            if r.step_pin(n):
                return t
        return None
    finally:
        r.close()


if __name__ == "__main__":
    elf = sys.argv[1]
    offs = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "0,250,500,750,950").split(",")]
    res = []
    for o in offs:
        t0 = time.time()
        v = measure(elf, o)
        res.append(v)
        print(f"faz {o:>4} us: gecikme <= {v} us  (koşu {time.time() - t0:.1f} s)", flush=True)
    ok = [v for v in res if v is not None]
    print("EN_KOTU_US", max(ok) if len(ok) == len(res) else "YOK")
