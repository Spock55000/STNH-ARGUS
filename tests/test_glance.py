"""Ergebnis auf einen Blick (glance.py). Start: python -m unittest discover tests"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]

import cases  # noqa: E402
import glance  # noqa: E402
import gui  # noqa: E402
import look  # noqa: E402
import precheck  # noqa: E402
import tables  # noqa: E402
from appcase import AppCase  # noqa: E402

ANALYSIS = "### Ursache\n**Gesichert:** Der Text `ap_x_desc` ruft einen Befehl auf, den es nicht gibt (common/a.txt, Zeile 5). Die Mod ersetzt die Datei. Das ist der dritte Satz.\n### Lösung\n1. Den Block übernehmen.\n```\ncode = 1. Test\n```\n### Dateien\nkeine"
REVIEW = """═══ Analyse ═══
x

═══ Gegenprüfung 1 (lokal) ═══
PRÜFLISTE:
- Der Befehl fehlt in der Mod – belegt
- Die drei _delayed-Texte sind leer – unbelegt
2. **Der Wert steht in Zeile 9** → falsch
- noch eine – nicht belegt
URTEIL: TEILWEISE
BEGRÜNDUNG: siehe oben
KORREKTUR: Es fehlt ein Blick in die Datei a.txt."""


class Levels(unittest.TestCase):
    def test_four_levels(self):
        for verdict, analysis, want in (("BESTÄTIGT", "x", glance.GREEN), ("TEILWEISE", "x", glance.YELLOW), ("UNKLAR", "x", glance.YELLOW), ("KORRIGIERT", "x", glance.YELLOW), ("", "### Ursache\nx", glance.YELLOW), ("", "x", glance.ORANGE),
                                        (cases.NO_EVIDENCE, "", glance.ORANGE), ("WIDERLEGT", "x", glance.RED), ("", "", "")):
            d = {"verdict": verdict, "analysis": analysis}
            self.assertEqual((glance.level(d), glance.build(d).get("level", "")), (want, want), verdict)
        self.assertEqual(glance.word({"glance": glance.stopped()}), "✗ abgebrochen")
        self.assertEqual(len({glance.SIGN[x] for x in glance.LEVELS} | {glance.WORD[x] for x in glance.LEVELS}), 8)        # auch ohne Farbe zu unterscheiden

    def test_a_text_without_a_cause_is_no_analysis(self):
        d = {"analysis": "tech_engineering_12901 - removed as legacy tech", "glance": {"level": glance.YELLOW, "now": "… dann melden."}}      # so stand es bis 1.142.0 im Fall
        got = glance.of(d)
        self.assertEqual((got["level"], got["plain"], glance.word(d)), (glance.ORANGE, True, "? keine Analyse"))
        self.assertNotIn("melden", got["now"])
        self.assertFalse(glance.plain({"analysis": "**Ursache:** x"}) or glance.plain({"analysis": "x", "verdict": "BESTÄTIGT"}))

    def test_a_reported_case_is_never_reported_again(self):
        for verdict in ("", "BESTÄTIGT", "TEILWEISE", "KORRIGIERT", "WIDERLEGT"):
            d = glance.build({"analysis": "### Ursache\nx", "verdict": verdict})
            self.assertEqual(glance.next_step(d, False), d["now"])
            self.assertIn("schon gemeldet", glance.next_step(d, True), verdict)

    def test_short_answers(self):
        got = glance.build({"verdict": "TEILWEISE", "analysis": ANALYSIS, "ai": REVIEW})
        self.assertEqual(got["what"], "Der Text ap_x_desc ruft einen Befehl auf, den es nicht gibt (common/a.txt, Zeile 5). Die Mod ersetzt die Datei.")
        self.assertEqual(got["fix"], "Den Block übernehmen.")
        self.assertEqual(got["open"], ["Die drei _delayed-Texte sind leer", "Der Wert steht in Zeile 9 (falsch)", "noch eine"])
        self.assertLess(len(glance.short("Wort " * 500)), 310)

    def test_open_points_are_few_and_never_only_a_word(self):
        many = "═══ Gegenprüfung 1 (Claude) ═══\n" + "\n".join(f"- Aussage {n}: unbelegt" for n in range(9)) + "\nURTEIL: TEILWEISE\nKORRIGIERTE ANALYSE\n- alles: falsch"
        self.assertEqual(glance.build({"verdict": "TEILWEISE", "analysis": "x", "ai": many})["open"], [f"Aussage {n}" for n in range(5)])
        only = glance.build({"verdict": "UNKLAR", "analysis": "x", "ai": "═══ Gegenprüfung 1 (lokal) ═══\nKORREKTUR: Wahrscheinlich liegt es am Auslöser des Events."})
        self.assertEqual(only["open"], ["Wahrscheinlich liegt es am Auslöser des Events."])
        self.assertIn("nicht eindeutig", glance.build({"verdict": "UNKLAR", "analysis": "x"})["now"])

    def test_no_evidence_says_what_to_check(self):
        got = glance.build({"verdict": cases.NO_EVIDENCE, "ai": "### Belege fehlen\n- Es fehlt: die Zeile mit dem Auslöser\n- Als Nächstes prüfen: events/x.txt"})
        self.assertIn("die Zeile mit dem Auslöser", got["what"])
        self.assertIn("events/x.txt", got["now"])

    def test_each_point_has_its_own_colour(self):
        steps = {"done": True, "steps": [{"text": "Knopf", "state": "fertig"}, {"text": "Text", "state": "unklar"}]}
        got = glance.build({"verdict": "BESTÄTIGT", "analysis": ANALYSIS, "stages": steps})
        self.assertEqual((got["level"], [p["level"] for p in got["points"]], got["open"]), (glance.YELLOW, [glance.GREEN, glance.ORANGE], ["Text (unklar geblieben)"]))
        self.assertEqual(glance.build({"verdict": "BESTÄTIGT", "analysis": ANALYSIS, "stages": steps | {"done": False}})["points"], [])


class InTheTool(AppCase):
    def case(self, **fields):
        app = self.app
        app.new_case()
        app.txt_desc.insert("1.0", "Fehler")
        app.save_case()
        f = app.CASES / f"{app.case_id()}.json"
        d = json.loads(f.read_text(encoding="utf-8")) | fields
        d.pop("glance", None)
        f.write_text(json.dumps(d), encoding="utf-8")
        app.new_case(keep=False)
        return f

    def test_older_case_gets_the_box_and_it_is_kept(self):
        app = self.app
        f = self.case(verdict="TEILWEISE", analysis=ANALYSIS, ai=REVIEW)                      # Prüffall: war nur „unklar“
        self.assertEqual(app.glance_box.winfo_manager(), "")
        app._load_case(f)
        box = app.glance_box
        self.assertEqual((box.data["level"], box.winfo_manager()), (glance.YELLOW, "pack"))
        self.assertIn("◐  Gelb: Ursache gefunden, einzelnes ist noch zu klären", box.head.cget("text"))
        said = "\n".join(str(w.cget("text")) for w in box.body.winfo_children() if isinstance(w, gui.tk.Label))
        for x in ("Was ist es?", "Was ist die Lösung?", "Was machst du jetzt?", "• Die drei _delayed-Texte sind leer"):
            self.assertIn(x, said)
        app.save_case()
        self.assertEqual(json.loads(f.read_text(encoding="utf-8"))["glance"]["level"], glance.YELLOW)
        with mock.patch.object(app.report_page, "add_newest_save"):
            app.report_page.from_bugsearch()
        self.assertNotIn("Was machst du jetzt", app.report_page.build().body())
        box.fold()
        self.assertEqual((box.view.winfo_manager(), box.hint.cget("text")), ("", "ausklappen"))
        self.assertTrue(app.cfg[box.OPTION])                                                  # gilt auch nach dem nächsten Start
        for theme in look.THEMES:
            app.cfg["theme"] = theme
            app.apply_theme()
            self.assertEqual(box.head.cget("bg"), glance.COLOURS[glance.YELLOW][int(app.dark)])
        app.new_case()
        self.assertEqual(box.winfo_manager(), "")

    def test_the_analysis_is_always_seen(self):
        """Zwölf Punkte füllten das ganze Feld, von der Analyse blieb keine Zeile (G376)."""
        points = [{"text": f"Punkt mit langem Text über eine ganze Zeile hinaus, Nummer {n}, " * 2, "state": "unklar" if n % 3 else "fertig"} for n in range(12)]
        ai = "\n\n".join(f"═══ Schritt {n} von 12 ═══\n" + "Zeile\n" * 30 for n in range(1, 13))
        f = self.case(verdict="BESTÄTIGT", analysis=ANALYSIS, ai=ai, stages={"done": True, "steps": points})
        app, box = self.app, self.app.glance_box
        app._load_case(f)
        self.assertEqual(glance.tally(box.data["points"]), "12 Punkte: 4 bestätigt, 8 Beweis fehlt noch")
        self.assertFalse(box.listed)
        host, font = box.master, app.tk.call("tk", "scaling")
        self.addCleanup(app.tk.call, "tk", "scaling", font)
        for factor in (1, 1.5, 2.5):
            app.tk.call("tk", "scaling", font * factor)
            for w, h in ((420, 300), (900, 1400)):
                for listed in (False, True):
                    top = gui.tk.Toplevel(app)                # eigenes Fenster in fester Größe, das Werkzeug selbst bleibt unsichtbar
                    top.geometry(f"{w}x{h}")
                    text = gui.tk.Text(top, wrap="word")
                    text.pack(fill="both", expand=True)
                    text.insert("1.0", ai)
                    one = glance.Box(app, text)
                    one.unfolded, one.listed = True, listed
                    one.show(box.data)
                    for _ in range(4):
                        app.update()
                    with self.subTest(factor=factor, size=(w, h), listed=listed):
                        self.assertGreaterEqual(text.winfo_height(), h * .5)
                        self.assertEqual(bool(one.bar.winfo_manager()), one.body.winfo_reqheight() > one.canvas.winfo_height())
                        self.assertTrue(one.hint.winfo_viewable())
                        if listed:
                            one.jump(7)
                            app.update()
                            self.assertIsNotNone(text.bbox(one.place(7)))
                    top.destroy()
        self.assertTrue(host.winfo_exists())

    def test_the_advice_belongs_to_the_open_case(self):
        """Der Kasten sah noch den Status des vorigen Falls: Ein Entwurf galt als schon gemeldet, und ein gemeldeter sollte gemeldet werden (G378)."""
        app = self.app
        sent, new = (self.case(verdict="BESTÄTIGT", analysis=ANALYSIS, status=s) for s in ("gemeldet", "Entwurf"))
        said = lambda: "\n".join(str(w.cget("text")) for w in app.glance_box.body.winfo_children() if isinstance(w, gui.tk.Label))
        for f, reported in ((sent, True), (new, False), (sent, True)):
            app._load_case(f)
            self.assertEqual("schon gemeldet" in said(), reported, f.stem)

    def test_a_click_says_what_is_missing(self):
        app, page = self.app, self.app.cases_page
        f = self.case(verdict="TEILWEISE", analysis="### Ursache\nx", glance={"level": glance.YELLOW}, stages={"done": True, "steps": [{"text": "Welche Karte?", "state": "unklar"}]})
        app.refresh_cases()
        page.fill()
        c = page.shown[f.stem]
        w = page.missing(c)
        self.assertTrue(w.lines and w.lines[0].strip("– "))
        again = page.missing(c)
        self.assertFalse(w.winfo_exists())
        again.destroy()

    def test_empty_columns_step_aside(self):
        app, page = self.app, self.app.cases_page
        f = self.case(verdict="", analysis="")
        app.refresh_cases()
        page.fill()
        t = page.tree.table
        self.assertIn("result", t.empty)
        self.assertNotIn("result", t.shown_cols())
        self.assertIn("title", t.shown_cols())
        self.assertEqual(t.hidden, [])                                           # die eigene Auswahl bleibt, wie sie ist
        cases.write_fields(f, verdict="BESTÄTIGT", analysis="x")
        app.refresh_cases()
        page.fill()
        self.assertIn("result", t.shown_cols())
        t.renamed = dict(glance.WERE)
        with mock.patch.object(tables.widetable, "prefs", return_value={"saved": {"alt": {"result": ["◐ Punkte offen"]}}}):
            self.assertEqual(t.saved(), {"alt": {"result": ["◐ noch zu klären"]}})

    def test_same_level_in_the_list(self):
        app, page = self.app, self.app.cases_page
        ids = [self.case(verdict=v, analysis=a).stem for v, a in (("WIDERLEGT", "x"), ("BESTÄTIGT", "x"), ("", ""), (cases.NO_EVIDENCE, ""))]
        app.refresh_cases()
        page.sort_by("result")
        self.assertEqual(list(page.tree.get_children()), [ids[1], ids[3], ids[0], ids[2]])
        self.assertEqual([page.tree.set(i, "result").strip() for i in ids], ["✗ Ursache falsch", "✓ bestätigt", "", "? Beweis fehlt noch"])
        self.assertEqual([page._light(i) for i in ids], [glance.COLOURS[x][int(app.dark)] if x else "" for x in (glance.RED, glance.GREEN, "", glance.ORANGE)])

    def run_ai(self, stop):
        app = self.app
        app._engines, app._abilities = (["m"], False), {}
        app.cmb_model.set("m")
        app.var_review.set(False)
        app._bug_ctx_text = precheck.HEAD
        with mock.patch.object(app, "_run_ollama", lambda *a: stop() or ANALYSIS), mock.patch.object(gui, "stellaris_running", lambda: False), mock.patch.object(app, "_ollama_unload", lambda *a: None), \
                mock.patch.object(gui.messagebox, "showerror"):
            app.analyse_bug("ollama")

            def poll():
                app.after(10, poll) if app._busy else app.quit()
            app.after(10, poll)
            app.mainloop()
            app.update()

    def test_result_error_and_earlier_result(self):
        app = self.app
        app.txt_desc.insert("1.0", "Der Text fehlt")

        def broken():
            raise RuntimeError("Ollama ist weg")
        self.run_ai(broken)
        self.assertEqual((app._glance["level"], app._glance["stopped"]), (glance.RED, True))
        self.assertIn("Ollama ist weg", app.glance_box.data["what"])
        self.run_ai(lambda: None)
        self.assertEqual(app._glance["level"], glance.YELLOW)                                 # ohne Gegenprüfung
        self.assertIn("keine Gegenprüfung", app._glance["now"])
        self.run_ai(broken)
        self.run_ai(broken)
        self.assertEqual((app._glance["level"], app._glance["now"].count("Der letzte Versuch brach ab")), (glance.YELLOW, 1))      # das Ergebnis davor gilt weiter


if __name__ == "__main__":
    unittest.main()
