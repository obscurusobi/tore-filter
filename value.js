function valueKey(x){
 return JSON.stringify([x.spiel,x.id,x.markt,x.linie])
}
function valueZeigen(){
 const suche=el('valueSuche').value.trim().toLowerCase(),art=el('valueArt').value
 const index=new Map(tipps.map(t=>[valueKey(t),t]))
 const profil=new Set(profilAuswahl(tipps))
 const jetzt=Date.now()
 const liste=(d.valueLive||[]).filter(x=>!veraltet()&&Date.parse(x.zeit)>jetzt&&jetzt-Date.parse(x.kurszeit)<=14400000&&index.has(valueKey(x))&&
  (!art||(art==='A'?x.strategieA:x.markt===art))&&(x.name+' '+x.teams.join(' ')).toLowerCase().includes(suche))
 const sort=el('valueSort').value
 if(sort==='zeit')liste.sort((a,b)=>Date.parse(a.zeit)-Date.parse(b.zeit))
 if(sort==='markt')liste.sort((a,b)=>b.modell-b.marktwert-(a.modell-a.marktwert))
 el('valueInfo').textContent=veraltet()?'Verletzungsbericht veraltet. Die Auswahl pausiert.':
  liste.length?liste.length+' Angebote · '+new Set(liste.map(x=>x.spiel+x.id)).size+' Spieler · +EV ist keine Gewinngarantie.':'Keine passenden Angebote mit aktueller Gegenquote.'
 el('valueKarten').innerHTML=liste.map((x,i)=>{
  const t=index.get(valueKey(x)),p=t.matchup?.punkte
  const marken=[...(t.abstandsfilter||[]).map(k=>'Abstand '+k),...(t.goldBasis||[]),...(t.rolleABC||[]).map(k=>'Rolle '+k)]
  if(profil.has(t))marken.push(...profilNamen(t).map(k=>'Profil '+k))
  if(t.bestfilter)marken.push('Bestfilter')
  if(t.goldPlatz)marken.push(t.goldPlatz<=5?'Top 5 + 6':'Top 6')
  const diff=x.markt==='DD'||!Number.isFinite(p)?null:(p-x.linie)*(x.markt==='Über'?1:-1)
  const a=(d.valueA||{})[x.spiel+'|'+x.id]
  const start=d.valueArchiv?.[x.spiel+'|'+x.id]
  const aktiv=start&&valueKey(start)===valueKey(x)
  return '<section class="abTipp '+(x.strategieA?'abA':'abB')+'">'+
   (x.strategieA?'<strong class="vorteil">★ Value-Strategie A · '+zahl(100*diff/x.linie,1)+' % unter der Linie</strong>':'')+'<small>'+datum(x.zeit)+' · '+esc(x.teams.join(' – '))+'</small>'+
   '<h3>'+esc(x.name)+' · '+marktKonto(x)+'</h3>'+
   zeile(esc(x.buch)+' · '+zahl(x.quote,2),'EV +'+zahl(x.ev,2)+' %')+
   zeile('Modell / Markt ohne Marge',proz(x.modell)+' / '+proz(x.marktwert))+
   zeile('Modellvorsprung',zahl(x.modell-x.marktwert)+' %-Punkte')+
   (diff===null?'':zeile('Prognose / Abstand',zahl(p,2)+' / '+(diff>0?'+':'')+zahl(diff,2)+' Pkt.'))+
   '<small>'+esc(marken.join(' · '))+'</small>'+deutschePreise(t)+
   '<details><summary>Marktpreis und Historie</summary>'+
   zeile('Quote erfasst',datum(x.kurszeit))+zeile('Gegenquote · '+esc(x.buch),zahl(x.gegen,2))+
   zeile('Quotenaufschlag',proz(x.marge))+zeile('Faire Marktquote',zahl(100/x.marktwert,2))+
   zeile('Faire Modellquote',zahl(100/x.modell,2))+
   zeile('Treffer letzte Spiele',sum(t.serie)+' / '+t.serie.length)+
   '<small>Marktanteil = Kehrwert der Quote geteilt durch die Summe beider Kehrwerte. EV = Modellwahrscheinlichkeit × Quote − 1. Ohne Gebühren.</small></details>'+
   form(t)+
   (a&&valueKey(a)===valueKey(x)?'<p>Im A-Test · '+esc(a.buch)+' · '+zahl(a.quote,2)+'</p>':'')+
   (aktiv?'<p>Im allgemeinen Zukunftstest · '+esc(start.buch)+' · '+zahl(start.quote,2)+'</p>':'')+
   '<button type="button" class="merken" data-value-index="'+i+'">+ Meine Wetten</button></section>'
 }).join('')
 el('valueKarten').onclick=e=>{
  const x=liste[e.target.closest('[data-value-index]')?.dataset.valueIndex]
  if(!x)return
  formularKonto({...angebotKonto(index.get(valueKey(x))),kurs:x.quote})
  tab=KONTO
  anzeigen()
  el('konto').scrollIntoView()
 }
}
el('valueSuche').oninput=el('valueArt').onchange=el('valueSort').onchange=valueZeigen

