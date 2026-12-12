#!/usr/bin/env python3
"""kicad-check: KiCad kartını modelle ve firmware pin haritasıyla karşılaştırır (PAN-VC-010).

`kicad-cli` ile şemadan netlist çıkarılır (ayrı süreç; KiCad GPL, kod bağlanmaz). Üç karşılaştırma yapılır; her
uyumsuzluk 1 sayılır, çıktı `boardMismatch` toplamdır (0 olmalı):
  1. Parça listesi: şemadaki `PN` alanları ile modeldeki beklenen parça numaraları (fazla ya da eksik).
  2. Pin haritası: firmware'in `pins.yaml` bildirimi (SİNYAL: MCU bacağı) ile netlist: sinyal adlı ağ, MCU'nun o
     bacağını ve en az bir başka bileşeni bağlamalı.
  3. Kart dış hattı: Edge.Cuts sınır kutusu, modeldeki zarf (boardLength x boardWidth, mm; yön fark etmez) ile ±0,1 mm.
Önkoşullar sağlanmazsa (kicad-cli çalışmaz, dosya özeti uyuşmaz, girdi eksik) iş `failed` olur; modele kanıt yazılmaz.
"""
import os
import platform
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2].parent / "dilim1a"))
import payanda_sdk as sdk  # noqa: E402

VERSION = "0.1.0"
TOL = 0.1


def artifact(job, role):
    a = next(a for a in job["artifactsIn"] if a["role"] == role)
    p = Path(urlparse(a["uri"]).path)
    if sdk.sha256_file(p) != a["sha256"]:
        raise ValueError(f"{role}: dosya özeti işteki özetle uyuşmuyor ({p.name})")
    return p


def netlist(sch):
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "n.xml"
        p = subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", str(out), str(sch)],
                           capture_output=True, text=True, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, timeout=120)
        if p.returncode != 0 or not out.exists():
            raise ValueError("kicad-cli netlist üretemedi: " + (p.stderr or p.stdout)[-300:])
        return ET.parse(out).getroot()


def outline(pcb):
    txt = pcb.read_text(encoding="utf-8")
    xs, ys = [], []
    for blk in re.findall(r"\((?:gr_rect|gr_line)\s.*?\(layer \"Edge\.Cuts\"\)", txt, re.S):
        for x, y in re.findall(r"\((?:start|end)\s+(-?[\d.]+)\s+(-?[\d.]+)\)", blk):
            xs.append(float(x))
            ys.append(float(y))
    if not xs:
        raise ValueError("Edge.Cuts katmanında dış hat yok")
    return max(xs) - min(xs), max(ys) - min(ys)


def handler(job, rundir, log):
    sch, pcb, pins = artifact(job, "kicad-schematic"), artifact(job, "kicad-pcb"), artifact(job, "pin-map")
    v = {k: i["value"]["value"] for k, i in job["inputs"].items()}
    root = netlist(sch)
    mismatches = []
    # 1) parça listesi
    want = {p for p in str(v["expectedParts"]).split(",") if p}
    have, ref_pn = set(), {}
    for c in root.find("components"):
        pn = next((f.text for f in c.iter("field") if f.get("name") == "PN"), None)
        if pn:
            have.add(pn)
            ref_pn[c.get("ref")] = pn
    for p in sorted(want - have):
        mismatches.append(f"modelde var, kartta yok: {p}")
    for p in sorted(have - want):
        mismatches.append(f"kartta var, modelde yok: {p}")
    # 2) pin haritası
    mcu_pn = str(v["mcuPart"])
    mcu_refs = {r for r, p in ref_pn.items() if p == mcu_pn}
    nets = {n.get("name").lstrip("/"): [(nd.get("ref"), nd.get("pinfunction")) for nd in n.findall("node")]
            for n in root.find("nets")}
    for sig, pin in (yaml.safe_load(pins.read_text(encoding="utf-8")) or {}).get("pins", {}).items():
        nodes = nets.get(sig, [])
        if not any(r in mcu_refs and f == pin for r, f in nodes):
            mismatches.append(f"firmware {sig}={pin} ama kartta {sig} ağı MCU {pin} bacağına bağlı değil "
                              f"(bağlı: {[f'{r}.{f}' for r, f in nodes] or 'ağ yok'})")
        elif len(nodes) < 2:
            mismatches.append(f"{sig} ağı yalnız MCU'ya bağlı (alıcı yok)")
    # 3) kart dış hattı
    w, h = outline(pcb)
    bw, bh = v["boardLength"], v["boardWidth"]
    if not ((abs(w - bw) <= TOL and abs(h - bh) <= TOL) or (abs(w - bh) <= TOL and abs(h - bw) <= TOL)):
        mismatches.append(f"kart dış hattı {w:g} x {h:g} mm, modelde {bw:g} x {bh:g} mm")
    log.append(f"bileşen {len(ref_pn)}, ağ {len(nets)}, dış hat {w:g} x {h:g} mm")
    log.extend("UYUMSUZLUK: " + m for m in mismatches) if mismatches else log.append("kart modelle ve firmware pin haritasıyla tutarlı")
    out_name, out_spec = next(iter(job["outputs"].items()))
    return {"outputs": {out_name: {"value": float(len(mismatches)), "unit": out_spec["unit"]}}}


def tools():
    p = subprocess.run(["kicad-cli", "version"], capture_output=True, text=True, timeout=60,
                       env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    return {"kicad-cli": p.stdout.strip() or "bilinmiyor", "python": platform.python_version()}


if __name__ == "__main__":
    sdk.run(handler, "kicad-check", VERSION, tools)
