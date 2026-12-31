// Die Auswahl darf weder das Ergebnis noch dessen Verfügbarkeit verwenden.
function einzelwahl(liste,m){
 const auswahl=new Map()
 for(const t of liste){
  if(!m.wahl(t))continue
  const key=schluessel(t),alt=auswahl.get(key)
  const rang=x=>Math.round((m.wert(x)-100/quote(x))*10)/10
  const kennung=x=>x.markt+'|'+x.linie
  if(!alt||rang(t)>rang(alt)||(rang(t)===rang(alt)&&kennung(t)<kennung(alt)))auswahl.set(key,t)
 }
 return [...auswahl.values()]
}

function zusammen(liste,key){
 const gruppen=new Map()
 for(const t of liste){
  const k=key(t)
  if(!gruppen.has(k))gruppen.set(k,[])
  gruppen.get(k).push(t)
 }
 return [...gruppen.values()]
}

function tagesIntervall(tage){
 if(tage.length<20)return null
 // Dieselben Zufallsziehungen bei jedem Seitenaufruf.
 let seed=7331
 const werte=[]
 for(let i=0;i<2000;i++){
  let netto=0,einsatz=0
  for(let j=0;j<tage.length;j++){
   seed=(Math.imul(seed,1664525)+1013904223)>>>0
   const tag=tage[Math.floor(seed/4294967296*tage.length)]
   netto+=tag.netto
   einsatz+=tag.einsatz
  }
  werte.push(100*netto/einsatz)
 }
 werte.sort((a,b)=>a-b)
 return [werte[49],werte[1949]]
}

