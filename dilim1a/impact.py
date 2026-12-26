"""Etki analizi (Dilim 1a): iki model sürümü arasındaki fark hangi işleri ve hangi hükümleri eskitir?

Girdi: eski ve yeni model metni, depo bağlama dosyası, isteğe bağlı eski/yeni firmware ELF özetleri ({yol: sha256}). Çıktı: değişen nitelikler, yeniden koşması
gereken işler (CAD ve toplam) ve eskiyen doğrulama kullanımları (suspect). Makine alanları
(`massComputed`) fark sayılmaz; onlar sonuçtur, girdi değil.
Bu, orkestratörün önbelleğinden bağımsız bir öngörüdür: önbellek 'aynı girdi mi' sorar,
etki analizi 'neden ve nereye yayılır' sorar.
"""
import modelio

MACHINE_ATTRS = {"massComputed", "commandLatencyComputed", "slewTime90Computed", "loadAngleMarginComputed",
                 "stepCpuLoadComputed", "boardMismatchComputed"}

# fmpy-slew adaptörünün model girdileri: iş girdi adı -> (parça tanımı, nitelik)
SIM_INPUTS = {"gearRatio": ("Reduktor", "gearRatio"), "payloadMass": ("PanUnit", "payloadMass"),
              "payloadRadius": ("PanUnit", "payloadRadiusMm"), "holdingTorque": ("AdimMotoru", "holdingTorqueNm"),
              "rotorInertia": ("AdimMotoru", "rotorInertiaGcm2"), "frictionTorque": ("AdimMotoru", "frictionTorqueNm"),
              "ratedCurrent": ("AdimMotoru", "ratedCurrent"), "phaseResistance": ("AdimMotoru", "phaseResistanceOhm"),
              "phaseInductance": ("AdimMotoru", "phaseInductanceMh"), "rotorTeeth": ("AdimMotoru", "rotorTeeth"),
              "supplyVoltage": ("SurucuKart", "supplyVoltageV"), "driveFactor": ("SurucuKart", "driveVoltageFactor"),
              "dampingRatio": ("AdimMotoru", "dampingRatio"), "microstep": ("PanFirmware", "microstep"),
              "cruiseStepRate": ("PanFirmware", "stepCruiseRate"), "startStepRate": ("PanFirmware", "stepStartRate"),
              "accelMs": ("PanFirmware", "stepAccelMs")}
# FMU çıktısı olan gereksinim nitelikleri: nitelik -> iş çıktı adı
SIM_ATTRS = {"slewTime90": "slewTime", "loadAngleMargin": "loadAngleMargin"}
# renode-step adaptörünün model girdileri (firmware STEP profili) ve ölçtüğü nitelik
STEP_INPUTS = {k: SIM_INPUTS[k] for k in ("microstep", "cruiseStepRate", "startStepRate", "accelMs")}
STEP_ATTR = "stepCpuLoad"
# kicad-check girdileri (modelde) ve çıktısı; kart dosyaları ve pin haritası dosya özetiyle izlenir
ELEC_INPUTS = {("SurucuKart", "envelopeLength"), ("SurucuKart", "envelopeWidth")}
ELEC_ATTR = "boardMismatch"


def changed_attrs(old, new):
    mo, mn = modelio.read(old), modelio.read(new)
    out = []
    for pname in sorted(set(mo.parts) | set(mn.parts)):
        po, pn = mo.parts.get(pname), mn.parts.get(pname)
        ao = po.attrs if po else {}
        an = pn.attrs if pn else {}
        for a in sorted(set(ao) | set(an)):
            if a in MACHINE_ATTRS:
                continue
            if ao.get(a) != an.get(a):
                out.append((pname, a, ao.get(a), an.get(a)))
        uo = {(n, t): q for n, t, q in (po.usages if po else [])}
        un = {(n, t): q for n, t, q in (pn.usages if pn else [])}
        for k in sorted(set(uo) | set(un)):
            if uo.get(k) != un.get(k):
                out.append((pname, f"{k[0]}[çokluk]", uo.get(k), un.get(k)))
    return out


