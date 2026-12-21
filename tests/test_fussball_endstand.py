import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import app


class EndstandTest(unittest.TestCase):
    def setUp(self):
        self.jetzt = datetime(2026, 12, 22, 0, 10, tzinfo=timezone.utc)
        self.h = {k: {"7": self.spiel(125)} for k in ("spiele", "filterspiele", "paralleltest")}

    def spiel(self, minuten):
        return dict(anstoss=(self.jetzt - timedelta(minutes=minuten)).isoformat(), ergebnis=None)

    def test_ein_abruf_fuer_alle_archive(self):
        self.h["spiele"]["8"] = self.spiel(55)
        self.h["spiele"]["9"] = self.spiel(110)
        m = dict(id=7, status="FINISHED", score=dict(duration="EXTRA_TIME",
                 fullTime=dict(home=3, away=1), regularTime=dict(home=1, away=1)))
        with patch.object(app, "fd", return_value={"matches": [m, dict(m, id=8),
                         dict(m, id=9, status="IN_PLAY")]}) as abruf:
            self.assertEqual(app.ergebnisse(self.h, True, self.jetzt), 1)
            abruf.assert_called_once_with("/matches", status="FINISHED",
                                         dateFrom="2026-12-21", dateTo="2026-12-23")
        for archiv in self.h.values():
            self.assertEqual(archiv["7"]["ergebnis"], [1, 1])
        self.assertIsNone(self.h["spiele"]["8"]["ergebnis"])
        self.assertIsNone(self.h["spiele"]["9"]["ergebnis"])

    def test_offen_und_null_null(self):
        with patch.object(app, "fd") as abruf:
            for score in [dict(fullTime=dict(home=0, away=None)),
                          dict(duration="PENALTY_SHOOTOUT", fullTime=dict(home=5, away=4))]:
                abruf.return_value = {"matches": [dict(id=7, status="FINISHED", score=score)]}
                self.assertEqual(app.ergebnisse(self.h, True, self.jetzt), 0)
            abruf.return_value = {"matches": [dict(id=7, status="FINISHED",
                                               score=dict(fullTime=dict(home=0, away=0)))]}
            self.assertEqual(app.ergebnisse(self.h, True, self.jetzt), 1)
            self.assertEqual(self.h["spiele"]["7"]["ergebnis"], [0, 0])
            self.h["spiele"]["8"] = self.spiel(800)
            self.h["spiele"]["9"] = self.spiel(99)
            abruf.reset_mock()
            self.assertEqual(app.ergebnisse(self.h, True, self.jetzt), 0)
            abruf.assert_not_called()
