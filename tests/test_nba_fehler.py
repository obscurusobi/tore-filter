import unittest
from nba_fehler import historie, vergleich


class FehlerTest(unittest.TestCase):
    def test_fruehere_spiele(self):
        def t(n):
            return dict(id="1",zeit=f"2026-12-{n:02}T21:00:00Z",
                        stand=f"2026-12-{n:02}T20:00:00Z",markt="Über",
                        linie=10.5,wert=14,matchup=dict(punkte=10,wert=50,anteil=45))
        spiele=historie([t(1),t(1),t(2),t(3),t(4),t(5)])
        self.assertIsNone(vergleich(t(3),spiele))
        z=vergleich(t(4),spiele)
        self.assertEqual(z["n"],3)
        self.assertEqual(z["punkte"],11.5)
        self.assertEqual(z["fehler"],4)
        self.assertGreater(z["wert"],50)
        self.assertIsNone(vergleich(dict(t(4),markt="DD"),spiele))
