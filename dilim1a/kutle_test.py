#!/usr/bin/env python3
"""Toplam kütle: düz ve iç içe ürün ağacı. İş orkestratörle kurulur, mass-rollup adaptörü gerçekten koşar."""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import impact  # noqa: E402
import modelio  # noqa: E402
from orchestrator import Orchestrator  # noqa: E402

GEREKSINIM = """
    requirement def <'TST-001'> MassReq {
        subject target : Unite;
        require constraint { target.massBudget <= 1.5 [kg] }
    }
    requirement kutle : MassReq;
    verification def <'TST-VC-001'> KutleDogrulama { subject target : Unite; objective { verify kutle; } }
    verification kutleDogrulama : KutleDogrulama;
"""


def part(name, body="", base=""):
    return f"    part def {name}{' :> ' + base if base else ''} {{\n{body}    }}\n"


def kg(name, value):
    return f"        attribute {name} : MassValue = {value} [kg];\n"


def use(name, typ, n=1):
    return f"        part {name} : {typ}{f'[{n}]' if n > 1 else ''};\n"


PARCALAR = (part("Govde", kg("massBudget", 0.55) + kg("massComputed", 0.5), "MekanikParca")
            + part("Motor", kg("massBudget", 0.3)) + part("Rulman", kg("massBudget", 0.04))
            + part("Konnektor", kg("massBudget", 0.02)) + part("Mcu")
            + part("Kart", kg("massBudget", 0.06) + use("mcu", "Mcu"), "ElektronikKart")
            + part("Yazilim", "", "YazilimBileseni"))
DUZ = [use("govde", "Govde"), use("motor", "Motor"), use("rulman", "Rulman", 2), use("konnektor", "Konnektor", 2),
       use("kart", "Kart"), use("yazilim", "Yazilim")]
BEKLENEN = 0.5 + 0.3 + 2 * 0.04 + 2 * 0.02 + 0.06


def model(unite, ek=""):
    return ("package M {\n" + GEREKSINIM + part("Unite", kg("massBudget", 1.5) + kg("massComputed", 0.6) + unite)
            + PARCALAR + ek + "}\n")


duz = model("".join(DUZ))
# Alt sistemlerin kendi massBudget'i hedeftir: alt parçaları tamken toplanmaz (0.7 ve 0.6 sayılırsa sonuç büyür).
ic_ice = model(use("tahrik", "Tahrik") + use("kontrol", "Kontrol") + use("yapi", "Yapi"),
               part("Tahrik", kg("massBudget", 0.7) + use("motor", "Motor") + use("rulman", "Rulman", 2))
               + part("Kontrol", use("kart", "Kart") + use("yazilim", "Yazilim"))
               + part("Yapi", kg("massBudget", 0.6) + use("govde", "Govde") + use("konnektor", "Konnektor", 2)))

W = HERE / "work_kutle"
shutil.rmtree(W, ignore_errors=True)
o = Orchestrator(W / "o", HERE / "pan-mekanik", isolate_network=False)
hata = []


def kos(src):
    m = modelio.read(src)
    job, res, _ = o.run_job(o.rollup_job(m, "Unite", "00000000-0000-0000-0000-000000000000"))
    out = res["outputs"].get("totalMass")
    return job, res, out and out["value"], res["verdicts"][0]


def bekle(ad, src, toplam, hukum):
    job, res, deger, v = kos(src)
    if deger is None or abs(deger - toplam) > 1e-9 or v["result"] != hukum:
        hata.append(f"{ad}: {deger} {v['result']}, beklenen {toplam:.4f} {hukum} ({v['message']})")


bekle("düz ağaç", duz, BEKLENEN, "passed")
bekle("iç içe ağaç", ic_ice, BEKLENEN, "passed")
# Alt sistem iki kez kullanılınca içindeki adetler de çarpılır (1.5 kg sınırını aşar).
bekle("adet çarpımı", ic_ice.replace("part tahrik : Tahrik;", "part tahrik : Tahrik[3];"),
      BEKLENEN + 2 * (0.3 + 2 * 0.04), "failed")
# Bir alt parçanın kütlesi yoksa alt sistemin kendi bütçesi sayılır, o da yoksa hüküm verilmez.
bekle("eksik parça, bütçeli alt sistem", ic_ice.replace(kg("massBudget", 0.3), ""),
      BEKLENEN - 0.3 - 2 * 0.04 + 0.7, "passed")
eksik = ic_ice.replace(kg("massBudget", 0.06), "")
job, res, deger, v = kos(eksik)
if res["status"] != "failed" or v["result"] != "error" or "kontrol.kart" not in v["message"] or deger is not None:
    hata.append(f"eksik dal: {res['status']} {v} {deger}")

# Etki analizi de içeri iner: iki kademe aşağıdaki bir parçanın kütlesi değişince toplam vakası şüpheli olur.
etki = impact.analyze(ic_ice, ic_ice.replace(kg("massBudget", 0.3), kg("massBudget", 0.4)), {"artifacts": []}, system="Unite")
if not etki["toplam"] or etki["suspect"] != ["TST-VC-001"]:
    hata.append(f"etki: {etki['nedenler']} {etki['suspect']}")

shutil.rmtree(W, ignore_errors=True)
for h in hata:
    print("HATA:", h)
print("kütle testi:", "BAŞARILI" if not hata else f"{len(hata)} HATA")
sys.exit(1 if hata else 0)
