const zonenNamen=['Korb','Zone','Mitteldistanz','Ecke links','Dreier außen','Ecke rechts']
const zonenModelle=['Gegnerprofil','+ Wurfzonen','+ Ausfallrolle','+ Beides']
function wurfkarte(t){
 const p=d.wurfkarten?.[schluessel(t)],w=t.zonenwerte
 if(!p||!w||tab===4)return ''
 const plus=x=>(x>0?'+':'')+zahl(x)
 const werte=zeile('Gegnerprofil',zahl(w[0])+' %')+
  (p.wurf?zeile('Mit Wurfzonen',zahl(w[1])+' %'):'')+
  (p.mit?zeile('Mit Ausfallrolle',zahl(w[2])+' %'):'')
 const karte=p.wurf?'<div class="zKarte"><select aria-label="Ansicht der Wurfzonen" onchange="this.parentNode.dataset.bild=this.value">'+
  ['Spieler · Wurfanteile','Gegner · Punkte je Spiel','Matchup · Zonenvergleich',...(sum(p.ausfall.slice(0,6))?['Ohne Mitspieler · Wurfanteile']:[])].map((x,i)=>'<option value="'+i+'">'+x+'</option>').join('')+'</select>'+
  [0,1,2,...(sum(p.ausfall.slice(0,6))?[3]:[])].map(i=>zonenBild(p,i)).join('')+'</div>':'<small>Zu wenige Würfe für eine Wurfkarte.</small>'
 const rolle=p.mit?'<h3>Ohne '+p.stars.map(esc).join(' und ')+'</h3><div class="strategieScroll"><table><thead><tr><th>Offensive</th><th>Mit</th><th>Ohne</th></tr></thead><tbody>'+
  ['Spiele','Ø Minuten','Würfe / 36 Min.','Dreier / 36 Min.','Freiwürfe / 36 Min.','Usage Rate %'].map((name,i)=>'<tr><th>'+name+'</th><td>'+zahl(p.mit[i],i?1:0)+'</td><td>'+zahl(p.ohne[i],i?1:0)+'</td></tr>').join('')+
  '</tbody></table></div><small>Usage Rate schätzt den Anteil der Teamabschlüsse inklusive Ballverlusten. Das Rollenmodell nutzt die Würfe und Freiwürfe pro Minute. Bei mehreren Ausfällen müssen alle genannten Spieler gemeinsam fehlen bzw. spielen.</small>':
  '<small>Kein auswertbarer Vergleich mit und ohne gemeldeten Hauptscorer.</small>'
 return '<details class="zProfil"><summary>Wurfkarte &amp; Rolle · Test '+zahl(w[3])+' %</summary>'+
  '<small>Alternatives Modell · Stand '+esc(p.stand)+' · Grundlage für Gold 1,72 bei vollständigen Daten</small>'+werte+
  zeile('Testprognose',zahl(w[3])+' % · '+plus(w[3]-w[0])+' Pp.')+
  zeile('Erwartete Punkte',zahl(t.matchup.punkte)+' → '+zahl(t.matchup.punkte+(p.zusammen??p.rolle)))+
  karte+rolle+rotationKarte(p,w,t)+'</details>'
}
function zonenBild(p,typ){
 const a=typ===3?p.ausfall:p.wurf,g=p.gegner,l=p.liga
 const anteil=i=>a[i]/sum(a.slice(0,6))
 const punkte=(z,n,i)=>z[i+6]*(i<3?2:3)/n
 const diff=i=>punkte(g,p.n,i)-punkte(l,p.nl,i)
 const wert=i=>typ===1?punkte(g,p.n,i):typ===2?diff(i):100*anteil(i)
 const farbe=i=>{
  const x=wert(i)
  if(typ===2)return x>0.5?'#16795f':x<-.5?'#9c424c':'#40516a'
  return ['#23344e','#285486','#217991','#157a66','#a35417'][Math.min(4,Math.floor(x/(typ===1?5:8)))]
 }
 const label=i=>(typ===2&&wert(i)>0?'+':'')+zahl(wert(i),typ===1||typ===2?1:0)+(typ===0||typ===3?'%':'')
 const feld=(i,d)=>'<path d="'+d+'" fill="'+farbe(i)+'" stroke="#bacedc" stroke-width="1.2"/>'
 const svg='<svg viewBox="0 0 360 245" role="img" aria-label="Wurfkarte mit sechs Zonen">'+
  feld(4,'M0 0H360V245H0Z')+feld(3,'M0 0H36V99H0Z')+feld(5,'M324 0H360V99H324Z')+
  feld(2,'M36 0H324V99A155 155 0 0 1 36 99Z')+feld(1,'M122 0H238V133H122Z')+
  '<circle cx="180" cy="40" r="32" fill="'+farbe(0)+'" stroke="#bacedc"/><path d="M163 18h34" stroke="white" stroke-width="2"/>'+
  [[180,48],[180,106],[180,166],[18,57],[180,223],[342,57]].map(([x,y],i)=>'<text x="'+x+'" y="'+y+'" text-anchor="middle" fill="white" font-size="'+(i===3||i===5?11:14)+'" font-weight="700">'+label(i)+'</text>').join('')+'</svg>'
 const legende=['Anteil aller Würfe · hellere Zonen werden häufiger genutzt.','Zugelassene Feldpunkte pro Spiel · '+p.n+' Spiele.','Zugelassene Punkte pro Spiel gegenüber der Liga. Grün = mehr, Rot = weniger. Die Tabelle zeigt dazu den Wurfanteil des Spielers.','Wurfverteilung bei Ausfall von '+(p.stars||[]).map(esc).join(' und ')][typ]
 return '<div class="zBild">'+svg+'<small>'+legende+'</small><div class="strategieScroll"><table><thead><tr><th>Bereich</th>'+
  (typ===2?'<th>Anteil</th><th>Δ Pkt.</th>':'<th>Treffer</th><th>Quote</th>')+'</tr></thead><tbody>'+
  zonenNamen.map((name,i)=>{
   const z=typ===1?g:a
   return '<tr><th>'+name+'</th><td>'+(typ===2?zahl(100*anteil(i))+' %':z[i+6]+'/'+z[i])+'</td><td>'+(typ===2?label(i):z[i]?zahl(100*z[i+6]/z[i])+' %':'–')+'</td></tr>'
  }).join('')+'</tbody></table></div></div>'
}
function zonenBilanz(){
 const feld=el('zBilanz'),art=el('zArt').value,cent=abCent(el('zCent').value)
 if(!cent){feld.textContent='Bitte einen gültigen Einsatz eingeben.';return}
 const archiv=art==='filter'?[...abwehrAuswahl(goldArchiv).keys()].filter(t=>wurfPasst(t,1.70)):goldArchiv
 const live=art==='live'
 const quelle=live?tipps.filter(t=>t.bestfilter&&t.zonenwerte&&Date.parse(t.zeit)<=Date.now()):archiv.filter(t=>art!=='spaet'||t.zeit.slice(0,10)>='2026-03-01')
 const prognose=t=>live?t.zonenwerte:d.zonenTest[schluessel(t)]
 const liste=quelle.filter(t=>prognose(t)&&Number.isFinite(t.wert)&&t.wert!==t.linie)
 if(!liste.length){feld.textContent=live?'Noch keine abgerechneten Bestfilter-Wetten mit Testprognose.':'Keine vergleichbaren Wetten.';return}
 modellTabelle(feld,liste,quelle.length,cent,zonenModelle,prognose,(p,q)=>p>=100/q+5)
}
function modellTabelle(feld,liste,gesamt,cent,modelle,prognose,passt){
 const tage=new Set(liste.map(t=>spieltag(t)))
 const zeilen=modelle.map((name,i)=>{
  const wert=t=>prognose(t)[i]
  const brier=sum(liste.map(t=>(wert(t)/100-Number(getroffen(t)))**2))/liste.length
  const auswahl=liste.filter(t=>passt(wert(t),quote(t)))
  const {netto,einsatz}=gewinnbilanz(auswahl,cent)
  return '<tr><th>'+name+'</th><td>'+zahl(brier,5)+'</td><td>'+auswahl.filter(getroffen).length+'/'+auswahl.length+'</td><td class="'+(netto<0?'nein':'ok')+'">'+(netto>0?'+':'')+euro(netto)+'</td><td>'+(einsatz?zahl(100*netto/einsatz)+' %':'–')+'</td></tr>'
 }).join('')
 const b=gewinnbilanz(liste,cent)
 feld.innerHTML='<p>'+liste.length+' von '+gesamt+' Linien · '+tage.size+' Spieltage</p>'+
  '<div class="strategieScroll"><table><thead><tr><th>Modell</th><th>Brier ↓</th><th>Treffer</th><th>Netto</th><th>ROI</th></tr></thead><tbody>'+zeilen+'</tbody></table></div>'+
  '<small>Ohne Zusatzschwelle · '+liste.filter(getroffen).length+'/'+liste.length+' Treffer · '+(b.netto>0?'+':'')+euro(b.netto)+'</small>'
}
einsatzFeld(el('zCent'),'nba.zonen.cent',zonenBilanz,500)
el('zArt').onchange=zonenBilanz

