"""SysML v2 metin modelinin Dilim 1a için gereken kısmını okur ve makine alanlarını geri yazar.

Okunanlar: paket adı, part def (nitelikler, alt parça kullanımları), requirement def/kullanım,
verification def/kullanım. Yazılanlar yalnızca makine sahibi öğelerdir: `massComputed`
(@ValueSource ile) ve doğrulama kullanımındaki `@Evidence`. Modelin geri kalanı karakter
karakter korunur. Tam SysML ayrıştırıcısı değildir; üretimde kaynak SysML v2 API olacaktır.
"""
import re
from dataclasses import dataclass, field

PARTDEF_RE = re.compile(r"part\s+def\s+(\w+)(?:\s*:>\s*(\w+))?\s*\{")
ATTR_RE = re.compile(
    r'attribute\s+(\w+)\s*(?::\s*[\w:]+)?\s*=\s*(?:"([^"]*)"|(-?\d+(?:\.\d+)?)(?:\s*\[(\w+)\])?)')
USAGE_RE = re.compile(r"\bpart\s+(\w+)\s*:\s*(\w+)\s*(?:\[(\d+)\])?\s*;")
REQDEF_RE = re.compile(r"requirement\s+def\s+<'([^']+)'>\s*(\w+)\s*\{")
REQUSE_RE = re.compile(r"requirement\s+(\w+)\s*:\s*(\w+)\s*;")
VERDEF_RE = re.compile(r"verification\s+def\s+<'([^']+)'>\s*(\w+)\s*\{")
VERUSE_RE = re.compile(r"verification\s+(\w+)\s*:\s*(\w+)\s*[;{]")
CONSTRAINT_RE = re.compile(r"(\w+)\.(\w+)\s*(<=|>=|<|>)\s*(-?[\d.]+)\s*(?:\[(\w+)\])?")


def match_brace(s, i):
    depth = 0
    for j in range(i, len(s)):
        depth += {"{": 1, "}": -1}.get(s[j], 0)
        if depth == 0:
            return j
    raise ValueError("Kapanmamış blok")


@dataclass
class PartDef:
    name: str
    base: str | None
    start: int          # '{' konumu
    end: int            # eşleşen '}' konumu
    attrs: dict = field(default_factory=dict)    # ad -> (değer, birim)
    usages: list = field(default_factory=list)   # (ad, tip, çokluk)


@dataclass
class Model:
    package: str
    parts: dict
    reqdefs: dict       # ad -> {short, subject, constraint}
    requsages: dict     # kullanım adı -> def adı
    verdefs: dict       # ad -> {short, subject, verifies}
    verusages: dict     # kullanım adı -> def adı


def read(src):
    pkg = re.search(r"package\s+(\w+)", src).group(1)
    parts = {}
    for m in PARTDEF_RE.finditer(src):
        end = match_brace(src, m.end() - 1)
        body = src[m.end():end]
        pd = PartDef(m.group(1), m.group(2), m.end() - 1, end)
        for a in ATTR_RE.finditer(body):
            name, s, num, unit = a.groups()
            pd.attrs[name] = (s, None) if s is not None else (float(num), unit)
        pd.usages = [(u.group(1), u.group(2), int(u.group(3) or 1)) for u in USAGE_RE.finditer(body)]
        parts[pd.name] = pd
    reqdefs, verdefs = {}, {}
    for m in REQDEF_RE.finditer(src):
        body = src[m.end():match_brace(src, m.end() - 1)]
        subj = re.search(r"subject\s+\w+\s*:\s*(\w+)", body)
        c = CONSTRAINT_RE.search(body)
        reqdefs[m.group(2)] = {"short": m.group(1), "subject": subj and subj.group(1),
                               "constraint": c and {"attr": c.group(2), "op": c.group(3),
                                                    "limit": float(c.group(4)), "unit": c.group(5)}}
    for m in VERDEF_RE.finditer(src):
        body = src[m.end():match_brace(src, m.end() - 1)]
        subj = re.search(r"subject\s+\w+\s*:\s*(\w+)", body)
        ver = re.search(r"verify\s+(\w+)\s*;", body)
        verdefs[m.group(2)] = {"short": m.group(1), "subject": subj and subj.group(1),
                               "verifies": ver and ver.group(1)}
    return Model(pkg, parts,
                 reqdefs, {m.group(1): m.group(2) for m in REQUSE_RE.finditer(src)},
                 verdefs, {m.group(1): m.group(2) for m in VERUSE_RE.finditer(src)})


