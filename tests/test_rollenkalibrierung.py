import unittest
from datetime import datetime, timezone
import rollen_kalibrierung as rk


class TestKalibrierung(unittest.TestCase):
    def test_zeitliche_trennung(self):
        a = [dict(spiel="2025-12-01" if i<90 else "2026-01-01", id=str(i),
                  wert=i%2, linie=.5) for i in range(100)]
        p = {t["spiel"]+"|"+t["id"]:[60] for t in a}
        test, _ = rk.ruecktest(a,p)
        self.assertEqual(len(test),10)
        for t in a[90:]:
            t["wert"]=1
        self.assertEqual(test,rk.ruecktest(a,p)[0])
        self.assertTrue(all(49<x<51 for x in test.values()))

    def test_start(self):
        t = dict(zeit="2026-12-31T12:00:00+00:00",markt="Über",goldBasis=["Gold A"],offensive=dict(rolle=70))
        self.assertTrue(rk.sichern([t],datetime(2026,12,31,tzinfo=timezone.utc),(0,0)))
        self.assertFalse(rk.sichern([t],datetime.fromisoformat(t["zeit"]),(0,1)))
        self.assertEqual(t["rolleKalibriert"],50)
