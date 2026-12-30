"""Keine Verbindung zu OpenLigaDB. Die drei Archive sind lokale Eingaben."""
from datetime import date, datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import patch
import io
import json

import aussenseiter as a
import torverlauf as tv


def tor(x, y, minute):
    return {"scoreTeam1": x, "scoreTeam2": y, "matchMinute": minute}


class Torverlauf(TestCase):
    def test_minuten_gehoeren_zum_richtigen_tor(self):
        tore = [tor(1, 1, 30), tor(0, 0, None), tor(0, 1, 15), tor(2, 1, 60)]
        folge = a.torfolge(tore, (2, 1))
        m = dict(folge=folge, minuten=a.torminuten(tore, folge))
        self.assertEqual(m, {"folge": "GHH", "minuten": "15;30;60"})
        heim, gast = tv.ereignisse(m, True), tv.ereignisse(m, False)
        self.assertEqual(heim["erste"], 30)
        self.assertEqual(gast["erste"], 15)
        self.assertFalse(heim["eroeffnet"])
        self.assertTrue(gast["eroeffnet"])
        self.assertTrue(heim["vorne"] and gast["vorne"])
        self.assertTrue(heim["sieg"])
        self.assertFalse(heim["zwei"])

    def test_fehlende_zeiten_und_null_null(self):
        for minute in [None, 0, -1, 200, 8]:
            tore = [tor(1, 0, 10), tor(2, 0, minute)]
            minuten = a.torminuten(tore, "HH")
            self.assertEqual(minuten, "?")
            m = dict(folge="HH", minuten=minuten)
            self.assertIsNone(tv.ereignisse(m, True)["erste"])
            self.assertTrue(tv.ereignisse(m, True)["zwei"])
        self.assertEqual(tv.ereignisse(dict(folge="", minuten=""), False)["erste"], 0)
        self.assertEqual(tv.ereignisse(dict(folge="H", minuten="15"), False)["erste"], 0)
        self.assertEqual(a.torminuten([tor(0, 1, 88), tor(0, 2, 88)], "GG"), "88;88")
        with self.assertRaises(ValueError):
            tv.ereignisse(dict(folge="?"), True)

    def test_ortspunkte_nur_fruehere_spieltage(self):
        tag = date(2026, 12, 30)
        reihe = [(tag-timedelta(days=i), 3) for i in [366, 6, 5, 4, 3, 2]]
        self.assertIsNone(tv.ortspunkte(reihe[:5], tag))
        self.assertEqual(tv.ortspunkte(reihe + [(tag-timedelta(days=1), 0), (tag, 3)], tag), 12)

    def test_heimfilter(self):
        self.assertFalse(tv.heimfilter(True, 0.39))
        self.assertTrue(tv.heimfilter(True, 0.4))
        self.assertTrue(tv.heimfilter(True, 0.699))
        self.assertFalse(tv.heimfilter(True, 0.7))
        self.assertFalse(tv.heimfilter(False, 0.5))

    def test_pausenstand_statt_minute(self):
        def pause(h, g):
            return a.pausenstand([dict(resultTypeKind="HalfTime", pointsTeam1=h, pointsTeam2=g)], "GGHH")
        m = dict(folge="GGHH", minuten="15;47;80;90", pause=pause(0, 2))
        self.assertEqual(tv.ereignisse(m, False)["halbzeit"], 1)
        self.assertEqual(tv.ereignisse(m, True)["halbzeit"], 0)
        m.update(pause=pause(0, 1), minuten="?")
        self.assertEqual(tv.ereignisse(m, False)["halbzeit"], 2)
        for wert in [pause(1, 0), pause(0, 3), pause(-1, 1), pause(None, 1), a.pausenstand([], "GGHH")]:
            self.assertEqual(wert, "?")
            self.assertIsNone(tv.ereignisse(dict(m, pause=wert), False)["halbzeit"])

    def test_abwehr_zeitfenster_und_fehlende_minuten(self):
        tag = date(2026, 12, 12)
        werte = [(tag - timedelta(days=i+1), 2, t) for i, t in enumerate([15, 30, 31, 0]*4+[None]*4)]
        werte += [(tag, 12, 1), (tag-timedelta(days=366), 12, 1)]
        self.assertEqual(tv.defensive(werte, tag), (2, [[4, 16], [8, 16]]))
        self.assertEqual(tv.defensive(werte[1:], tag), (2, [None, None]))
        self.assertEqual(tv.defensive(werte[:9], tag), (None, [None, None]))

    def test_abdeckung_und_grenzen(self):
        tag = date(2026, 12, 12)
        werte = [(tag - timedelta(days=i+1), (15 if i<4 else 30, i<8)) for i in range(16)]
        werte += [(tag - timedelta(days=20), (None, False))]*4
        self.assertEqual(tv.vorher(werte, tag), ([[4, 16], [16, 16]], [8, 20]))
        werte[0] = (tag - timedelta(days=1), (None, False))
        self.assertEqual(tv.vorher(werte, tag), ([None, None], [7, 20]))
        self.assertEqual(tv.vorher(werte[:9], tag), ([None, None], None))
        self.assertEqual(tv.vorher([(tag, (10, True))]*20, tag), ([None, None], None))
        self.assertEqual(tv.vorher(werte, tag + timedelta(days=366)), ([None, None], None))

    def test_vorwissen_ohne_spaetere_ergebnisse(self):
        daten = a.laden()
        grenze = "2024-06-01"
        jetzt = datetime(2026, 12, 16, tzinfo=timezone.utc)
        frueh, _ = tv.analysieren([m for m in daten if m["anstoss"][:10] < grenze], jetzt, 2023, 4)
        alle, _ = tv.analysieren(daten[::-1], jetzt, 2023, 4)
        self.assertEqual(frueh, alle[:len(frueh)])
        ziel = frueh[0]
        self.assertTrue(ziel["frueh"][1])
        zeit = next(m["anstoss"] for m in daten if m["id"] == ziel["id"])
        vorher = datetime.fromisoformat(zeit.replace("Z", "+00:00")) - timedelta(hours=1)
        auszug = [dict(m, h="", g="", folge="", minuten="") if m["anstoss"] >= zeit else m for m in daten]
        _, vorschau = tv.analysieren(auszug, vorher, 2023, 4)
        spiel = next(x for x in vorschau if x["id"] == ziel["id"])
        self.assertNotIn("sieg", spiel)
        for key in ["team", "heim", "gruppe", "frueh", "hinten", "gegen", "schnitt", "abstand", "heimfilter", "merkmale"]:
            self.assertEqual(spiel[key], ziel[key])

    def test_archiv_und_heim_auswaerts(self):
        jetzt = datetime(2026, 12, 16, tzinfo=a.BERLIN)
        for liga, (_, n, ab) in a.LIGEN.items():
            daten = [m for m in a.laden(liga) if int(m["saison"]) <= 2026]
            self.assertEqual(len({m["id"] for m in daten}), len(daten))
            self.assertEqual(len(daten), n * (4 if liga == "bl3" else 6))
            for m in daten:
                if m["folge"] == "?" or not m["h"]:
                    continue
                self.assertEqual(m["folge"].count("H"), int(m["h"]))
                self.assertEqual(m["folge"].count("G"), int(m["g"]))
                if m["minuten"] not in ("?", ""):
                    self.assertEqual(len(m["minuten"].split(";")), len(m["folge"]))
            historie, _ = tv.analysieren(daten, jetzt, ab, 4)
            self.assertGreater(len(historie), 300)
            self.assertTrue(all(int(x["saison"]) >= ab for x in historie))
            self.assertTrue(all(not x["zwei"] or x["vorne"] for x in historie))
            self.assertTrue(all(not x["eroeffnet"] or x["vorne"] for x in historie))
            self.assertEqual(sum(x["zwei"] for x in historie),
                             a.bilanz(a.untersuchen(daten, jetzt, ab)[0])[1])

    def test_ausfall_einer_liga_schont_die_anderen(self):
        jahr = datetime.now(a.BERLIN)
        saison = jahr.year - int(jahr.month < 7)
        alt = [dict(saison=str(saison), id="1", h="0")]
        spiel = dict(saison=str(saison), id="1", h="1", anstoss=f"{saison}-10-10T12:00:00Z")
        daten = [[spiel], [], [spiel]]
        with patch.object(a, "LIGEN", {k:(k, 1, 2023) for k in ("bl1", "bl2", "bl3")}), \
                patch.object(a, "laden", return_value=alt), patch.object(a, "speichern") as speichern, \
                patch.object(a, "normalisieren", side_effect=daten), patch("builtins.print"), \
                patch("urllib.request.urlopen", side_effect=lambda *args, **kwargs: io.BytesIO(json.dumps([]).encode())):
            a.aktualisieren()
        self.assertEqual([x.args[1] for x in speichern.call_args_list], ["bl1", "bl3"])