const varianten172=[
 {name:'Ab 40 %',passt:(p,q)=>p>=40,text:'Die neue Wahrscheinlichkeit beträgt mindestens 40 %.'},
 {name:'Ab 0 Pp.',passt:(p,q)=>p>=100/q,text:'Die neue Wahrscheinlichkeit erreicht mindestens 100 / Quote.'},
 {name:'Ab +5 Pp.',passt:(p,q)=>p>=100/q+5,text:'Die neue Wahrscheinlichkeit liegt mindestens 5 Prozentpunkte über 100 / Quote.'}
]
const basisIndex=varianten172.length+1
const rollenStart=basisIndex+3, rollenCodes=['A','B','C']
const rollenTexte=['Alle Goldwetten ohne Zusatzschwelle.', 'Linie bis 1,72 × erwartete Würfe und mindestens 40 % nach der neuen Rollenprognose.', 'Linie bis 1,72 × erwartete Würfe und mindestens 5 Prozentpunkte über 100 / Quote nach der neuen Rollenprognose.']
let wahl172=0
function passende172(t,p=t.zonenwerte?.[3]){
 return Number.isFinite(p)?varianten172.filter(v=>v.passt(p,quote(t))):[]
}
function topText(t){
 return t.goldPlatz&&t.goldBasis?' · '+(t.goldPlatz<=5?'Top 5 + 6':'Top 6'):''
}
function marke172(t){
 if(veraltet()||Date.parse(t.zeit)<=Date.now())return ''
 const rolle=t.rolleABC?.length?'<b class="marke172">Rolle '+t.rolleABC.join(' / ')+(t.offensive?' · '+zahl(t.offensive.rolle)+' %':'')+'</b>':''
 if(!t.gold172)return rolle
 const namen=passende172(t).map(v=>v.name)
 return rolle+(namen.length?'<b class="marke172">1,72 · '+namen.join(' / ')+'</b>':'')
}
function auswahl172(aktuell,standard){
 const listen=[standard,...varianten172.map(v=>aktuell.filter(t=>t.gold172&&passende172(t).includes(v)).map(t=>[t,t.gold172]))]
 listen.push(aktuell.filter(t=>t.goldBasis).map(t=>[t,t.goldBasis]))
 for(const n of [5,6])listen.push(listen[basisIndex].filter(([t])=>t.goldPlatz<=n))
 for(const k of rollenCodes)listen.push(aktuell.filter(t=>t.rolleABC?.includes(k)).map(t=>[t,t.goldBasis]))
 const box=el('wahl172')
 if(!box.children.length){
  for(const [i,name] of ['Bestfilter',...varianten172.map(v=>v.name),'Ohne Schwelle','Top 5','Top 6',...rollenCodes.map(k=>'Rolle '+k)].entries()){
   const b=document.createElement('button')
   b.type='button'
   b.append(name,document.createElement('small'))
   b.onclick=()=>{wahl172=i;besteZeigen()}
   box.append(b)
  }
 }
 Array.from(box.children).forEach((b,i)=>{
  b.setAttribute('aria-pressed',i===wahl172)
  b.lastChild.textContent=(i>=basisIndex?'Gold A/B/C':i?'Gold 1,72':'Automatisch')+' · '+listen[i].length
 })
 el('bestKopf').hidden=!!wahl172
 el('regeln172').hidden=!wahl172
 if(wahl172>=rollenStart)el('regeln172').textContent='Gold A, B oder C · '+rollenTexte[wahl172-rollenStart]
 else if(wahl172>basisIndex)el('regeln172').textContent='Gold A/B/C ohne Schwelle · Die niedrigsten Quoten je NBA-Spieltag. Gestartete Wetten behalten ihren Platz. Nur bevorstehende Spiele werden angezeigt.'
 else if(wahl172===basisIndex)el('regeln172').textContent=el('goldBasisBox').querySelector('p').textContent
 else if(wahl172)el('regeln172').textContent='Gold A, B oder C · alle Gegner · Linie höchstens 1,72 × erwartete Würfe. '+varianten172[wahl172-1].text+' Grundlage sind die Wurfzonen und die offensive Rolle bei Ausfällen.'
 return listen[wahl172]
}
function archiv172(){
 const auswahl=new Set()
 for(const regel of Object.values(goldRegeln)){
  for(const t of goldTipps(goldArchiv,regel)){
   if(wurfPasst(t,1.72)&&d.zonenTest[schluessel(t)])auswahl.add(t)
  }
 }
 return [...auswahl]
}
function bilanz172(){
 const test=el('zeit172').value==='test',cent=abCent(el('cent172').value)
 const saldo=el('saldo172'),box=el('liste172')
 el('hinweis172').textContent=test?'Rücktest mit den Daten, auf denen die Regeln ausgewählt wurden.':'Bis Spielbeginn vorläufig. Danach zählen die zuletzt gespeicherte Prognose und Quote.'
 if(!cent){saldo.textContent='Bitte einen gültigen Einsatz eingeben.';box.replaceChildren();return}
 const q=el('suche').value.trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'')
 const wetten=(test?archiv172():tipps.filter(t=>t.gold172)).filter(t=>
  (t.name+' '+t.team+' '+t.teams.join(' ')).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').includes(q))
 const wert=t=>test?d.zonenTest[schluessel(t)][3]:t.zonenwerte[3]
 const listen=varianten172.map(v=>abrechnungen(wetten.filter(t=>v.passt(wert(t),quote(t))).map(t=>{
  const delta=wert(t)-100/quote(t)
  return [t,[v.name+' · Neu '+zahl(wert(t))+' % · '+(delta>=0?'+':'')+zahl(delta)+' Pp.']]
 }),cent))
 const namen=varianten172.map(v=>v.name)
 saldo.innerHTML=bilanzTabelle(listen.flatMap((liste,i)=>liste.map(x=>({...x,namen:[namen[i]]}))),namen,false,!test)
 const feld=el('detail172')
 listen.forEach((liste,i)=>{
  const offen=liste.filter(x=>x.status==='Offen').length
  feld.options[i].textContent=namen[i]+' · '+liste.length+' Wetten'+(offen?' · '+offen+' offen':'')
 })
 const liste=listen[feld.selectedIndex]
 if(!liste.length){box.textContent='Keine passenden Wetten für diese Auswahl.';return}
 detailBilanz(box,liste,cent,[],'')
}
for(const v of varianten172)el('detail172').add(new Option(v.name))
el('zeit172').onchange=el('detail172').onchange=bilanz172
einsatzFeld(el('cent172'),'nba.gold172.einsatz',bilanz172,500)

