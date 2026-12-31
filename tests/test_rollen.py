import unittest
import nba


class RollenTest(unittest.TestCase):
    def test_schwellen(self):
        t = dict(goldBasis=["Gold A", "Gold C"], linie=21.5, matchup=dict(wuerfe=12.5), kurse={"X":2})
        self.assertEqual(nba.rollenvarianten(t), ["A"])
        for wert, erwartet in [(39.9,"A"),(40,"AB"),(54.9,"AB"),(55,"ABC")]:
            t["offensive"] = dict(rolle=wert)
            self.assertEqual(nba.rollenvarianten(t), list(erwartet))
        t["linie"] = 22.5
        self.assertEqual(nba.rollenvarianten(t), ["A"])
        del t["goldBasis"]
        self.assertFalse(nba.rollenvarianten(t))
