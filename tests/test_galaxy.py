"""Einstellungen der Partie aus dem Spielstand (galaxy.py, galaxywin.py). Start: python -m unittest discover tests"""
import os
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]

import galaxy  # noqa: E402
import galaxywin  # noqa: E402
import report as rp  # noqa: E402
import tellrepo  # noqa: E402
from appcase import AppCase  # noqa: E402

GALAXY = '''galaxy=
{
	template="STH_karte"
	habitability=0.8
	crises=1
	difficulty=grand_admiral
	aggressiveness=high
	scaling=scaling_off
	technology=0.75
	traditions=1
	lgate_enabled=yes
	ironman=no
	name="7e2501ef-9ead-4b75-9637-aaf440703cc1"
	victory_year=350
	primitive=0
}
'''
FLAGS = '''flags=
{
	sth_cache_cd=
	{
		flag_date=62376024
		flag_days=179
	}
	human_homeworld_spawned=62376000
	sth_migration_done=62376000
	stnh_combat_speed=62376024
	sth_borg_cooldown_on=62376024
	STH_canon_mode_on=62376024
	galactic_war_NO=62376024
	sth_ufp_force_on=62376024
}
'''
EVENTS = '''country_event = {
	id = sth_start.10000
	hide_window = yes
	immediate = { set_global_flag = sth_borg_cooldown_on country_event = { id = sth_start.1001 } }
}
country_event = {
	id = sth_start.102
	option = { name = sth_start.102.a set_global_flag = sth_ufp_force_on remove_global_flag = sth_ufp_force_off }
	option = { name = sth_start.102.b set_global_flag = sth_ufp_force_off }
}
country_event = {
	id = sth_start.1001
	option = { name = sth_start.1001.e }
	option = { # Canon Mode
		name = sth_start.1001.can2
		trigger = { sth_random_maps = no NOT = { has_global_flag = STH_canon_mode_on } }
		set_global_flag = STH_canon_mode_on
	}
	option = {
		name = sth_start.1001.can1
		trigger = { has_global_flag = STH_canon_mode_on }
		remove_global_flag = STH_canon_mode_on
	}
	option = { name = sth_start.1001.c trigger = { has_global_flag = galactic_war_NO } }
	option = { name = sth_start.1001.j trigger = { has_global_flag = galactic_war_YES } }
	option = { name = sth_start.1001.d trigger = { is_ai = no } country_event = { id = sth_start.102 } }
	option = { name = sth_start.1001.borg1 trigger = { has_global_flag = sth_borg_cooldown_on } }
	# option = { name = sth_start.1001.combat1 trigger = { has_global_flag = stnh_combat_speed } }
}
'''
TEXTS = '''\ufeffl_english:
 DIFFICULTY_GRAND_ADMIRAL:0 "Q"
 sth_start.1001.e:0 "Start Game."
 sth_start.1001.can1:0 "Canon Mode - §GON§!."
 sth_start.1001.can2:0 "Canon Mode - §ROFF§!."
 sth_start.1001.c:0 "Canon Wars Mode - §ROFF§!."
 sth_start.1001.j:0 "Canon Wars Mode - §GON§!."
 sth_start.1001.d:0 "AI UFP Formation Mode - §ROFF§!."
 sth_start.1001.borg1:0 "Borg Sleep Cycle Mode - §GON§!."
 sth_start.1001.combat1:0 "STNH Combat Mode - §GON§!."
'''
LINE = "Difficulty Q (Grand Admiral), AI Aggressiveness High, Crisis Strength 1x, Technology Cost 0.75x, Victory Year +350, Canon Mode on, AI UFP Formation Mode on"


def mod(root: Path) -> Path:
    for name, text in {galaxy.EVENT_FILE: EVENTS, "localisation/english/a_l_english.yml": TEXTS,
                       "common/defines/a.txt": "NGameplay = {\n\tVICTORY_YEAR_DEFAULT = 300\n\tTECH_COST_DEFAULT = 1.0\n\tTRADITION_COST_DEFAULT = 1.0\n}\n",
                       "map/setup_scenarios/1.txt": 'static_galaxy_scenario = {\n\tname = "STH_karte"\n\tcolonizable_planet_odds = 0.80\n\tprimitive_odds = 0\n\tcrisis_strength = 0\n}\n'}.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


def save(path: Path, before: str = "version=1\n", galaxy_=GALAXY, flags=FLAGS) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("meta", 'version="v4.6.2"\nname="Undine"\ndate="2250.01.01"\n')
        z.writestr("gamestate", before + galaxy_ + flags + "rest=\n{\n\tx=1\n}\n" * 50)
    return path