const rotationsModelle=['Zonen & Rolle','+ Bankphasen','+ Wurfverteilung','+ Beides']
function rotationKarte(p,w,t){
 const r=p.rotation
 if(!r||w.length<7)return p.mit?'<small>Zu wenige vollständige Spielphasen für den zusätzlichen Vergleich.</small>':''
 const [mit,ohne]=r.phasen
 const a=t.offensive,o=r.offensive
 const vergleich=a&&o?'<h3>Offensive Rolle &amp; Simulation</h3>'+
  zeile('Anteil Teamwürfe · mit → ohne',o.anteile.map(x=>zahl(x)+' %').join(' → '))+
  zeile('Erwartete Würfe',zahl(o.wuerfe))+
  zeile('Davon Dreier',zahl(o.drei))+zeile('Freiwürfe',zahl(o.frei))+
  (Number.isFinite(t.rolleKalibriert)?zeile('Kalibriert · Über '+zahl(t.linie),zahl(t.rolleKalibriert)+' %'):'')+
  zeile('Neue Rolle · '+t.markt+' '+zahl(t.linie),zahl(a.rolle)+' %')+
  (Number.isFinite(a.kombiniert)?zeile('Mind. '+a.mindestwurf+' Würfe (80 % des Ziels)',zahl(a.sicherheit)+' %')+
  zeile('Volles Wurfziel erreicht',zahl(a.voll)+' %')+
  zeile('Rolle + Wurfvolumen · '+t.markt+' '+zahl(t.linie),zahl(a.kombiniert)+' %')+
  '<small>Schätzung aus bis zu 20 früheren Spielen mit angepasster Einsatzzeit und Wurfrate.</small>':'')+
  zeile('Simulation · '+t.markt+' '+zahl(t.linie),zahl(a.simulation)+' %')+
  zeile('Ø Punkte',zahl(a.mittel))+zeile('Mittlere 80 %',a.band.join(' – ')+' Punkte')+
  '<small>10.000 Simulationen mit Einsatzzeit und Würfen aus früheren Spielen. Tempo und Gegner fließen in die Erwartungswerte ein. Beide Prognosen laufen im Vergleich.</small>':''
 return '<h3>Wenn '+p.stars.map(esc).join(' und ')+' pausieren</h3>'+
  '<small>Nur Spiele, in denen alle Genannten eingesetzt wurden. Mindestens 10 Minuten je Situation.</small>'+
  '<div class="strategieScroll"><table><thead><tr><th>Spielphase</th><th>Mit</th><th>Ohne</th></tr></thead><tbody>'+
  ['Minuten insgesamt','Würfe / 36 Min.','Feldpunkte / 36 Min.'].map((name,i)=>'<tr><th>'+name+'</th><td>'+zahl(mit[i])+'</td><td>'+zahl(ohne[i])+'</td></tr>').join('')+
  '</tbody></table></div><h3>Wer übernimmt die Würfe?</h3>'+
  '<small>Ganze Spiele mit und ohne die genannten Spieler, je 90 Teamwürfe. Die größten Zuwächse sind Schätzungen aus früheren Spielen.</small>'+
  zeile('Würfe der Ausfälle',zahl(r.frei))+zeile('Eigene Würfe · mit → ohne',zahl(r.vorher)+' → '+zahl(r.danach))+
  r.empfaenger.map(([name,x])=>zeile(esc(name),'+'+zahl(x,2))).join('')+
  '<h3>Prognosen im Vergleich</h3>'+rotationsModelle.map((name,i)=>zeile(name,zahl(w[i+3])+' %')).join('')+
  '<small>Bankphasen und Wurfverteilung werden separat getestet. Die Kombination mittelt beide Anpassungen.</small>'+vergleich
}
function rotationBilanz(){
 const feld=el('rotBilanz'),art=el('rotArt').value,cent=abCent(el('rotCent').value)
 if(!cent){feld.textContent='Bitte einen gültigen Einsatz eingeben.';return}
 const live=art==='live'
 const quelle=live?tipps.filter(t=>t.gold172&&t.zonenwerte?.length===7&&t.offensive):art==='gold'?archiv172():goldArchiv
 const prognose=t=>live?[...t.zonenwerte.slice(3),t.offensive.rolle,t.offensive.simulation,t.offensive.kombiniert]:[d.zonenTest[schluessel(t)][3],...d.rotationTest[schluessel(t)],...d.offensiveTest[schluessel(t)],d.volumenTest[schluessel(t)].kombiniert]
 const volumen=t=>live?t.offensive:d.volumenTest[schluessel(t)]
 const liste=quelle.filter(t=>volumen(t)?.sicherheit>=Number(el('rotVol').value)&&Number.isFinite(t.wert)&&t.wert!==t.linie)
 if(!liste.length){feld.textContent='Noch keine abgerechneten Linien mit allen sieben Prognosen.';return}
 modellTabelle(feld,liste,quelle.length,cent,[...rotationsModelle,'Neue Rolle','Monte Carlo','Rolle + Wurfvolumen'],prognose,varianten172[el('rotGrenze').selectedIndex].passt)
}
el('rotVol').onchange=el('rotArt').onchange=el('rotGrenze').onchange=rotationBilanz
einsatzFeld(el('rotCent'),'nba.rotation.cent',rotationBilanz,500)

