#!/usr/bin/env python3
"""Modelden KiCad iskeleti (Dilim 1b, aşama E): SurucuKart için şema ve kart dış hattı üretir.

Girdi model metnidir: kartın zarfı (envelopeLength x envelopeWidth, mm) kart dış hattına, alt parçalar ve parça
numaraları (@PayandaItem) şemadaki sembollerin `PN` alanına yazılır. Sembol bacak adları ve ağ adları aşağıdaki
TEMPLATES tablosundan gelir (yer tutucu: gerçek bileşen sembolü ve ayak izi tasarımcıda). KiCad 7 biçimi.
Kullanım: kicad_skeleton.py MODEL.sysml ÇIKIŞ_DİZİNİ
"""
import re
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dilim1a"))
import modelio  # noqa: E402

BOARD = "SurucuKart"
NS = uuid.UUID("6f1c2f0e-7a52-4b6e-9d0a-5a7c1b9a0001")   # deterministik uuid'ler: aynı model, aynı dosya
# parça tanımı -> (gösterge, değer, bacaklar [(bacak adı, ağ adı)])
TEMPLATES = {
    "PanMikrodenetleyici": ("U1", "STM32G071", [("PA0", "STEP"), ("PA1", "DIR"), ("PA2", "EN"), ("PA3", "TEMP"),
                                                ("PA5", "SPI_SCK"), ("PA6", "SPI_MISO"), ("PB0", "SPI_CS"),
                                                ("VDD", "3V3"), ("VSS", "GND")]),
    "MotorSurucuEntegre": ("U2", "STEP-DRV", [("STEP", "STEP"), ("DIR", "DIR"), ("EN", "EN"), ("VMOT", "VMOT"),
                                              ("GND", "GND"), ("A1", "MOT_A1"), ("A2", "MOT_A2"),
                                              ("B1", "MOT_B1"), ("B2", "MOT_B2")]),
    "ManyetikEnkoder": ("U3", "ENC-12BIT", [("SCK", "SPI_SCK"), ("MISO", "SPI_MISO"), ("CS", "SPI_CS"),
                                            ("VDD", "3V3"), ("GND", "GND")]),
    "SicaklikSensoru": ("U4", "TEMP-SENS", [("OUT", "TEMP"), ("VDD", "3V3"), ("GND", "GND")]),
}
PITCH = 2.54


def uid(*parts):
    return str(uuid.uuid5(NS, "/".join(map(str, parts))))


def symbol_def(name, pins):
    h = (len(pins) + 1) * PITCH / 2 * 2 / 2
    half = max(len(pins), 2) * PITCH / 2
    body = [f'    (symbol "PAN:{name}" (pin_names (offset 1.016)) (in_bom yes) (on_board yes)',
            '      (property "Reference" "U" (at 0 %.2f 0) (effects (font (size 1.27 1.27))))' % (half + 2.54),
            f'      (property "Value" "{name}" (at 0 {-half - 2.54:.2f} 0) (effects (font (size 1.27 1.27))))',
            '      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
            '      (property "PN" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))',
            f'      (symbol "{name}_0_1" (rectangle (start -10.16 {half:.2f}) (end 10.16 {-half:.2f}) '
            '(stroke (width 0.254) (type default)) (fill (type background))))',
            f'      (symbol "{name}_1_1"']
    for i, (pin, _) in enumerate(pins):
        y = half - PITCH / 2 - i * PITCH
        body.append(f'        (pin passive line (at -15.24 {y:.2f} 0) (length 5.08) '
                    f'(name "{pin}" (effects (font (size 1.27 1.27)))) (number "{i + 1}" (effects (font (size 1.27 1.27)))))')
    body.append("      )\n    )")
    return "\n".join(body), half


