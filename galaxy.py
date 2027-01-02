"""
Womit wurde gespielt? Die Einstellungen einer Partie aus dem Spielstand (ohne KI, nur lesen).

Im gamestate stehen zwei Blöcke hintereinander:
  galaxy={…}   was beim Anlegen der Partie gewählt wurde: Schwierigkeitsgrad, Krisen, Kosten, Jahre
  flags={…}    globale Merker. Einige davon sind Einstellungen der Mod, die meisten nicht

Was ein Merker bedeutet, wird nie geraten, sondern in der Mod nachgelesen: STNH zeigt am Anfang ein Event (EVENT), dessen Optionen „Canon Mode - ON“ oder
„Canon Mode - OFF“ heißen. Ihre Bedingung (trigger) nennt den Merker, der dann gesetzt ist. Ändert die Mod ihre Einstellungen, ändert sich die Liste hier mit.

  read     die beiden Blöcke eines Spielstands. Entpackt nur bis dahin, der Rest des gamestate (oft über 100 MB) bleibt liegen
  Rules    was Mod und Spiel dazu sagen: Einstellungen der Mod, Namen der Schwierigkeitsgrade, Vorgaben
  rows     alle Einstellungen als Liste
  line     eine kurze Zeile auf Englisch für den Bericht: nur, was vom Üblichen abweicht
  common   worin mehrere Fälle übereinstimmen
"""
from __future__ import annotations

import functools
import re
import threading
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import guard

EVENT, EVENT_FILE = "sth_start.1001", "events/STH_start.txt"      # das Fenster mit den Einstellungen der Mod („The Q Continuum“)
MOD, GAME, OTHER = "Einstellungen der Mod", "Beim Anlegen der Partie", "Weitere, Bedeutung nicht geklärt"

# Name im Spielstand -> (Name im Spiel, woher die Vorgabe stammt). Ein Name in Großbuchstaben steht in common/defines, einer in Kleinbuchstaben in der Karte
# (map/setup_scenarios), „=…“ ist der Wert selbst. Leer: Es gibt keine nachlesbare Vorgabe, dann steht die Einstellung nur in der ganzen Liste.
FIELDS = {
    "difficulty": ("Difficulty", "!"), "aggressiveness": ("AI Aggressiveness", "!"),                     # „!“: immer in die kurze Zeile
    "scaling": ("Scaling Difficulty", "=scaling_off"), "difficulty_adjusted_ai_modifiers": ("Difficulty Adjusted AI Modifiers", "=no"), "ironman": ("Ironman Mode", "=no"),
    "crises": ("Crisis Strength", "crisis_strength"), "crisis_type": ("Crisis Type", ""),
    "technology": ("Technology Cost", "TECH_COST_DEFAULT"), "technology_difficulty_scale": ("Difficulty Adjusted Technology Costs", ""), "traditions": ("Tradition Cost", "TRADITION_COST_DEFAULT"),
    "habitability": ("Habitable Worlds", "colonizable_planet_odds"), "num_guaranteed_colonies": ("Guaranteed Habitable Worlds", "GUARANTEED_COLONIES_DEFAULT"),
    "resource_abundance": ("Resource Abundance", "RESOURCE_ABUNDANCE_DEFAULT"), "primitive": ("Pre-FTL Civilizations", "primitive_odds"),
    "growth_scale": ("Growth Required Scaling", "GROWTH_SCALE_DEFAULT"), "logistic_ceiling_v2": ("Logistic Growth Ceiling", "LOGISTIC_CEILING_DEFAULT"),
    "naval_capacity_mult": ("Naval Capacity", "NAVAL_CAPACITY_MULT_DEFAULT"), "command_limit_galaxy_mult": ("Command Limit", "COMMAND_LIMIT_MULT_DEFAULT"),
    "logistics_fleet_upkeep_costs": ("Fleet Upkeep Logistics Costs", "LOGISTICS_FLEET_UPKEEP_DEFAULT"), "logistics_planet_deficit_costs": ("Planetary Deficit Logistics Costs", "LOGISTICS_PLANET_DEFICIT_DEFAULT"),
    "mid_game_start": ("Mid-Game Start Year", "MID_GAME_START_DEFAULT"), "end_game_start": ("End-Game Start Year", "END_GAME_START_DEFAULT"), "victory_year": ("Victory Year", "VICTORY_YEAR_DEFAULT"),
    "num_empires": ("AI Empires", "num_empire_default"), "num_advanced_empires": ("Advanced AI Starts", "advanced_empire_default"), "num_fallen_empires": ("Fallen Empires", "fallen_empire_default"),
    "num_marauder_empires": ("Marauder Empires", "marauder_empire_default"), "num_nomad_empires": ("Randomized Nomadic Empires", ""),
    "num_gateways": ("Abandoned Gateways", "num_gateways_default"), "num_wormhole_pairs": ("Wormhole Pairs", "num_wormhole_pairs_default"), "num_hyperlanes": ("Hyperlane Density", ""),
    "lgate_enabled": ("L-Gates", ""), "caravaneers_enabled": ("Caravaneers", ""), "template": ("Map", ""), "shape": ("Shape", ""),
}
YEARS = ("mid_game_start", "end_game_start", "victory_year")      # gezählt ab Spielbeginn
TIMES = ("technology", "traditions", "crises", "naval_capacity_mult", "command_limit_galaxy_mult", "habitability", "primitive", "logistics_fleet_upkeep_costs", "logistics_planet_deficit_costs")
STEP, TAIL = 1 << 20, 1 << 18                    # so viel auf einmal entpacken, und so lang dürfen beide Blöcke zusammen höchstens sein
START = re.compile(rb"(?:^|\n)galaxy=\s*\{")
LIKE_SETTING = re.compile(r"(?i)^(?:sth|stnh)_\w*(?:_on|_mode|_enabled|_speed|_yes)$")      # sieht nach einer Einstellung aus, die Mod nennt aber keine dazu
STATE = re.compile(r"^(.*?)[\s\-–:]*\b(ON|OFF)\b[\s.!]*$")
FLAG = re.compile(r"\bhas_global_flag\s*=\s*([\w.@]+)")
SET = re.compile(r"\bset_global_flag\s*=\s*([\w.@]+)")


