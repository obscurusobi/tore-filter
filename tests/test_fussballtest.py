import unittest
import app
import fussballtest as f


class Validierung(unittest.TestCase):
    def test_saldo(self):
        def t(hit, q, tag):
            return dict(hit=hit, q=q, tag=tag, liga=tag)

        v = f.statistik(
            [t(1, 1.8, "a"), t(0, 2, "b"), t(1, None, "c"), t(None, 4, "d")]
        )
        self.assertEqual(
            v[:8], [1, "2 / 3", "66,7 %", 1, "2,00 €", "1,80 €", "-0,20 €", "-10,0 %"]
        )
        self.assertEqual(v[-2:], ["-1,00 €", "-1,00 €"])

    def test_tage(self):
        self.assertEqual(
            f.intervall({i: [10, 100] for i in range(20)}), "10,0 % – 10,0 %"
        )

    def test_archiv(self):
        s = dict(
            anstoss="2026-12-10T18:00:00Z",
            liga="A",
            ergebnis=[1, 1],
            quote=1.5,
            quote25=2.3,
            kandidat25=False,
        )
        h = {"spiele": {"1": s}}
        self.assertEqual(len(f.archiv(h, app.BERLIN, app.p_ueber)[True]), 1)
        s["erste_tipps"] = {
            "quote": dict(zeit=s["anstoss"], anstoss=s["anstoss"], preis=1.5)
        }
        self.assertFalse(f.archiv(h, app.BERLIN, app.p_ueber))
