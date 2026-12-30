from unittest import TestCase

import wettkonto as w


def spiel():
    return dict(heim="Heim", gast="Gast", anstoss="2026-12-10T12:00:00Z",
                ergebnis=[1, 1], quote=1.5, quote25=2, kandidat25=False)


class Konto(TestCase):
    def test_altbestand_und_auswahl(self):
        s = spiel()
        daten = w.konten({"spiele": {"1": s}})
        self.assertNotIn("Über 2,5 · Altbestand", daten)
        self.assertEqual(daten["Über 1,5 · Ersttipps"], [])
        self.assertTrue(daten["Über 1,5 · Altbestand"][0]["sieg"])
        s.update(kandidat25=True, heim="</script>")
        self.assertFalse(w.konten({"spiele": {"1": s}})["Über 2,5 · Altbestand"][0]["sieg"])
        self.assertNotIn('"</script>', w.ansicht({"spiele": {"1": s}}))

    def test_erstpreis_bleibt_unveraendert(self):
        s = spiel()
        quelle = dict(abruf="2026-12-10T10:59:00Z", linie=2.5, anbieter="winamax.de", fixtureId="op")
        t = dict(zeit="2026-12-10T11:00:00Z", preis=1.75, quelle=quelle, fixtureId="op", anstoss=s["anstoss"])
        s.update(erste_tipps={"quote25": t}, fixtureId="op")
        def eintrag():
            return w.konten({"spiele": {"1": s}})["Über 2,5 · Ersttipps"][0]
        self.assertEqual(eintrag()["quote"], "1.75")
        self.assertEqual(eintrag()["status"], "abgerechnet")
        t["preis"] = None
        self.assertEqual(eintrag()["status"], "ohne Quote")
        t["preis"] = 1.75
        for feld, wert in (("anbieter", "winamax.fr"), ("fixtureId", "falsch"), ("linie", 1.5),
                           ("abruf", s["anstoss"])):
            t["quelle"] = dict(quelle, **{feld: wert})
            self.assertEqual(eintrag()["status"], "unklar")
        t.update(quelle=quelle, zeit=s["anstoss"])
        self.assertEqual(eintrag()["status"], "unklar")

    def test_status(self):
        s = spiel()
        for wert in (None, float("nan"), 1, -3, "Infinity"):
            self.assertEqual(w.buchung([(s, 2)], wert, "Test")["status"], "ohne Quote")
        s.update(ergebnis=None)
        self.assertEqual(w.buchung([(s, 2)], 2, "Test")["status"], "offen")
        s.update(ausgefallen=True)
        self.assertEqual(w.buchung([(s, 2)], 2, "Test")["status"], "entfallen")

    def test_kombi_zaehlt_einmal(self):
        a,b = spiel(),spiel()
        b.update(anstoss="2026-12-10T15:00:00Z", ergebnis=None)
        k = dict(art="Gemischt", stand="2026-12-09T12:00:00Z", quote="3.00",
                 tipps=[dict(id="1", grenze=3, anstoss=a["anstoss"]),
                        dict(id="2", grenze=2, anstoss=b["anstoss"])])
        def scheine():
            return w.konten(dict(spiele={"1": a,"2": b}, kombis={"x": k}))["2er-Kombi · Gemischt"]
        self.assertEqual(scheine()[0]["status"], "offen")
        b.update(ergebnis=[3,0])
        self.assertEqual(len(scheine()), 1)
        self.assertFalse(scheine()[0]["sieg"])
        self.assertEqual(scheine()[0]["zeit"], "2026-12-10T15:00:00+00:00")
        a.update(ergebnis=[2,2])
        self.assertTrue(scheine()[0]["sieg"])
        k["stand"] = a["anstoss"]
        self.assertEqual(scheine()[0]["status"], "unklar")

    def test_vorsprung_getrennte_datenbasis(self):
        import vorsprung
        historisch, modell = vorsprung.vergleich().values()
        self.assertEqual(len(historisch), sum(x["zeit"].startswith("2026-") for x in modell))
        self.assertGreaterEqual(sum(x["status"] == "abgerechnet" for x in historisch), 10)
        self.assertTrue(any(x["zwei"] and not x["sieg"] for x in modell))
        self.assertTrue(all("quote" not in x for x in modell))
        self.assertTrue(all(float(x["quote"]) > 1 for x in historisch if x["status"] == "abgerechnet"))
        self.assertTrue(all(x["zeit"] in {m["zeit"] for m in modell} for x in historisch))

    def test_siegquote_vor_anstoss(self):
        from vorsprung import mit_quote
        z = dict(zeit="2026-12-10T12:00:00Z")
        s = dict(anstoss=z["zeit"], grenze=z["zeit"], status="aktiv",
                 quote=dict(zeit="2026-12-10T11:59:00Z", preis=3.1))
        self.assertEqual(mit_quote(z, s)["quote"], "3.1")
        self.assertEqual(mit_quote(z, {})["status"], "ohne Quote")
        self.assertEqual(mit_quote(z, dict(s, status="inaktiv"))["status"], "ohne Quote")
        for aenderung in (dict(anstoss=None), dict(grenze=s["quote"]["zeit"]),
                          dict(quote=dict(s["quote"], preis=1))):
            self.assertEqual(mit_quote(z, {**s, **aenderung})["status"], "unklar")

    def test_heimtest_einfrieren(self):
        import vorsprung as v
        from unittest.mock import patch
        h = {}
        m = dict(id="1", anstoss="2027-01-02T12:00:00Z", h="", g="", folge="")
        x = dict(id="1", heimfilter=True, merkmale={"heim5": 8, "gast5": 6}, team="A", favorit="B", schnitt=1.5, abstand=.4)
        with patch.object(v.a, "LIGEN", {"bl3": ("Liga", 380, 2024)}), patch.object(
                v.a, "laden", return_value=[m]), patch.object(v.tv, "analysieren", return_value=([], [x])):
            t = w.zeit("2027-01-01T10:00:00Z")
            neu = v.vormerken(h, 4, t)
            neu[0].update(quote=3, preiszeit=t.isoformat())
            x["merkmale"]["heim5"] = 0
            self.assertEqual(v.zukunft(h)[0]["merkmale"]["heim5"], 8)
            x["schnitt"] = 2
            self.assertFalse(v.vormerken(h, 4, t))
            self.assertEqual(v.zukunft(h)[0]["schnitt"], 1.5)
            self.assertEqual(v.zukunft(h)[0]["status"], "offen")
            m.update(h="2", g="2", folge="HHGG", minuten="?")
            z = v.zukunft(h)[0]
            self.assertTrue(z["zwei"] and not z["sieg"])
            self.assertEqual(z["status"], "abgerechnet")
            m["anstoss"] = "2027-01-03T12:00:00Z"
            self.assertEqual(v.zukunft(h)[0]["status"], "unklar")