@dataclass(frozen=True)
class Save:
    galaxy: dict[str, str]
    flags: frozenset[str]


def _unpack(path: Path) -> bytes:
    """Der Anfang des gamestate ab „galaxy=“, höchstens TAIL Byte. Leer, wenn es den Block nicht gibt."""
    with zipfile.ZipFile(path) as z:
        if z.getinfo("gamestate").file_size > guard.LARGE:
            raise KeyError("gamestate")
        with z.open("gamestate") as f:
            rest = b""
            while part := f.read(STEP):
                rest += part
                if m := START.search(rest):
                    return rest[m.start():] + f.read(TAIL)
                rest = rest[-16:]                        # der Anfang des Blocks kann genau auf der Naht liegen
    return b""


@functools.lru_cache(maxsize=16)
def _read(path: Path, stamp: tuple) -> Save | None:
    try:
        text = _unpack(path).decode("utf-8", "replace").replace("\r", "")
    except (OSError, KeyError, EOFError, RuntimeError, NotImplementedError, ValueError, zipfile.BadZipFile, zipfile.zlib.error):
        return None
    galaxy = re.search(r"^galaxy=\s*\{\n(.*?)^\}", text, re.M | re.S)
    flags = re.search(r"^flags=\s*\{\n(.*?)^\}", text, re.M | re.S)
    if not galaxy:
        return None
    return Save({k: v.strip('"') for k, v in re.findall(r"^\t(\w+)=([^\n{]+)$", galaxy[1], re.M) if k != "name"},
                frozenset(re.findall(r"^\t([\w.@]+)=", flags[1], re.M)) if flags else frozenset())


def read(path: Path) -> Save | None:
    """None: Der Spielstand lässt sich nicht lesen, oder es steht nichts darin. Dauert bei großen Spielständen eine Sekunde, nie im Fenster selbst aufrufen."""
    try:
        st = Path(path).stat()
    except OSError:
        return None
    return _read(Path(path), (st.st_mtime_ns, st.st_size))


# --------------------------------------------------------------------------
# Was Mod und Spiel dazu sagen
# --------------------------------------------------------------------------

def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def _script(path: Path) -> str:
    return re.sub(r"#[^\n]*", "", _text(path))


