"""Two header fields for data analyses: `isotope` and `run`.

isotope: mass number then element, as written in physics (`229Th`, `133Cs`, an isomer `229mTh`);
         one, or a list.
run:     the run numbers of the data analysed (the number in the DAQ file name): a whole number,
         a range `40-47`, or a list of those.

A book makes them required for a project in projects.yaml (`requires: [isotope, run]`).
"""

from __future__ import annotations

import re

ELEMENTS = (
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr "
    "Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb "
    "Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf "
    "Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og").split()
_SYMBOL = {s.lower(): s for s in ELEMENTS}
CANONICAL = re.compile(r"^(\d{1,3})(m\d?)?([A-Z][a-z]?)$")
_LOOSE = (re.compile(r"^(\d{1,3})\s*-?\s*(m\d?)?\s*-?\s*([A-Za-z]{1,2})$"),       # 229Th, 229 th, 229mTh
          re.compile(r"^([A-Za-z]{1,2})\s*-?\s*(\d{1,3})\s*(m\d?)?$"))           # Th-229, th229, Th229m
RUN = re.compile(r"^\s*(\d+)\s*(?:[-–]\s*(\d+)\s*)?$")


def isotope_ok(s: str) -> bool:
    m = CANONICAL.match(s)
    return bool(m) and m.group(3) in ELEMENTS and int(m.group(1)) > 0


def normalize_isotope(s: str) -> str | None:
    """`Th-229`, `th229`, `229 th`, `229mth` -> `229Th` (`229mTh`); None if it is not an isotope."""
    s = s.strip()
    m = _LOOSE[0].match(s)
    if m:
        mass, iso, sym = m.group(1), m.group(2) or "", m.group(3)
    else:
        m = _LOOSE[1].match(s)
        if not m:
            return None
        sym, mass, iso = m.group(1), m.group(2), m.group(3) or ""
    sym = _SYMBOL.get(sym.lower())
    return f"{int(mass)}{iso.lower()}{sym}" if sym and int(mass) > 0 else None


def isotopes(v) -> list[str]:
    """The header's isotope(s) as a list."""
    if v in (None, "", []):
        return []
    return [str(x) for x in (v if isinstance(v, list) else [v])]


def isotope_key(s: str) -> tuple:
    """Sorts isotopes by mass number, then element."""
    m = CANONICAL.match(s)
    return (int(m.group(1)), m.group(3), m.group(2) or "") if m else (10**6, s, "")


def run_ranges(v) -> list[tuple[int, int]] | None:
    """The header's run(s) as (first, last) ranges; None if one is not a run number or range."""
    if v in (None, "", []):
        return []
    out = []
    for x in (v if isinstance(v, list) else [v]):
        if isinstance(x, bool):
            return None
        if isinstance(x, int):
            if x < 0:
                return None
            out.append((x, x))
            continue
        m = RUN.match(str(x))
        if not m:
            return None
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        if b < a:
            return None
        out.append((a, b))
    return out


def parse_runs(text: str) -> list:
    """A form's `42, 45, 40-47` (or `42 45`, `run 0042`) as the header's run value: [42, 45, "40-47"]."""
    out = []
    text = re.sub(r"\b(?:runs?|r)\s*(?=\d)", "", text.strip(), flags=re.I)
    for part in re.split(r"[,;\s]+", re.sub(r"\s*[-–]\s*", "-", text)):
        part = part.strip()
        if not part:
            continue
        m = RUN.match(part)
        if m and not m.group(2):
            out.append(int(m.group(1)))
        elif m:
            out.append(f"{int(m.group(1))}-{int(m.group(2))}")
        else:
            out.append(part)   # left for the checker to report
    return out


def runs_text(v) -> str:
    """42, 45, 40–47."""
    r = run_ranges(v) or []
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in r)
