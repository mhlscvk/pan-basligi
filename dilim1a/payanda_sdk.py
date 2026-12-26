"""Payanda adaptör SDK'sı (v0.1.0).

Bir adaptör yalnızca bir `handler(job, rundir, log)` işlevi yazar; iş okuma,
hüküm hesabı, hata yakalama ve result.json yazımı burada. Sözleşme: sozlesme/README.md
"""
import hashlib
import json
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

SDK_VERSION = "0.1.0"


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canon(obj):
    """Kanonik JSON (sıralı anahtar, boşluksuz). Not: RFC 8785 (JCS) açık nokta."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path):
    return sha256_bytes(Path(path).read_bytes())


def inputs_hash(job):
    """Aynı adaptör + aynı girdiler = aynı sonuç. Model commit'i ve iş kimliği hariç."""
    payload = {
        "adapter": job["adapter"],
        "inputs": {k: v["value"] for k, v in sorted(job["inputs"].items())},
        "artifactsIn": sorted([a["role"], a["sha256"]] for a in job.get("artifactsIn", [])),
        "outputs": {k: [o["ref"], o.get("unit"), o["writeAs"]] for k, o in sorted(job["outputs"].items())},
        "verifications": job["verifications"],
    }
    return sha256_bytes(canon(payload).encode("utf-8"))


def evaluate(value, crit):
    """Ölçüte göre hüküm ve pay. Belirsizlik bandı: sınıra bu oranda yakın = inconclusive."""
    op, lim = crit["op"], crit["limit"]["value"]
    ok = {"<=": value <= lim, "<": value < lim, ">=": value >= lim, ">": value > lim, "==": value == lim}[op]
    if op in ("<=", "<"):
        margin = (lim - value) / lim if lim else None
    elif op in (">=", ">"):
        margin = (value - lim) / lim if lim else None
    else:
        margin = None
    band = crit.get("inconclusiveBand", 0.0) * abs(lim)
    if band and abs(value - lim) <= band:
        return "inconclusive", margin
    return ("passed" if ok else "failed"), margin


def run(handler, name, version, tools_fn=lambda: {}):
    """Komut satırı girişi: adapter.py <job.json> <koşu klasörü>"""
    job_path, rundir = Path(sys.argv[1]), Path(sys.argv[2])
    job = json.loads(job_path.read_text(encoding="utf-8"))
    started, status, outputs, artifacts, log = now(), "succeeded", {}, [], []
    failure = ""
    try:
        out = handler(job, rundir, log)
        outputs, artifacts = out["outputs"], out.get("artifactsOut", [])
    except Exception as e:  # noqa: BLE001 — her hata 'failed' koşusudur
        status, failure = "failed", f": {e}"
        log.append(traceback.format_exc())
    verdicts = []
    for v in job["verifications"]:
        crit = v.get("criterion")
        if status != "succeeded":
            verdicts.append({"case": v["case"], "result": "error", "message": f"Koşu başarısız; kanıt üretilmedi{failure}"[:500]})
        elif crit and crit["output"] in outputs:
            val = outputs[crit["output"]]["value"]
            res, margin = evaluate(val, crit)
            vd = {"case": v["case"], "result": res,
                  "message": f"{crit['output']} = {val:g} {outputs[crit['output']].get('unit', '')} "
                             f"{crit['op']} {crit['limit']['value']:g} {crit['limit'].get('unit', '')}"}
            if margin is not None:
                vd["margin"] = round(margin, 4)
            verdicts.append(vd)
        else:
            verdicts.append({"case": v["case"], "result": "error", "message": "Ölçüt yok ya da çıktısı üretilmedi"})
    (rundir / "log.txt").write_text("\n".join(log), encoding="utf-8")
    result = {
        "contractVersion": "1.0", "jobId": job["jobId"],
        "adapter": {"name": name, "version": version},
        "status": status, "startedAt": started, "finishedAt": now(),
        "outputs": outputs, "verdicts": verdicts, "artifactsOut": artifacts, "log": "log.txt",
        "environment": {"image": job["adapter"]["image"],
                        "tools": {**tools_fn(), "payanda-adapter-sdk": SDK_VERSION},
                        "inputsHash": inputs_hash(job)},
        "security": job["security"],
    }
    (rundir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