function basisWetten(art){
 const auswahl=new Map()
 if(art==='live'){
  for(const t of tipps)if(t.goldBasis)auswahl.set(t,t.goldBasis)
 }else{
  const quelle=art==='test'?goldArchiv.filter(t=>d.rotationTest[schluessel(t)]):goldArchiv
  for(const [name,r] of Object.entries(goldRegeln)){
   for(const t of goldTipps(quelle,r,(a,b)=>b.matchup.wert-a.matchup.wert||b.matchup.abstand-a.matchup.abstand)){
    if(!auswahl.has(t))auswahl.set(t,[])
    auswahl.get(t).push(name)
   }
  }
 }
 return auswahl
}
function goldBasisBilanz(){
 const art=el('basisZeit').value,box=el('basisSaldo'),cent=abCent(el('basisCent').value)
 const auswahl=basisWetten(art)
 el('basisInfo').textContent=(art==='live'?'Bis Spielbeginn vorläufig. Danach zählt der letzte gespeicherte Stand. ':art==='test'?'Gleiche Datenbasis wie beim Vergleich der Bankphasen und Wurfverteilung. ':'Auch Spiele ohne vollständige Wechselzeiten. ')+'Jede Linie zählt insgesamt einmal, auch wenn sie B und C erfüllt.'
 const norm=x=>x.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'')
 const q=norm(el('suche').value.trim())
 const liste=[...auswahl].filter(([t])=>norm(t.name+' '+t.team+' '+t.teams.join(' ')).includes(q))
 if(!cent){box.textContent='Bitte einen gültigen Einsatz eingeben.';return}
 if(!liste.length){box.textContent='Noch keine passenden Goldwetten für diese Auswahl.';return}
 detailBilanz(box,abrechnungen(liste,cent),cent,Object.keys(goldRegeln),'')
}
el('basisZeit').onchange=goldBasisBilanz
einsatzFeld(el('basisCent'),'nba.gold.basis.einsatz',goldBasisBilanz,500)

