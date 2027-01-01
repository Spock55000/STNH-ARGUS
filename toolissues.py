"""
Probleme mit dem Werkzeug selbst, für die Seite probleme.html der Anleitungen (guidesite.py). Quelle sind die Issues dieses Repos.

  load     liest, was „gh api“ geholt hat (.github/workflows/anleitung.yml)
  rows     je Problem: Nummer, Titel, Stand und ab welcher Version es behoben ist
  body     daraus die Seite, offene zuerst

Den Stand setzt Spock auf GitHub, sonst niemand:
  offen ohne Label      gemeldet
  Label „seen“          gesehen
  Label „question“      Rückfrage
  Label „in progress“   wird behoben
  geschlossen           behoben, oder „not planned“ / „duplicate“, je nachdem, was beim Schließen gewählt wurde
  Label „invalid“       steht nicht auf der Seite, zum Beispiel Werbung

Titel und Texte der Issues schreibt jeder im Internet: Auf die Seite kommen nur Titel, Datum und Version, immer maskiert, nie Namen oder der Bericht selbst.
"""
from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from pathlib import Path

HEAD = "[A.R.G.U.S.]"                               # damit beginnen Titel aus dem Werkzeug (trouble.HEAD)
LABELS = {"in progress": "work", "question": "question", "seen": "seen"}      # das erste, das passt, gilt
CLOSED = {"not_planned": "no", "duplicate": "twice"}                           # alles andere heißt behoben
STATES = ("new", "seen", "question", "work", "fixed", "no", "twice")           # in dieser Reihenfolge erklärt
HIDE = "invalid"
VERSION = re.compile(r"v?(\d+\.\d+\.\d+)")


@dataclass
class Row:
    number: int
    title: str
    state: str
    day: str                                        # gemeldet am
    version: str = ""                               # gemeldet mit, steht im Bericht des Werkzeugs
    since: str = ""                                 # behoben ab. Leer: noch in keiner Veröffentlichung
    votes: int = 0


def load(file: Path) -> list[dict]:
    """„--slurp“ liefert eine Liste je Abfrage, ohne steht alles in einer."""
    data = json.loads(Path(file).read_text(encoding="utf-8"))
    return [x for part in data for x in (part if isinstance(part, list) else [part])]


def rows(issues: list[dict], releases: list[dict]) -> list[Row]:
    out = sorted((r["published_at"], m[1]) for r in releases if not r.get("draft") and not r.get("prerelease") and r.get("published_at") and (m := VERSION.fullmatch(r["tag_name"])))
    got = []
    for x in issues:
        labels = {str(n["name"]).lower() for n in x.get("labels") or []}
        if "pull_request" in x or HIDE in labels:       # GitHub führt Pull Requests auch als Issues
            continue
        state = since = ""
        if x["state"] == "closed":
            state = CLOSED.get(x.get("state_reason") or "", "fixed")
            if state == "fixed":                        # die erste Veröffentlichung danach enthält es. GitHub schreibt Zeiten so, dass man sie als Text vergleichen kann
                since = next((v for when, v in out if when > (x.get("closed_at") or "")), "")
        else:
            state = next((s for name, s in LABELS.items() if name in labels), "new")
        told = re.search(r"^### Version\s+(\d+\.\d+\.\d+)\s*$", (x.get("body") or "").replace("\r", ""), re.M)
        got.append(Row(x["number"], " ".join(x["title"].split()).removeprefix(HEAD).strip() or f"#{x['number']}", state, x["created_at"][:10], told[1] if told else "", since, (x.get("reactions") or {}).get("+1") or 0))
    return sorted(got, key=lambda r: -r.number)


def _card(r: Row, home: str, say) -> str:
    badge = say("st_fixed").replace("{}", r.since) if r.since else say("st_next" if r.state == "fixed" else f"st_{r.state}")
    more = [f'<time datetime="{r.day}">{r.day}</time>', *([f'A.R.G.U.S. {r.version}'] if r.version else []), *([f"👍 {r.votes}"] if r.votes else [])]
    return f'<li><span class="state {r.state}">{badge}</span><a href="{home}/issues/{r.number}" rel="noopener">{html.escape(r.title)}</a><small>#{r.number} · {" · ".join(more)}</small></li>'


def body(found: list[Row], home: str, reports: str, button: str, say) -> str:
    """say(Schlüssel) gibt ein Wort der Seite in ihrer Sprache, schon maskiert, button heißt der Knopf im Werkzeug."""
    still, done = ([r for r in found if (r.state in ("new", "seen", "question", "work")) is x] for x in (True, False))
    cards = lambda some, none: f'<ul class="issues">{"".join(_card(r, home, say) for r in some)}</ul>' if some else f"<p>{say(none)}</p>"
    told = "".join(f'<li><span class="state {s}">{say("st_next" if s == "fixed" else f"st_{s}")}</span> {say(f"ex_{s}")}</li>' for s in STATES)
    return f"""<h1 id="top">{say("p_title")}</h1>
<p>{say("p_intro")}</p>
<p class="note">{say("p_report").replace("{}", f"<b>{button}</b>")} <a href="{home}/issues/new" rel="noopener">GitHub</a></p>
<p>{say("p_mod")} <a href="{reports}" rel="noopener">STNH Reports</a></p>
<h2 id="open">{say("p_open")} ({len(still)})</h2>
{cards(still, "p_none")}
<h2 id="done">{say("p_done")} ({len(done)})</h2>
{cards(done, "p_none")}
<h2 id="status">{say("p_status")}</h2>
<ul class="states">{told}</ul>
<p>{say("p_too")}</p>"""
