function valueKey(x){
 return JSON.stringify([x.spiel,x.id,x.markt,x.linie])
}
function valueZeigen(){
 const suche=el('valueSuche').value.trim().toLowerCase(),art=el('valueArt').value
 const index=new Map(tipps.map(t=>[valueKey(t),t]))
 const profil=new Set(profilAuswahl(tipps))
 const jetzt=Date.now()
 const neu=el('fehlerModell').value==='neu',filter=el('fehlerWahl').value
 const passt=x=>{
  if(!filter)return true
  const z=x.analyse
  if(!z)return false
  if(filter==='genau')return z.fehler<=3
  const sign=x.markt==='Über'?1:-1
  if(filter==='richtung')return sign*z.bias>0
  return (neu?z.abstand:sign*(index.get(valueKey(x)).matchup.punkte-x.linie))>z.fehler
 }
 const liste=((neu?d.fehlerLive:d.valueLive)||[]).filter(x=>!veraltet()&&Date.parse(x.zeit)>jetzt&&jetzt-Date.parse(x.kurszeit)<=14400000&&index.has(valueKey(x))&&passt(x)&&
  (!art||(art==='A'?x.strategieA:x.markt===art||x.strategienBC?.includes(art)))&&(x.name+' '+x.teams.join(' ')).toLowerCase().includes(suche))
 const sort=el('valueSort').value
 if(sort==='zeit')liste.sort((a,b)=>Date.parse(a.zeit)-Date.parse(b.zeit))
 if(sort==='markt')liste.sort((a,b)=>b.modell-b.marktwert-(a.modell-a.marktwert))
 el('valueInfo').textContent=veraltet()?'Verletzungsbericht veraltet. Die Auswahl pausiert.':
  liste.length?liste.length+' Angebote · '+new Set(liste.map(x=>x.spiel+x.id)).size+' Spieler · +EV ist keine Gewinngarantie.':'Keine passenden Angebote mit aktueller Gegenquote.'
 el('valueKarten').innerHTML=liste.map((x,i)=>{
  const t=index.get(valueKey(x)),z=x.analyse,p=neu?z.punkte:t.matchup?.punkte
  const marken=[...(t.abstandsfilter||[]).map(k=>'Abstand '+k),...(t.goldBasis||[]),...(t.rolleABC||[]).map(k=>'Rolle '+k)]
  if(profil.has(t))marken.push(...profilNamen(t).map(k=>'Profil '+k))
  if(t.bestfilter)marken.push('Bestfilter')
  if(t.goldPlatz)marken.push(t.goldPlatz<=5?'Top 5 + 6':'Top 6')
  const diff=x.markt==='DD'||!Number.isFinite(p)?null:(p-x.linie)*(x.markt==='Über'?1:-1)
  const a=(d.valueA||{})[x.spiel+'|'+x.id]
  const start=d.valueArchiv?.[x.spiel+'|'+x.id]
  const aktiv=start&&valueKey(start)===valueKey(x)
  return '<section class="abTipp '+(x.strategieA?'abA':'abB')+'">'+
   (x.strategienBC||[]).map(k=>{
    const eintrag=d['value'+k]?.[x.spiel+'|'+x.id]
    const info=k==='B'?'schwache Abwehr':'Ø Fehler '+zahl(z.fehler,2)+' Pkt.'
    return '<strong class="vorteil">★ Value-Strategie '+k+' · '+info+'</strong>'+
     (eintrag&&valueKey(eintrag)===valueKey(x)?'<small>Im '+k+'-Test · '+esc(eintrag.buch)+' · '+zahl(eintrag.quote,2)+'</small>':'')
   }).join('')+
   (x.strategieA?'<strong class="vorteil">★ Value-Strategie A · '+zahl(100*diff/x.linie,1)+' % unter der Linie</strong>':'')+'<small>'+datum(x.zeit)+' · '+esc(x.teams.join(' – '))+'</small>'+
   '<h3>'+esc(x.name)+' · '+marktKonto(x)+'</h3>'+
   zeile(esc(x.buch)+' · '+zahl(x.quote,2),'EV +'+zahl(x.ev,2)+' %')+
   zeile('Modell / Markt ohne Marge',proz(x.modell)+' / '+proz(x.marktwert))+
   zeile('Modellvorsprung',zahl(x.modell-x.marktwert)+' %-Punkte')+
   (diff===null?'':zeile('Prognose / Abstand',zahl(p,2)+' / '+(diff>0?'+':'')+zahl(diff,2)+' Pkt.'))+
   (z?'<details><summary>Ø Fehler '+zahl(z.fehler)+' Pkt. · '+z.n+' Einsätze</summary>'+
    zeile('Ø erzielt minus Prognose',zahl(z.bias)+' Pkt.')+
    zeile('Prognose alt → Test',zahl(t.matchup.punkte)+' → '+zahl(z.punkte))+
    zeile('Chance alt → Test',proz(t.matchup.wert)+' → '+proz(z.wert))+
    zeile('EV alt → Test',proz(t.matchup.wert*x.quote-100)+' → '+proz(z.wert*x.quote-100))+
    '<small>Bis zu 20 frühere Prognosen. Korrektur = Summe der Abweichungen geteilt durch Anzahl + 5. Kleine Stichproben wirken dadurch schwächer.</small></details>':'<small>Weniger als drei frühere Punkteprognosen oder kein Punktemarkt.</small>')+
   '<small>'+esc(marken.join(' · '))+'</small>'+deutschePreise(t)+
   '<details><summary>Marktpreis und Historie</summary>'+
   zeile('Quote erfasst',datum(x.kurszeit))+zeile('Gegenquote · '+esc(x.buch),zahl(x.gegen,2))+
   zeile('Quotenaufschlag',proz(x.marge))+zeile('Faire Marktquote',zahl(100/x.marktwert,2))+
   zeile('Faire Modellquote',zahl(100/x.modell,2))+
   zeile('Treffer letzte Spiele',sum(t.serie)+' / '+t.serie.length)+
   '<small>Marktanteil = Kehrwert der Quote geteilt durch die Summe beider Kehrwerte. EV = Modellwahrscheinlichkeit × Quote − 1. Ohne Gebühren.</small></details>'+
   heatMarke(t)+wurfHeatmap(t)+duellKarte(t)+form(t)+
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
el('fehlerModell').onchange=()=>{
 const neu=el('fehlerModell').value==='neu'
 const art=el('valueArt')
 if((neu?['DD','A']:['B','C']).includes(art.value))art.value=''
 valueZeigen()
}
el('fehlerWahl').onchange=el('valueSuche').oninput=el('valueSort').onchange=valueZeigen
el('valueArt').onchange=()=>{
 const art=el('valueArt').value
 if(['B','C'].includes(art))el('fehlerModell').value='neu'
 if(['DD','A'].includes(art))el('fehlerModell').value=''
 valueZeigen()
}

function alternativName(code){
 return code.startsWith('heat')?heatName(code.slice(4)):'Value '+code.slice(5)
}
function valueBilanz(){
 for(const k of 'ABCD')valueTabelle('multi'+k,d['multi'+k])
 for(const k of 'ABC')valueTabelle('alt'+k,d['alt'+k])
 valueTabelle('alternativen',d.alternativenArchiv)
 for(const k of 'ABCDEFGHIJKLMN')valueTabelle('heat'+k,d['heat'+k])
 valueTabelle('value',d.valueArchiv)
 valueTabelle('valueA',d.valueA)
 valueTabelle('valueB',d.valueB)
 valueTabelle('valueC',d.valueC)
 valueTabelle('fehler',d.fehlerArchiv)
}
function valueTabelle(id,archiv){
 const cent=abCent(el(id+'Cent').value),box=el(id+'Saldo')
 const liste=abrechnungen(Object.values(archiv||{}).map(x=>[{...x,kurse:{[x.buch]:x.quote}},[x.buch]]),cent)
 const alt=id==='alternativen'||/^alt[ABC]$/.test(id)
 if(alt)for(const x of liste)x.namen=Object.keys(x.t.signale).map(alternativName)
 const gruppen=alt?[...new Set(liste.flatMap(x=>x.namen))].sort():['Winamax DE','Tipico DE']
 const clv=t=>100*(t.quote/t.letzteQuote-1)
 const paare=liste.map(x=>x.t).filter(t=>t.letzteQuote&&Date.parse(t.zeit)<=Date.now())
 const offen=box.querySelector('details[open]')
 box.innerHTML=zeile('Tipps / offen',liste.length+' / '+liste.filter(x=>x.status==='Offen').length)+
  bilanzTabelle(liste,gruppen,true,alt)+
  zeile('Ø CLV · '+paare.length+' Vergleiche',paare.length?zahl(sum(paare.map(clv))/paare.length,2)+' %':'–')+
  zeile('Bessere Einstiegsquote',paare.filter(x=>clv(x)>0).length+' / '+paare.length)+
  '<small>CLV = Einstiegsquote ÷ letzte spätere Vorabquote − 1. Gleicher Anbieter, gleiche Linie und Richtung. Nur gestartete Spiele mit Folgeabruf. Keine garantierte Schlussquote. Keine Margenbereinigung beim CLV.</small>'+
  '<details'+(offen?' open':'')+'><summary>Einzelwetten</summary>'+liste.map(({t,status,ertrag})=>
   '<p><b>'+esc(t.name)+' · '+marktKonto(t)+'</b><br>'+datum(t.zeit)+' · '+esc(t.buch)+(t.mehrfach?'<br>'+t.mehrfach.map(k=>esc(alternativName(k))+' '+proz(t.signale[k])).join(' · '):'<br>Modell '+proz(t.modell)+' · Markt '+proz(t.marktwert)+' · EV +'+proz(t.ev))+
   (alt?'<br>'+Object.entries(t.signale).map(([k,p])=>esc(alternativName(k))+' '+proz(p)).join(' · ')+(t.nachtrag?'<br>Aus gespeichertem Vorabstand nachgetragen':''):'')+
   (t.variante?'<br>'+esc(t.variante)+' · Stil '+zahl(t.stilDelta,2)+' Pkt.':'')+(t.fenster?'<br>'+heatName(t.heat)+' · +'+zahl(t.zone)+' % · '+t.wuerfe+' Würfe':'')+(t.prognose!=null?'<br>Prognose '+zahl(t.prognose,2)+' Punkte · '+zahl(100*(t.linie-t.prognose)/t.linie,1)+' % unter Linie':'')+'<br>Einstieg '+datum(t.stand)+' · '+zahl(t.quote,2)+
   (t.letzteQuote?'<br>Letzter Abruf '+datum(t.letzterStand)+' · '+zahl(t.letzteQuote,2)+' · '+(Date.parse(t.zeit)>Date.now()?'vorläufig ':'CLV ')+zahl(clv(t),2)+' %':' · kein Folgeabruf')+
   '<br>'+status+(ertrag===null?'':' · '+euro(ertrag))+'</p>').join('')+'</details>'
}
for(const k of 'ABCD')einsatzFeld(el('multi'+k+'Cent'),'nba.multi.'+k,valueBilanz,500)
for(const k of 'ABC')einsatzFeld(el('alt'+k+'Cent'),'nba.alternativen.'+k,valueBilanz,500)
einsatzFeld(el('alternativenCent'),'nba.alternativen.einsatz',valueBilanz,500)
einsatzFeld(el('valueCent'),'nba.value.einsatz',valueBilanz,500)

einsatzFeld(el('valueACent'),'nba.valueA.einsatz',valueBilanz,500)

einsatzFeld(el('fehlerCent'),'nba.fehler.einsatz',valueBilanz,500)
einsatzFeld(el('valueBCent'),'nba.valueB.einsatz',valueBilanz,500)
einsatzFeld(el('valueCCent'),'nba.valueC.einsatz',valueBilanz,500)
for(const k of 'ABCDEFGHIJKLMN')einsatzFeld(el('heat'+k+'Cent'),'nba.heat.'+k,valueBilanz,500)

function heatName(k){
 return ({G:'Heatmap D + Minuten',H:'Value A + Minuten',I:'Value B + Streuung',J:'Heatmap D + Offensive',K:'Heatmap F + Offensive',L:'Automatische Modellwahl',M:'Spielertyp',N:'Heatmap D + Stil und Deckung'})[k]||'Heatmap '+k
}
function testInfo(x){
 if(x.variante)return zeile('Modell',esc(x.variante))+zeile('Stilkorrektur',zahl(x.stilDelta,2)+' Pkt.')
 return x.startChance==null?'':zeile('Startchance bei Einsatz',proz(x.startChance))+
  (x.offensivPunkte!=null?zeile('Offensivprognose',zahl(x.offensivPunkte,1)+' Pkt.'):'')+
  zeile('Minuten / Streuung',zahl(x.testMinuten,1)+' Min. / '+zahl(x.testStreuung,1)+' Pkt.')
}
function heatMarke(t,kurz=false){
 if(tab===4||veraltet()||Date.parse(t.zeit)<=Date.now())return ''
 const codes=(d.heatLive||[]).filter(x=>x.spiel===t.spiel&&x.id===t.id&&(kurz||valueKey(t)===valueKey(x))&&Date.now()-Date.parse(x.kurszeit)<=14400000)
 return codes.length?'<small class="vorteil">★ '+codes.map(x=>heatName(x.heat)+(kurz?' · '+esc(x.markt)+' '+zahl(x.linie):'')).join(' / ')+'</small>':''
}
function heatZeigen(){
 const index=new Map(tipps.map(t=>[valueKey(t),t])),wahl=el('heatWahl').value
 const liste=(d.heatLive||[]).filter(x=>(!wahl||wahl===x.heat||(wahl==='neu'&&'GHIJKLMN'.includes(x.heat)))&&index.has(valueKey(x))&&Date.parse(x.zeit)>Date.now()&&Date.now()-Date.parse(x.kurszeit)<=14400000&&!veraltet())
 const box=el('heatListe')
 box.innerHTML=liste.map((x,i)=>{
  const t=index.get(valueKey(x)),start=d['heat'+x.heat]?.[x.spiel+'|'+x.id]
  return '<section class="abTipp ab'+x.heat+'"><strong>★ '+heatName(x.heat)+' · '+datum(x.zeit)+'</strong><br>'+esc(x.teams.join(' – '))+
   '<h3>'+esc(x.name)+' · '+esc(x.markt)+' '+zahl(x.linie)+' Punkte</h3>'+
   zeile(esc(x.buch)+' · '+zahl(x.quote,2),'EV +'+zahl(x.ev)+' %')+
   testInfo(x)+(x.fenster?zeile('Zonenvorteil · '+x.fenster+' Spiele','+'+zahl(x.zone,2)+' % · '+x.wuerfe+' Würfe'):'')+
   zeile('Modell / Markt ohne Marge',proz(x.modell)+' / '+proz(x.marktwert))+
   (x.heat==='C'?'<small>'+(x.analyse?'Mit Spielerkorrektur':'Bisheriges Modell · zu wenige frühere Prognosen')+'</small>':'')+
   (start?'<small>Im Test gespeichert · '+esc(start.markt)+' '+zahl(start.linie)+' bei '+esc(start.buch)+' · '+zahl(start.quote,2)+'</small>':'')+
   (x.fenster?wurfHeatmap(t).replace('value="20" selected','value="20"').replace('value="'+x.fenster+'"','value="'+x.fenster+'" selected'):wurfHeatmap(t))+
   duellKarte(t)+form(t)+'<button type="button" class="merken" data-heat="'+i+'">+ Meine Wetten</button></section>'
 }).join('')||'<p>'+(veraltet()?'Verletzungsbericht veraltet. Die Auswahl pausiert.':'Aktuell keine passenden Heatmap-Wetten.')+'</p>'
 box.onclick=e=>{
  const x=liste[e.target.closest('[data-heat]')?.dataset.heat]
  if(!x)return
  formularKonto({...angebotKonto(index.get(valueKey(x))),kurs:x.quote})
  tab=KONTO
  anzeigen()
  el('konto').scrollIntoView()
 }
}
el('heatWahl').onchange=heatZeigen

function alternativeSignale(daten,index,jetzt){
 const gruppiert=new Map()
 for(const x of [...(daten.valueLive||[]),...(daten.fehlerLive||[]),...(daten.heatLive||[])]){
  const key=valueKey(x)
  if(!index.has(key)||!(Date.parse(x.zeit)>jetzt)||!(jetzt-Date.parse(x.kurszeit)<=14400000)||!(x.quote>1))continue
  const labels=x.heat?[heatName(x.heat)]:x.strategieA?['Value A']:(x.strategienBC||[]).map(k=>'Value '+k)
  if(!labels.length)continue
  if(!gruppiert.has(key))gruppiert.set(key,{t:index.get(key),signale:[]})
  gruppiert.get(key).signale.push({x,labels})
 }
 return [...gruppiert.values()].sort((a,b)=>Date.parse(a.t.zeit)-Date.parse(b.t.zeit)||a.t.spiel.localeCompare(b.t.spiel)||b.signale[0].x.modell-a.signale[0].x.modell)
}
function altVarianten({t,signale}){
 const codes=[]
 if(new Set(signale.flatMap(s=>s.labels)).size>=2)codes.push('A')
 const p=t.duellTest?.stil?.chancen,q=signale[0].x.quote
 if(p&&t.minutenTest?.start>=40){
  if(codes.length&&Math.round((p[2]*q-100)*10000)>0)codes.push('B')
  if(Math.round((p[1]*q-100)*10000)>0)codes.push('C')
 }
 return codes
}
el('altWahl').onchange=alternativenZeigen
function alternativenZeigen(){
 const jetzt=Date.now(),box=el('altListe'),info=el('altInfo')
 const offen=new Set(Array.from(box.querySelectorAll('details[data-alt][open]'),e=>e.dataset.alt))
 box.replaceChildren()
 el('zumBesten').hidden=true
 if(!tipps.some(t=>Date.parse(t.zeit)>jetzt)){info.textContent=naechsterLauf(jetzt);return}
 if(veraltet()){info.textContent='Warte auf eine aktuelle Einsatzprüfung.';return}
 if(standardWetten(jetzt,bestRangfolge(jetzt).rang[0]).standard.length){
  info.textContent='Der führende Bestfilter hat offene Wetten. Die Alternativen pausieren.'
  el('zumBesten').hidden=false
  return
 }
 const wahl=el('altWahl').value
 const liste=alternativeSignale(d,new Map(tipps.map(t=>[valueKey(t),t])),jetzt).filter(g=>!wahl||altVarianten(g).includes(wahl))
 info.textContent=liste.length?liste.length+' Alternativen · Value A–C, Heatmap und Modelltests. Die Prozentwerte sind Modellschätzungen.':'Aktuell keine passenden Alternativen mit frischer Quote.'
 signalKarten(box,liste,offen,altVarianten,'Alternativen')
}
el('multiWahl').onchange=mehrfachZeigen
function mehrfachZeigen(){
 const jetzt=Date.now(),box=el('multiListe'),info=el('multiInfo'),wahl=el('multiWahl').value
 const offen=new Set(Array.from(box.querySelectorAll('details[data-alt][open]'),e=>e.dataset.alt))
 box.replaceChildren()
 const tage=[...new Set(tipps.filter(t=>Date.parse(t.zeit)>jetzt).map(t=>spieltag(t)))].sort()
 if(!tage.length){info.textContent=naechsterLauf(jetzt);return}
 if(veraltet()){info.textContent='Warte auf eine aktuelle Einsatzprüfung.';return}
 function varianten({t,signale}){
  const regeln={A:['valueB','heatI'],B:['heatG','heatJ','heatN'],C:d.multiPlan?.[spieltag(t)]||[],D:d.multiPlanD?.[spieltag(t)]||[]}
  const namen=new Set(signale.flatMap(s=>s.labels))
  return Object.keys(regeln).filter(k=>regeln[k].length&&regeln[k].every(c=>namen.has(alternativName(c))))
 }
 const liste=alternativeSignale(d,new Map(tipps.map(t=>[valueKey(t),t])),jetzt).filter(g=>wahl?varianten(g).includes(wahl):varianten(g).length)
 info.textContent=(liste.length?liste.length+' passende Wetten. ':'Keine passenden Wetten mit frischer Quote. ')+tage.flatMap(tag=>['C','D'].filter(k=>!wahl||wahl===k).map(k=>{
  const regel=(k==='C'?d.multiPlan:d.multiPlanD)?.[tag]
  return k+' am '+tag+' (New York) · '+(regel?regel.map(alternativName).join(' + ')||'pausiert':'Auswahl ausstehend')
 })).join(' / ')
 signalKarten(box,liste,offen,varianten,'Mehrfach')
}
function signalKarten(box,liste,offen,varianten,titel){
 box.innerHTML=liste.map(({t,signale},i)=>{
  const codes=varianten({t,signale})
  const key=encodeURIComponent(valueKey(t))
  const kopf=liste[i-1]?.t.spiel===t.spiel?'':'<h3>'+esc(t.teams.join(' – '))+' · '+datum(t.zeit)+' Uhr</h3>'
  return kopf+'<details class="abTipp abB" data-alt="'+esc(key)+'"'+(offen.has(key)?' open':'')+'><summary><strong>'+esc(t.name)+' · '+marktKonto(t)+'</strong>'+
   (codes.length?'<small class="vorteil">★ '+titel+' '+codes.join(' · ')+'</small>':'')+
   signale.map(({x,labels})=>'<small>'+esc(labels.join(' + '))+' · '+proz(x.modell)+' · '+esc(x.buch)+' '+zahl(x.quote,2)+'</small>').join('')+'</summary>'+
   (t.minutenTest?zeile('Startchance bei Einsatz',proz(t.minutenTest.start)):'')+
   codes.filter(k=>varianten===altVarianten&&k!=='A').map(k=>zeile(k==='B'?'B · Stil und Deckung':'C · Deckung',proz(t.duellTest.stil.chancen[k==='B'?2:1]))).join('')+
   signale.map(({x,labels},j)=>{
    const a=x.strategienBC?x.analyse:null
    const p=a?.punkte??x.offensivPunkte??x.prognose??t.matchup?.punkte
    return '<h4>'+esc(labels.join(' + '))+'</h4>'+
     (Number.isFinite(p)?zeile(a||x.offensivPunkte!=null||x.prognose!=null?'Prognose':'Basisprognose',zahl(p,1)+' Pkt.'):'')+
     (x.analyse?zeile('Ø absoluter Basisfehler · '+x.analyse.n+' Spiele',zahl(x.analyse.fehler,1)+' Pkt.'):'')+
     zeile('Modell / Markt ohne Marge',proz(x.modell)+' / '+proz(x.marktwert))+
     zeile('Quotenstand',datum(x.kurszeit))+
     '<button type="button" class="merken" data-aindex="'+i+'" data-sindex="'+j+'">+ Meine Wetten · '+esc(x.buch)+' '+zahl(x.quote,2)+'</button>'
   }).join('')+form(t)+'</details>'
 }).join('')
 box.onclick=e=>{
  const b=e.target.closest('[data-aindex]')
  if(!b)return
  const {t,signale}=liste[b.dataset.aindex]
  formularKonto({...angebotKonto(t),kurs:signale[b.dataset.sindex].x.quote})
  tab=KONTO
  anzeigen()
  el('konto').scrollIntoView()
 }
}
