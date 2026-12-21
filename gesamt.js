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
function gesamtLinie(l){
 const seite=(name,p,i)=>{
  const [buch,...q]=l.kurse.reduce((a,b)=>a[i]>=b[i]?a:b)
  return '<div>'+name+' '+zahl(l.linie)+'<strong>'+proz(p)+'</strong><small>Quote '+zahl(q[i-1],2)+' · '+esc(buch)+'</small></div>'
 }
 return '<div class="sumseiten">'+seite('Über',l.ueber,1)+seite('Unter',l.unter,2)+'</div>'+
  (Number.isInteger(l.linie)?'<small>Einsatz zurück bei '+l.linie+' Punkten · '+proz(100-l.ueber-l.unter)+'</small>':'')+
  '<details><summary>Quotenvergleich · Über / Unter</summary>'+l.kurse.map(([name,a,b])=>zeile(esc(name),zahl(a,2)+' / '+zahl(b,2))).join('')+'</details>'
}
function gesamtZeigen(q){
 const jetzt=Date.now(), karten=el('karten')
 const alle=Object.values(d.gesamt||{}).filter(s=>Date.parse(s.zeit)>jetzt)
 const liste=alle.filter(s=>s.teams.join(' ').toLowerCase().includes(q)).sort((a,b)=>Date.parse(a.zeit)-Date.parse(b.zeit))
 karten.replaceChildren()
 el('mehr').hidden=true
 el('pause').hidden=!!alle.length
 if(!alle.length)el('termin').textContent=naechsterLauf(jetzt)
 el('info').hidden=false
 el('info').textContent=(d.gesamtHinweis||'')+' '+(liste.length?'Gesamtpunkte inkl. Verlängerung · Heimteam zuerst · Uhrzeit Berlin · Testmodell':alle.length?'Keine passenden Teams.':'Noch keine kommenden Partien im Gesamtpunkte-Archiv.')
 for(const s of liste){
  const karte=document.createElement('article'), m=s.modell
  karte.dataset.start=s.zeit
  karte.className='gesamt'
  karte.innerHTML='<small>'+datum(s.zeit)+' Uhr · '+esc(s.teams.join(' – '))+'</small>'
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
    feld.onchange=()=>{karte.querySelector('.sumlinie').innerHTML=gesamtLinie(s.linien[feld.selectedIndex])}
    feld.onchange()
   }
  }
  karten.append(karte)
 }
}
