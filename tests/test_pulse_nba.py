import unittest
from datetime import datetime, timedelta, timezone
import nba
import pulse_nba as pulse


class PulseTest(unittest.TestCase):
    def test_preise(self):
        jetzt = datetime(2026,12,31,22,tzinfo=timezone.utc)
        s = dict(teams=["OKC","MIA"],zeit=(jetzt+timedelta(hours=2)).isoformat(),linien=[])
        p = dict(name="Aday Mara",team="OKC",tage=[["2026-12-30","OKC","MIA",14,1,1,1,1]])
        h = dict(gesamt={"s":s},spieler={"1":p},tipps=[])
        self.assertTrue(pulse.faellig(h,jetzt))
        h["pulsePlan"]=dict(tag=pulse.tag(jetzt),stand=jetzt.isoformat(),anzahl=7)
        self.assertFalse(pulse.faellig(h,jetzt+timedelta(minutes=45)))

        def buch(name,spieler,q):
            markt=dict(isActive=True,canonicalMarket="PLAYER_POINTS",period="FULL_TIME",
                       line=13.5,moreInfo=dict(player=spieler),selections=[
                       dict(isActive=True,canonicalOutcome="OVER",odds=q),
                       dict(isActive=True,suspended=True,canonicalOutcome="UNDER",odds=2)])
            return pulse.angebote(dict(markets=[markt]),name)
        a=buch("Winamax DE","Aday Mara",2.1)
        b=buch("Tipico DE","Aday Mara Gomez",1.9)
        pulse.einbauen(h,"s",[a,b],jetzt,nba)
        t,=h["tipps"]
        self.assertEqual(t["kurse"],{"Winamax DE":2.1,"Tipico DE":1.9})
        pulse.einbauen(h,"s",[buch("Winamax DE","Aday Mara",2)],jetzt+timedelta(minutes=30),nba)
        self.assertEqual([x[1] for x in t["pulse"]["Winamax DE"]],[2.1,2])
        self.assertEqual(t["kurse"]["Tipico DE"],1.9)