class Reading(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.mod = mod(self.dir / "mod")
        self.rows = {r.name: r for r in galaxy.of(save(self.dir / "a.sav"), self.mod)}

    def test_short_line_names_only_what_is_unusual(self):
        self.assertEqual(galaxy.line(list(self.rows.values())), LINE)
        self.assertEqual(self.rows["Borg Sleep Cycle Mode"], galaxy.Row(galaxy.MOD, "Borg Sleep Cycle Mode", "on", False))      # schaltet die Mod selbst ein
        self.assertEqual((self.rows["Canon Wars Mode"].value, self.rows["Habitable Worlds"].odd), ("off", False))

    def test_usual_switched_off_is_named(self):
        got = galaxy.line(galaxy.of(save(self.dir / "b.sav", flags=FLAGS.replace("sth_borg_cooldown_on", "x")), self.mod))
        self.assertIn("Borg Sleep Cycle Mode off", got)

    def test_unknown_flags_are_named_but_never_explained(self):
        other = [r.name for r in self.rows.values() if r.group == galaxy.OTHER]
        self.assertEqual(other, ["stnh_combat_speed"])           # die Option dazu ist in der Mod auskommentiert
        self.assertNotIn("7e2501ef", str(self.rows))

    def test_without_the_mod_nothing_is_guessed(self):
        got = galaxy.of(self.dir / "a.sav", self.dir / "fehlt")
        self.assertEqual(galaxy.line(got), "Difficulty Grand Admiral, AI Aggressiveness High")
        self.assertFalse([r for r in got if r.group == galaxy.MOD])

    def test_block_on_the_seam(self):
        for gap in (0, 1, 5, 8, 9, 20):
            with self.subTest(gap=gap):
                p = save(self.dir / f"{gap}.sav", "x" * (galaxy.STEP - gap - 1) + "\n")
                self.assertEqual(galaxy.read(p).galaxy["victory_year"], "350")

    def test_broken_files(self):
        (self.dir / "c.sav").write_bytes(b"kein Archiv")
        for p in (self.dir / "c.sav", self.dir / "fehlt.sav", save(self.dir / "d.sav", galaxy_="")):
            self.assertIsNone(galaxy.read(p))
        self.assertEqual(galaxy.of(self.dir / "c.sav", self.mod), [])

    def test_common(self):
        a, b = "Difficulty Ensign, Canon Mode on, Victory Year +350", "Difficulty Q, Canon Mode on, Victory Year +350"
        self.assertEqual(galaxy.common([a, b, ""]), ["Canon Mode on", "Victory Year +350"])
        self.assertEqual(galaxy.common([a, ""]), [])
        self.assertEqual(galaxywin.table([a, b], [a, b, "Victory Year +350"])[:2], [("Canon Mode on", 2, 2), ("Victory Year +350", 2, 3)])


class InTheCase(AppCase):
    def setUp(self):
        super().setUp()
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.app.var_mod.set(str(mod(self.dir / "mod")))
        self.sav = save(self.dir / "Partie" / "a.sav")

    def wait(self, done):
        end = time.time() + 15

        def poll():
            self.app.quit() if done() or time.time() > end else self.app.after(20, poll)
        self.app.after(20, poll)
        self.app.mainloop()
        self.assertTrue(done())

    def test_filled_in_and_in_the_report(self):
        r = self.app.report_page
        r.vars["title"].set("Titel")
        r.add_save(self.sav)
        self.wait(lambda: r.vars["galaxy"].get())
        self.assertEqual(r.vars["galaxy"].get(), LINE)
        self.assertNotIn("galaxy", r.typed())
        self.assertIn(f"**Settings:** {LINE}", r.build().body())
        self.assertIn(f"### Game settings\n\n{LINE}", tellrepo.body(r.build(), []))

    def test_own_text_stays(self):
        r = self.app.report_page
        r.vars["galaxy"].set("von Hand")
        with mock.patch.object(galaxy, "of", side_effect=AssertionError):
            r.add_save(self.sav)
        self.assertEqual(r.vars["galaxy"].get(), "von Hand")

    def test_late_answer_never_reaches_another_case(self):
        r = self.app.report_page
        r.add_save(self.sav)
        r.clear()
        gone = []
        self.app.after(1500, lambda: gone.append(1))
        self.wait(lambda: gone)
        self.assertEqual(r.vars["galaxy"].get(), "")

    def test_window_shows_everything(self):
        w = galaxywin.Window(self.app, self.app, self.sav)
        self.addCleanup(w.destroy)
        self.wait(lambda: w.rows)
        every = len(w.tree.get_children())
        self.assertEqual(w.tree.set(w.tree.get_children()[0], "name"), "Difficulty")
        w.var_odd.set(True)
        w.fill()
        self.assertEqual((every, len(w.tree.get_children())), (len(w.rows), 7))

    def test_compare_cases(self):
        app, r = self.app, self.app.report_page
        for title, said in (("A", "Difficulty Ensign, Canon Mode on"), ("B", "Difficulty Q, Canon Mode on"), ("C", "")):
            app.new_case()
            app.txt_desc.insert("1.0", title)
            r.vars["title"].set(title)
            r.vars["galaxy"].set(said)
            app.save_case()
        app.refresh_cases()
        w = galaxywin.Compare(app, list(app.known_cases))
        self.addCleanup(w.destroy)
        self.wait(lambda: w.lines)
        self.assertEqual(w.tree.item(w.tree.get_children()[0], "values"), ("Canon Mode on", "2 / 2", "2 / 2"))
        self.assertTrue(w.lbl_low.cget("text"))


if __name__ == "__main__":
    unittest.main()