def schematic(src, name):
    m = modelio.read(src)
    pn = modelio.part_numbers(src)
    usages = {t: u for u, t, _ in m.parts[BOARD].usages}
    root = uid("sch", name)
    libs, insts, labels = [], [], []
    y0 = 40.0
    for ptype in TEMPLATES:
        if ptype not in usages:
            continue
        ref, val, pins = TEMPLATES[ptype]
        lib, half = symbol_def(ptype, pins)
        libs.append(lib)
        x, y = 100.0, y0 + half
        insts.append(
            f'  (symbol (lib_id "PAN:{ptype}") (at {x} {y:.2f} 0) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid "{uid(root, ref)}")\n'
            f'    (property "Reference" "{ref}" (at {x} {y - half - 3:.2f} 0) (effects (font (size 1.27 1.27))))\n'
            f'    (property "Value" "{val}" (at {x} {y + half + 3:.2f} 0) (effects (font (size 1.27 1.27))))\n'
            f'    (property "Footprint" "" (at {x} {y:.2f} 0) (effects (font (size 1.27 1.27)) hide))\n'
            f'    (property "PN" "{pn[ptype]}" (at {x} {y:.2f} 0) (effects (font (size 1.27 1.27)) hide))\n'
            + "".join(f'    (pin "{i + 1}" (uuid "{uid(root, ref, i)}"))\n' for i in range(len(pins)))
            + f'    (instances (project "{name}" (path "/{root}" (reference "{ref}") (unit 1))))\n  )')
        for i, (pin, net) in enumerate(pins):
            py = y - (half - PITCH / 2 - i * PITCH)
            labels.append(f'  (label "{net}" (at {x - 15.24} {py:.2f} 180) (fields_autoplaced) '
                          f'(effects (font (size 1.27 1.27)) (justify right bottom)) (uuid "{uid(root, ref, "l", i)}"))')
        y0 += 2 * half + 15
    return (f'(kicad_sch (version 20230121) (generator payanda_skeleton)\n  (uuid "{root}")\n  (paper "A3")\n'
            f'  (title_block (title "{BOARD} (PYD-PAN-0030)") (comment 1 "Modelden üretilen iskelet; tasarım KiCad\'de sürer"))\n'
            "  (lib_symbols\n" + "\n".join(libs) + "\n  )\n" + "\n".join(labels) + "\n" + "\n".join(insts) +
            f'\n  (sheet_instances (path "/" (page "1")))\n)\n')


def board(src, name):
    a = modelio.read(src).parts[BOARD].attrs
    w, h = a["envelopeLength"][0], a["envelopeWidth"][0]
    x0, y0 = 100.0, 100.0
    return ('(kicad_pcb (version 20221018) (generator payanda_skeleton)\n  (general (thickness 1.6))\n  (paper "A4")\n'
            '  (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user) (32 "B.Adhes" user) (33 "F.Adhes" user)'
            ' (34 "B.Paste" user) (35 "F.Paste" user) (36 "B.SilkS" user) (37 "F.SilkS" user) (38 "B.Mask" user) (39 "F.Mask" user))\n'
            '  (setup (pad_to_mask_clearance 0))\n  (net 0 "")\n'
            f'  (gr_rect (start {x0:g} {y0:g}) (end {x0 + w:g} {y0 + h:g}) (stroke (width 0.1) (type default)) '
            f'(fill none) (layer "Edge.Cuts") (tstamp "{uid("pcb", name)}"))\n)\n')


def project(name):
    return ('{\n  "meta": {"filename": "%s.kicad_pro", "version": 1},\n  "board": {},\n  "sheets": [["%s", "Root"]]\n}\n'
            % (name, uid("sch", name)))


def generate(src, out, name="pan-surucu"):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.kicad_pro").write_text(project(name), encoding="utf-8")
    (out / f"{name}.kicad_sch").write_text(schematic(src, name), encoding="utf-8")
    (out / f"{name}.kicad_pcb").write_text(board(src, name), encoding="utf-8")
    return [f"{name}.kicad_pro", f"{name}.kicad_sch", f"{name}.kicad_pcb"]


if __name__ == "__main__":
    print("\n".join(generate(Path(sys.argv[1]).read_text(encoding="utf-8"), sys.argv[2])))
