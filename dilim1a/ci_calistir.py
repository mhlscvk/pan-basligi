#!/usr/bin/env python3
"""CI'da doğrulama döngüsünü koşturur ve Payanda'nın okuyacağı `payanda-dogrulama` çıktısını yazar.

Çıktı klasörü (varsayılan `payanda-dogrulama/`):
  ozet.json                          kaynak commit, model özeti, adım başına durum, hüküm ve değer
  kosular/<id>/{job,result}.json     adaptör sözleşmesine göre işler ve sonuçlar
Model bu betikle DEĞİŞTİRİLMEZ; modele kanıt yazmak Payanda'nın işidir.

PAYANDA_VAKALAR (isteğe bağlı): virgülle ayrılmış test durumu kısa adları (ör. PAN-VC-007,PAN-VC-010).
Payanda'nın sunucudaki koşucusu seçili koşumda verir; yalnızca bu durumları kapsayan işler koşar ve
yalnızca onların hükümleri yazılır. Yoksa ya da boşsa hepsi koşar (CI'daki gibi).
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import canli_model  # noqa: E402
from orchestrator import Orchestrator  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "payanda-dogrulama")
work = ROOT / ".dogrulama-calisma"
shutil.rmtree(out, ignore_errors=True)
shutil.rmtree(work, ignore_errors=True)
work.mkdir()
fw = work / "fw"
shutil.copytree(HERE / "pan-yazilim", fw)
sim = work / "sim"
shutil.copytree(HERE / "pan-simulasyon", sim)
subprocess.run(["make", "-C", str(sim)], check=True)   # PanSlew.fmu
canli = None
if canli_model.yapilandirildi():
    # Karar (13 Aralık 2026): CI canlı modeli Systemodel'den çeker ve koştuğu commit'i bildirir.
    # Hata sessizce depodaki kopyaya düşmez: yanlış modelle üretilmiş kanıt, kanıt yokluğundan kötüdür.
    canli = canli_model.cek()
    src = canli["metin"]
    print(f"canlı model: commit {canli['commit'][:8]} ({canli['olusma']})")
else:
    src = (ROOT / "models/PanBasligi.sysml").read_text(encoding="utf-8")
    print("uyarı: PAYANDA_SYSML_TOKEN/PROJECT yok; depodaki model kopyasıyla koşuluyor (commit bildirilmez)")
o = Orchestrator(work / "o", HERE / "pan-mekanik", sim_repo_dir=sim, fw_repo_dir=fw,
                 build_firmware=True, elec_repo_dir=ROOT / "dilim1b/pan-elektronik",
                 isolate_network=os.environ.get("PAYANDA_AGSIZ", "0") == "1")
secili = sorted({v.strip() for v in os.environ.get("PAYANDA_VAKALAR", "").split(",") if v.strip()})
if secili:
    print("seçili test durumları: " + ", ".join(secili))
_, steps = o.cycle(src, vakalar=secili or None)
if secili and not steps:
    print("uyarı: seçilen test durumlarının hiçbiri modeldeki bir işe karşılık gelmiyor")
(out / "kosular").mkdir(parents=True)
for s in steps:
    esle = [x for x in (work / "o/runs").iterdir() if x.is_dir() and x.name.endswith(s["koşu"])]
    d = esle[0] if esle else work / "o/runs" / s["koşu"]
    s["koşuKimliği"] = d.name
    for ad in ("job.json", "result.json"):
        if (d / ad).exists():
            (out / "kosular" / d.name).mkdir(exist_ok=True)
            shutil.copy(d / ad, out / "kosular" / d.name / ad)
ozet = {
    "surum": 1,
    "kaynak": {"depo": os.environ.get("GITHUB_REPOSITORY"), "commit": os.environ.get("GITHUB_SHA")},
    "modelSha256": hashlib.sha256(src.encode("utf-8")).hexdigest(),
    "adimlar": steps,
}
if canli:
    ozet["modelCommit"] = canli["commit"]
    ozet["modelCommitCreated"] = canli["olusma"]
(out / "ozet.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
bad = [s for s in steps if s["durum"] not in ("succeeded", "atlandı")]
print(f"{len(steps)} adım, {len(bad)} hatalı")
for s in steps:
    print(" ", s["adım"], s["durum"], s["hükümler"])
sys.exit(1 if bad else 0)