# --- Geri yazım ---------------------------------------------------------------

def upsert_attribute(src, part, name, stmt):
    """Part def içinde `attribute <name>` ifadesini değiştirir; yoksa kapanıştan önce ekler."""
    pd = read(src).parts[part]
    body = src[pd.start + 1:pd.end]
    pat = re.compile(rf"[ \t]*attribute\s+{name}\b[^;{{]*(?:;|\{{(?:[^{{}}]|\{{[^{{}}]*\}})*\}})")
    m = pat.search(body)
    if m:
        a, b = pd.start + 1 + m.start(), pd.start + 1 + m.end()
        return src[:a] + stmt + src[b:]
    line_start = src.rfind("\n", 0, pd.end) + 1
    return src[:line_start] + stmt + "\n" + src[line_start:]


def computed_stmt(name, typ, value, unit, run_id, recorded_at, fmt=".6g"):
    unit_s = "" if unit == "1" else f" [{unit}]"
    return (f"        attribute {name} : {typ} = {value:{fmt}}{unit_s} {{\n"
            f"            @ValueSource {{ source = ValueSourceKind::computed; sourceRef = \"{run_id}\"; "
            f"recordedAt = \"{recorded_at}\"; }}\n"
            f"        }}")


def mass_computed_stmt(value, run_id, recorded_at):
    return (f"        attribute massComputed : MassValue = {value:.4f} [kg] {{\n"
            f"            @ValueSource {{ source = ValueSourceKind::computed; sourceRef = \"{run_id}\"; "
            f"recordedAt = \"{recorded_at}\"; }}\n"
            f"        }}")


def upsert_evidence(src, usage, result, produced_by, run_id, produced_at):
    pat = re.compile(rf"([ \t]*)verification\s+{usage}\s*:\s*(\w+)\s*(?:;|\{{(?:[^{{}}]|\{{[^{{}}]*\}})*\}})")
    m = pat.search(src)
    if not m:
        raise KeyError(f"Doğrulama kullanımı yok: {usage}")
    ind, typ = m.group(1), m.group(2)
    new = (f"{ind}verification {usage} : {typ} {{\n"
           f"{ind}    @Evidence {{ result = EvidenceResult::{result}; producedBy = \"{produced_by}\"; "
           f"runRef = \"{run_id}\"; producedAt = \"{produced_at}\"; }}\n"
           f"{ind}}}")
    return src[:m.start()] + new + src[m.end():]


def set_attribute_value(src, part, name, value):
    """Tasarım düzenlemesi (kullanıcı niyeti): sayısal bir niteliğin değerini değiştirir."""
    pd = read(src).parts[part]
    body = src[pd.start + 1:pd.end]
    pat = re.compile(rf"(attribute\s+{name}\s*(?::\s*[\w:]+)?\s*=\s*)(-?\d+(?:\.\d+)?)")
    m = pat.search(body)
    if not m:
        raise KeyError(f"{part}.{name} sayısal nitelik değil ya da yok")
    a, b = pd.start + 1 + m.start(2), pd.start + 1 + m.end(2)
    return src[:a] + f"{value:g}" + src[b:]


def part_numbers(src):
    """Parça tanımı -> @PayandaItem parça numarası."""
    return {m.group(1): m.group(2) for m in re.finditer(
        r'part\s+def\s+(\w+)[^{]*\{\s*@PayandaItem\s*\{\s*partNumber\s*=\s*"([^"]+)"', src)}
