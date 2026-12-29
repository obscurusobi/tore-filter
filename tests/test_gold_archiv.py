import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path


class GoldArchivTest(unittest.TestCase):
    def test_zeitpunkte_und_eindeutigkeit(self):
        a = json.loads((Path(__file__).resolve().parents[1] / "data/gold-archiv.json").read_bytes())
        tipps = a["tipps"]
        self.assertEqual(len(tipps), 1337)
        self.assertEqual(len({t["spiel"][:10] for t in tipps}), 120)
        self.assertEqual(len({(t["spiel"], t["id"]) for t in tipps}), len(tipps))
        for t in tipps:
            self.assertLessEqual(datetime.fromisoformat(t["bericht"]) + timedelta(minutes=15),
                                 datetime.fromisoformat(t["zeit"]))
            self.assertEqual(t["markt"], "Über")
            self.assertEqual(len(t["serie"]), 20)
            self.assertTrue(t["vergleich"])
            for v in t["vergleich"]:
                self.assertGreaterEqual(min(v["mit"], v["ohne"]), 3)
                self.assertGreaterEqual(min(v["minuten"], v["punkte"]), 2)
        stark = [t for t in tipps if any(min(v["minuten"], v["punkte"]) >= 5 for v in t["vergleich"])]
        self.assertEqual(len(stark), 445)
        self.assertEqual(sum(t["wert"] > t["linie"] for t in stark), 225)

    def test_abwehr_und_fuenf_euro(self):
        daten = json.loads((Path(__file__).resolve().parents[1] / "data/gold-archiv.json").read_bytes())
        auswahl = []
        for t in daten["tipps"]:
            m = t.get("matchup")
            if not m:
                continue
            self.assertEqual(set(t["teams"]), {t["team"], m["gegner"]})
            if m["defense"] <= m["liga"]:
                continue
            q = max(t["kurse"].values())
            plus = max(min(v["minuten"], v["punkte"]) for v in t["vergleich"])
            if ((q >= 2.30 and plus >= 2 and m["wuerfe"] < 18) or
                    (1.70 <= q < 1.85 and ((plus >= 3 and m["wuerfe"] < 12) or
                                          (plus >= 5 and m["wuerfe"] < 13)))):
                auswahl.append(t)
        treffer = [t for t in auswahl if t["wert"] > t["linie"]]
        self.assertEqual(len({t["spiel"][:10] for t in auswahl}), 58)
        self.assertEqual((len(auswahl), len(treffer)), (109, 75))
        self.assertEqual(sum(round(500 * max(t["kurse"].values())) for t in treffer) - 500 * len(auswahl), 24160)

    def test_goldstrategien(self):
        daten = json.loads((Path(__file__).resolve().parents[1] / "data/gold-archiv.json").read_bytes())
        for plus, von, bis, wurf, erwartet in [
            (2, 2.30, float("inf"), 18, (116, 68, 7995)),
            (3, 1.70, 1.85, 12, (166, 111, 3465)),
            (5, 1.70, 1.85, 13, (88, 61, 2235)),
        ]:
            tipps = [t for t in daten["tipps"]
                     if von <= max(t["kurse"].values()) < bis
                     and t.get("matchup", {}).get("wuerfe", float("inf")) < wurf
                     and any(min(v["minuten"], v["punkte"]) >= plus for v in t["vergleich"])]
            treffer = [t for t in tipps if t["wert"] > t["linie"]]
            netto = sum(round(100 * max(t["kurse"].values())) for t in treffer) - 100 * len(tipps)
            self.assertEqual((len(tipps), len(treffer), netto), erwartet)