function topBilanz(){
 const art=el('topZeit').value,cent=abCent(el('topCent').value),box=el('topDetails'),saldo=el('topSaldo')
 el('topInfo').textContent=art==='live'?'Bis Spielbeginn vorläufig. Gestartete Wetten behalten ihren Platz.':'Historische Tagesauswahl mit allen Archivangeboten. Spätere Ausfälle waren vor dem ersten Spiel eventuell noch unbekannt.'
 saldo.replaceChildren()
 if(!cent){box.textContent='Bitte einen gültigen Einsatz eingeben.';return}
 const zaehler=new Map(),liste=[]
 const norm=x=>x.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'')
 const q=norm(el('suche').value.trim())
 for(const [t,namen] of [...basisWetten(art)].sort(([a],[b])=>quote(a)-quote(b)||(a.name<b.name?-1:a.name>b.name?1:a.linie-b.linie))){
  const tag=t.spiel.slice(0,10)
  const platz=art==='live'?t.goldPlatz:(zaehler.get(tag)||0)+1
  zaehler.set(tag,platz)
  if(platz<=6&&norm(t.name+' '+t.team+' '+t.teams.join(' ')).includes(q))liste.push([t,namen,platz])
 }
 const gruppen=[5,6].map(n=>abrechnungen(liste.filter(x=>x[2]<=n),cent))
 const namen=['Top 5','Top 6']
 saldo.innerHTML=bilanzTabelle(gruppen.flatMap((g,i)=>g.map(x=>({...x,namen:[namen[i]]}))),namen,false,true)
 const w=gruppen[el('topLimit').selectedIndex]
 if(!w.length){box.textContent='Noch keine passenden Wetten für diese Auswahl.';return}
 const kurse=w.map(x=>quote(x.t)).sort((a,b)=>a-b),n=kurse.length
 const median=(kurse[Math.floor(n/2)]+kurse[Math.floor((n-1)/2)])/2
 detailBilanz(box,w,cent,[],zeile('Ø Quote / Median',zahl(sum(kurse)/n,2)+' / '+zahl(median,2))+zeile('Quotenspanne',zahl(kurse[0],2)+' – '+zahl(kurse[n-1],2)))
}
el('topZeit').onchange=el('topLimit').onchange=topBilanz
einsatzFeld(el('topCent'),'nba.gold.top.einsatz',topBilanz,500)