const tagFormat=new Intl.DateTimeFormat('sv-SE',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit'})
const spieltag=t=>tagFormat.format(new Date(t.zeit))
const proz=x=>zahl(x)+' %'
function validiere(liste,m){
 const auswahl=einzelwahl(liste,m)
 const fertig=auswahl.filter(t=>Number.isFinite(t.wert))
 const bilanz=gewinnbilanz(fertig)
 // map übergibt den Index als zweites Argument. Der Einsatz bleibt für jede Gruppe 100 Cent.
 const tage=zusammen(fertig,spieltag).map(gruppe=>gewinnbilanz(gruppe,100))
 const spiele=zusammen(fertig,t=>t.spiel).map(gruppe=>gewinnbilanz(gruppe,100))
 const spieler=zusammen(fertig,t=>t.id).map(gruppe=>gewinnbilanz(gruppe,100))
 const intervall=tagesIntervall(tage)
 function ohneBeste(gruppen){
  return gruppen.length<2?'–':euro(bilanz.netto-Math.max(...gruppen.map(g=>g.netto)))
 }
 return {fertig,offen:auswahl.length-fertig.length,spiele:spiele.length,spieler:spieler.length,
  tage:tage.length,positiv:tage.filter(x=>x.netto>0).length,
  netto:fertig.length?euro(bilanz.netto):'–',
  roi:fertig.length?proz(100*bilanz.netto/bilanz.einsatz):'–',
  treffer:fertig.length?proz(100*fertig.filter(getroffen).length/fertig.length):'–',
  ohneSpiel:ohneBeste(spiele),ohneSpieler:ohneBeste(spieler),ohneTag:ohneBeste(tage),
  intervall:intervall?intervall.map(proz).join(' bis '):'–'}
}

function pruefTabelle(titel,kopf,zeilen){
 return '<h3>'+titel+'</h3><table><thead><tr>'+kopf.map(x=>'<th scope="col">'+x+'</th>').join('')+
 '</tr></thead><tbody>'+zeilen.map(([label,...werte])=>'<tr><th scope="row">'+label+'</th>'+
 werte.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table>'
}

function validierung(liste){
 const daten=liste.filter(trio)
 const alle=daten.filter(t=>Number.isFinite(t.wert))
 const bilanzen=methoden.map(m=>validiere(daten,m))
 const z=(titel,key)=>[titel,...bilanzen.map(x=>x[key])]
 const tage=new Set(alle.map(spieltag)).size
 el('einzelbilanz').innerHTML=pruefTabelle('Nur eine Wette pro Spieler und Spiel',['Je 1 €',...methoden.map(m=>m.name)],[
  ['Abgerechnet',...bilanzen.map(x=>x.fertig.length)],z('Offen','offen'),z('Spieler','spieler'),z('Spiele','spiele'),z('Spieltage','tage'),
  z('Trefferquote','treffer'),z('Nettogewinn','netto'),z('Rendite','roi'),z('95 % Bereich','intervall'),
  z('Positive Tage','positiv'),z('Ohne bestes Spiel','ohneSpiel'),z('Ohne besten Spieler','ohneSpieler'),z('Ohne besten Tag','ohneTag')])
 el('unsicherheit').textContent=!tage?'Noch keine Ergebnisse. Die Auswahl steht bereits fest, auch wenn ein Ergebnis fehlt.':
  tage<20?'Ausgewertete NBA-Spieltage: '+tage+'. Ein langfristiger Vorteil lässt sich daraus noch nicht ableiten.':
  'Auch ein positiver Zeitraum garantiert keine künftigen Gewinne. Ein Bereich über null ist ein Hinweis, kein Beweis.'
 const i=el('pruefmethode').selectedIndex,m=methoden[i],einzeln=bilanzen[i].fertig
 const profil={name:'Gegnerprofil',wahl:t=>t.matchup.auffaellig,wert:t=>t.matchup.wert}
 const mitProfil=einzelwahl(daten.filter(t=>Number.isFinite(t.matchup?.wert)),profil)
 el('gegnerquoten').innerHTML=quotenBilanz(mitProfil.filter(t=>Number.isFinite(t.wert)),profil)
 el('quotenbilanz').innerHTML=quotenBilanz(einzeln,m)
 const kalibrierung=[]
 for(let start=0;start<100;start+=10){
  const g=alle.filter(t=>m.wert(t)>=start&&(start===90||m.wert(t)<start+10))
  if(g.length)kalibrierung.push([start===90?'90–100 %':start+'–<'+(start+10)+' %',g.length,proz(sum(g.map(m.wert))/g.length),proz(100*g.filter(getroffen).length/g.length)])
 }
 const renditen=[]
 for(const [a,b] of [[0,15],[15,20],[20,30],[30,Infinity]]){
  const g=einzeln.filter(t=>{const x=Math.round((m.wert(t)-100/quote(t))*10)/10;return x>=a&&x<b})
  if(g.length){
   const v=gewinnbilanz(g)
   renditen.push([b===Infinity?'ab 30':a===0?'unter 15':a+'–<'+b,g.length,euro(v.netto),proz(100*v.netto/v.einsatz)])
  }
 }
 el('modelltest').innerHTML=alle.length?pruefTabelle('Wie gut stimmen die Prozentwerte?',['Prognose','Linien','Ø Modell','Treffer'],kalibrierung)+
 '<p class="leise">Alle abgerechneten Vergleichslinien. Liegt der Modellwert über der Trefferquote, hat die Methode in dieser Gruppe zu hoch geschätzt.</p>'+
 (renditen.length?pruefTabelle('Lohnt sich ein größerer Abstand?',['Abstand','Wetten','Netto','Rendite'],renditen)+
 '<p class="leise">Nur Einzelwahl. Abstand in Prozentpunkten zwischen Modell und benötigter Trefferquote, aus den angezeigten Werten berechnet.</p>':'<p>Keine abgerechnete Einzelwahl.</p>'):'<p class="leise">Die Tabellen erscheinen nach den ersten Ergebnissen.</p>'
}

// Gegenquoten nur aus demselben Abruf und demselben Datenbestand zuordnen.
const gegenkurse=new WeakMap()
for(const liste of [tipps,d.ruecktest||[]]){
 const schluessel=t=>JSON.stringify([t.spiel,t.id,t.linie,t.stand,t.zeit])
 const punkte=new Map()
 for(const t of liste){
  if(t.markt==='DD'||!t.stand)continue
  const key=schluessel(t)
  if(!punkte.has(key))punkte.set(key,{})
  punkte.get(key)[t.markt]=t.kurse
 }
 for(const t of liste){
  const kurse=t.markt==='DD'?t.nein:punkte.get(schluessel(t))?.[t.markt==='Über'?'Unter':'Über']
  if(kurse)gegenkurse.set(t,kurse)
 }
}

function marktPaar(t){
 const q=quote(t),gegen=gegenkurse.get(t)
 // Bei gleicher Bestquote den ersten Anbieter mit passender Gegenseite nehmen.
 for(const [name,preis] of Object.entries(t.kurse)){
  const u=gegen?.[name]
  if(preis!==q||!Number.isFinite(u)||u<=1)continue
  const faktor=1/q+1/u
  return {name,u,marge:faktor-1,p:1/q/faktor}
 }
 return null
}

function deutschePreise(t){
 const buecher=['Winamax DE','Tipico DE']
 const beste=quote(t)
 const liste=[...new Set([...buecher,...Object.keys(t.kurse).filter(b=>t.kurse[b]===beste)])]
 return '<div class="dePreise">'+liste.map(b=>{
  const q=t.kurse[b],reihe=t.pulse?.[b]||[]
  const verlauf=reihe.map(([stand,kurs])=>new Date(stand).toLocaleTimeString('de-DE',{hour:'2-digit',minute:'2-digit'})+' · '+zahl(kurs,2))
  const trend=reihe.length>1?(q>reihe.at(-2)[1]?' ↑':' ↓'):''
  return '<div><small>'+esc(b)+'</small><br><strong '+(q===beste?'class="bestPreis"':'')+'>'+(q?zahl(q,2)+trend:'–')+'</strong>'+
   (verlauf.length?'<details><summary>Verlauf</summary>'+verlauf.join('<br>')+'</details>':'')+'</div>'
 }).join('')+'</div>'
}
function quotenKarte(t){
 const q=quote(t),p=chance(t),paar=marktPaar(t)
 const anbieter=paar?.name??Object.keys(t.kurse).find(name=>t.kurse[name]===q)
 let html='<details><summary>Quotenanalyse · benötigt '+proz(100/q)+'</summary>'+
  zeile(esc(anbieter),zahl(q,2))
 if(Number.isFinite(p)){
  html+=zeile('Rechnerisch faire Quote',p>0?zahl(100/p,2):'–')+
   zeile('Geschätzter Erwartungswert',proz(p*q-100))+
   '<small>Basis · '+(aktuellModell(t)?(t.matchup?'mit Gegnerprofil':'gewichtete Schätzung'):'bisherige Trefferhäufigkeit')+
   '. Schätzung bei Einsatz des Spielers, ohne Gebühren. Auch 100 % in der Stichprobe sind keine Garantie.</small>'
 }
 if(paar){
  html+=zeile('Gegenquote · '+(t.markt==='DD'?'Nein':t.markt==='Über'?'Unter':'Über'),zahl(paar.u,2))+
   zeile('Quotenaufschlag',proz(100*paar.marge))+zeile('Markt ohne Marge',proz(100*paar.p))+
   '<small>Beide Seiten beim selben Anbieter, proportional bereinigt.</small>'
 }else html+='<small>Zur Bestquote fehlt die Gegenquote desselben Anbieters.</small>'
 return deutschePreise(t)+html+'<small>Gespeicherte Vorabquoten · keine bestätigten Schlussquoten.</small></details>'
}

function quotenGruppen(liste){
 const grenzen=[1,1.5,1.8,2,2.5,3]
 return grenzen.map((a,i)=>{
  const b=grenzen[i+1]??Infinity
  return [b===Infinity?'ab 3,00':zahl(a,2)+'–<'+zahl(b,2),liste.filter(t=>quote(t)>=a&&quote(t)<b)]
 })
}

function quotenBilanz(liste,m){
 if(!liste.length)return '<p class="leise">Noch keine abgerechnete Einzelwahl für diese Auswahl.</p>'
 function tabelle(titel,gruppen){
  const zeilen=[]
  for(const [name,g] of gruppen){
   if(!g.length)continue
   const v=gewinnbilanz(g)
   const erwartung=sum(g.map(t=>m.wert(t)*quote(t)-100))/g.length
   zeilen.push([name,g.length,proz(100*g.filter(getroffen).length/g.length),proz(erwartung),proz(100*v.netto/v.einsatz)])
  }
  return pruefTabelle(titel,['Gruppe','Tipps','Treffer','Ø EW','Rendite'],zeilen)
 }
 const gruppen=quotenGruppen(liste)
 const maerkte=['Über','Unter','DD'].map(k=>[k==='DD'?'Double-Double':'Punkte '+k,liste.filter(t=>t.markt===k)])
 const paare=liste.filter(t=>marktPaar(t))
 let html=tabelle('Nach Quotenbereich · '+m.name,gruppen)+tabelle('Nach Wettart',maerkte)+
  '<p class="leise">Ø EW ist der durchschnittliche geschätzte Erwartungswert aus Wahrscheinlichkeit × Quote minus 1. Die Rendite zeigt das simulierte Ergebnis.</p>'+
  '<h3>Modell und Markt im Vergleich</h3><p class="leise">Passende Gegenquote zur Bestquote bei '+paare.length+' von '+liste.length+' Tipps.</p>'
 if(paare.length){
  const fehler=f=>zahl(sum(paare.map(t=>(f(t)-Number(getroffen(t)))**2))/paare.length,4)
  html+=zeile('Brier · '+m.name,fehler(t=>m.wert(t)/100))+
   zeile('Brier · Markt ohne Marge',fehler(t=>marktPaar(t).p))+
   '<p class="leise">Kleinere Werte bedeuten geringere Prognosefehler. Beide Werte verwenden dieselben Tipps mit vollständigem Quotenpaar.</p>'
 }
 return html
}

// Der fünfte Vergleich verändert die bisherige Auswahl nicht.
function kalibrierKarte(t){
 const vorab=el('bilanzfilter').selectedIndex===12&&spieltag(t)>'2026-12-20'
 const k=tab===4&&!vorab&&el('zeitraum').selectedIndex===1?t.nachgerechnet:t.kalibriert
 if(!k||tab!==4&&veraltet())return ''
 return '<details><summary>Kalibriert · '+proz(k.wert)+(k.auffaellig?' ★':'')+'</summary>'+
  zeile('Markt ohne Marge',proz(k.markt))+zeile('Modellgewicht',proz(k.gewicht))+
  zeile('Faire Quote',k.wert?zahl(100/k.wert,2):'–')+
  zeile('Erwartungswert',proz(k.wert*quote(t)-100))+
  '<small>'+(k.stand?'Vorab gespeichert · '+datum(k.stand):'Rückrechnung')+' · '+k.n+' frühere Einzelwetten zur Anpassung</small></details>'
}

function fuenferTest(liste,rueckblick){
 const k=t=>rueckblick?t.nachgerechnet:t.kalibriert
 const basis=liste.filter(t=>trio(t)&&Number.isFinite(t.matchup?.wert))
 const daten=basis.filter(t=>Number.isFinite(k(t)?.wert)&&(rueckblick||Date.parse(k(t).stand)<Date.parse(t.zeit)))
 const box=el('fuenfWerte')
 if(!daten.length){
  box.innerHTML='<p>'+(rueckblick?'Keine vergleichbaren Quotenpaare.':'Noch keine vorab gespeicherten Werte für diese Auswahl. Wähle oben den Rücktest für die historische Simulation.')+'</p>'
  return new Set()
 }
 const neu={name:'Kalibriert',wert:t=>k(t).wert,wahl:t=>k(t).auffaellig}
 const fertig=daten.filter(t=>Number.isFinite(t.wert))
 const fest=einzelwahl(daten,vier[2]).filter(t=>Number.isFinite(t.wert))
 const mittel=(a,f)=>a.length?proz(sum(a.map(f))/a.length):'–'
 const fehler=(a,f)=>a.length?zahl(sum(a.map(t=>(f(t)/100-Number(getroffen(t)))**2))/a.length,4):'–'
 const reihen=[],erfolg=[]
 for(const m of [...vier,neu]){
  const auswahl=einzelwahl(daten,m),g=auswahl.filter(t=>Number.isFinite(t.wert)),b=gewinnbilanz(g)
  reihen.push([m.name,mittel(fest,m.wert),fehler(fest,m.wert),fehler(fertig,m.wert)])
  erfolg.push([m.name,g.length,auswahl.length-g.length,g.length?euro(b.netto):'–',g.length?proz(100*b.netto/b.einsatz):'–'])
 }
 reihen.push(['Markt',mittel(fest,t=>k(t).markt),fehler(fest,t=>k(t).markt),fehler(fertig,t=>k(t).markt)])
 box.innerHTML='<p>'+(rueckblick?'Rückrechnung · Nachträglich entwickeltes Modell':'Vor Spielbeginn gespeichert')+
  ' · '+daten.length+' von '+basis.length+' Linien vergleichbar. '+fertig.length+' mit Ergebnis.</p>'+
  pruefTabelle('Prognosefehler',['Modell','Ø Prognose','Brier','Brier alle'],reihen)+
  '<p class="leise">Die ersten beiden Werte nutzen dieselben '+fest.length+' abgerechneten Einzeltipps von Stark. Trefferquote '+mittel(fest,t=>100*Number(getroffen(t)))+
  '. Die letzte Spalte zählt alle vergleichbaren Linien mit Ergebnis. Kleinere Brier-Werte sind besser. Mehrere Linien einer Partie hängen zusammen.</p>'+
  pruefTabelle('Eigene Einzelwahl · je 1 €',['Modell','Fertig','Offen','Netto','Rendite'],erfolg)+
  '<p class="leise">Jede Methode wählt selbst höchstens eine Linie je Spieler und Partie. Nur gemeinsame Linien mit Gegenquote zählen. Die übrigen Bilanzen bleiben unverändert.</p>'+
  quotenBilanz(einzelwahl(daten,neu).filter(t=>Number.isFinite(t.wert)),neu)
 return new Set(einzelwahl(daten,neu))
}

// Erst die Einzelwahl festlegen, dann filtern. Keine Ersatzlinie nach dem Ergebnis.
function kalibrierAuswahl(liste,rueckblick){
 const k=t=>rueckblick?t.nachgerechnet:t.kalibriert
 return einzelwahl(liste.filter(t=>trio(t)&&Number.isFinite(t.matchup?.wert)&&
  Number.isFinite(k(t)?.wert)&&(rueckblick||Date.parse(k(t).stand)<Date.parse(t.zeit))),
  {wahl:t=>k(t).auffaellig,wert:t=>k(t).wert})
}

function filterGruppen(profil,kalibriert){
 const beide=new Set(kalibriert)
 return [
  ['Profil',profil],
  ...Object.entries(profilRegeln).map(([name,r])=>['Profil '+name,profil.filter(r.passt)]),
  ['Kalibriert',kalibriert],
  ['Kal. unter 2',kalibriert.filter(t=>quote(t)<2)],
  ['Beide',profil.filter(t=>beide.has(t))]
 ]
}

function filterVergleich(profil,kalibriert){
 const gruppen=filterGruppen(profil,kalibriert)
 const zeit=t=>spieltag(t)<='2026-12-12'?1:spieltag(t)<='2026-12-20'?2:3
 const abschnitt=el('filterzeit').selectedIndex
 const auszug=g=>g.filter(t=>!abschnitt||zeit(t)===abschnitt)
 const fertig=g=>g.filter(t=>Number.isFinite(t.wert))
 function kurz(g){
  const f=fertig(g)
  return f.length?f.filter(getroffen).length+'/'+f.length+'<br>'+euro(gewinnbilanz(f).netto):'–'
 }
 const teilen=gruppen.map(([name,g])=>[name,...[1,2,3].map(i=>kurz(g.filter(t=>zeit(t)===i)))])
 const details=gruppen.map(([name,g])=>{
  const a=auszug(g),f=fertig(a),b=gewinnbilanz(f)
  const tage=zusammen(f,spieltag).map(l=>gewinnbilanz(l).netto)
  return [name,f.length,a.length-f.length,tage.length,f.length?proz(100*b.netto/b.einsatz):'–',
   tage.length>1?euro(b.netto-Math.max(...tage)):'–']
 })
 el('filterwerte').innerHTML=pruefTabelle('Treffer und Netto je Zeitraum',['Auswahl','1.–12.12.','13.–20.12.','Ab 21.12.'],teilen)+
  '<small>Dezember 2026 · Je 1 € pro Tipp. Ein Strich bedeutet keine abgerechneten Tipps. Die ersten beiden Zeiträume waren bei der Entwicklung bekannt.</small>'+
  pruefTabelle(el('filterzeit').selectedOptions[0].textContent,['Auswahl','Fertig','Offen','Tage','Rendite','Ohne Top-Tag'],details)
 return gruppen.map(([,g])=>new Set(auszug(g)))
}

// Separater Datensatz mit einer Punktelinie pro Spieler. Bleibt außerhalb der Modellanpassung.
function zeigeZusatzC({spiele,tipps},bereich){
 const netto=t=>getroffen(t)?Math.round(t.quote*100)-100:-100
 const betrag=sum(tipps.map(netto))
 const tage=zusammen(tipps,t=>t.tag)
 const bester=Math.max(...tage.map(g=>sum(g.map(netto))))
 if(el(bereich+'Werte'))el(bereich+'Werte').innerHTML=zeile('Partien geprüft',spiele.length)+
  zeile('Partien mit Auswahl',new Set(tipps.map(t=>t.tag+t.spiel)).size)+
  zeile('Treffer',tipps.filter(getroffen).length+' von '+tipps.length+' · '+proz(100*tipps.filter(getroffen).length/tipps.length))+
  zeile('Netto · Rendite',euro(betrag)+' · '+proz(betrag/tipps.length))+
  zeile('Ohne besten Spieltag',euro(betrag-bester))
 el(bereich+'Tipps').innerHTML=tage.map(g=>{
  const t=g[0]
  const link='https://ak-static.cms.nba.com/referee/injury/'+encodeURIComponent(t.pdf)
  return '<h3><a href="'+link+'">'+t.tag.split('-').reverse().join('.')+'</a> · '+euro(sum(g.map(netto)))+'</h3>'+
   g.map(x=>'<details><summary>'+ (getroffen(x)?'✓ ':'✗ ')+esc(x.name)+' · '+esc(x.markt)+' '+zahl(x.linie)+' · '+x.wert+' Pkt.</summary>'+
    zeile(esc(x.spiel),esc(x.anbieter)+' · '+zahl(x.quote,2))+
    zeile('Letzte 5 · Minutenprognose',x.form+'/5 · '+zahl(x.minuten))+
    zeile('Profilchance',proz(x.prognose))+zeile('Quotenstand · Berlin',datum(x.stand))+
    '<a href="https://ak-static.cms.nba.com/referee/injury/'+encodeURIComponent(x.pdf)+'">NBA-Bericht</a></details>').join('')
 }).join('')
}
if(d.profilCZusatz?.tipps?.length)zeigeZusatzC(d.profilCZusatz,'zusatz')
else el('zusatzC').hidden=true

if(d.profilCVorsaison?.tipps?.length)zeigeZusatzC(d.profilCVorsaison,'vorsaison')
else el('vorsaisonC').hidden=true

// Die gespeicherten Archive enthalten bereits ausschließlich Profil-C-Tipps.
const archivPlus=t=>cPlusQuote(t.markt,t.quote)
function plusPruefung(frueher,spaeter){
 const mittel=(liste,fn)=>sum(liste.map(fn))/liste.length
 const roh=t=>t.prognose/100
 const hit=t=>Number(getroffen(t))
 const alle=frueher.concat(spaeter)
 const basis=mittel(frueher,hit)
 const abschlag=mittel(frueher,roh)-basis
 const vergleich=[['Profil C+',roh],['Mit Abschlag',t=>Math.max(0,roh(t)-abschlag)],['Frühere Trefferquote',()=>basis]]
 el('plusFehler').innerHTML=zeile('Ø Modellwert',proz(100*mittel(alle,roh)))+
  zeile('Tatsächlich getroffen',proz(100*mittel(alle,hit)))+
  zeile('Überschätzung',zahl(100*(mittel(alle,roh)-mittel(alle,hit)))+' Prozentpunkte')
 el('plusTest').innerHTML='<p>Die ersten '+frueher.length+' Tipps bis April 2025 ergaben einen mittleren Fehler von +'+
  zahl(100*abschlag)+' Prozentpunkten. Diesen Wert haben wir bei den späteren '+spaeter.length+
  ' Tipps abgezogen. Tatsächlich trafen '+proz(100*mittel(spaeter,hit))+' ein.</p>'+
  pruefTabelle('Zeitlicher Vergleich 2025/26',['Methode','Ø Prognose','Brier-Score'],vergleich.map(([name,fn])=>
   [name,proz(100*mittel(spaeter,fn)),mittel(spaeter,t=>(fn(t)-hit(t))**2).toFixed(5).replace('.',',')]))
}
function plusHistorie(){
 const alt=d.profilCAlt.tipps.filter(archivPlus)
 const saison=d.profilCArchiv.tipps.filter(archivPlus)
 const neu=d.profilCPlus.tipps.filter(archivPlus)
 plusPruefung(alt.concat(neu),saison)
 const zeilen=[['März 24 – Jan 25',alt],['2025/26',saison],['Bisher',alt.concat(saison)],
  ['Neu 23/24',neu.filter(t=>t.tag<'2024-09')],['Neu 24/25',neu.filter(t=>t.tag>='2024-09')],
  ['Zusatztest',neu],['Zusammen',alt.concat(saison,neu)]].map(([name,g])=>{
  const netto=sum(g.map(t=>getroffen(t)?Math.round(t.quote*100)-100:-100))
  return [name,g.filter(getroffen).length+'/'+g.length,euro(netto),g.length?proz(netto/g.length):'–']
 })
 el('plusHistorie').innerHTML=pruefTabelle('Profil C+',['Zeitraum','Treffer','Netto','Rendite'],zeilen)
 el('plusNeu').innerHTML=zusammen(neu,t=>t.tag).map(g=>'<h3>'+g[0].tag.split('-').reverse().join('.')+'</h3>'+
  g.map(t=>'<details><summary>'+(getroffen(t)?'✓ ':'✗ ')+esc(t.name)+' · Unter '+zahl(t.linie)+' · '+t.wert+' Pkt.</summary>'+
   zeile(esc(t.spiel),'Quote '+zahl(t.quote,2))+zeile('Form',t.form+'/5 · '+sum(t.serie)+'/10')+
   zeile('Minutenprognose',zahl(t.minuten))+zeile('Profilchance',proz(t.prognose))+
   zeile('Bericht · Berlin',datum(t.bericht))+'</details>').join('')).join('')
 zeigeZusatzC({tipps:alt},'altPlus')
}
if(d.profilCAlt?.tipps?.length&&d.profilCArchiv?.tipps?.length)plusHistorie()
else el('archivPlus').hidden=true
function profilArchiv(){
 const monat=el('archivMonat'),seite=el('archivSeite')
 const daten=d.profilCArchiv.tipps
 for(const m of [...new Set(daten.map(t=>t.tag.slice(0,7)))].sort()){
  monat.add(new Option(m.split('-').reverse().join('/'),m))
 }
 const netto=t=>getroffen(t)?Math.round(100*t.quote)-100:-100
 const regeln=[
  ['Ohne Zusatz',()=>true],
  ['Ab 35 Min.',t=>t.minuten>=35],
  ['Form 5/5',t=>t.form===5],
  ['Unter 1,80',t=>t.quote<1.8],
  ['1,80 bis <1,90',t=>t.quote>=1.8&&t.quote<1.9],
  ['1,90 bis <2',t=>t.quote>=1.9&&t.quote<2],
  ['Kalibriert ≈',t=>t.kalibriertTest-100/t.quote>=9.95]
 ]
 const regel=el('archivRegel')
 regeln.forEach(([name],i)=>regel.add(new Option(name,i)))
 const bilanz=g=>g.length?g.filter(getroffen).length+'/'+g.length+'<br>'+euro(sum(g.map(netto))):'–'
 const auswahl={}
 el('archivVarianten').innerHTML=['Über','Unter'].map(richtung=>{
  const teil=daten.filter(t=>t.markt===richtung)
  let best=0
  const zeilen=regeln.map(([name,passt],i)=>{
   const liste=teil.filter(passt)
   const start=liste.filter(t=>t.tag<'2026-02-01')
   const gewinn=sum(start.map(netto))
   if(i&&start.length>=15&&gewinn>best){
    best=gewinn
    auswahl[richtung]=i
   }
   return [name,bilanz(start),bilanz(liste.filter(t=>t.tag>='2026-02-01'))]
  })
  const index=auswahl[richtung]
  if(index)zeilen[index][0]='★ '+zeilen[index][0]
  return pruefTabelle(richtung+' · Treffer/Tipps und Netto',['Regel','Dez–Jan','Feb–Apr'],zeilen)
 }).join('')
 regeln.push(['★ Je Richtung gewählt',t=>!!auswahl[t.markt]&&regeln[auswahl[t.markt]][1](t)])
 regel.add(new Option(regeln.at(-1)[0],regeln.length-1))
 regeln.push(['Profil C+',archivPlus])
 regel.add(new Option('Profil C+',regeln.length-1))
 regel.onchange=ausgabe
 function ausgabe(){
  const liste=daten.filter(t=>t.tag.startsWith(monat.value)&&(!seite.value||t.markt===seite.value)&&regeln[regel.selectedIndex][1](t))
  const tage=zusammen(liste,t=>t.tag)
  const n=liste.length,treffer=liste.filter(getroffen).length,betrag=sum(liste.map(netto))
  el('archivBilanz').innerHTML=n?
   zeile('Tipps · Partien · Tage',[n,new Set(liste.map(t=>t.tag+t.spiel)).size,tage.length].join(' · '))+
   zeile('Treffer',treffer+' von '+n+' · '+proz(100*treffer/n))+
   zeile('Ø Profilprognose',proz(sum(liste.map(t=>t.prognose))/n))+
   zeile('Ø kalibriert (Näherung)',proz(sum(liste.map(t=>t.kalibriertTest))/n))+
   zeile('Netto · Rendite',euro(betrag)+' · '+proz(betrag/n))+
   pruefTabelle('Monatsbilanz',['Monat','Treffer','Netto','Rendite'],zusammen(liste,t=>t.tag.slice(0,7)).map(g=>{
    const v=sum(g.map(netto))
    return [g[0].tag.slice(0,7).split('-').reverse().join('/'),g.filter(getroffen).length+'/'+g.length,euro(v),proz(v/g.length)]
   })):'<p>Keine passenden Tipps.</p>'
  el('archivTipps').innerHTML=tage.map(g=>'<h3>'+g[0].tag.split('-').reverse().join('.')+' · '+euro(sum(g.map(netto)))+'</h3>'+
   g.map(t=>'<details><summary>'+(getroffen(t)?'✓ ':'✗ ')+esc(t.name)+' · '+esc(t.markt)+' '+zahl(t.linie)+' · '+t.wert+' Pkt.</summary>'+
    zeile(esc(t.spiel),'Quote '+zahl(t.quote,2))+zeile('Form · Minuten',t.form+'/5 · '+zahl(t.minuten))+
    zeile('Profilchance',proz(t.prognose))+zeile('Bericht · Berlin',datum(t.bericht))+'</details>').join('')).join('')
 }
 monat.onchange=seite.onchange=ausgabe
 ausgabe()
}
if(d.profilCArchiv?.tipps?.length)profilArchiv()
else el('archivC').hidden=true
