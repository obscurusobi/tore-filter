"""Grenzen, getrennte Archive und unabhängige Suche mit simulierten Spielen."""
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import app
import filterlogik
from test_app import spiel


def form(tore, gegentore):
    return {"schnitt": sum(tore) / len(tore), "spiele": [
        {"eigene": a, "fremde": b} for a, b in zip(tore, gegentore)]}


def pruefen(a, b):
    return filterlogik.pruefen(a, b, app.TEAMREGELN, app.UNTERREGELN)


class Filter(unittest.TestCase):
    def test_teamstufen(self):
        standard = form([2, 2, 3, 3, 0], [1]*5)
        streng = form([3, 3, 3, 2, 2], [1]*5)
        schwach = form([0]*5, [2, 2, 2, 1, 0])
        sehr_schwach = form([0]*5, [2, 2, 2, 3, 0])
        self.assertEqual(pruefen(standard, schwach)[0], {"heim": "Standard"})
        self.assertEqual(pruefen(sehr_schwach, streng)[0], {"gast": "Streng"})
        self.assertFalse(pruefen(form([4, 3, 3, 0, 0], [0]*5), schwach)[0])
        self.assertFalse(pruefen(standard, form([1]*5, [4, 3, 0, 0, 0]))[0])
        self.assertEqual(pruefen(standard, None), ({}, []))

    def test_unter(self):
        for tore, gegen, erwartet in [
                ([0]*5, [1, 1, 1, 1, 0], [3.5, 2.5, 1.5]),
                ([1]*5, [1]*5, [3.5, 2.5]),
                ([1]*5, [2, 2, 2, 1, 0], [3.5]),
                ([3]*5, [0]*5, [])]:
            f = form(tore, gegen)
            self.assertEqual(pruefen(f, f)[1], erwartet)
        for key in ("1.5", "2.5", "3.5"):
            n = int(float(key))
            self.assertTrue(filterlogik.getroffen(key, [n, 0]))
            self.assertFalse(filterlogik.getroffen(key, [n, 1]))
        self.assertFalse(filterlogik.getroffen("heim", [1, 3]))
        self.assertTrue(filterlogik.getroffen("gast", [1, 3]))

    def setUp(self):
        self.jetzt = datetime.now(timezone.utc)
        self.duelle = []
        self.endstand = [0, 1]

    def fd(self, pfad, **params):
        morgen = self.jetzt + timedelta(days=1)
        gestern = self.jetzt - timedelta(days=1)
        if pfad == "/matches":
            if params.get("status"):
                return {"matches": [spiel(10, 1, 2, gestern)]}
            return {"matches": [spiel(10, 1, 2, morgen, False), spiel(20, 3, 4, morgen, False)]}
        if pfad.endswith("/head2head"):
            self.duelle.append(pfad)
            m = spiel(92, 3, 4, gestern)
            if self.endstand is None:
                return {"matches": []}
            m["score"]["fullTime"] = dict(zip(("home", "away"), self.endstand))
            return {"matches": [m]}
        i = int(pfad.split("/")[2])
        liste = []
        for j in range(5):
            a, b = (i, 5) if i % 2 else (5, i)
            m = spiel(100*i+j, a, b, gestern-timedelta(days=j))
            m["score"]["fullTime"] = dict(home=3 if i < 3 else 0, away=0)
            liste.append(m)
        return {"matches": liste}

    def test_duelle(self):
        with patch.object(app, "fd", self.fd):
            for self.endstand, keys in [(None, []), ([2, 1], ["3.5"]), ([1, 1], ["3.5", "2.5", "1.5"])]:
                weitere = app.suche()[-1]
                self.assertEqual([k for s in weitere if s["id"] == 20 for k in s["tipps"]], keys)
                self.assertEqual(weitere[0]["tipps"], {"heim": "Streng"})

    def test_getrennte_archive(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(temp.name)
        with patch.object(app, "fd", self.fd), patch.object(app, "op") as op, redirect_stdout(io.StringIO()):
            app.main()
            op.assert_not_called()
            self.assertEqual(self.duelle, ["/matches/20/head2head"])
            h = app.laden()
            self.assertEqual(h["spiele"], {})
            team = h["filterspiele"]["10"]
            self.assertEqual(len(h["filterspiele"]["20"]["tipps"]), 3)
            self.assertEqual(len(team["staende"]), 1)
            html = Path("public/index.html").read_text(encoding="utf-8")
            self.assertIn("Alpha · Über 1,5 eigene Tore", html)
            self.assertIn("Unter 1,5 Tore", html)
            self.assertIn("Auswärts: Ø 0,00", html)
            app.main()
            self.assertEqual(app.laden()["filterspiele"], h["filterspiele"])
            team["anstoss"] = (self.jetzt - timedelta(days=1)).isoformat()
            h["spiele"]["10"] = dict(anstoss=team["anstoss"], ergebnis=None)
            app.ergebnisse(h)
            self.assertEqual(team["ergebnis"], [2, 2])
            self.assertEqual(h["spiele"]["10"]["ergebnis"], [2, 2])
            self.assertIn("1 von 1 getroffen", app.filteransicht.bilanz(h, app.BERLIN))
