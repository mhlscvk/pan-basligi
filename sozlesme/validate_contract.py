#!/usr/bin/env python3
"""Payanda adaptör sözleşmesi doğrulayıcısı (v1.0).

Kullanım:
    python3 validate_contract.py job.json                 # yalnız iş
    python3 validate_contract.py job.json result.json     # iş + sonuç eşleşmesi
    python3 validate_contract.py --binding binding.yaml   # depo bağlama dosyası
    python3 validate_contract.py --selftest               # examples/ altındaki örnekler

Gerekenler: pip install jsonschema pyyaml
Çıkış kodu: 0 = geçerli, 1 = hata var.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

HERE = Path(__file__).resolve().parent

DOMAIN_FORMATS = {
    "mechanical": {"build123d-py", "FCStd", "STEP AP242", "CalculiX-inp"},
    "electronic": {"KiCad", "IPC-2581"},
    "software": {"git-src", "ELF", "Renode-resc"},
    "simulation": {"FMU 2.0", "FMU 3.0", "SSP 2.0", "Modelica", "CalculiX-inp", "Renode-resc"},
    "document": {"StrictDoc-sdoc"},
}


def _load(path):
    text = Path(path).read_text(encoding="utf-8")
    return yaml.safe_load(text) if str(path).endswith((".yaml", ".yml")) else json.loads(text)


def _registry():
    reg = Registry()
    for f in HERE.glob("*.schema.json"):
        schema = json.loads(f.read_text(encoding="utf-8"))
        res = Resource.from_contents(schema)
        reg = reg.with_resource(f.name, res).with_resource(schema["$id"], res)
    return reg


REGISTRY = _registry()


def structural(doc, schema_file):
    schema = json.loads((HERE / schema_file).read_text(encoding="utf-8"))
    v = Draft202012Validator(schema, registry=REGISTRY, format_checker=FormatChecker())
    return [f"[şema] {'/'.join(map(str, e.absolute_path)) or '(kök)'}: {e.message}"
            for e in sorted(v.iter_errors(doc), key=lambda e: list(e.absolute_path))]


def _key(ref):
    return ref.get("threadId") or ref.get("qualifiedName")


def check_job(job):
    errs = structural(job, "adapter-job.schema.json")
    if errs:
        return errs
    outs = job["outputs"]
    seen = set()
    for i, v in enumerate(job["verifications"]):
        k = _key(v["case"])
        if k in seen:
            errs.append(f"[J1] verifications/{i}: {k} iki kez listelenmiş")
        seen.add(k)
        sn = v["case"].get("shortName")
        if sn and "-VC-" not in sn:
            errs.append(f"[J2] verifications/{i}: doğrulama vakası kısa adı -VC- içermeli ({sn})")
        c = v.get("criterion")
        if c:
            if c["output"] not in outs:
                errs.append(f"[J3] verifications/{i}: ölçüt çıktısı '{c['output']}' outputs içinde yok")
            elif outs[c["output"]].get("unit") != c["limit"].get("unit"):
                errs.append(f"[J4] verifications/{i}: sınır birimi {c['limit'].get('unit')} çıktı birimi "
                            f"{outs[c['output']].get('unit')} ile aynı değil")
    for name, o in outs.items():
        if "unit" not in o:
            errs.append(f"[J5] outputs/{name}: birim belirtilmeli (birimsiz için '1')")
    return errs


def _expected_verdict(value, crit):
    op, lim = crit["op"], crit["limit"]["value"]
    band = crit.get("inconclusiveBand", 0.0) * abs(lim)
    ok = {"<=": value <= lim, "<": value < lim, ">=": value >= lim, ">": value > lim, "==": value == lim}[op]
    if op in ("<=", "<"):
        margin = (lim - value) / lim if lim else None
    elif op in (">=", ">"):
        margin = (value - lim) / lim if lim else None
    else:
        margin = None
    if band and abs(value - lim) <= band:
        return "inconclusive", margin
    return ("passed" if ok else "failed"), margin


def check_result(job, res):
    errs = structural(res, "adapter-result.schema.json")
    if res.get("jobId") != job["jobId"]:
        errs.append(f"[R1] jobId {res.get('jobId')} işle eşleşmiyor ({job['jobId']})")
    a = res.get("adapter", {})
    if (a.get("name"), a.get("version")) != (job["adapter"]["name"], job["adapter"]["version"]):
        errs.append(f"[R2] adaptör {a.get('name')} {a.get('version')} işteki "
                    f"{job['adapter']['name']} {job['adapter']['version']} değil")
    try:
        t0 = datetime.fromisoformat(res["startedAt"].replace("Z", "+00:00"))
        t1 = datetime.fromisoformat(res["finishedAt"].replace("Z", "+00:00"))
        if t1 < t0:
            errs.append("[R3] finishedAt, startedAt'ten önce")
    except (KeyError, ValueError):
        pass
    outs, verdicts = res.get("outputs", {}), res.get("verdicts", [])
    if res.get("status") != "succeeded":
        if outs:
            errs.append(f"[R4] durum {res.get('status')} iken çıktı yazılmış; modele değer gitmemeli")
        for i, v in enumerate(verdicts):
            if v.get("result") != "error":
                errs.append(f"[R4] verdicts/{i}: durum {res.get('status')} iken hüküm 'error' olmalı, '{v.get('result')}' verilmiş")
    else:
        for name, o in job["outputs"].items():
            if name not in outs:
                errs.append(f"[R5] beklenen çıktı '{name}' yok")
            elif outs[name].get("unit") != o.get("unit"):
                errs.append(f"[R5] çıktı '{name}' birimi {outs[name].get('unit')}, beklenen {o.get('unit')}")
    for name in outs:
        if name not in job["outputs"]:
            errs.append(f"[R6] işte tanımlı olmayan çıktı '{name}'")
    jv = {_key(v["case"]): v for v in job["verifications"]}
    got = {}
    for i, v in enumerate(verdicts):
        k = _key(v.get("case", {}))
        if k not in jv:
            errs.append(f"[R7] verdicts/{i}: {k} bu işin doğrulama vakalarından değil")
        elif k in got:
            errs.append(f"[R7] verdicts/{i}: {k} için birden çok hüküm")
        got[k] = v
    for k in jv:
        if k not in got:
            errs.append(f"[R7] {k} için hüküm yok")
    if res.get("status") == "succeeded":
        for k, jver in jv.items():
            crit, v = jver.get("criterion"), got.get(k)
            if not (crit and v) or crit["output"] not in outs:
                continue
            exp, margin = _expected_verdict(outs[crit["output"]]["value"], crit)
            if v["result"] != exp:
                errs.append(f"[R8] {k}: hüküm '{v['result']}', ölçüte göre '{exp}' olmalı")
            if margin is not None and "margin" in v and abs(v["margin"] - margin) > 1e-3:
                errs.append(f"[R8] {k}: pay {v['margin']}, ölçüte göre {margin:.4f}")
    if res.get("environment", {}).get("image") != job["adapter"]["image"]:
        errs.append("[R9] ortam imajı işteki imajla aynı değil")
    if res.get("security", {}).get("classification", 0) < job["security"]["classification"]:
        errs.append("[R10] sonucun gizlilik derecesi işten düşük olamaz")
    return errs


def check_binding(b):
    errs = structural(b, "repo-binding.schema.json")
    if errs:
        return errs
    paths = set()  # (yol, adaptör): aynı dosya farklı adaptörlerle doğrulanabilir (ör. ELF: gecikme ve STEP)
    allowed = DOMAIN_FORMATS[b["domain"]]
    pkg = b["model"]["package"] + "::"
    for i, a in enumerate(b["artifacts"]):
        key = (a["path"], a.get("adapter"))
        if key in paths:
            errs.append(f"[B1] artifacts/{i}: {a['path']} aynı adaptörle iki kez")
        paths.add(key)
        if a["format"] not in allowed:
            errs.append(f"[B2] artifacts/{i}: {a['format']} biçimi {b['domain']} deposuna uymuyor")
        if not a["describes"]["qualifiedName"].startswith(pkg):
            errs.append(f"[B3] artifacts/{i}: {a['describes']['qualifiedName']} {b['model']['package']} paketinde değil")
    return errs


def report(title, errs):
    print(f"{title}: {'GEÇERLİ' if not errs else f'{len(errs)} HATA'}")
    for e in errs:
        print("   -", e)
    return not errs


def selftest():
    ex = HERE / "examples"
    ok = True
    for stem in ("pan-govde-kutle", "pan-unite-kutle"):
        job = _load(ex / f"{stem}.job.json")
        ok &= report(f"{stem}.job.json", check_job(job))
        ok &= report(f"{stem}.result.json", check_result(job, _load(ex / f"{stem}.result.json")))
    ok &= report("pan-mekanik.binding.yaml", check_binding(_load(ex / "pan-mekanik.binding.yaml")))
    bad_errs = check_result(_load(ex / "pan-unite-kutle.job.json"), _load(ex / "bad.result.json"))
    report("bad.result.json (reddedilmeli)", bad_errs)
    ok &= bool(bad_errs)
    print("\nÖz test:", "BAŞARILI" if ok else "BAŞARISIZ")
    return ok


def main(argv):
    if argv[:1] == ["--selftest"]:
        return 0 if selftest() else 1
    if argv[:1] == ["--binding"] and len(argv) == 2:
        return 0 if report(argv[1], check_binding(_load(argv[1]))) else 1
    if len(argv) in (1, 2):
        job = _load(argv[0])
        ok = report(argv[0], check_job(job))
        if len(argv) == 2:
            ok &= report(argv[1], check_result(job, _load(argv[1])))
        return 0 if ok else 1
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
