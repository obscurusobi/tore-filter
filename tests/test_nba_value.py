import unittest
from datetime import datetime, timedelta, timezone
from nba_value import sichern


class ValueTest(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2027,1,1,tzinfo=timezone.utc)
        self.b="Tipico DE"
        self.h=dict(tipps=[],einsatz=dict(stand=self.now.isoformat()))
        for markt,q,p in [("Über",2,55),("Unter",1.8,45)]:
            self.h["tipps"].append(dict(id="1",spiel="s",team="A",teams=["A","B"],name="Test",
                zeit=(self.now+timedelta(hours=1)).isoformat(),linie=13.5,markt=markt,
                matchup=dict(wert=p),kurse={self.b:q},pulse={self.b:[[self.now.isoformat(),q]]}))

    def test_verlauf(self):
        sichern(self.h,self.now)
        a=self.h["valueArchiv"]["s|1"]
        self.assertAlmostEqual(a["marktwert"],100*1.8/3.8)
        self.assertEqual(a["ev"],10)
        self.assertNotIn("letzteQuote",a)
        t=self.h["tipps"][0]
        for minute,preis in [(10,2),(20,1.7),(61,1.5)]:
            nun=self.now+timedelta(minutes=minute)
            t["pulseZeit"]={self.b:nun.isoformat()}
            t["kurse"][self.b]=preis
            t["pulse"][self.b].append([nun.isoformat(),preis])
            sichern(self.h,nun)
            self.assertEqual(a["letzteQuote"],2 if minute==10 else 1.7)
            self.assertEqual(a["quote"],2)

    def test_linie(self):
        sichern(self.h,self.now)
        nun=self.now+timedelta(minutes=30)
        for t in self.h["tipps"]:
            t["linie"]=14.5
            t["pulseZeit"]={self.b:nun.isoformat()}
        sichern(self.h,nun)
        self.assertNotIn("letzteQuote",self.h["valueArchiv"]["s|1"])
        self.assertEqual(self.h["valueArchiv"]["s|1"]["linie"],13.5)

    def test_ohne_gegenquote(self):
        self.h["tipps"].pop()
        sichern(self.h,self.now)
        self.assertFalse(self.h["valueLive"])

    def test_strategie_a_getrennt(self):
        sichern(self.h,self.now)
        self.assertFalse(self.h["valueA"])
        t=self.h["tipps"][1]
        t["matchup"].update(wert=55,punkte=12.825)
        t["kurse"][self.b]=2
        t["pulse"][self.b][0][1]=2
        sichern(self.h,self.now)
        a=self.h["valueA"]["s|1"]
        self.assertEqual(a["markt"],"Unter")
        self.assertEqual(self.h["valueArchiv"]["s|1"]["markt"],"Über")
        t["matchup"]["punkte"]=13
        t["pulseZeit"]={self.b:(self.now+timedelta(minutes=10)).isoformat()}
        sichern(self.h,self.now+timedelta(minutes=10))
        self.assertEqual(a["letzteQuote"],2)
        self.assertEqual(a["prognose"],12.825)
        t["wert"]=11
        sichern(self.h,self.now+timedelta(hours=2))
        self.assertEqual(a["wert"],11)

    def test_grenzen_a(self):
        from nba_value import strategie_a
        for q in (1.90,2.50,1.89,2.51):
            x=dict(markt="Unter",linie=20,ev=5,quote=q)
            self.assertEqual(strategie_a(x,19),q in (1.90,2.50))
            self.assertFalse(strategie_a(x,19.01))
            self.assertFalse(strategie_a(dict(x,ev=4.99),19))

    def test_bc_grenzen(self):
        from nba_value import strategien_bc
        z=dict(n=3,fehler=3)
        m=dict(defense=115,liga=114)
        for q in (1.50,2.50):
            self.assertEqual(strategien_bc(q,20,z,m),["B","C"])
        self.assertEqual(strategien_bc(2.51,20,z,m),["C"])
        self.assertEqual(strategien_bc(2,19.99,z,m),["C"])
        self.assertEqual(strategien_bc(2,20,z,{}),["C"])
        self.assertEqual(strategien_bc(2,20,dict(z,fehler=3.01),m),["B"])
        self.assertFalse(strategien_bc(2,0,z,m))
        self.assertFalse(strategien_bc(2,20,dict(z,n=2),m))

    def test_bc_eigenes_signal(self):
        from unittest.mock import patch
        t=self.h["tipps"][0]
        t["matchup"].update(defense=115,liga=114)
        with patch("nba_fehler.vergleich",return_value=dict(n=4,fehler=2,wert=55)) as modell:
            sichern(self.h,self.now)
            self.assertFalse(self.h["valueB"])
            modell.return_value=dict(n=4,fehler=2,wert=65)
            sichern(self.h,self.now+timedelta(minutes=1))
            self.assertEqual(self.h["valueB"]["s|1"]["modell"],65)
            self.assertEqual(self.h["valueC"]["s|1"]["modell"],55)
            t["wert"]=18
            sichern(self.h,self.now+timedelta(hours=2))
            for k in ("valueB","valueC"):
                self.assertEqual(self.h[k]["s|1"]["wert"],18)

    def test_heatmap(self):
        from nba_value import heat_tipps
        from unittest.mock import patch
        x=dict(markt="Über",quote=2,modell=60,marktwert=50,analyse=dict(wert=55))
        with patch("nba_value.wurfprofil",return_value=(2.5,30)):
            self.assertEqual([y["heat"] for y in heat_tipps({},x,{})],["A","B"])
            x.pop("analyse")
            self.assertEqual([y["heat"] for y in heat_tipps({},x,{})],["A","B","C"])
        with patch("nba_value.wurfprofil",return_value=(2.49,30)):
            self.assertFalse(list(heat_tipps({},x,{})))

    def test_getrennte_heatmap(self):
        from unittest.mock import patch
        t=self.h["tipps"][0]
        t["matchup"]["wert"]=70
        with patch("nba_value.wurfprofil",return_value=(4,31)):
            sichern(self.h,self.now)
            t["wert"]=20
            sichern(self.h,self.now+timedelta(hours=2))
            for k in "ABC":
                self.assertEqual(self.h["heat"+k]["s|1"]["wert"],20)

    def test_heat_def(self):
        from unittest.mock import patch
        from nba_value import heat_tipps
        x=dict(markt="Über",quote=2,modell=60,marktwert=50,marge=8)
        a=dict(zone=1,duell=2,id="42")
        def codes(v):
            with patch("nba_value.wurfprofil",return_value=(v,30)):
                return [y["heat"] for y in heat_tipps({},x,{},dict(duellTest=a)) if y["heat"] in "DEF"]
        with patch("nba_duell.prognose",return_value=60) as p:
            self.assertEqual(codes(7.5),list("DEF"))
            self.assertEqual([c.args[2] for c in p.call_args_list],[3,1])
            self.assertEqual(codes(5),list("EF"))
            self.assertEqual(codes(2.5),["F"])
            del a["id"]
            self.assertEqual(codes(8),list("EF"))
            x["marge"]=8.01
            self.assertEqual(codes(8),[])

    def test_minuten_signale(self):
        from unittest.mock import patch
        over, under = self.h["tipps"]
        for t in (over,under):
            t["matchup"].update(wert=60,punkte=12,defense=115,liga=110)
            t["minutenTest"]=dict(start=40,minuten=25,streu=5,punkte=12.5,
                chancen=[57,58,59],korrektur=dict(wert=60,n=3,fehler=4))
            t["kurse"][self.b]=2
            t["pulse"][self.b][0][1]=2
        over["duellTest"]=dict(id="2",zone=1,duell=1)
        with patch("nba_value.wurfprofil",return_value=(8,33)),patch("nba_duell.prognose",return_value=60):
            sichern(self.h,self.now)
            for k,markt,p in [("G","Über",57),("H","Unter",57),("I","Über",58)]:
                x=self.h["heat"+k]["s|1"]
                self.assertEqual((x["markt"],x["modell"]),(markt,p))
            for t in (over,under):
                t["minutenTest"]["start"]=39
                t["wert"]=11
            sichern(self.h,self.now+timedelta(minutes=1))
            self.assertFalse(any(x["heat"] in "GHI" for x in self.h["heatLive"]))
            sichern(self.h,self.now+timedelta(hours=2))
            for k in "GHI":
                self.assertEqual(self.h["heat"+k]["s|1"]["wert"],11)

    def test_offensive_getrennt(self):
        from unittest.mock import patch
        t=self.h["tipps"][0]
        t["matchup"]["wert"]=70
        t["duellTest"]=dict(id="2",zone=1,duell=1)
        a=t["minutenTest"]=dict(start=39,minuten=25,streu=5,punkte=14,
            chancen=[55,56,57],verlauf=dict(chancen=[51,60,53],punkte=[13,16,15]))
        with patch("nba_value.wurfprofil",return_value=(8,33)),patch("nba_duell.prognose",return_value=60):
            sichern(self.h,self.now)
            self.assertEqual(self.h["heatJ"]["s|1"]["modell"],60)
            self.assertFalse(self.h["heatK"])
            a["start"]=40
            a["verlauf"]["chancen"][1]=55
            sichern(self.h,self.now)
            self.assertFalse(self.h["heatK"])
            a["verlauf"]["chancen"][1]=61
            sichern(self.h,self.now)
            self.assertEqual(self.h["heatK"]["s|1"]["modell"],61)
            self.assertEqual(self.h["heatJ"]["s|1"]["modell"],60)
            t["wert"]=16
            sichern(self.h,self.now+timedelta(hours=2))
            for k in "JK":
                self.assertEqual(self.h["heat"+k]["s|1"]["wert"],16)

    def test_stil_und_modellwahl(self):
        from unittest.mock import patch
        t=self.h["tipps"][0]
        t["matchup"].update(wert=65,punkte=14)
        t["duellTest"]=dict(id="2",zone=1,duell=1,stil=dict(delta=[-.25,0,-.125],chancen=[65,61,62]))
        t["minutenTest"]=dict(start=39,minuten=25,streu=5,punkte=14,
            chancen=[60,56,57],verlauf=dict(chancen=[51,60,53],punkte=[13,16,15]))
        with patch("nba_value.wurfprofil",return_value=(8,33)),patch("nba_duell.prognose",return_value=60):
            sichern(self.h,self.now)
            for k,p in zip("LMN",[60,65,62]):
                self.assertEqual(self.h["heat"+k]["s|1"]["modell"],p)
            self.assertFalse(any(x["heat"].isdigit() for x in self.h["heatLive"]))
            t["wert"]=16
            sichern(self.h,self.now+timedelta(hours=2))
            for k in "LMN1":
                self.assertEqual(self.h["heat"+k]["s|1"]["wert"],16)

    def test_blockwechsel(self):
        from nba_value import modellwahl
        heat={str(i):{} for i in range(10)}
        heat["7"]["a"]=dict(zeit="2027-01-01T22:00:00Z",wert=12,linie=10,markt="Über",quote=2)
        plan={f"2027-01-0{i}":"1" for i in range(1,4)}
        self.assertEqual(modellwahl(heat,plan,"2027-01-04"),"1")
        plan["2027-01-04"]="1"
        self.assertEqual(modellwahl(heat,plan,"2027-01-05"),"7")

    def test_alternativen_bleiben(self):
        from nba_value import alternativen_sichern
        t=self.h["tipps"][0]
        x=dict(t,quote=2,modell=55,kurszeit=self.now.isoformat(),strategieA=True,buch=self.b)
        self.h.update(valueLive=[x],fehlerLive=[dict(x,strategienBC=["B"],modell=61)],
                      heatLive=[dict(x,heat="D",modell=60)])
        t["bestfilter"]="Eng"
        self.assertTrue(alternativen_sichern(self.h,self.now))
        self.assertFalse(self.h["alternativenArchiv"])
        del t["bestfilter"]
        self.assertTrue(alternativen_sichern(self.h,self.now))
        eintrag,=self.h["alternativenArchiv"].values()
        self.assertEqual(eintrag["signale"],dict(valueA=55,valueB=61,heatD=60))
        x["quote"]=2.2
        self.assertFalse(alternativen_sichern(self.h,self.now))
        t.update(wert=15,bestfilter="Eng")
        sichern(self.h,self.now+timedelta(hours=2))
        self.assertEqual((eintrag["quote"],eintrag["wert"]),(2,15))

    def test_alternativ_varianten(self):
        from nba_value import alternativ_varianten
        t=dict(minutenTest=dict(start=40),duellTest=dict(stil=dict(chancen=[48,51,55])))
        x=dict(modell=54,quote=2,signale={"valueB":54})
        self.assertEqual(alternativ_varianten(t,x),{"C":51})
        x["signale"]["heatB"]=62
        self.assertEqual(alternativ_varianten(t,x),{"A":54,"B":55,"C":51})
        t["minutenTest"]["start"]=39.9
        self.assertEqual(alternativ_varianten(t,x),{"A":54})
        t["minutenTest"]["start"]=40
        t["duellTest"]["stil"]["chancen"]=[50,50,48]
        self.assertEqual(alternativ_varianten(t,x),{"A":54})

    def test_mehrfach(self):
        from nba_value import mehrfach_wahl,alternativen_sichern
        self.assertEqual(set(mehrfach_wahl({},'2027-01-01')),{'valueB','heatI'})
        t=self.h["tipps"][0]
        t["bestfilter"]="Eng"
        x=dict(t,quote=2,modell=60,kurszeit=self.now.isoformat(),buch=self.b,ev=20)
        self.h.update(fehlerLive=[dict(x,strategienBC=['B'])],heatLive=[dict(x,heat=k) for k in 'IGJND'])
        alternativen_sichern(self.h,self.now)
        self.assertFalse(self.h["alternativenArchiv"])
        t["wert"]=15
        sichern(self.h,self.now+timedelta(hours=2))
        for k in "ABCD":
            self.assertEqual([x.get("wert") for x in self.h["multi"+k].values()],[15])

    def test_mehrfach_ohne_besttag(self):
        from nba_value import mehrfach_wahl
        from unittest.mock import patch
        codes=["heatD","heatJ","heatN"]
        daten=[(codes,500,"2026-12-01")]*49
        with patch("json.loads",return_value=daten):
            def wahl():
                return mehrfach_wahl({},"2027-01-01",True)
            self.assertEqual(wahl(),[])
            daten.append((codes,500,"2027-01-01"))
            self.assertEqual(wahl(),[])
            daten.append((codes,-500,"2026-12-02"))
            self.assertEqual(wahl(),[])
            daten.extend([(codes,500,"2026-12-03")]*2)
            self.assertEqual(wahl(),codes)
