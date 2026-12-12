#!/usr/bin/env python3
"""build123d-mass: parametrik CAD betiğini çalıştırır, hacimden kütle hesaplar, STEP üretir.

Girdiler: betiğin beklediği parametreler (mm), malzeme adı. Betik, `build(p)` işleviyle
bir build123d Part döndürür. Betiğin sha256'sı işte sabittir; farklıysa koşu reddedilir.
Malzeme yoğunlukları (kg/m3, malzeme tablosu 1.0) adaptörle birlikte gelir.
"""
import importlib.util
import platform
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import payanda_sdk as sdk  # noqa: E402

VERSION = "0.1.0"
MATERIALS_VERSION = "1.0"
DENSITY = {"Aluminum": 2700.0, "Steel": 7850.0}  # kg/m3


def handler(job, rundir, log):
    from build123d import export_step

    p = {}
    for name, i in job["inputs"].items():
        v = i["value"]
        if isinstance(v["value"], (int, float)):
            if v.get("unit") != "mm":
                raise ValueError(f"Girdi '{name}' mm olmalı, {v.get('unit')} verilmiş")
        p[name] = v["value"]
    material = p.get("material")
    if material not in DENSITY:
        raise ValueError(f"Malzeme tablosunda yok: {material!r} (var: {', '.join(DENSITY)})")

    art = next(a for a in job["artifactsIn"] if a["role"] == "cad-script")
    script = Path(urlparse(art["uri"]).path)
    if sdk.sha256_file(script) != art["sha256"]:
        raise ValueError(f"Betik özeti işteki özetle uyuşmuyor: {script.name}")
    spec = importlib.util.spec_from_file_location("cad_script", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    part = mod.build(p)
    if not part.is_valid:
        raise ValueError("Üretilen katı geçersiz (is_valid=False)")
    volume_mm3 = part.volume
    mass = volume_mm3 * 1e-9 * DENSITY[material]
    log.append(f"hacim {volume_mm3:.1f} mm3, yoğunluk {DENSITY[material]} kg/m3, kütle {mass:.6f} kg")

    stem = job["subject"]["qualifiedName"].split("::")[-1].lower()
    (rundir / "out").mkdir(exist_ok=True)
    step = rundir / "out" / f"{stem}.step"
    export_step(part, str(step))
    out_name, out_spec = next(iter(job["outputs"].items()))
    return {
        "outputs": {out_name: {"value": round(mass, 6), "unit": out_spec["unit"]}},
        "artifactsOut": [{"role": "step", "path": f"out/{stem}.step", "sha256": sdk.sha256_file(step),
                          "format": "STEP", "describes": job["subject"]}],
    }


def tools():
    import build123d
    return {"build123d": build123d.__version__, "python": platform.python_version(),
            "materials": MATERIALS_VERSION}


if __name__ == "__main__":
    sdk.run(handler, "build123d-mass", VERSION, tools)
