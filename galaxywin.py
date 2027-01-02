"""
Die Einstellungen einer Partie im Fenster (gelesen in galaxy.py). Ohne KI, nur lesend.

  Window   alle Einstellungen eines Spielstands, was vom Üblichen abweicht, steht oben
  Compare  markierte Fälle nebeneinander: Welche Einstellung haben sie gemeinsam? Ein Hinweis, nie eine Ursache
"""
from __future__ import annotations

import json
import threading
import tkinter as tk
from collections import Counter
from pathlib import Path
from tkinter import ttk

import cases as cs
import galaxy
import guard
import places
from lang import tr
from tips import tip

NOTHING = "In diesem Spielstand stehen keine Einstellungen, oder er lässt sich nicht lesen."


def roots(app) -> tuple[str, str]:
    """Mod und Spiel, im Fenster abgefragt: Tk darf nur von dort gelesen werden."""
    return app.var_mod.get().strip(), app.var_game.get().strip()


class Window(tk.Toplevel):
    def __init__(self, app, parent, path: Path):
        super().__init__(parent)
        self.app, self.path, self.rows = app, Path(path), None
        self.title("Einstellungen der Partie")
        s = app.scale
        places.remember(app, self, "galaxy", (int(700 * s), int(640 * s)))
        self.minsize(int(460 * s), int(360 * s))
        self.transient(parent)
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=f"{self.path.parent.name} · {self.path.name}", style="Head.TLabel").pack(anchor="w")
        app._wrapped(ttk.Label(f, style="Muted.TLabel", text="Die Namen stehen wie im Spiel auf Englisch da. Was die Einstellungen der Mod bedeuten, liest das Werkzeug aus der Mod selbst.")).pack(fill="x", pady=(2, 6))
        low = ttk.Frame(f)
        low.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Button(low, text="Schließen", command=self.destroy).pack(side="right")
        self.btn_copy = tip(ttk.Button(low, text="📋 Kurz auf Englisch", command=self.copy, state="disabled"), "Kopiert nur, was vom Üblichen abweicht, so wie es im Bericht steht.")
        self.btn_copy.pack(side="right", padx=6)
        self.var_odd = tk.BooleanVar(self, False)
        tip(ttk.Checkbutton(low, text="nur Abweichungen", variable=self.var_odd, command=self.fill), "Blendet aus, was der Vorgabe von Spiel und Karte entspricht.").pack(side="left")
        self.lbl = app._wrapped(ttk.Label(low, text="Lese den Spielstand …"))
        self.lbl.pack(side="left", fill="x", expand=True, padx=8)
        self.tree = app._tree(f, (("name", "Einstellung", 270, True), ("value", "Wert", 130, False), ("odd", "Abweichung", 95, False), ("group", "Woher", 190, True)), name="galaxy", left=("value",))
        self.bind("<Escape>", lambda e: self.destroy())
        app.apply_theme()
        mod, game = roots(app)

        def work():
            got = galaxy.of(self.path, mod, game)
            app.q.put(("callback", lambda: self.winfo_exists() and self.show(got)))
        threading.Thread(target=work, daemon=True).start()

    def show(self, rows: list[galaxy.Row]):
        self.rows = rows
        self.btn_copy.configure(state="normal" if rows else "disabled")
        self.fill()

    def fill(self):
        if self.rows is None:
            return
        t = self.tree
        t.delete(*t.get_children())
        for n, r in sorted(enumerate(self.rows), key=lambda x: not x[1].odd):
            if r.odd or not self.var_odd.get():
                t.insert("", "end", iid=str(n), values=(r.name, r.value, "●" if r.odd else "", tr(r.group)))
        odd = sum(r.odd for r in self.rows)
        said = tr("1 Einstellung steht im Bericht.") if odd == 1 else tr(f"{odd} Einstellungen stehen im Bericht.")
        if not any(r.group == galaxy.MOD for r in self.rows):
            said = tr("Was die Mod einstellt, ließ sich in ihrem Ordner nicht nachlesen.")
        self.lbl.configure(text=said if self.rows else NOTHING)

    def copy(self):
        self.app.copy_str("Settings: " + galaxy.line(self.rows))
        self.lbl.configure(text="Kopiert.")


