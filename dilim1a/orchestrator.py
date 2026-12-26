#!/usr/bin/env python3
"""Payanda orkestratörü — ilk sürüm (Dilim 1a).

Bir model metnini alır; bağlama dosyasındaki parametrik parçalar için CAD işi, sonra
sistem kütle toplamı ve hüküm işi üretir; adaptörleri koşturur, sonuçları sözleşmeye
göre doğrular ve yalnızca doğrulanmış sonuçları modele geri yazar.

Adaptörler şimdilik yerel süreç olarak çalışır; imaj özeti adaptör kaynağının özetidir.
Üretimde aynı sözleşme ayrı kapsayıcılarda (ağsız) çalışacak.
"""
import json
import secrets
import subprocess
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import quote

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "sozlesme"))
import impact  # noqa: E402
import modelio  # noqa: E402
import payanda_sdk as sdk  # noqa: E402
import validate_contract as vc  # noqa: E402

ADAPTERS = {"build123d-mass": HERE / "adapters/build123d_mass/adapter.py",
            "mass-rollup": HERE / "adapters/mass_rollup/adapter.py",
            "renode-latency": HERE / "adapters/renode_latency/adapter.py",
            "renode-step": HERE / "adapters/renode_step/adapter.py",
            "fmpy-slew": HERE / "adapters/fmpy_slew/adapter.py",
            "kicad-check": HERE.parent / "dilim1b/adapters/kicad_check/adapter.py"}
# Yazılım işleri: adaptör → işin ölçtüğü kısıt öznitelikleri (fw_job / step_job ile aynı)
FW_ATTRS = {"renode-latency": {"commandLatency"}, "renode-step": {impact.STEP_ATTR}}
UNIT_TYPES = {"kg": "MassValue", "s": "DurationValue", "1": "Real"}
ADAPTER_VERSION = "0.1.0"
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
TENANT = "payanda"


class ContractError(Exception):
    pass


def ulid():
    n = (int(time.time() * 1000) << 80) | int.from_bytes(secrets.token_bytes(10), "big")
    return "".join(CROCKFORD[(n >> (5 * i)) & 31] for i in range(25, -1, -1))


def image_ref(name):
    h = sdk.sha256_bytes(ADAPTERS[name].read_bytes() + (HERE / "payanda_sdk.py").read_bytes())
    return f"registry.payandalab.com/adapters/{name}:{ADAPTER_VERSION}@sha256:{h}"


