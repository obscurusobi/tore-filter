import unittest
import json
from pathlib import Path
import rotation


class RotationTest(unittest.TestCase):
    def test_wechsel(self):
        text = "game_id,team_id,period,clock_in,clock_out,player_id\n"
        text += "".join(f"1,A,1,720,0,{i}\n" for i in range(4))
        text += "1,A,1,720,300,4\n1,A,1,300,0,5\n"
        gruppen = rotation.zeiten(text)["1", "A"]
        self.assertEqual(gruppen[tuple("01234")], 420)
        self.assertEqual(gruppen[tuple("01235")], 300)
        self.assertFalse(rotation.pruefen(gruppen, {tuple("01236"): [0]*10}, {}))

    def test_ruecktest(self):
        pfad = Path(__file__).resolve().parents[1] / "data"
        archiv = json.loads((pfad/"gold-archiv.json").read_bytes())["tipps"]
        alt = json.loads((pfad/"zonen-test.json").read_bytes())
        neu = json.loads((pfad/"rotation-test.json").read_bytes())
        self.assertTrue(neu.keys() <= alt.keys())
        self.assertEqual(len(neu), 873)
        netto = [0]*4
        for t in archiv:
            key = t["spiel"]+"|"+t["id"]
            if key not in neu:
                continue
            q = max(t["kurse"].values())
            self.assertEqual(len(neu[key]), 3)
            for i, wert in enumerate([alt[key][3], *neu[key]]):
                if wert >= 100/q+5:
                    netto[i] += round(500*q)-500 if t["wert"]>t["linie"] else -500
        self.assertEqual(netto, [13785, 14335, 12645, 13835])
