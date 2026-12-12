#!/usr/bin/env python3
"""Üretim paketi (Dilim 1b, aşama C): kicad-cli ile kart katmanları Gerber, delik, dizgi konumları ve BOM; zip.
Kullanım: fab_package.py KICAD_PCB KICAD_SCH ÇIKIŞ.zip
KiBot (AGPL) yerine kicad-cli kullanılır: bu kart iskeletinde gereken çıktılar kicad-cli'de var; KiBot, kart
gerçek tasarıma dönüşünce (ayrı kapsayıcıda, karar #10) eklenir."""
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ENV = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}


def run(*args):
    p = subprocess.run(["kicad-cli", *map(str, args)], capture_output=True, text=True, env=ENV, timeout=300)
    if p.returncode != 0:
        raise SystemExit(f"kicad-cli {' '.join(map(str, args[:3]))} başarısız: {(p.stderr or p.stdout)[-300:]}")


def main(pcb, sch, out):
    pcb, sch, out = Path(pcb), Path(sch), Path(out)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        run("pcb", "export", "gerbers", "-o", str(d) + "/", "--layers", "F.Cu,B.Cu,F.Mask,B.Mask,F.SilkS,Edge.Cuts", pcb)
        run("pcb", "export", "drill", "-o", str(d) + "/", pcb)
        run("pcb", "export", "pos", "--format", "csv", "-o", d / "konum.csv", pcb)
        run("sch", "export", "python-bom", "-o", d / "bom.xml", sch)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(d.iterdir()):
                z.write(f, f.name)
    with zipfile.ZipFile(out) as z:
        print(f"{out.name}: {len(z.namelist())} dosya: {', '.join(z.namelist())}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
