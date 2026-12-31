const abRegeln={A:'Über oder Unter · Quote 1,85–1,89 · mit Verletzungsbericht für beide Teams am Spieltag',B:'Unter · Formprognose mindestens 10 Punkte unter der Linie · alle Quoten'}
function abText(t){
 return esc(t.teams.join(' – '))+' · '+datum(t.zeit)+' Uhr<br>'+
  (t.i?'Unter ':'Über ')+zahl(t.linie)+' · Quote '+zahl(t.quote,2)+' · '+esc(t.buch||'DraftKings')+
  '<small>Formmodell '+zahl(t.modell)+' Punkte · '+proz(t.chance)+' für diese Seite</small>'
}
function abMarke(t){
 return t.namen.map(k=>'<div class="abTipp ab'+k+'"><strong>Strategie '+k+'</strong><br>'+abText(t)+'</div>').join('')
}
function abArchiv(s){
 const m=s.varianten.form,p=m.chancen
 const ew=p.map((v,i)=>v*s.quoten[i]-sum(p))
 const i=ew[0]>=ew[1]?0:1,quote=s.quoten[i]
 if(ew[i]<=0)return null
 const namen=[]
 if(s.bericht&&quote>=1.85&&quote<1.90)namen.push('A')
 if(i===1&&Math.round(1000*(s.linie-m.modell))>=10000)namen.push('B')
 return namen.length?{...s,namen,i,quote,chance:p[i],modell:m.modell}:null
}
function abCent(wert){
 if(!/^\d{1,6}([,.]\d{1,2})?$/.test(wert.trim()))return 0
 return Math.round(Number(wert.replace(',','.'))*100)
}
function einsatzFeld(feld,key,aktualisieren,standard=100){
 let cent=standard
 try{cent=abCent(localStorage.getItem(key)||'')||standard}catch{}
 feld.value=zahl(cent/100,2)
 feld.oninput=()=>{
  const neu=abCent(feld.value)
  feld.setAttribute('aria-invalid',String(!neu))
  if(neu){
   cent=neu
   try{localStorage.setItem(key,feld.value.trim())}catch{}
  }
  aktualisieren()
 }
 feld.onblur=()=>{
  const ungueltig=!abCent(feld.value)
  feld.value=zahl(cent/100,2)
  feld.removeAttribute('aria-invalid')
  if(ungueltig)aktualisieren()
 }
}
let abSuche=''
for(const k of Object.keys(abRegeln)){
 einsatzFeld(el('abBetrag'+k),'nba.gesamt.einsatz.'+k,()=>strategieBilanz(abSuche))
}
function strategieBilanz(q){
 abSuche=q
 const gruppe=el('abZeitraum').value
 const live=gruppe==='live'
 const listen=gruppe==='alle'?['gesamttest','vorjahr','neu','januar']:[gruppe]
 const tipps=(live?Object.values(d.strategien||{}).filter(t=>Date.parse(t.zeit)<=Date.now()):
  listen.flatMap(k=>Object.values(d[k]).flatMap(tag=>tag.spiele.map(abArchiv).filter(Boolean))))
  .filter(t=>t.teams.join(' ').toLowerCase().includes(q)).sort((a,b)=>Date.parse(b.zeit)-Date.parse(a.zeit))
 const saldo=n=>(n>0?'+':'')+euro(n)
 const offen=k=>el('abErgebnisse').querySelector('.ab'+k+' details[open]')
 el('abErgebnisse').innerHTML='<div class="abZeilen">'+Object.keys(abRegeln).map(k=>{
  const cent=abCent(el('abBetrag'+k).value)
  if(!cent)return '<div class="abTipp ab'+k+'">Strategie '+k+' · Bitte 0,01 bis 999999,99 € eingeben.</div>'
  const a=tipps.filter(t=>t.namen.includes(k)),f=a.filter(t=>t.punkte)
  const diff=t=>(sum(t.punkte)-t.linie)*(t.i?-1:1)
  const netto=t=>diff(t)===0?0:diff(t)>0?Math.round(cent*Math.round(t.quote*100)/100)-cent:-cent
  const n=f.length,treffer=f.filter(t=>diff(t)>0).length,push=f.filter(t=>diff(t)===0).length
  const gewinn=sum(f.map(netto))
  return '<div class="abTipp ab'+k+'"><strong>Strategie '+k+'</strong><small>'+abRegeln[k]+'</small>'+
   (a.length?zeile('Abgerechnet / offen',n+' / '+(a.length-n))+
   zeile('Treffer / zurück',treffer+' / '+push)+zeile('Trefferquote',n>push?proz(100*treffer/(n-push)):'–')+
   zeile('Gesamteinsatz',euro(n*cent))+zeile('Netto',n?saldo(gewinn):'–')+zeile('Rendite',n?proz(100*gewinn/(n*cent)):'–')+
   '<details'+(offen(k)?' open':'')+'><summary>Einzelwetten · '+a.length+'</summary>'+a.map(t=>'<p>'+abText(t)+
   (t.punkte?t.punkte.join(' : ')+' · '+(diff(t)?saldo(netto(t)):'Einsatz zurück'):'Ergebnis offen')+'</p>').join('')+'</details>':
   '<p>'+ (live?'Noch keine gestarteten Tipps.':'Keine passenden Tipps.')+'</p>')+'</div>'
 }).join('')+'</div>'
}
el('abZeitraum').onchange=anzeigen
function gesamtDetails(m){
 const [a,b]=m.teams
 const zahlen=[['Spiele','n'],['Davon passend zum Spielort','ort'],['Ø Punkte','p'],['Ø Gegenpunkte','g'],['Tempo pro 48 Min.','tempo'],['Angriff pro 100','angriff'],['Zugelassen pro 100','abwehr'],['Effektive Feldwurfquote','wurf'],['Ø Dreierversuche','dreier'],['Ø Freiwürfe','frei'],['Ø Offensivrebounds','offreb'],['Ø Ballverluste','verlust'],['Freie Tage seit letztem Spiel','pause'],['Abzug für Ausfälle und Belastung','korrektur']]
 const wert=(x,k)=>['n','ort','pause'].includes(k)?x[k]:zahl(x[k])+(k==='wurf'?' %':'')
 return '<details><summary>Teamvergleich und letzte Spiele</summary>'+
  zeile('Statistik',esc(a.team)+' / '+esc(b.team))+
  zahlen.map(([name,k])=>zeile(name,wert(a,k)+' / '+wert(b,k))).join('')+
  '<p class="leise">Prognose · '+zahl(m.tempo)+' Ballbesitze je Team pro 48 Minuten · Streuung '+zahl(m.streuung)+' Punkte</p>'+
  m.teams.map(x=>'<h3>'+esc(x.team)+' · letzte fünf Spiele</h3>'+x.letzte.map(([tag,geg,p,g])=>
   zeile(esc(tag+' · '+geg),p+' : '+g+' · '+(p+g))).join('')).join('')+'</details>'
}
const gesamtNamen={alt:'Alt',team:'Team',form:'Form',markt:'Markt'}
function gesamtLinie(l){
 const seite=(name,p,i)=>{
  const [buch,...q]=l.kurse.reduce((a,b)=>a[i]>=b[i]?a:b)
  return '<div>'+name+' '+zahl(l.linie)+'<strong>'+proz(p)+'</strong><small>Quote '+zahl(q[i-1],2)+' · '+esc(buch)+'</small><button type="button" class="merken" data-summe="'+i+'">+ Meine Wetten</button></div>'
 }
 return '<div class="sumseiten">'+seite('Über',l.ueber,1)+seite('Unter',l.unter,2)+'</div>'+
  (Number.isInteger(l.linie)?'<small>Einsatz zurück bei '+l.linie+' Punkten · '+proz(100-l.ueber-l.unter)+'</small>':'')+
  (l.varianten?'<details><summary>Alternative Prognosen</summary><small>Punkte · Über / Unter</small>'+
  Object.entries(l.varianten).map(([k,v])=>zeile(gesamtNamen[k],zahl(v.modell)+' · '+v.chancen.map(proz).join(' / '))).join('')+'</details>':'')+
  '<details><summary>Quotenvergleich · Über / Unter</summary>'+l.kurse.map(([name,a,b])=>zeile(esc(name),zahl(a,2)+' / '+zahl(b,2))).join('')+'</details>'
}
function gesamtZeigen(q){
 const jetzt=Date.now(), karten=el('karten')
 const alle=Object.entries(d.gesamt||{}).map(([id,s])=>({...s,id})).filter(s=>Date.parse(s.zeit)>jetzt)
 const liste=alle.filter(s=>s.teams.join(' ').toLowerCase().includes(q)).sort((a,b)=>Date.parse(a.zeit)-Date.parse(b.zeit))
 karten.replaceChildren()
 el('mehr').hidden=true
 el('pause').hidden=!!alle.length
 if(!alle.length)el('termin').textContent=naechsterLauf(jetzt)
 el('info').hidden=false
 el('info').textContent=(d.gesamtHinweis||'')+' '+(liste.length?'Gesamtpunkte inkl. Verlängerung · Heimteam zuerst · Uhrzeit Berlin · Testmodell':alle.length?'Keine passenden Teams.':'Noch keine kommenden Partien im Gesamtpunkte-Archiv.')
 const ab=d.strategien||{}
 el('abHeute').innerHTML='<h2>Strategiewetten · Gesamtpunkte</h2><small>Formmodell · Tipico DE / Winamax DE bevorzugt · Nur bei positivem geschätztem Erwartungswert. Die Auswahl kann sich bis Spielbeginn ändern.</small>'+
  '<div class="abZeilen">'+Object.keys(abRegeln).map(k=>{
   const spiele=liste.filter(s=>ab[s.id]?.namen.includes(k))
   return '<div class="abTipp ab'+k+'"><strong>Strategie '+k+' · '+spiele.length+'</strong><small>'+abRegeln[k]+'</small>'+
    (spiele.length?spiele.map(s=>'<button type="button" class="abTipp" data-sprung="'+liste.indexOf(s)+'">'+abText(ab[s.id])+'Zum Spiel ↓</button>').join(''):'<p>Aktuell kein passender Tipp.</p>')+'</div>'
  }).join('')+'</div><small>Die hervorgehobene Wette verwendet die angegebene Anbieterquote. Die Spielkarte zeigt zusätzlich das alte Modell und Bestquoten anderer Anbieter.</small>'
 el('abHeute').querySelectorAll('button').forEach(b=>b.onclick=()=>{
  const ziel=karten.children[Number(b.dataset.sprung)]
  ziel.scrollIntoView({block:'start'})
  ziel.querySelector('select')?.focus({preventScroll:true})
 })
 for(const s of liste){
  const tipp=ab[s.id]
  const karte=document.createElement('article'), m=s.modell
  karte.dataset.spiel=s.id
  karte.dataset.start=s.zeit
  karte.className='gesamt'
  karte.innerHTML='<small>'+datum(s.zeit)+' Uhr · '+esc(s.teams.join(' – '))+'</small>'
  if(tipp)karte.innerHTML+=abMarke(tipp)
  if(!m)karte.innerHTML+='<p>Zu wenige vollständige Teamspiele für eine Schätzung.</p>'
  else {
   const meldungen=m.teams.map(x=>[x.aus.length?'Ausfall · '+x.aus.join(', '):'',x.fraglich.length?'Fraglich · '+x.fraglich.join(', '):''].filter(Boolean).map(y=>'<small class="vorteil">'+esc(x.team+' · '+y)+'</small>').join('')).join('')
   karte.innerHTML+='<div class="sumkopf"><h2>Erwartete Punkte</h2><strong>'+zahl(m.wert)+'</strong></div>'+
    zeile(esc(m.teams[0].team)+' '+zahl(m.teams[0].punkte),esc(m.teams[1].team)+' '+zahl(m.teams[1].punkte))+
    (veraltet()?'<small class="vorteil">Keine aktuelle Einsatzprüfung. Letzte Schätzung vom '+datum(s.berechnet)+' Uhr.</small>':meldungen)+
    (s.linien.length?'<select aria-label="Gesamtpunktlinie '+esc(s.teams.join(' – '))+'">'+s.linien.map(l=>'<option>'+zahl(l.linie)+' Punkte · '+l.kurse.length+' Anbieter</option>').join('')+'</select><div class="sumlinie"></div><small>Quotenstand '+datum(s.stand)+' Uhr</small>':'<p class="leise">Noch keine beidseitige Quote verfügbar.</p>')+
    gesamtDetails(m)
   const feld=karte.querySelector('select')
   if(feld){
    if(tipp)feld.selectedIndex=Math.max(0,s.linien.findIndex(l=>l.linie===tipp.linie))
    feld.onchange=()=>{karte.querySelector('.sumlinie').innerHTML=gesamtLinie(s.linien[feld.selectedIndex])}
    feld.onchange()
   }
  }
  karten.append(karte)
 }
}