function valueBilanz(){
 valueTabelle('value',d.valueArchiv)
 valueTabelle('valueA',d.valueA)
}
function valueTabelle(id,archiv){
 const cent=abCent(el(id+'Cent').value),box=el(id+'Saldo')
 const liste=abrechnungen(Object.values(archiv||{}).map(x=>[{...x,kurse:{[x.buch]:x.quote}},[x.buch]]),cent)
 const clv=t=>100*(t.quote/t.letzteQuote-1)
 const paare=liste.map(x=>x.t).filter(t=>t.letzteQuote&&Date.parse(t.zeit)<=Date.now())
 const offen=box.querySelector('details[open]')
 box.innerHTML=zeile('Tipps / offen',liste.length+' / '+liste.filter(x=>x.status==='Offen').length)+
  bilanzTabelle(liste,['Winamax DE','Tipico DE'],true)+
  zeile('Ø CLV · '+paare.length+' Vergleiche',paare.length?zahl(sum(paare.map(clv))/paare.length,2)+' %':'–')+
  zeile('Bessere Einstiegsquote',paare.filter(x=>clv(x)>0).length+' / '+paare.length)+
  '<small>CLV = Einstiegsquote ÷ letzte spätere Vorabquote − 1. Gleicher Anbieter, gleiche Linie und Richtung. Nur gestartete Spiele mit Folgeabruf. Keine garantierte Schlussquote. Keine Margenbereinigung beim CLV.</small>'+
  '<details'+(offen?' open':'')+'><summary>Einzelwetten</summary>'+liste.map(({t,status,ertrag})=>
   '<p><b>'+esc(t.name)+' · '+marktKonto(t)+'</b><br>'+datum(t.zeit)+' · '+esc(t.buch)+'<br>Modell '+proz(t.modell)+' · Markt '+proz(t.marktwert)+' · EV +'+proz(t.ev)+
   (t.prognose!=null?'<br>Prognose '+zahl(t.prognose,2)+' Punkte · '+zahl(100*(t.linie-t.prognose)/t.linie,1)+' % unter Linie':'')+'<br>Einstieg '+datum(t.stand)+' · '+zahl(t.quote,2)+
   (t.letzteQuote?'<br>Letzter Abruf '+datum(t.letzterStand)+' · '+zahl(t.letzteQuote,2)+' · '+(Date.parse(t.zeit)>Date.now()?'vorläufig ':'CLV ')+zahl(clv(t),2)+' %':' · kein Folgeabruf')+
   '<br>'+status+(ertrag===null?'':' · '+euro(ertrag))+'</p>').join('')+'</details>'
}
einsatzFeld(el('valueCent'),'nba.value.einsatz',valueBilanz,500)

einsatzFeld(el('valueACent'),'nba.valueA.einsatz',valueBilanz,500)
