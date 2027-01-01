import json
import unittest
from pathlib import Path
from datetime import datetime, timezone

import wurfzonen as w


class ZonenTest(unittest.TestCase):
    def test_wurforte_nur_vollstaendige_karten(self):
        log = ("game_id,team_id,min,fga,fgm,fg3a,fta,tov,player_id,game_date,team_abbreviation,matchup\n"
               "1,5,240,2,1,1,0,0,7,2026-12-01,OKC,OKC vs MIA\n")
        shots = ("game_id,shooter_id,x_legacy,y_legacy,made,shot_value\n"
                 "1,7,-230,15,true,3\n1,7,20,30,false,2\n")
        orte = {}
        abwehr = {}
        w.laden(log, shots, orte=orte, zugelassen=abwehr)
        self.assertEqual(abwehr, {"MIA": [["2026-12-01", [[-230,15,3,3]]]]})
        self.assertEqual(orte["7"], [["2026-12-01", [[-230,15,1],[20,30,0]]]])
        orte = {}
        w.laden(log, shots.replace("20,30", ",30"), orte=orte)
        self.assertFalse(orte)

    def test_sechs_bereiche(self):
        for i, punkt in enumerate([(0, 0, 2), (25, 100, 2), (-115, 120, 2),
                                   (-230, 15, 3), (0, 251, 3), (225, 20, 3)]):
            self.assertEqual(w.zone(*punkt), i)

    def test_keine_zukunft_oder_spieltag(self):
        def spiel(n):
            return [["A", "B", {"1": [30, n, 0, 0, 20, [n]+[0]*11]}]]
        s = w.Saison({"2026-01-03": spiel(8), "2026-01-02": spiel(4), "2026-01-01": spiel(3)})
        s.vor("2026-01-02")
        self.assertEqual(s.abwehr["B"][0], 3)
        s.vor("2026-01-03")
        self.assertEqual(s.abwehr["B"][0], 7)
        with self.assertRaises(ValueError):
            s.vor("2026-01-01")

    def test_ausfaelle_gemeinsam(self):
        s = w.Saison({})
        s.reihen["1", "A"] = {d: [30, n, 1, 2, 20, None] for d, n in zip("abc", (7, 9, 15))}
        t = dict(id="1", team="A", modell=dict(stars=["2", "3"]),
                 matchup=dict(gegner="B", minuten=30, tempo=1, wuerfe=8, dreier=1, frei=2))
        def tage(ds):
            return [[0, 0, 0, d] for d in ds]
        rollen = {"2": dict(mit=tage("a"), ohne=tage("bc")),
                  "3": dict(mit=tage("ab"), ohne=tage("c"))}
        p = s.profil(t, rollen, {"2": {"name": "X"}, "3": {"name": "Y"}})
        self.assertEqual(p["ohne"][:3], [1, 30, 18])
        self.assertEqual(p["mit"][:3], [1, 30, 8.4])
        self.assertGreater(p["rolle"], 0)

    def test_einfrieren(self):
        t = dict(zeit="2026-12-01T22:00:00Z", zonenwerte=[50]*4)
        h = dict(tipps=[t], wurfAbruf="2026-12-01")
        w.aktualisieren(h, datetime(2026, 12, 1, 22, tzinfo=timezone.utc), self.fail)
        self.assertEqual(t["zonenwerte"], [50]*4)

    def test_identische_basis_im_archiv(self):
        pfad = Path(__file__).resolve().parents[1] / "data"
        daten = json.loads((pfad / "zonen-test.json").read_bytes())
        archiv = json.loads((pfad / "gold-archiv.json").read_bytes())["tipps"]
        self.assertEqual(len(daten), 1258)
        for t in archiv:
            werte = daten.get(t["spiel"]+"|"+t["id"])
            if werte:
                self.assertEqual(werte[0], t["matchup"]["wert"])
                self.assertEqual(len(werte), 4)
                self.assertTrue(all(0 <= p <= 100 for p in werte))