function rollenBilanz(){
 const test=el('rollenZeit').value==='test',cent=abCent(el('rollenCent').value)
 el('kalVergleich').replaceChildren()
 const box=el('rollenListe'),saldo=el('rollenSaldo')
 el('rollenHinweis').textContent=(test?'Feste Regeln im Optimierungsarchiv mit vollständigen Vergleichsdaten. Kein monatlicher Walk-Forward-Test.':'Bis Spielstart vorläufig. Danach zählt der zuletzt gespeicherte Stand.')+' Überschneidungen sind möglich. Gewinne nicht addieren.'
 if(!cent){saldo.textContent='Bitte einen gültigen Einsatz eingeben.';box.replaceChildren();return}
 const q=el('suche').value.trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'')
 const quelle=(test?[...basisWetten('test').keys()]:tipps.filter(t=>t.rolleABC)).filter(t=>
  [t.name,t.team,...t.teams].join(' ').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').includes(q))
 const wert=t=>test?d.offensiveTest[schluessel(t)]?.[0]:t.offensive?.rolle
 const namen=rollenCodes.map(k=>'Rolle '+k)
 const kal=t=>test?d.kalTest[schluessel(t)]:t.rolleKalibriert
 const paare=quelle.filter(t=>wurfPasst(t,1.72)&&Number.isFinite(kal(t))&&Number.isFinite(wert(t)))
 el('kalText').textContent=test?'Januar bis 12. April 2026 · monatlich mit früheren Monaten kalibriert. Die Goldregeln wurden bereits am Archiv entwickelt.':'Zukunftstest ab Einführung · feste Kalibrierung aus der Saison 2025/26. Die ursprünglichen Strategien bleiben aktiv.'
 const fertig=paare.filter(t=>Number.isFinite(t.wert)&&t.wert!==t.linie)
 const daten=[],titel=[]
 const fehler=[wert,kal,()=>50].map((fn,i)=>{
  const name=['Original','Kalibriert','Kontrolle'][i]
  for(const k of ['B','C']){
   const label=k+' · '+name
   titel.push(label)
   daten.push(...abrechnungen(paare.filter(t=>fn(t)>=(k==='B'?40:100/quote(t)+5)).map(t=>[t,[label]]),cent))
  }
  return name+' '+(fertig.length?zahl(sum(fertig.map(t=>(fn(t)/100-Number(getroffen(t)))**2))/fertig.length,5):'–')
 })
 el('kalVergleich').innerHTML=paare.length?'<p>Brier · '+fertig.length+' gewertet · '+fehler.join(' · ')+'</p>'+bilanzTabelle(daten,titel,false,!test):'<p>Noch keine vergleichbaren Linien.</p>'
 const listen=rollenCodes.map((k,i)=>abrechnungen(quelle.filter(t=>test?
  (k==='A'||(wurfPasst(t,1.72)&&wert(t)>=(k==='B'?40:100/quote(t)+5))):t.rolleABC.includes(k)
 ).map(t=>[t,[namen[i]+(Number.isFinite(wert(t))?' · '+zahl(wert(t))+' %':'')]]),cent))
 saldo.innerHTML=bilanzTabelle(listen.flatMap((liste,i)=>liste.map(x=>({...x,namen:[namen[i]]}))),namen,false,!test)
 const liste=listen[el('rollenDetail').selectedIndex]
 if(liste.length)detailBilanz(box,liste,cent,[],'')
 else box.textContent='Noch keine passenden Wetten für diese Variante.'
}
el('rollenZeit').onchange=el('rollenDetail').onchange=rollenBilanz
einsatzFeld(el('rollenCent'),'nba.rolleABC.cent',rollenBilanz,500)
