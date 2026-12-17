"""Chronologischer Test der Live-Regeln mit einem festen, lokalen Ligaarchiv."""
import csv
import json
from collections import defaultdict
from datetime import date, timedelta
from itertools import groupby
from pathlib import Path

import filterlogik

ARCHIV = Path(__file__).with_name("data") / "backtest.csv"
LIGEN = {"de": "Bundesliga", "en": "Premier League", "es": "La Liga",
         "it": "Serie A", "fr": "Ligue 1"}
ARTEN = ("Über 1,5", "Über 2,5", "Team · Standard", "Team · Streng",
         "Unter 3,5", "Unter 2,5", "Unter 1,5")


def laden():
    with ARCHIV.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def partie(r):
    # Gleiche Datenform wie bei football-data, mit ligaweit eindeutigen Teamnamen.
    return {"utcDate": r["datum"], "status": "FINISHED",
            "homeTeam": {"id": r["heim"], "name": r["heim"]},
            "awayTeam": {"id": r["gast"], "name": r["gast"]},
            "score": {"fullTime": {"home": int(r["tore_heim"]), "away": int(r["tore_gast"])}}}


def zeitreihe(zeilen, ab):
    """Erst nach Prüfung des gesamten Tages dürfen dessen Resultate in die Form eingehen."""
    teams, paare = defaultdict(list), defaultdict(list)
    for tag, gruppe in groupby(sorted(zeilen, key=lambda x: x["datum"]), key=lambda x: x["datum"]):
        spiele = list(gruppe)
        start = (date.fromisoformat(tag) - timedelta(days=365)).isoformat()
        for r in spiele:
            if r["saison"] < ab:
                continue
            liga, heim, gast = r["liga"], r["heim"], r["gast"]
            a, b = ([m for m in teams[liga, name][-100:] if m["utcDate"] >= start] for name in (heim, gast))
            yield r, a, b, paare[liga, frozenset((heim, gast))][-10:]
        for r in spiele:
            liga, heim, gast = r["liga"], r["heim"], r["gast"]
            m = partie(r)
            teams[liga, heim].append(m)
            teams[liga, gast].append(m)
            paare[liga, frozenset((heim, gast))].append(m)


def berechnen(zeilen, form, h2h, auswahl, ab="2023-24"):
    """Je Filter: Treffer, Tipps, Treffer ohne Filter, auswertbare Vergleichsfälle."""
    gruppen = {}
    for r, historie_a, historie_b, duelle in zeitreihe(zeilen, ab):
        gruppe = gruppen.setdefault((r["saison"], r["liga"]), {
            "saison": r["saison"].replace("-", "/"), "liga": LIGEN[r["liga"]],
            "spiele": 0, "form": 0, "duelle": 0, "werte": [[0]*4 for _ in ARTEN], "auswahl": []})
        gruppe["spiele"] += 1
        a = form(historie_a, r["heim"], r["gast"])
        b = form(historie_b, r["gast"], r["heim"])
        if not a or not b:
            continue
        gruppe["form"] += 1
        d = h2h(duelle)
        if d:
            gruppe["duelle"] += 1
        ueber, kandidat, tipps = auswahl(a, b, d)
        ergebnis = [int(r["tore_heim"]), int(r["tore_gast"])]

        def zaehle(i, gewaehlt, getroffen, seite=""):
            werte = gruppe["werte"][i]
            werte[2] += int(getroffen)
            werte[3] += 1
            if gewaehlt:
                werte[0] += int(getroffen)
                werte[1] += 1
                gruppe["auswahl"].append([i, r["datum"], r["heim"], r["gast"], *ergebnis, seite, getroffen])

        if d:
            zaehle(0, ueber, sum(ergebnis) >= 2)
            zaehle(1, kandidat, sum(ergebnis) >= 3)
            for i, key in enumerate(("3.5", "2.5", "1.5"), 4):
                zaehle(i, key in tipps, filterlogik.getroffen(key, ergebnis))
        for seite in ("heim", "gast"):
            for i, stufe in enumerate(("Standard", "Streng"), 2):
                zaehle(i, tipps.get(seite) == stufe, filterlogik.getroffen(seite, ergebnis), seite)
    return list(gruppen.values())


