"""Kein Fenster darf eine Methode von Tk überdecken (G378). Start: python -m unittest discover tests"""
import ast
import tkinter as tk
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Eigene Methoden, die so heißen dürfen. destroy räumt auf und ruft das Original, die übrigen benutzt Tk selbst nirgends. Für Angaben (self.x = …) gibt es keine Ausnahme
ON_PURPOSE = {"destroy", "send", "size", "_do"}


def targets(node: ast.AST):
    """self.x = …, auch mehrere auf einmal."""
    for n in ast.walk(node):
        if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name) and n.value.id == "self":
            yield n.attr


def windows():
    for f in sorted(ROOT.glob("*.py*")):
        if f.suffix not in (".py", ".pyw"):
            continue
        for c in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(c, ast.ClassDef) and any(ast.unparse(b) in ("tk.Toplevel", "tkinter.Toplevel", "Toplevel", "tk.Tk") for b in c.bases):
                yield f.name, c


class Shadow(unittest.TestCase):
    def test_no_window_hides_a_method_of_tk(self):
        known, found = {x for x in dir(tk.Toplevel) if not x.startswith("__")}, list(windows())
        self.assertGreater(len(found), 20)
        for file, c in found:
            own = {n.name for n in c.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
            self.assertEqual(sorted(set(targets(c)) & known | (own & known) - ON_PURPOSE), [], f"{file}: {c.name}")


if __name__ == "__main__":
    unittest.main()