function gesamtRuecktest(q){
 const ziel=el('gesamtbilanz')
 const stichprobe=id=>Object.values(d[id]).flatMap(tag=>tag.spiele).filter(s=>
  (!el('mitBericht').checked||s.bericht)&&s.teams.join(' ').toLowerCase().includes(q))
 const basis=stichprobe(el('gesamtgruppe').value)
 const aktiv=wettfilter.map(id=>el(id).selectedIndex)
 function passt(t,filter){
  const [abstand,seite,bereich]=filter
  const quote=t.quoten[t.i]
  return (!abstand||t.abstand>=Number(el('gAbstand').options[abstand].value))&&
   (!seite||t.i===seite-1)&&(!bereich||bereich===(quote<1.85?1:quote<1.90?2:quote<1.95?3:4))
 }
 function auswertung(key,basisdaten=basis){
 const daten=key==='alt'?basisdaten:basisdaten.map(s=>({...s,...s.varianten[key]}))
 const wetten=[]
 for(const s of daten){
  // Pro Spiel höchstens ein Tipp. Entscheidung vor der Abrechnung.
  const rand=100-sum(s.chancen)
  const ew=s.chancen.map((p,i)=>p*s.quoten[i]+rand-100)
  const i=ew[0]>=ew[1]?0:1
  if(ew[i]<=0)continue
  const diff=(sum(s.punkte)-s.linie)*(i===0?1:-1)
  const abstand=Math.round(1000*(s.modell-s.linie)*(i===0?1:-1))/1000
  wetten.push({...s,i,abstand,netto:diff===0?0:diff>0?Math.round(s.quoten[i]*100)-100:-100})
 }
 return {daten,alle:wetten,wetten:wetten.filter(t=>passt(t,aktiv))}
 }
 const key=el('gesamtmethode').value
 const {daten,wetten,alle}=auswertung(key)
 if(!daten.length){ziel.innerHTML='<p>Keine passenden Spiele.</p>';return}
 const saldo=n=>(n>0?'+':'')+euro(n)
 const ergebnis=a=>({netto:sum(a.map(t=>t.netto)),einsatz:100*a.length})
 const tage=zusammen(wetten,spieltag).map(ergebnis)
 const intervall=tagesIntervall(tage)
 const fehler=k=>zahl(sum(daten.map(s=>Math.abs(s[k]-sum(s.punkte))))/daten.length,2)
 const gewertet=daten.filter(s=>sum(s.punkte)!==s.linie)
 const brier=f=>gewertet.length?zahl(sum(gewertet.map(s=>(f(s)-Number(sum(s.punkte)>s.linie))**2))/gewertet.length,4):'–'
 const reihe=(name,a)=>{
  const v=ergebnis(a),k=a.filter(t=>t.netto>0).length,push=a.filter(t=>!t.netto).length
  return [name,a.length,k,push,a.length?saldo(v.netto):'–',a.length?proz(100*v.netto/v.einsatz):'–']
 }
 function filterTabelle(id,j){
  const feld=el(id)
  const zeilen=Array.from(feld.options,(o,i)=>{
   const f=aktiv.slice()
   f[j]=i
   const a=alle.filter(t=>passt(t,f)),r=reihe(esc(o.text),a)
   return [r[0],r[1],r[2],r[4],r[5]]
  })
  const titel=['Abstand','Wettseite','Quote'][j]
  return '<div class="tabscroll">'+pruefTabelle(titel,['Filter','Tipps','Treffer','Netto','Rendite'],zeilen)+'</div>'
 }
 const vergleich=wettfilter.map(filterTabelle).join('')
 const grund=reihe('Ohne Wettfilter',alle)
 ziel.innerHTML='<p>'+daten.length+' Spiele · '+new Set(daten.map(spieltag)).size+' Spieltage · '+daten.filter(s=>s.bericht).length+' mit Verletzungsbericht für beide Teams am Spieltag</p>'+
  '<div class="tabscroll">'+pruefTabelle('Alle Modelle · 1 € pro Tipp',['Modell','Tipps','Treffer','Netto','Rendite','Fehler ↓'],
   Object.entries(gesamtNamen).map(([k,name])=>{
    const a=auswertung(k),r=reihe(name,a.wetten)
    return [name,r[1],r[2],r[4],r[5],zahl(sum(a.daten.map(s=>Math.abs(s.modell-sum(s.punkte))))/a.daten.length,2)]
   }))+
  '</div><small>Fehler in Punkten über alle Spiele. Jede Methode entscheidet separat, ob sie eine Wette auswählt.</small>'+
  '<h3>'+gesamtNamen[key]+' · Filtervergleich</h3>'+
  '<p>Ohne die drei Wettfilter · '+grund[1]+' Tipps · '+grund[4]+' · '+grund[5]+'</p>'+
  '<small>Jede Tabelle variiert einen Filter und behält die beiden anderen bei. Markiert ist die aktive Kombination. Die Abstandsgruppen überschneiden sich. Kleine Gruppen und viele Vergleiche können Zufallstreffer erzeugen.</small>'+
  '<div id="filtertabellen">'+vergleich+'</div>'+
  '<div class="tabscroll">'+pruefTabelle(gesamtNamen[key]+' · Gleiche Filter in allen Testgruppen',
   ['Gruppe','Tipps','Treffer','Netto','Rendite'],
   [['gesamttest','268 Spiele'],['vorjahr','147 Spiele'],['neu','8 Spiele'],['januar','Januar 2026']].map(([id,titel])=>{
    const a=auswertung(key,stichprobe(id)),r=reihe(titel,a.wetten)
    return [titel,r[1],r[2],r[4],r[5]]
   }))+'</div><small>Die 233 Spiele aus Januar 2026 waren in den vorherigen Rücktests nicht enthalten. Die Teams können sich zwischen den Testgruppen wiederholen.</small>'+
  '<div class="tabscroll">'+pruefTabelle(gesamtNamen[key]+' · Details',['Seite','Tipps','Treffer','Zurück','Netto','Rendite'],
    [reihe('Alle',wetten),reihe('Über',wetten.filter(t=>!t.i)),reihe('Unter',wetten.filter(t=>t.i))])+
  '</div><p>95-%-Bereich für die Rendite · '+(intervall?intervall.map(proz).join(' bis '):'zu wenige Spieltage')+'</p>'+
  '<small>Wiederholte Stichproben ganzer Spieltage. Enthält der Bereich null, ist auch ein Ergebnis ohne Gewinn mit den Daten vereinbar.</small>'+
  '<h3>Durchschnittlicher absoluter Fehler in Punkten</h3>'+
  zeile(gesamtNamen[key],fehler('modell'))+zeile('Einfacher Punkteschnitt',fehler('einfach'))+zeile('DraftKings-Schlusslinie',fehler('linie'))+
  '<h3>Prognosefehler der Wahrscheinlichkeiten</h3>'+
  zeile('Brier-Score · Modell',brier(s=>s.chancen[0]/sum(s.chancen)))+
  zeile('Brier-Score · Markt ohne Marge',brier(s=>s.quoten[1]/sum(s.quoten)))+
  '<small>Kleinere Fehler sind besser. Die Punkteschätzung wird an allen Spielen geprüft. Für den Brier-Score zählen nur Entscheidungen ohne Rückzahlung.</small>'+
  '<details'+(ziel.querySelector('details[open]')?' open':'')+'><summary>Einzelwetten · '+wetten.length+'</summary>'+wetten.slice().reverse().map(t=>
   '<p><b>'+datum(t.zeit)+' · '+esc(t.teams.join(' – '))+'</b><br>'+
   (t.i?'Unter ':'Über ')+zahl(t.linie)+' · Quote '+zahl(t.quoten[t.i],2)+' · '+proz(t.chancen[t.i])+
   '<br>Abstand '+zahl(t.abstand,2)+' Pkt. · Modell '+zahl(t.modell)+' · Ergebnis '+t.punkte.join(' : ')+' ('+sum(t.punkte)+') · '+(t.netto?saldo(t.netto):'Einsatz zurück')+
   '<br><small>'+(t.bericht?'Berücksichtigte Ausfälle · '+(esc(t.fehlt.join(', '))||'keine'):'Ohne Ausfallkorrektur')+
   ' · <a href="https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/events/'+t.id+'/competitions/'+t.id+'/odds">Quoten</a></small></p>').join('')+'</details>'
 el('filtertabellen').querySelectorAll('tbody').forEach((body,j)=>body.rows[aktiv[j]].classList.add('aktiv'))
}