class Orchestrator:
    def __init__(self, workdir, repo_dir, project="PayandaCore", model_file="PanBasligi.sysml", fw_repo_dir=None,
                 sim_repo_dir=None, build_firmware=False, isolate_network=True, elec_repo_dir=None):
        self.isolate_network = isolate_network
        self.build_firmware = build_firmware
        self.work = Path(workdir)
        self.runs = self.work / "runs"
        self.runs.mkdir(parents=True, exist_ok=True)
        self.repo = Path(repo_dir)
        self.project, self.model_file = project, model_file
        self.index_path = self.runs / "index.json"
        self.index = json.loads(self.index_path.read_text()) if self.index_path.exists() else {}
        self.binding = yaml.safe_load((self.repo / ".payanda/binding.yaml").read_text(encoding="utf-8"))
        errs = vc.check_binding(self.binding)
        if errs:
            raise ContractError("Bağlama dosyası geçersiz: " + "; ".join(errs))
        self.fw_repo, self.fw_binding = None, None
        if fw_repo_dir:
            self.fw_repo = Path(fw_repo_dir)
            self.fw_binding = yaml.safe_load((self.fw_repo / ".payanda/binding.yaml").read_text(encoding="utf-8"))
            errs = vc.check_binding(self.fw_binding)
            if errs:
                raise ContractError("Yazılım bağlama dosyası geçersiz: " + "; ".join(errs))
        self.elec_repo, self.elec_binding = None, None
        if elec_repo_dir:
            self.elec_repo = Path(elec_repo_dir)
            self.elec_binding = yaml.safe_load((self.elec_repo / ".payanda/binding.yaml").read_text(encoding="utf-8"))
            errs = vc.check_binding(self.elec_binding)
            if errs:
                raise ContractError("Elektronik bağlama dosyası geçersiz: " + "; ".join(errs))
        self.sim_repo, self.sim_binding = None, None
        if sim_repo_dir:
            self.sim_repo = Path(sim_repo_dir)
            self.sim_binding = yaml.safe_load((self.sim_repo / ".payanda/binding.yaml").read_text(encoding="utf-8"))
            errs = vc.check_binding(self.sim_binding)
            if errs:
                raise ContractError("Simülasyon bağlama dosyası geçersiz: " + "; ".join(errs))

    # -- iş çalıştırma ---------------------------------------------------------
    def run_job(self, job):
        errs = vc.check_job(job)
        if errs:
            raise ContractError("İş geçersiz: " + "; ".join(errs))
        key = f"{job['adapter']['name']}@{job['adapter']['version']}:{sdk.inputs_hash(job)}"
        if key in self.index:  # aynı adaptör + aynı girdi: koşuyu tekrarlama
            old = self.runs / self.index[key]
            return (json.loads((old / "job.json").read_text()),
                    json.loads((old / "result.json").read_text()), True)
        run_id = job["jobId"].split(":")[-1]
        rundir = self.runs / run_id
        rundir.mkdir()
        (rundir / "job.json").write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
        cmd = [sys.executable, str(ADAPTERS[job["adapter"]["name"]]), str(rundir / "job.json"), str(rundir)]
        if job["limits"].get("network") is False and self.isolate_network:
            # Ağsız iş: yeni ağ ad alanında (yalnız loopback) koşar; üretimde kapsayıcı `--network none`
            cmd = ["unshare", "-n", "--", sys.executable, str(HERE / "netns_run.py")] + cmd
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0:
            raise ContractError(f"Adaptör süreci çöktü (kod {p.returncode}): {p.stderr[-500:]}")
        result = json.loads((rundir / "result.json").read_text(encoding="utf-8"))
        errs = vc.check_result(job, result)
        if errs:
            raise ContractError("Sonuç sözleşmeye uymuyor: " + "; ".join(errs))
        if result["status"] == "succeeded":  # başarısız koşular önbelleğe alınmaz
            self.index[key] = run_id
            self.index_path.write_text(json.dumps(self.index, indent=1))
        return job, result, False

    # -- iş üretimi ------------------------------------------------------------
    def _base(self, model, commit, adapter, subject):
        return {"contractVersion": "1.0", "jobId": f"pyd:{TENANT}:Run:{ulid()}",
                "adapter": {"name": adapter, "version": ADAPTER_VERSION, "image": image_ref(adapter)},
                "trigger": {"kind": "manual", "by": "orkestrator"},
                "model": {"project": self.project, "commit": commit, "file": self.model_file},
                "subject": subject, "security": {"classification": 1}}

    def cad_job(self, m, art, commit):
        pkg, part = m.package, art["describes"]["qualifiedName"].split("::")[-1]
        pd = m.parts[part]
        inputs = {}
        for local, attr in art["params"].items():
            if attr not in pd.attrs:
                raise ContractError(f"{part}.{attr} modelde yok (bağlama: {local})")
            val, unit = pd.attrs[attr]
            inputs[local] = {"ref": {"qualifiedName": f"{pkg}::{part}::{attr}"},
                             "value": {"value": val, **({"unit": unit} if unit else {})}, "source": "budget"}
        script = (self.repo / art["path"]).resolve()
        job = self._base(m, commit, art["adapter"], {"qualifiedName": f"{pkg}::{part}",
                                                     "partNumber": art["describes"]["partNumber"]})
        job.update(inputs=inputs, verifications=[],
                   artifactsIn=[{"role": "cad-script", "uri": f"file://{quote(str(script))}",
                                 "sha256": sdk.sha256_file(script),
                                 "describes": {"qualifiedName": f"{pkg}::{part}"}}],
                   outputs={"mass": {"ref": {"qualifiedName": f"{pkg}::{part}::massComputed"},
                                     "unit": "kg", "writeAs": "computed"}},
                   limits={"timeoutSec": 300, "cpu": 1, "memoryMb": 2048, "network": False})
        return job

    def rollup_job(self, m, system, commit):
        pkg = m.package
        inputs = {}
        rows, missing = modelio.mass_breakdown(m, system)
        for path, utype, attr, qty in rows:
            val, unit = m.parts[utype].attrs[attr]
            # Girdi adı kullanım yolundan: tahrik.motor -> tahrikMotor (sözleşme: en çok 41 harf/rakam)
            name = path[0] + "".join(s[0].upper() + s[1:] for s in path[1:])
            name = "".join(c for c in name if c.isascii() and c.isalnum())[:36] or "parca"
            key, i = name, 2
            while f"{key}Mass" in inputs:
                key, i = f"{name}{i}", i + 1
            inputs[f"{key}Mass"] = {"ref": {"qualifiedName": f"{pkg}::{utype}::{attr}"},
                                    "value": {"value": val, "unit": unit},
                                    "source": "computed" if attr == "massComputed" else "budget"}
            inputs[f"{key}Qty"] = {"ref": {"qualifiedName": "::".join((pkg, system) + path)},
                                   "value": {"value": qty, "unit": "1"}, "source": "budget"}
        if missing:
            inputs["kutlesiEksik"] = {"ref": {"qualifiedName": f"{pkg}::{system}"},
                                      "value": {"value": ", ".join(missing)}, "source": "budget"}
        verifs = []
        for vname, vdef in m.verusages.items():
            vd = m.verdefs[vdef]
            req = next((r for r, rd in m.requsages.items() if r == vd["verifies"]), None)
            rd = m.reqdefs.get(m.requsages.get(req)) if req else None
            if vd["subject"] != system or not rd or not rd["constraint"] or rd["constraint"]["attr"] != "massBudget":
                continue
            c = rd["constraint"]
            verifs.append({"case": {"qualifiedName": f"{pkg}::{vname}", "shortName": vd["short"]},
                           "requirement": {"qualifiedName": f"{pkg}::{req}", "shortName": rd["short"]},
                           "criterion": {"output": "totalMass", "op": c["op"],
                                         "limit": {"value": c["limit"], "unit": c["unit"]},
                                         "inconclusiveBand": 0.02}})
        job = self._base(m, commit, "mass-rollup", {"qualifiedName": f"{pkg}::{system}"})
        job.update(inputs=inputs, verifications=verifs, artifactsIn=[],
                   outputs={"totalMass": {"ref": {"qualifiedName": f"{pkg}::{system}::massComputed"},
                                          "unit": "kg", "writeAs": "computed"}},
                   limits={"timeoutSec": 60, "network": False})
        return job

    def fw_job(self, m, art, commit):
        pkg, part = m.package, art["describes"]["qualifiedName"].split("::")[-1]
        attr = {"PanFirmware": "commandLatency"}[part]
        elf = (self.fw_repo / art["path"]).resolve()
        if not elf.exists():
            raise ContractError(f"Firmware ELF yok: {art['path']} (önce derleyin)")
        verifs = []
        for vname, vdef in m.verusages.items():
            vd = m.verdefs[vdef]
            req = vd["verifies"]
            rd = m.reqdefs.get(m.requsages.get(req)) if req else None
            if vd["subject"] != part or not rd or not rd["constraint"] or rd["constraint"]["attr"] != attr:
                continue
            c = rd["constraint"]
            verifs.append({"case": {"qualifiedName": f"{pkg}::{vname}", "shortName": vd["short"]},
                           "requirement": {"qualifiedName": f"{pkg}::{req}", "shortName": rd["short"]},
                           "criterion": {"output": "commandLatency", "op": c["op"],
                                         "limit": {"value": c["limit"], "unit": c["unit"]},
                                         "inconclusiveBand": 0.02}})
        job = self._base(m, commit, art["adapter"], {"qualifiedName": f"{pkg}::{part}",
                                                     "partNumber": art["describes"]["partNumber"]})
        job.update(inputs={}, verifications=verifs,
                   artifactsIn=[{"role": "firmware-elf", "uri": f"file://{quote(str(elf))}",
                                 "sha256": sdk.sha256_file(elf),
                                 "describes": {"qualifiedName": f"{pkg}::{part}"}}],
                   outputs={"commandLatency": {"ref": {"qualifiedName": f"{pkg}::{part}::commandLatencyComputed"},
                                               "unit": "s", "writeAs": "computed"}},
                   limits={"timeoutSec": 600, "cpu": 2, "memoryMb": 2048, "network": False})
        return job

    def sim_job(self, m, art, commit):
        pkg, part = m.package, art["describes"]["qualifiedName"].split("::")[-1]
        fmu = (self.sim_repo / art["path"]).resolve()
        if not fmu.exists():
            raise ContractError(f"FMU yok: {art['path']} (önce derleyin)")
        inputs = {}
        for local, (ppart, attr) in impact.SIM_INPUTS.items():
            if attr not in m.parts[ppart].attrs:
                raise ContractError(f"{ppart}.{attr} modelde yok (sim girdisi: {local})")
            val, unit = m.parts[ppart].attrs[attr]
            inputs[local] = {"ref": {"qualifiedName": f"{pkg}::{ppart}::{attr}"},
                             "value": {"value": val, "unit": unit or "1"}, "source": "budget"}
        verifs = []
        for vname, vdef in m.verusages.items():
            vd = m.verdefs[vdef]
            req = vd["verifies"]
            rd = m.reqdefs.get(m.requsages.get(req)) if req else None
            if vd["subject"] != part or not rd or not rd["constraint"] or rd["constraint"]["attr"] not in impact.SIM_ATTRS:
                continue
            c = rd["constraint"]
            verifs.append({"case": {"qualifiedName": f"{pkg}::{vname}", "shortName": vd["short"]},
                           "requirement": {"qualifiedName": f"{pkg}::{req}", "shortName": rd["short"]},
                           "criterion": {"output": impact.SIM_ATTRS[c["attr"]], "op": c["op"],
                                         "limit": {"value": c["limit"], "unit": c["unit"] or "1"},
                                         "inconclusiveBand": 0.02}})
        job = self._base(m, commit, art["adapter"], {"qualifiedName": f"{pkg}::{part}",
                                                     "partNumber": art["describes"]["partNumber"]})
        job.update(inputs=inputs, verifications=verifs,
                   artifactsIn=[{"role": "fmu", "uri": f"file://{quote(str(fmu))}", "sha256": sdk.sha256_file(fmu),
                                 "describes": {"qualifiedName": f"{pkg}::{part}"}}],
                   outputs={"slewTime": {"ref": {"qualifiedName": f"{pkg}::{part}::slewTime90Computed"},
                                         "unit": "s", "writeAs": "computed"},
                            "loadAngleMargin": {"ref": {"qualifiedName": f"{pkg}::{part}::loadAngleMarginComputed"},
                                                "unit": "1", "writeAs": "computed"}},
                   limits={"timeoutSec": 300, "cpu": 1, "memoryMb": 1024, "network": False})
        return job

    def step_job(self, m, art, commit):
        pkg, part = m.package, art["describes"]["qualifiedName"].split("::")[-1]
        elf = (self.fw_repo / art["path"]).resolve()
        if not elf.exists():
            raise ContractError(f"Firmware ELF yok: {art['path']} (önce derleyin)")
        inputs = {}
        for local, (ppart, attr) in impact.STEP_INPUTS.items():
            if attr not in m.parts[ppart].attrs:
                raise ContractError(f"{ppart}.{attr} modelde yok (STEP girdisi: {local})")
            val, unit = m.parts[ppart].attrs[attr]
            inputs[local] = {"ref": {"qualifiedName": f"{pkg}::{ppart}::{attr}"},
                             "value": {"value": val, "unit": unit or "1"}, "source": "budget"}
        verifs = []
        for vname, vdef in m.verusages.items():
            vd = m.verdefs[vdef]
            req = vd["verifies"]
            rd = m.reqdefs.get(m.requsages.get(req)) if req else None
            if vd["subject"] != part or not rd or not rd["constraint"] or rd["constraint"]["attr"] != impact.STEP_ATTR:
                continue
            c = rd["constraint"]
            verifs.append({"case": {"qualifiedName": f"{pkg}::{vname}", "shortName": vd["short"]},
                           "requirement": {"qualifiedName": f"{pkg}::{req}", "shortName": rd["short"]},
                           "criterion": {"output": "stepCpuLoad", "op": c["op"],
                                         "limit": {"value": c["limit"], "unit": c["unit"] or "1"},
                                         "inconclusiveBand": 0.02}})
        job = self._base(m, commit, art["adapter"], {"qualifiedName": f"{pkg}::{part}",
                                                     "partNumber": art["describes"]["partNumber"]})
        job.update(inputs=inputs, verifications=verifs,
                   artifactsIn=[{"role": "firmware-elf", "uri": f"file://{quote(str(elf))}",
                                 "sha256": sdk.sha256_file(elf),
                                 "describes": {"qualifiedName": f"{pkg}::{part}"}}],
                   outputs={"stepCpuLoad": {"ref": {"qualifiedName": f"{pkg}::{part}::stepCpuLoadComputed"},
                                            "unit": "1", "writeAs": "computed"}},
                   limits={"timeoutSec": 600, "cpu": 2, "memoryMb": 2048, "network": False})
        return job

    # -- elektronik (kicad-check) -------------------------------------------------
    def elec_files(self, art):
        base = (self.elec_repo / art["path"]).resolve()
        files = {"kicad-schematic": base.with_suffix(".kicad_sch"), "kicad-pcb": base.with_suffix(".kicad_pcb")}
        if self.fw_repo:
            files["pin-map"] = (self.fw_repo / "pins.yaml").resolve()
        return files

    def elec_digests(self):
        out = {}
        for art in (self.elec_binding or {}).get("artifacts", []):
            for role, f in self.elec_files(art).items():
                if f.exists():
                    out[f"{role}:{f.name}"] = sdk.sha256_file(f)
        return out

    def elec_job(self, m, art, commit, src):
        pkg, part = m.package, art["describes"]["qualifiedName"].split("::")[-1]
        files = self.elec_files(art)
        for role, f in files.items():
            if not f.exists():
                raise ContractError(f"Elektronik girdi yok: {f.name} ({role})")
        pns = modelio.part_numbers(src)
        usages = m.parts[part].usages
        expected = ",".join(sorted(pns[t] for _, t, _ in usages if t in pns))
        mcu = next(pns[t] for u, t, _ in usages if u == "mcu")
        inputs = {}
        for local, attr in (("boardLength", "envelopeLength"), ("boardWidth", "envelopeWidth")):
            val, unit = m.parts[part].attrs[attr]
            inputs[local] = {"ref": {"qualifiedName": f"{pkg}::{part}::{attr}"},
                             "value": {"value": val, "unit": unit or "mm"}, "source": "budget"}
        for local, val in (("expectedParts", expected), ("mcuPart", mcu)):
            inputs[local] = {"ref": {"qualifiedName": f"{pkg}::{part}"}, "value": {"value": val}, "source": "budget"}
        verifs = []
        for vname, vdef in m.verusages.items():
            vd = m.verdefs[vdef]
            req = vd["verifies"]
            rd = m.reqdefs.get(m.requsages.get(req)) if req else None
            if vd["subject"] != part or not rd or not rd["constraint"] or rd["constraint"]["attr"] != impact.ELEC_ATTR:
                continue
            c = rd["constraint"]
            verifs.append({"case": {"qualifiedName": f"{pkg}::{vname}", "shortName": vd["short"]},
                           "requirement": {"qualifiedName": f"{pkg}::{req}", "shortName": rd["short"]},
                           "criterion": {"output": "boardMismatch", "op": c["op"],
                                         "limit": {"value": c["limit"], "unit": c["unit"] or "1"},
                                         "inconclusiveBand": 0.0}})
        job = self._base(m, commit, art["adapter"], {"qualifiedName": f"{pkg}::{part}",
                                                     "partNumber": art["describes"]["partNumber"]})
        job.update(inputs=inputs, verifications=verifs,
                   artifactsIn=[{"role": role, "uri": f"file://{quote(str(f))}", "sha256": sdk.sha256_file(f),
                                 "describes": {"qualifiedName": f"{pkg}::{part}"}} for role, f in files.items()],
                   outputs={"boardMismatch": {"ref": {"qualifiedName": f"{pkg}::{part}::boardMismatchComputed"},
                                              "unit": "1", "writeAs": "computed"}},
                   limits={"timeoutSec": 300, "cpu": 1, "memoryMb": 1024, "network": False})
        return job

    # -- firmware ELF izleme -----------------------------------------------------
    def elf_digests(self):
        """Yazılım deposundaki bağlı ELF'lerin sha256 özetleri {yol: özet}; dosya henüz yoksa girmez."""
        out = {}
        for art in (self.fw_binding or {}).get("artifacts", []):
            f = self.fw_repo / art["path"]
            if art.get("format") == "ELF" and f.exists():
                out[art["path"]] = sdk.sha256_file(f)
        return out

    def save_elf_state(self):
        (self.runs / "elf_state.json").write_text(json.dumps(self.elf_digests(), indent=1))
        (self.runs / "elec_state.json").write_text(json.dumps(self.elec_digests(), indent=1))

    def predict(self, old_src, new_src, system="PanUnit"):
        """Etki analizi: ELF özetleri depodan okunur; eski değer son döngünün kaydıdır (yoksa hepsi değişmiş sayılır).
        Not: build_firmware açıkken ELF döngü sırasında yeniden derlenir; öngörü diskteki ELF'e göre yapılır."""
        st = self.runs / "elf_state.json"
        old = json.loads(st.read_text()) if st.exists() else {}
        st2 = self.runs / "elec_state.json"
        old2 = json.loads(st2.read_text()) if st2.exists() else {}
        return impact.analyze(old_src, new_src, self.binding, system, elf_old=old, elf_new=self.elf_digests(),
                              elec_old=old2, elec_new=self.elec_digests())

    def build_fw(self, m):
        """Modeldeki PanFirmware STEP profiliyle ELF'i derler (make -B); ELF böylece modelle uyumlu doğar.
        Derleme deterministiktir: profil değişmediyse ELF özeti de değişmez, işler önbellekten gelir."""
        a = m.parts["PanFirmware"].attrs
        args = [f"MS={a['microstep'][0]:g}", f"VMAX={a['stepCruiseRate'][0]:g}",
                f"ACCEL={a['stepAccelMs'][0]:g}", f"START={a['stepStartRate'][0]:g}"]
        p = subprocess.run(["make", "-B", "-C", str(self.fw_repo), *args], capture_output=True, text=True)
        if p.returncode != 0:
            raise ContractError("Firmware derlenemedi: " + p.stderr[-400:])
        return args

    # -- seçili test durumları --------------------------------------------------
    @staticmethod
    def case_shorts(m, part, attrs):
        """Modelde konusu `part` olan ve kısıtı `attrs`'taki bir özniteliği ölçen doğrulama durumlarının kısa adları.
        İş üreticilerinin (`*_job`) vaka seçimiyle aynı kural; işi kurmadan hangi vakaları kapsayacağını söyler."""
        out = []
        for vname, vdef in m.verusages.items():
            vd = m.verdefs[vdef]
            req = vd["verifies"]
            rd = m.reqdefs.get(m.requsages.get(req)) if req else None
            if vd["subject"] == part and rd and rd["constraint"] and rd["constraint"]["attr"] in attrs:
                out.append(vd["short"])
        return out

    # -- tam döngü -------------------------------------------------------------
    def cycle(self, src, system="PanUnit", vakalar=None):
        """`vakalar`: koşturulacak test durumlarının kısa adları (ör. PAN-VC-007). Boş ya da None ise hepsi.
        Seçim varsa seçilen bir vakayı kapsamayan iş koşmaz (seçilen vakaya girdi veren iş, ör. toplam kütle
        için parça kütleleri, koşar) ve işlerin `verifications` listesi seçilenlere süzülür."""
        out = self._cycle(src, system, set(vakalar) if vakalar else None)
        self.save_elf_state()  # sonraki öngörü için: işler hangi ELF özetleriyle koştu
        return out

    def _cycle(self, src, system="PanUnit", sec=None):
        """Model metnini alır, geri yazılmış metni ve adım özetini döndürür."""
        commit = str(uuid.uuid5(uuid.NAMESPACE_URL, sdk.sha256_bytes(src.encode())))
        steps = []

        def wanted(m, part, attrs):
            return sec is None or bool(sec & set(self.case_shorts(m, part, attrs)))

        def only(job):
            if sec is not None:
                job["verifications"] = [v for v in job["verifications"] if v["case"].get("shortName") in sec]
            return job

        def apply_mass(src, job, res, cached, label):
            ok = res["status"] == "succeeded"
            out = next(iter(res["outputs"].values()), None)
            steps.append({"adım": label, "adaptör": job["adapter"]["name"], "koşu": job["jobId"][-8:],
                          "önbellek": cached, "durum": res["status"],
                          "değer": out and out["value"], "birim": out and out["unit"],
                          "kütle_kg": out and out["unit"] == "kg" and out["value"] or None,
                          "hükümler": [(v["case"].get("shortName"), v["result"], v.get("margin"))
                                       for v in res["verdicts"]]})
            if not ok:
                return src
            part = job["subject"]["qualifiedName"].split("::")[-1]
            for oname, spec in job["outputs"].items():
                o = res["outputs"][oname]
                attr = spec["ref"]["qualifiedName"].split("::")[-1]
                if spec["unit"] == "kg":
                    stmt = modelio.mass_computed_stmt(o["value"], res["jobId"], res["finishedAt"])
                else:
                    stmt = modelio.computed_stmt(attr, UNIT_TYPES[spec["unit"]], o["value"], spec["unit"],
                                                 res["jobId"], res["finishedAt"])
                src = modelio.upsert_attribute(src, part, attr, stmt)
            for v in res["verdicts"]:
                if v["result"] != "error":  # 'error' kanıt değildir; modele yazılmaz
                    usage = v["case"]["qualifiedName"].split("::")[-1]
                    src = modelio.upsert_evidence(src, usage, v["result"], "payanda-orkestrator",
                                                  res["jobId"], res["finishedAt"])
            return src

        fw_steps_done = []

        def run_firmware(src):
            if not self.fw_binding or fw_steps_done:
                return src
            fw_steps_done.append(1)
            m = modelio.read(src)
            arts = [a for a in self.fw_binding["artifacts"] if a.get("adapter") in FW_ATTRS
                    and wanted(m, a["describes"]["qualifiedName"].split("::")[-1], FW_ATTRS[a["adapter"]])]
            if not arts:
                return src
            if self.build_firmware:
                args = self.build_fw(modelio.read(src))
                steps.append({"adım": "PanFirmware derleme", "adaptör": "make", "koşu": "-", "önbellek": False,
                              "durum": "succeeded", "değer": None, "birim": None, "kütle_kg": None,
                              "hükümler": [], "neden": " ".join(args)})
            for art in arts:
                m = modelio.read(src)
                name = art["describes"]["qualifiedName"].split("::")[-1]
                if art["adapter"] == "renode-latency":
                    job, res, cached = self.run_job(only(self.fw_job(m, art, commit)))
                    src = apply_mass(src, job, res, cached, name + " gecikme")
                else:
                    job, res, cached = self.run_job(only(self.step_job(m, art, commit)))
                    src = apply_mass(src, job, res, cached, name + " STEP")
            return src

        def run_electronics(src):
            if not self.elec_binding:
                return src
            for art in self.elec_binding["artifacts"]:
                if art.get("adapter") != "kicad-check":
                    continue
                m = modelio.read(src)
                if not wanted(m, art["describes"]["qualifiedName"].split("::")[-1], {impact.ELEC_ATTR}):
                    continue
                job, res, cached = self.run_job(only(self.elec_job(m, art, commit, src)))
                src = apply_mass(src, job, res, cached, art["describes"]["qualifiedName"].split("::")[-1] + " kart")
            return src

        def run_sim(src):
            if not self.sim_binding:
                return src
            for art in self.sim_binding["artifacts"]:
                if art.get("adapter") != "fmpy-slew":
                    continue
                m = modelio.read(src)
                if not wanted(m, art["describes"]["qualifiedName"].split("::")[-1], set(impact.SIM_ATTRS)):
                    continue
                job, res, cached = self.run_job(only(self.sim_job(m, art, commit)))
                src = apply_mass(src, job, res, cached, art["describes"]["qualifiedName"].split("::")[-1] + " dönüş")
            return src

        if not wanted(modelio.read(src), system, {"massBudget"}):
            # Kütle vakası seçilmedi: parça kütleleri yalnızca toplam kütle hükmüne girdi verir, koşmaz.
            return run_sim(run_electronics(run_firmware(src))), steps
        failed = []
        for art in self.binding["artifacts"]:
            if art.get("adapter") != "build123d-mass":
                continue
            m = modelio.read(src)
            job, res, cached = self.run_job(self.cad_job(m, art, commit))
            src = apply_mass(src, job, res, cached, art["describes"]["qualifiedName"].split("::")[-1])
            if res["status"] != "succeeded":
                failed.append(art["describes"]["qualifiedName"].split("::")[-1])
        if failed:
            # Hesabı başarısız parçanın yerine bütçesiyle kanıt üretmek yanıltıcıdır: toplam hükmü atlanır.
            steps.append({"adım": f"{system} toplam", "adaptör": "mass-rollup", "koşu": "-", "önbellek": False,
                          "durum": "atlandı", "kütle_kg": None, "hesaplanan_pay": None, "hükümler": [],
                          "neden": f"hesabı başarısız parça: {', '.join(failed)}"})
            return run_sim(run_electronics(run_firmware(src))), steps
        m = modelio.read(src)
        job, res, cached = self.run_job(only(self.rollup_job(m, system, commit)))
        src = apply_mass(src, job, res, cached, f"{system} toplam")
        steps[-1]["hesaplanan_pay"] = self.computed_share(job)
        return run_sim(run_electronics(run_firmware(src))), steps

    @staticmethod
    def computed_share(job):
        """Toplam kütlenin ne kadarı hesaplanmış (computed) girdilerden geliyor; geri kalanı bütçe."""
        tot = comp = 0.0
        for k, v in job["inputs"].items():
            if k.endswith("Mass"):
                part = v["value"]["value"] * job["inputs"][k[:-4] + "Qty"]["value"]["value"]
                tot += part
                comp += part if v["source"] == "computed" else 0.0
        return comp / tot if tot else 0.0