def _block(text: str, at: int) -> str:
    """Inhalt der Klammer, die ab at als nächste aufgeht."""
    start = text.find("{", at)
    depth = 0
    for m in re.compile(r"[{}]").finditer(text, max(start, 0)):
        depth += 1 if m[0] == "{" else -1
        if not depth:
            return text[start + 1:m.start()]
    return ""


def _blocks(text: str, key: str) -> list[str]:
    return [_block(text, m.end() - 1) for m in re.finditer(rf"(?<![\w.]){key}\s*=\s*\{{", text)]


def _plain(text: str) -> str:
    return re.sub(r"§.|£\w+£", "", text).strip()


@dataclass
class Option:
    """Eine Einstellung der Mod. on und off: Merker, an denen man sie erkennt."""
    name: str
    on: set[str] = field(default_factory=set)
    off: set[str] = field(default_factory=set)
    usual: bool = False                          # schaltet die Mod beim Start selbst ein

    def state(self, flags) -> bool:
        return bool(self.on & flags)


@dataclass
class Rules:
    options: list[Option] = field(default_factory=list)
    texts: dict[str, str] = field(default_factory=dict)
    defines: dict[str, str] = field(default_factory=dict)
    maps: dict[str, dict[str, str]] = field(default_factory=dict)

    def usual(self, key: str, template: str) -> str | None:
        """Vorgabe beim Anlegen einer Partie, None = nicht nachlesbar."""
        src = FIELDS.get(key, ("", ""))[1]
        if src.startswith("="):
            return src[1:]
        return (self.defines if src.isupper() else self.maps.get(template, {})).get(src) if src and src != "!" else None


def _texts(mod: Path) -> dict[str, str]:
    """Nur die paar Texte, die gebraucht werden. Was in replace steht, gewinnt."""
    out, base = {}, mod / "localisation"
    row = re.compile(rf'^\s*((?:DIFFICULTY|AGGRESSIVENESS|SCALING|CRISIS_TYPE)_\w+|STH_galaxy_\w+|{re.escape(EVENT)}\.\w+):\d*\s*"(.*)"', re.M)
    hints = (b"DIFFICULTY_", EVENT.encode(), b"STH_galaxy_")
    for folder in (base / "english", base / "replace"):
        for p in sorted(folder.rglob("*_l_english.yml")) if folder.is_dir() else ():
            try:
                raw = p.read_bytes()
            except OSError:
                continue
            if any(h in raw for h in hints):
                out |= {k: _plain(v.split("\\n")[0]) for k, v in row.findall(raw.decode("utf-8-sig", "replace"))}
    return out


def _options(script: str, texts: dict[str, str]) -> list[Option]:
    events = {m[1]: b for b in _blocks(script, "country_event") if "option" in b and (m := re.search(r"^\s*id\s*=\s*([\w.]+)", b))}
    found: dict[str, Option] = {}
    for opt in _blocks(events.get(EVENT, ""), "option"):
        key = re.search(r"\bname\s*=\s*([\w.]+)", opt)
        said = STATE.match(texts.get(key[1], "")) if key else None
        if not said:
            continue                                     # „Start Game.“ und Ähnliches
        o = found.setdefault(said[1], Option(said[1]))
        when = re.sub(r"\b(?:NOT|NOR)\s*=\s*\{[^{}]*\}", "", next(iter(_blocks(opt, "trigger")), ""))      # „NOT = { has_global_flag = x }“ sagt nur, dass der Merker fehlt
        names = set(FLAG.findall(when))
        (o.on if said[2] == "ON" else o.off).update(names)
        if not names and "has_global_flag" not in opt:   # die Wahl fällt erst im Event dahinter. Dort heißen die Merker …_on und …_off
            for after in re.findall(r"\bcountry_event\s*=\s*\{\s*id\s*=\s*([\w.]+)", opt):
                flags = set(SET.findall(events.get(after, "")))
                if after != EVENT:
                    o.on |= {f for f in flags if f.lower().endswith("_on")}
                    o.off |= {f for f in flags if f.lower().endswith("_off")}
    hidden = {f for b in _blocks(script, "country_event") if re.search(r"\bhide_window\s*=\s*yes", b) for f in SET.findall(b)}
    for o in found.values():
        o.usual = bool(o.on & hidden)
    return [o for o in found.values() if o.on]


_lock = threading.Lock()                         # zwei Spielstände auf einmal sollen die Mod nicht zweimal lesen


