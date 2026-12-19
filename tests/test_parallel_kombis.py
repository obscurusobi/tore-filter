"""Keine Netzaufrufe. Ergebnisse und Quoten sind simuliert."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import patch

import app
import kombis
import paralleltest


def form(tore, gegen):
    return {"spiele": [{"eigene": t, "fremde": gegen} for t in tore],
            "schnitt": sum(tore)/len(tore), "mit_tor": sum(t > 0 for t in tore)}


def spiel(i):
    return dict(id=i, heim=f"Heim {i}", gast=f"Gast {i}", liga="Test",
                anstoss=datetime.now(timezone.utc)+timedelta(days=1),
                a=form([2]*5, 1), b=form([2]*5, 1),
                h2h={"anzahl": 1, "schnitt": 3}, summe=4, p25=0.76, quote=1.15, quote25=1.75, kandidat25=True)


class Paralleltest(TestCase):
    def test_vor_anpfiff_einfrieren(self):
        s, archiv = spiel(1), {}
        paralleltest.erfassen(archiv, s)
        s["h2h"]["anzahl"] = 3
        paralleltest.erfassen(archiv, s)
        self.assertEqual(archiv["1"]["vergleich"]["1"]["variante"], [])
        h = {"spiele": {}, "paralleltest": archiv}
        self.assertEqual(paralleltest.bilanz(h, 1, "original"), (0, 0, 1))
        archiv["1"]["ergebnis"] = [2, 1]
        self.assertEqual(paralleltest.bilanz(h, 1, "original"), (1, 1, 0))
        self.assertEqual(paralleltest.bilanz(h, 1, "variante"), (0, 0, 0))
        s["anstoss"] -= timedelta(days=2)
        leer = {}
        paralleltest.erfassen(leer, s)
        self.assertFalse(leer)

    def test_nur_variante_und_getrennte_wertung(self):
        s = spiel(1)
        s["a"] = s["b"] = form([2, 2, 1, 1, 1], 1)
        s["h2h"] = {"anzahl": 1, "schnitt": 2.5}
        self.assertTrue(paralleltest.vorpruefung(s["a"], s["b"])[1])
        archiv = {}
        paralleltest.erfassen(archiv, s)
        h = {"spiele": {}, "paralleltest": archiv}
        archiv["1"]["ergebnis"] = [1, 1]
        self.assertEqual(paralleltest.bilanz(h, 5, "original"), (0, 0, 0))
        self.assertEqual(paralleltest.bilanz(h, 5, "variante"), (1, 1, 0))
        self.assertEqual(h["spiele"], {})

    def test_schatten_ohne_live_tipp(self):
        jetzt = datetime.now(timezone.utc)
        m = {"id": 9, "homeTeam": {"id": 1, "name": "A"}, "awayTeam": {"id": 2, "name": "B"},
             "competition": {"name": "Test"}, "status": "TIMED",
             "utcDate": (jetzt + timedelta(days=1)).isoformat()}
        def fd(pfad, **params):
            if params.get("status") == "FINISHED" and pfad == "/matches":
                return {"matches": [{"id": 9, "score": {"fullTime": {"home": 1, "away": 0}}}]}
            return {"matches": [m] if pfad == "/matches" else []}
        h = {"spiele": {}, "paralleltest": {}}
        f = form([0, 0, 3, 0, 3], 1)
        with patch.object(app, "fd", fd), patch.object(app, "form", return_value=f), \
                patch.object(app, "h2h", return_value={"schnitt": 2.5, "anzahl": 2}):
            live, _, _, _, weitere = app.suche(h["paralleltest"])
            self.assertFalse(live or weitere)
            h["paralleltest"]["9"]["anstoss"] = (jetzt - timedelta(days=1)).isoformat()
            app.ergebnisse(h)
            self.assertEqual(paralleltest.bilanz(h, 6, "variante"), (1, 1, 0))

    def test_varianten_festgeschrieben(self):
        self.assertEqual(list(paralleltest.WAHL.values()), [6, 3, 7, 4, 5, 5])


class Kombis(TestCase):
    def setUp(self):
        self.spiele = [spiel(i) for i in range(3)]
        self.h = {"spiele": {}}
        app.merken(self.h, self.spiele)

    def test_laengen_typen_und_quoten(self):
        kombis.bilden(self.h, self.spiele)
        self.assertEqual(len(self.h["kombis"]), 6)
        for k in self.h["kombis"].values():
            self.assertEqual(len({t["id"] for t in k["tipps"]}), len(k["tipps"]))
            if k["art"] == "Gemischt":
                self.assertEqual(sum(t["grenze"] == 3 for t in k["tipps"]), 1)
        self.assertEqual(kombis.preis([{"quote": 1.15}, {"quote": 1.75}]), "2.01")
        original = deepcopy(self.h["kombis"])
        kombis.bilden(self.h, self.spiele[::-1])
        self.assertEqual(self.h["kombis"], original)
        self.spiele[0]["quote"] = 1.99
        kombis.bilden(self.h, self.spiele[::-1])
        # Neue Quoten können andere Kombinationen ergänzen, alte bleiben unverändert.
        for key, eintrag in original.items():
            self.assertEqual(self.h["kombis"][key], eintrag)

    def test_keine_altquoten_oder_doppelten_teams(self):
        for s in self.spiele:
            s["quote"] = None
            s["kandidat25"] = False
        kombis.bilden(self.h, self.spiele)
        self.assertFalse(self.h["kombis"])
        self.spiele[0]["quote"] = self.spiele[1]["quote"] = 1.2
        self.h["spiele"]["0"]["heim"] = self.h["spiele"]["1"]["gast"]
        kombis.bilden(self.h, self.spiele)
        self.assertFalse(self.h["kombis"])

    def test_ergebnisse(self):
        kombis.bilden(self.h, self.spiele)
        k = self.h["kombis"]["0-3|1-3|2-3"]
        self.assertEqual(kombis.status(self.h, k), "Offen")
        for s in self.h["spiele"].values():
            s["ergebnis"] = [2, 1]
        self.assertEqual(kombis.status(self.h, k), "Getroffen")
        self.h["spiele"]["0"]["ergebnis"] = [1, 1]
        self.assertEqual(kombis.status(self.h, k), "Verfehlt")
        self.h["spiele"]["1"]["ausgefallen"] = True
        self.assertEqual(kombis.status(self.h, k), "Entfallen")

    def test_tagesfenster(self):
        basis = (datetime.now(app.BERLIN) + timedelta(days=2)).replace(hour=20, minute=0)
        self.spiele = [spiel(i) for i in range(5)]
        for s, minuten in zip(self.spiele, (0, 0, 180, 181, 240)):
            s["anstoss"] = (basis + timedelta(minutes=minuten)).astimezone(timezone.utc)
        self.h = {"spiele": {}}
        app.merken(self.h, self.spiele)
        kombis.bilden(self.h, self.spiele)
        for k in self.h["kombis"].values():
            ids = {t["id"] for t in k["tipps"]}
            self.assertEqual(ids, {"0", "1"} if len(ids) == 2 else {"0", "1", "2"})
        self.assertEqual(len(self.h["kombis"]), 6)
        self.assertIn("zeitgleich", kombis.ansicht(self.h, app.BERLIN))

    def test_mitternacht_und_mehrere_tage(self):
        basis = (datetime.now(app.BERLIN) + timedelta(days=2)).replace(hour=23, minute=45)
        for s, minuten in zip(self.spiele, (0, 30, 45)):
            s["anstoss"] = (basis + timedelta(minutes=minuten)).astimezone(timezone.utc)
        self.h = {"spiele": {}}
        app.merken(self.h, self.spiele)
        kombis.bilden(self.h, self.spiele)
        self.assertEqual(len(self.h["kombis"]), 3)
        self.assertTrue(all({t["id"] for t in k["tipps"]} == {"1","2"} for k in self.h["kombis"].values()))

    def test_vierer_und_altbestand(self):
        spiele = [spiel(i) for i in range(4)]
        self.h = {"spiele": {}}
        app.merken(self.h, spiele)
        kombis.bilden(self.h, spiele)
        vierer = [k for k in self.h["kombis"].values() if len(k["tipps"]) == 4]
        self.assertEqual(len(vierer), 1)
        self.assertEqual(sorted(t["grenze"] for t in vierer[0]["tipps"]), [2,2,3,3])
        vierer[0]["tipps"][0] = dict(vierer[0]["tipps"][0], anstoss=(spiele[0]["anstoss"] + timedelta(days=1)).isoformat())
        self.assertIn("Frühere Auswahl (1)", kombis.ansicht(self.h, app.BERLIN))

    def test_zielquote_und_zeitabstand(self):
        basis = (datetime.now(app.BERLIN) + timedelta(days=2)).replace(hour=12, minute=0)
        for s, minuten, q in zip(self.spiele, (0, 0, 90), (1.25, 1.20, 1.60)):
            s.update(anstoss=basis + timedelta(minutes=minuten), quote=q, kandidat25=False)
        self.h = {"spiele": {}}
        app.merken(self.h, self.spiele)
        kombis.bilden(self.h, self.spiele)
        self.assertEqual(self.h["kombis"]["0-2|2-2"]["quote"], "2.00")
        self.assertNotIn("0-2|1-2", self.h["kombis"])
        self.assertEqual(kombis.abweichung("1.98"), kombis.abweichung("2.02"))
        self.assertIn("Zielquote 2,00", kombis.ansicht(self.h, app.BERLIN))
        self.spiele[2]["anstoss"] = basis + timedelta(minutes=181)
        self.h = {"spiele": {}}
        app.merken(self.h, self.spiele)
        kombis.bilden(self.h, self.spiele)
        self.assertEqual(list(self.h["kombis"]), ["0-2|1-2"])
