from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import patch

import aussenseiter as a


class TestVerlauf(TestCase):
    def test_torfolgen(self):
        def folge(*staende):
            return a.torfolge([dict(scoreTeam1=x, scoreTeam2=y) for x, y in staende], (2, 2))
        self.assertEqual(folge((0, 0), (1, 0), (2, 1), (2, 0), (2, 2)), "HHGG")
        self.assertEqual(folge((1, 0), (2, 1), (2, 2)), "?")
        self.assertEqual(folge((1, 0), (2, 0)), "?")
        self.assertEqual(a.torfolge([], (0, 0)), "")

    def test_endstand_allein_reicht_nicht(self):
        spiel = dict(h="2", g="2", folge="GGHH")
        self.assertTrue(a.ereignisse(spiel, False)["fuehrung"])
        self.assertFalse(a.ereignisse(spiel, True)["fuehrung"])
        spiel["folge"] = "GHGH"
        self.assertFalse(a.ereignisse(spiel, False)["fuehrung"])
        self.assertEqual(a.bilanz([dict(sieg=True, fuehrung=True), dict(sieg=False, fuehrung=True),
                                   dict(sieg=True, fuehrung=False)]), (2, 2, 1))

    def test_grenzen_und_stichprobe(self):
        form = {"a": [1]*10, "b": [1]*8+[3, 3]}
        gruppen = {"a": [("stark", 1)]*6 + [("schwach", 0)]*6}
        self.assertTrue(a.vergleich(form, gruppen, "a", "b")["passt"])
        gruppen["a"].pop()
        self.assertFalse(a.vergleich(form, gruppen, "a", "b")["genug"])
        form["b"].pop()
        self.assertIsNone(a.vergleich(form, gruppen, "a", "b"))

    def test_zeitliche_trennung(self):
        daten = a.laden()
        grenze = "2024-06-01"
        jetzt = datetime(2026, 12, 16, tzinfo=timezone.utc)
        frueh, _ = a.untersuchen([x for x in daten if x["anstoss"][:10] < grenze], jetzt)
        alle, _ = a.untersuchen(daten[::-1], jetzt)
        self.assertGreater(len(frueh), 0)
        self.assertEqual(frueh, alle[:len(frueh)])

    def test_vorabtipps(self):
        jetzt = datetime(2026, 12, 16, tzinfo=timezone.utc)
        spiel = dict(id="1", zeit=jetzt+timedelta(days=1), passt=True, ort="Auswärts")
        h = {}
        a.fortschreiben(h, [spiel], [], jetzt)
        archiv = h["aussenseiter"]["1"]
        ende = dict(id="1", anstoss=spiel["zeit"].isoformat(), h="2", g="2", folge="GGHH")
        a.fortschreiben(h, [], [ende], jetzt)
        self.assertNotIn("sieg", archiv)
        a.fortschreiben(h, [], [ende], jetzt+timedelta(days=2))
        self.assertTrue(archiv["fuehrung"])
        self.assertFalse(archiv["sieg"])

    def test_quelle_ausgefallen(self):
        with patch("urllib.request.urlopen", side_effect=TimeoutError()), patch.object(a, "speichern") as speichern:
            with patch("builtins.print"):
                a.aktualisieren()
            speichern.assert_not_called()