def analyze(old, new, binding, system="PanUnit", elf_old=None, elf_new=None,
            elec_old=None, elec_new=None):
    m = modelio.read(new)
    changes = changed_attrs(old, new)
    cad = []
    for art in binding["artifacts"]:
        if art.get("adapter") != "build123d-mass":
            continue
        part = art["describes"]["qualifiedName"].split("::")[-1]
        hit = [a for p, a, *_ in changes if p == part and a in art["params"].values()]
        if hit:
            cad.append((part, hit))
    cad_parts = {p for p, _ in cad}
    # Toplam: bir alt parçanın kütle girdisi (bütçe), çokluğu veya hesaplı değeri değiştiyse
    sys_children = modelio.descendants(m, system)
    rollup_reasons = [f"{p}.{a}" for p, a, *_ in changes
                      if (p in sys_children and a == "massBudget") or ((p == system or p in sys_children) and a.endswith("[çokluk]"))]
    rollup_reasons += [f"{p} CAD sonucu" for p in sorted(cad_parts) if p in sys_children]
    rollup = bool(rollup_reasons)
    suspects = []
    if rollup:
        for vname, vdef in m.verusages.items():
            vd = m.verdefs[vdef]
            req = vd["verifies"]
            rd = m.reqdefs.get(m.requsages.get(req)) if req else None
            # Kütle ölçütlü vakalar burada; dönüş süresi vakası aşağıda (SIM_INPUTS); diğerleri için adaptör yok
            if vd["subject"] == system and rd and rd["constraint"] and rd["constraint"]["attr"] == "massBudget":
                suspects.append(vd["short"])
    # Gereksinim sınırı değiştiyse yalnızca hüküm yeniden hesaplanır (toplam girdisi aynı kalır ama iş girdisi sınırı içerir)
    for p, a, *_ in changes:
        if a == "massBudget" and p == system and not rollup:
            rollup_reasons.append(f"{p}.massBudget (sınır)")
    sim = sorted(f"{p}.{a}" for p, a, *_ in changes if (p, a) in set(SIM_INPUTS.values()))
    step = sorted(f"{p}.{a}" for p, a, *_ in changes if (p, a) in set(STEP_INPUTS.values()))

    def mark(inputs_changed, attrs):
        if inputs_changed:
            for vname, vdef in m.verusages.items():
                vd = m.verdefs[vdef]
                rd = m.reqdefs.get(m.requsages.get(vd["verifies"])) if vd["verifies"] else None
                if rd and rd["constraint"] and rd["constraint"]["attr"] in attrs:
                    suspects.append(vd["short"])
    mark(sim, SIM_ATTRS)
    mark(step, {STEP_ATTR})
    # Firmware ELF modelde değil, yazılım deposunda: özeti (sha256) değiştiyse ELF'i okuyan her iş yeniden koşar
    elf = sorted(p for p in (elf_new or {}) if (elf_old or {}).get(p) != elf_new[p])
    if elf:
        mark(elf, {"commandLatency", STEP_ATTR})
    # Kart: zarf girdisi, parça listesi (SurucuKart alt parçaları) ya da kart/pin dosyası değiştiyse
    elec = sorted(f"{p}.{a}" for p, a, *_ in changes if (p, a) in ELEC_INPUTS or (p == "SurucuKart" and a.endswith("[çokluk]")))
    elec += sorted(p for p in (elec_new or {}) if (elec_old or {}).get(p) != elec_new[p])
    mark(elec, {ELEC_ATTR})
    return {"elec": elec, "elf": elf, "değişenler": changes, "cad": cad, "toplam": rollup, "nedenler": rollup_reasons, "sim": sim, "step": step,
            "suspect": sorted(set(suspects))}
