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
 const tage=zusammen(fertig,spieltag).map(gewinnbilanz)
 const spiele=zusammen(fertig,t=>t.spiel).map(gewinnbilanz)
 const spieler=zusammen(fertig,t=>t.id).map(gewinnbilanz)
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
