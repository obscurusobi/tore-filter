const risikoGruppen={gold:'Gold A/B/C',top5:'Top 5',top6:'Top 6',p40:'1,72 · 40 %',p0:'1,72 · 0 Pp.',p5:'1,72 · +5 Pp.',abwehr:'Schwache Abwehr',eng:'Enger Filter'}
const risikoGeld=n=>(n>0?'+':'')+euro(n)
function risikoArchiv(){
 const tage=new Map()
 return [...basisWetten('test').keys()].sort((a,b)=>quote(a)-quote(b)||(a.name<b.name?-1:a.name>b.name?1:a.linie-b.linie)).map(t=>{
  const tag=spieltag(t),platz=(tage.get(tag)||0)+1,gruppen=['gold']
  tage.set(tag,platz)
  if(platz<=5)gruppen.push('top5')
  if(platz<=6)gruppen.push('top6')
  if(wurfPasst(t,1.72)){
   const p=d.zonenTest[schluessel(t)][3]
   varianten172.forEach((v,i)=>{if(v.passt(p,quote(t)))gruppen.push(['p40','p0','p5'][i])})
  }
  if(goldMerkmale(t).schwach)gruppen.push('abwehr')
  if(engerGoldfilter(t))gruppen.push('eng')
  return {...t,zukunft1:{gruppen,quote:quote(t)}}
 })
}
function risikoRechnen(liste,cent,jetzt){
 let serie=0,rekord=0,siege=0,offen=0,vorab=0,push=0
 const tage=new Map(),monate=new Map()
 for(const t of liste){
  if(Date.parse(t.zeit)>jetzt){vorab++;continue}
  if(!Number.isFinite(t.wert)){offen++;continue}
  if(t.wert===t.linie){push++;continue}
  const hit=t.wert>t.linie
  const profit=(hit?Math.round(cent*Math.round(100*t.zukunft1.quote)/100):0)-cent
  if(hit)siege++
  serie=hit?0:serie+1
  rekord=Math.max(rekord,serie)
  const tag=spieltag(t),monat=tag.slice(0,7)
  if(!tage.has(tag))tage.set(tag,{tag,netto:0,einsatz:0})
  tage.get(tag).netto+=profit
  tage.get(tag).einsatz+=cent
  monate.set(monat,(monate.get(monat)||0)+profit)
 }
 const verlauf=[...tage.values()]
 let netto=0,hoch=0,rueckgang=0,einsatz=0
 for(const a of verlauf){
  einsatz+=a.einsatz
  netto+=a.netto
  a.stand=netto
  hoch=Math.max(hoch,netto)
  rueckgang=Math.max(rueckgang,hoch-netto)
 }
 return {netto,einsatz,n:einsatz/cent,siege,rekord,offen,vorab,push,rueckgang,verlauf,monate:[...monate]}
}
function risikoZufall(tage){
 const mittel=sum(tage.map(x=>x.netto))/tage.length
 let seed=8127,anzahl=0
 for(let i=0;i<2000;i++){
  let wert=0
  for(let j=0;j<tage.length;j++){
   seed=(Math.imul(seed,1664525)+1013904223)>>>0
   wert+=tage[Math.floor(seed/4294967296*tage.length)].netto
  }
  if(wert>=2*mittel*tage.length-1e-6)anzahl++
 }
 return Math.min(1,8*(anzahl+1)/2001)
}
function risikoKurve(tage){
 const werte=[0,...tage.map(a=>a.stand)],min=Math.min(...werte),max=Math.max(...werte)
 const y=n=>max===min?85:15+135*(max-n)/(max-min)
 const punkte=werte.map((n,i)=>(88+i*406/tage.length)+','+y(n)).join(' ')
 return '<svg viewBox="0 0 510 185" role="img" aria-label="Kumulierter Nettogewinn je Spieltag">'+
  '<g fill="currentColor" font-size="14">'+[...new Set([max,min])].map(n=>'<text x="0" y="'+(y(n)+5)+'">'+euro(n)+'</text>').join('')+
  '<text x="88" y="178">'+tage[0].tag+'</text><text x="494" y="178" text-anchor="end">'+tage.at(-1).tag+'</text></g>'+
  '<path d="M88 '+y(0)+'H494" stroke="currentColor" opacity=".5" stroke-dasharray="4 4"/>'+
  '<polyline points="'+punkte+'" fill="none" stroke="var(--tone)" stroke-width="3" stroke-linejoin="round"/></svg>'
}
function risikoZeigen(){
 const cent=abCent(el('risCent').value),live=el('risQuelle').value==='live',jetzt=Date.now()
 const feld=el('risWahl'),box=el('risDetails'),tabelle=el('risTabelle')
 const daten=(live?tipps.filter(t=>t.zukunft1):risikoArchiv()).sort((a,b)=>Date.parse(a.zeit)-Date.parse(b.zeit)||a.name.localeCompare(b.name)||a.linie-b.linie)
 el('risInfo').textContent=live?'Gemeinsamer Start am NBA-Spieltag 30.12.2026. Nur vor Spielbeginn gespeicherte Tipps. '+(daten.length?'':'Noch keine Auswahl gespeichert. Der Rücktest ist unter „Daten“ verfügbar.'):'184 Goldwetten aus 873 vergleichbaren Linien. Die Regeln wurden mit diesen Daten optimiert. Im Archiv steht die gesamte Tagesauswahl zur Verfügung.'
 if(!cent){tabelle.textContent='Bitte einen gültigen Einsatz eingeben.';box.replaceChildren();return}
 let auswahl
 const rows=Object.entries(risikoGruppen).map(([id,name])=>{
  const a=risikoRechnen(daten.filter(t=>t.zukunft1.gruppen.includes(id)),cent,jetzt)
  if(id===feld.value)auswahl=a
  const zellen=[a.siege+'/'+a.n,a.n?proz(100*a.siege/a.n):'–',a.n?risikoGeld(a.netto):'–',a.n?proz(100*a.netto/a.einsatz):'–',a.n?euro(a.rueckgang):'–',a.n?a.rekord:'–',...(live?[a.vorab,a.offen]:[])]
  return '<tr class="'+(id===feld.value?'auswahl':'')+'"><th>'+name+'</th>'+zellen.map(x=>'<td>'+x+'</td>').join('')+'</tr>'
 }).join('')
 tabelle.innerHTML='<div class="strategieScroll"><table><thead><tr><th>Strategie</th><th>Treffer</th><th>Quote</th><th>Netto</th><th>ROI</th><th>Max. Rückgang</th><th>Verlustserie</th>'+(live?'<th>Vorläufig</th><th>Offen</th>':'')+'</tr></thead><tbody>'+rows+'</tbody></table></div>'
 const a=auswahl,v=a.verlauf
 if(!a.n){box.textContent='Noch keine entschiedenen Wetten. Vorläufig '+a.vorab+' · offen '+a.offen+' · zurückgezahlt '+a.push;return}
 const tief=[...a.monate].sort((a,b)=>a[1]-b[1])[0]
 const intervall=tagesIntervall(v)
 const plus=v.filter(x=>x.netto>0).length,minus=v.filter(x=>x.netto<0).length
 const offen=box.querySelector('details[open]')
 box.innerHTML='<h3>Gewinnverlauf · '+risikoGeld(a.netto)+'</h3>'+risikoKurve(v)+
  zeile('Abgerechneter Einsatz',euro(a.einsatz))+zeile('Größter Rückgang',euro(a.rueckgang))+
  zeile('Längste Verlustserie',a.rekord+' Wetten')+zeile('Spieltage im Plus / Minus / neutral',plus+' / '+minus+' / '+(v.length-plus-minus))+
  zeile('Schwächster Monat · '+tief[0],risikoGeld(tief[1]))+zeile('Zurückgezahlt',a.push)+
  (intervall?zeile('95-%-Bereich für ROI',intervall.map(proz).join(' bis '))+(live?zeile('Zufallstest · korrigierter p-Wert',zahl(risikoZufall(v),3))+'<small>Wie häufig unter der Annahme eines mittleren Gewinns von null ein mindestens so hoher Gewinn auftritt. Kein Beweis für einen Vorteil.</small>':''):'<small>Statistische Auswertung ab 20 abgerechneten Spieltagen.</small>')+
  '<details'+(offen?' open':'')+'><summary>Monats- und Tagesbilanzen</summary>'+a.monate.map(([m,g])=>zeile(m,risikoGeld(g))).join('')+'<h3>Spieltag · Netto / kumuliert</h3>'+v.map(x=>zeile(x.tag,risikoGeld(x.netto)+' / '+risikoGeld(x.stand))).join('')+'</details>'
}
for(const [id,name] of Object.entries(risikoGruppen))el('risWahl').add(new Option(name,id))
el('risQuelle').onchange=el('risWahl').onchange=risikoZeigen
einsatzFeld(el('risCent'),'nba.risiko.cent',risikoZeigen,500)