def ansicht(gruppen):
    daten = json.dumps([ARTEN, gruppen], ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return VORLAGE.replace("DATEN_JSON", daten)


VORLAGE = """
<details id="backtest">
<summary><span>Historischer Filtertest <small>2023/24 bis 2025/26 · 5 Ligen</small></span><b>Öffnen</b></summary>
<p>Wie oft traf die Auswahl im Vergleich zu allen auswertbaren Spielen?</p>
<div class="filter"><select aria-label="Testliga" id="bt-liga"><option value="">Alle Ligen</option></select>
<select aria-label="Testsaison" id="bt-saison"><option value="">Alle Spielzeiten</option></select></div>
<p class="leise" id="bt-umfang"></p>
<p class="leise">Heller Balken = Filter, blaue Marke = Vergleich ohne Filter. Zeilen für Einzelspiele öffnen.</p>
<div id="bt-werte"></div>
<p class="leise">Der Vergleich nutzt dieselben Datenvoraussetzungen wie der jeweilige Filter.
Bei Mannschaftstoren zählt jede Teamseite einzeln, die strengste passende Stufe zählt einmal.
Die übrigen Filter benötigen zusätzlich direkte Duelle. Ein Spiel kann mehrere Linien erfüllen.</p>
<p class="leise">Nur Ligaspiele aus dem Archiv, keine Pokale. Die Form nutzt die letzten fünf Spiele innerhalb
eines Jahres ohne direkte Duelle. Bis zu zehn frühere Duelle ab 2021/22 fließen separat ein.
Elf fehlende Endstände sind ausgeschlossen. Weniger als 50 Tipps sind als kleine Stichprobe markiert.
Keine historischen Quoten oder Gewinne. Getrennt von den vorab gespeicherten Tipps.</p>
<p class="leise">Quelle · <a class="hit" href="https://github.com/openfootball/football.json/tree/254520874b77d916d77ce64888e7889963b4efc6">OpenFootball</a></p>
</details>
<script>
(()=>{
const [arten,daten]=DATEN_JSON;
const wurzel=document.getElementById('backtest'),liga=document.getElementById('bt-liga'),saison=document.getElementById('bt-saison');
wurzel.addEventListener('toggle',()=>wurzel.querySelector('summary b').textContent=wurzel.open?'Schließen':'Öffnen');
for(const [feld,key] of [[liga,'liga'],[saison,'saison']]){
  for(const name of [...new Set(daten.map(x=>x[key]))].sort())feld.add(new Option(name,name));
  feld.onchange=anzeigen;
}
const prozent=(k,n)=>n?(100*k/n).toFixed(1).replace('.',',')+' %':'–';
function anzeigen(){
 const gruppen=daten.filter(g=>(!liga.value||g.liga===liga.value)&&(!saison.value||g.saison===saison.value));
 const summe=f=>gruppen.reduce((s,g)=>s+f(g),0);
 document.getElementById('bt-umfang').textContent=summe(g=>g.spiele)+' Spiele · '+summe(g=>g.form)+' mit Formdaten · '+summe(g=>g.duelle)+' davon mit direkten Duellen';
 const liste=document.getElementById('bt-werte');liste.replaceChildren();
 arten.forEach((art,i)=>{
   const [k,n,v,m]=[0,1,2,3].map(j=>summe(g=>g.werte[i][j]));
   const box=document.createElement('div');box.style.paddingBottom='12px';
   const diff=n&&m?100*(k/n-v/m):null;
   const abstand=diff===null?'':(' · '+(diff>0?'+':'')+diff.toFixed(1).replace('.',',')+' Prozentpunkte');
   box.innerHTML='<details><summary><span class="teams">'+art+'<small>'+k+' von '+n+' getroffen'+(n>0&&n<50?' · kleine Stichprobe':'')+'</small></span><b class="quote">'+prozent(k,n)+'</b></summary></details>'+
    '<div class="balken" style="position:relative;margin:0 0 9px"><i style="background:var(--chart-1);width:'+(n?100*k/n:0)+'%"></i>'+
    (m?'<i style="position:absolute;top:-3px;height:11px;width:3px;left:'+100*v/m+'%;background:var(--chart-2)"></i>':'')+'</div>'+
    '<p class="leise">Ohne Filter '+prozent(v,m)+' ('+v+'/'+m+')'+abstand+'</p>';
   liste.append(box);
   const detail=box.querySelector('details');
   detail.ontoggle=()=>{
     if(!detail.open||detail.querySelector('ul'))return;
     if(!n){detail.append('Keine passenden Tipps.');detail.ontoggle=null;return;}
     const ul=document.createElement('ul');ul.style.cssText='max-height:300px;overflow:auto';
     const spiele=gruppen.flatMap(g=>g.auswahl).filter(x=>x[0]===i).sort((a,b)=>b[1].localeCompare(a[1]));
     for(const x of spiele){
       const li=document.createElement('li');
       li.textContent=(x[7]?'✓ ':'✗ ')+x[1].split('-').reverse().join('.')+' · '+x[2]+' – '+x[3]+' '+x[4]+':'+x[5]+(x[6]?' · '+(x[6]==='heim'?x[2]:x[3]):'');
       ul.append(li);
     }
     detail.append(ul);
   };
 });
}
anzeigen();
})();
</script>
"""