def told(file: Path) -> str:
    """Die Zeile, die im Fall steht."""
    try:
        d = json.loads(Path(file).read_text(encoding="utf-8"))
        return str(d["bugreport"]["vars"].get("galaxy") or "").strip()
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return ""


def a_save(app, c: cs.Case) -> Path | None:
    """Der erste Spielstand eines Falls, am liebsten die Kopie im Fallordner. Nur für Fälle aus der Zeit, als die Zeile noch nicht darin stand."""
    try:
        saves = json.loads(c.file.read_text(encoding="utf-8"))["bugreport"].get("saves") or []
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return None
    copies = app.files.copies(c.id)
    return next((p for x in saves if (p := copies.get(str(x)) or Path(str(x))) and guard.there(p)), None)


def table(mine: list[str], every: list[str]) -> list[tuple[str, int, int]]:
    """Je Einstellung (Name und Wert, so viele der markierten Fälle, so viele aller Fälle). Was alle markierten haben und sonst kaum jemand, steht oben."""
    here, there = (Counter(p for x in rows for p in dict.fromkeys(galaxy.parts(x))) for rows in (mine, every))
    return sorted(((p, n, max(n, there[p])) for p, n in here.items()), key=lambda x: (-x[1], x[2], x[0]))


class Compare(tk.Toplevel):
    def __init__(self, app, sel: list[cs.Case]):
        super().__init__(app)
        self.app, self.sel, self.lines = app, sel, {}
        self.title("Einstellungen vergleichen")
        s = app.scale
        places.remember(app, self, "galaxycompare", (int(760 * s), int(560 * s)))
        self.minsize(int(480 * s), int(340 * s))
        self.transient(app)
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        self.lbl = app._wrapped(ttk.Label(f, text="Lese die Fälle …", style="Head.TLabel"))
        self.lbl.pack(fill="x")
        app._wrapped(ttk.Label(f, style="Muted.TLabel", text="Das ist nur ein Hinweis, keine Ursache. Spielst du immer mit denselben Einstellungen, haben sie auch alle Fälle gemeinsam. Auffällig ist, was hier alle haben und sonst nur wenige.")).pack(fill="x", pady=(2, 6))
        low = ttk.Frame(f)
        low.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Button(low, text="Schließen", command=self.destroy).pack(side="right")
        self.lbl_low = app._wrapped(ttk.Label(low, style="Muted.TLabel"))
        self.lbl_low.pack(side="left", fill="x", expand=True)
        self.tree = app._tree(f, (("what", "Einstellung", 380, True), ("here", "In den markierten Fällen", 170, False), ("all", "In allen Fällen", 130, False)), name="galaxycompare")
        self.bind("<Escape>", lambda e: self.destroy())
        app.apply_theme()
        mod, game = roots(app)
        rows, marked = list(app.known_cases), {c.id for c in sel}

        def work():
            got = {c.id: told(c.file) for c in rows if not c.kind}
            for c in sel:
                if not got.get(c.id) and (p := a_save(app, c)):
                    got[c.id] = galaxy.line(galaxy.of(p, mod, game))
            app.q.put(("callback", lambda: self.winfo_exists() and self.show({k: v for k, v in got.items() if k in marked}, [v for v in got.values() if v])))
        threading.Thread(target=work, daemon=True).start()

    def show(self, mine: dict[str, str], every: list[str]):
        self.lines = mine
        have = [v for v in mine.values() if v]
        same = galaxy.common(have)
        t = self.tree
        t.delete(*t.get_children())
        for n, (what, here, there) in enumerate(table(have, every)):
            t.insert("", "end", iid=str(n), values=(what, f"{here} / {len(have)}", f"{there} / {len(every)}"))
        gone = len(self.sel) - len(have)
        self.lbl.configure(text=tr("Zum Vergleichen braucht es mindestens zwei Fälle mit Spielstand.") if len(have) < 2 else
                           tr(f"Gemeinsame Einstellungen in allen {len(have)} Fällen: {len(same)}") if same else tr("Diese Fälle haben keine Einstellung gemeinsam."))
        self.lbl_low.configure(text=tr("1 Fall ohne Spielstand zählt nicht mit.") if gone == 1 else tr(f"{gone} Fälle ohne Spielstand zählen nicht mit.") if gone else "")
