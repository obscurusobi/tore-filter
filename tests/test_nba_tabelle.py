import unittest
import nba_tabelle as nt


class Tabelle(unittest.TestCase):
    def test_vortag(self):
        spiele = [["2025-01-01", t, int(i<6)] for i,t in enumerate(nt.OST)]
        spiele.append(["2025-01-02", "TOR", 1])
        tab = nt.tabelle(spiele, "2025-01-02")
        self.assertEqual(tab["TOR"]["rang"], 7)
        self.assertEqual(tab["TOR"]["bilanz"], [0,1])
        self.assertNotIn("LAL", tab)

    def test_quoten(self):
        t = dict(stand="2025-01-01T10:00:00+00:00", zeit="2025-01-01T12:00:00+00:00",kurse={"FanDuel":2})
        self.assertEqual(nt.bereinigt([t,dict(t,kurse={"PropEdge":3}),dict(t,stand=t["zeit"])]),[t])