@functools.lru_cache(maxsize=4)
def _rules(mod: str, game: str, stamp: float) -> Rules:
    out, here = Rules(), Path(mod)
    out.texts = _texts(here)
    out.options = _options(_script(here / EVENT_FILE), out.texts)
    for root in (Path(game or "?"), here):               # die Mod zuletzt, sie gewinnt
        for p in sorted((root / "common" / "defines").glob("*.txt")):
            out.defines |= dict(re.findall(r"^\s*([A-Z_]+_DEFAULT)\s*=\s*([\w.\-]+)", _script(p), re.M))
    for p in sorted((here / "map" / "setup_scenarios").glob("*.txt")):
        text = _text(p)                                  # die Systeme darin machen die Dateien groß, darum ohne Umweg über _script
        if m := re.search(r'^\s*name\s*=\s*"?(\w+)', text, re.M):
            out.maps[m[1]] = dict(re.findall(r"^\s*(" + "|".join(src for _, src in FIELDS.values() if src and src.islower() and src[0] != "=") + r")\s*=\s*([\w.\-]+)", text, re.M))
    return out


def rules(mod, game="") -> Rules:
    try:
        stamp = (Path(mod) / EVENT_FILE).stat().st_mtime
    except OSError:
        stamp = 0.0
    with _lock:
        return _rules(str(mod), str(game), stamp)


# --------------------------------------------------------------------------
# Zeigen
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Row:
    group: str
    name: str
    value: str
    odd: bool                                    # weicht vom Üblichen ab, gehört also in die kurze Zeile


def _same(a: str, b: str) -> bool:
    try:
        return abs(float(a) - float(b)) < 1e-6
    except ValueError:
        return a == b


def _value(key: str, value: str, r: Rules) -> str:
    if value in ("yes", "no"):
        return "on" if value == "yes" else "off"
    if key == "template":
        return r.texts.get(value) or value
    if key in ("difficulty", "aggressiveness", "scaling", "crisis_type"):
        raw = value if value.startswith(key) else f"{key}_{value}"
        plain = value.removeprefix("scaling_").replace("_", " ").title()
        shown = r.texts.get(raw.upper()) or plain
        return shown if key != "difficulty" or shown == plain else f"{shown} ({plain})"      # der höchste Grad heißt in STNH „Q“, das versteht nicht jeder
    if key == "technology_difficulty_scale":
        return value.removeprefix("scaling_").title()
    return f"+{value}" if key in YEARS and value.isdigit() else f"{value}x" if key in TIMES else value


def rows(s: Save, r: Rules) -> list[Row]:
    """Alles, zuerst das Wichtigste. Was die Mod oder die Karte nicht vorsieht, steht nicht da."""
    out, template = [], s.galaxy.get("template", "")
    for key, (name, src) in FIELDS.items():
        if key in s.galaxy:
            usual = r.usual(key, template)
            odd = src == "!" or usual is not None and not _same(s.galaxy[key], usual)
            out.append(Row(GAME, name, _value(key, s.galaxy[key], r), odd))
    for o in r.options:
        on = o.state(s.flags)
        out.append(Row(MOD, o.name, "on" if on else "off", on != o.usual))
    known = {f for o in r.options for f in o.on | o.off}
    out += [Row(OTHER, f, "on", False) for f in sorted(s.flags - known) if LIKE_SETTING.match(f)]
    return out


def line(all_rows: list[Row]) -> str:
    """„Difficulty Q (Grand Admiral), AI Aggressiveness High, Canon Mode on“"""
    return ", ".join(f"{x.name} {x.value}" for x in all_rows if x.odd)


def of(path: Path, mod, game="") -> list[Row]:
    """Alles auf einmal, leer, wenn nichts zu lesen war."""
    s = read(path)
    return rows(s, rules(mod, game)) if s else []


def parts(said: str) -> list[str]:
    return [x.strip() for x in said.split(",") if x.strip()]


def common(lines: list[str]) -> list[str]:
    """Was in jeder dieser Zeilen steht. Leere Zeilen (Fälle ohne Angabe) zählen nicht mit, unter zwei gibt es nichts zu vergleichen."""
    got = [parts(x) for x in lines if x.strip()]
    if len(got) < 2:
        return []
    count = Counter(p for x in got for p in dict.fromkeys(x))
    return [p for p in got[0] if count[p] == len(got)]
