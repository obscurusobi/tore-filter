function kursBuch(t){
 return Object.keys(t.kurse).find(b=>t.kurse[b]===quote(t))
}
function kursPaar(t,b,s,preis=t.kurse[b],ab=t.stand){
 if(!b||!s||!(Date.parse(ab)<Date.parse(s.zeit)&&Date.parse(s.zeit)<Date.parse(t.zeit)))return null
 const liste=(s.preise[t.id]?.[t.markt]||[]).filter(([,k])=>Object.hasOwn(k,b))
 const paar=liste.find(([l])=>l===t.linie)||(liste.length===1?liste[0]:null)
 if(!paar)return null
 const [linie,k]=paar,kurs=k[b],delta=(linie-t.linie)*(t.markt==='Über'?1:-1)
 return {linie,kurs,delta,clv:delta===0?100*(preis/kurs-1):null}
}
function kursText(a){
 return zahl(a.linie)+' Pkt. · '+zahl(a.kurs,2)+(a.clv===null?' · Linie '+(a.delta>0?'früh':'spät')+' besser':' · CLV '+(a.clv>0?'+':'')+zahl(a.clv,2)+' %')
}
function kursKarte(t){
 if(t.markt==='DD'||!t.stand)return ''
 const stand=d.kursverlauf?.[t.spiel]||{}
 if(!stand.vorab&&!stand.ausfall)return t.goldBasis?'<p>Quotenverlauf · Noch kein zweiter Abruf</p>':''
 return '<details><summary>Quotenverlauf · '+zahl(t.linie)+' Punkte</summary>'+Object.keys(t.kurse).map(b=>{
  let text='<p><b>'+esc(b)+'</b><br>Erster Abruf '+datum(t.stand)+' · '+zahl(t.kurse[b],2)
  for(const [art,label] of [['ausfall','Rollenänderung'],['vorab','Vor Spielstart']]){
   const s=stand[art]
   if(!s)continue
   const a=kursPaar(t,b,s)
   text+='<br>'+label+' '+datum(s.zeit)+' · '+(a?kursText(a):'kein Vergleich')
  }
  return text+'</p>'
 }).join('')+'<small>CLV vergleicht gleiche Linien mit dem jeweiligen Abruf. Keine garantierte Schlussquote.</small></details>'
}
function kontoTipp(w){
 return w&&tipps.find(t=>t.spiel===w.spiel&&t.id===w.id&&t.markt===w.markt&&t.linie===w.linie&&t.markt!=='DD')
}
function kontoKurs(w){
 const t=kontoTipp(w)
 if(!t)return ''
 const s=d.kursverlauf?.[w.spiel]?.vorab
 const a=w.buch&&w.kursZeit&&kursPaar(t,w.buch,s,w.kurs,w.kursZeit)
 return (w.buch?'<small>'+esc(w.buch)+' · '+(a?'Persönlicher Vergleich mit '+datum(s.zeit)+' · '+kursText(a):'Kein späterer Vergleich vorhanden')+'</small>':'')+kursKarte(t)
}
function kursBilanz(){
 const cent=abCent(el('kursCent').value)
 const daten=tipps.filter(t=>t.zukunft1&&Date.parse(t.zeit)<=Date.now()&&Date.parse(t.stand)>=Date.parse(d.kursAb))
 const zeilen=Object.entries(risikoGruppen).map(([id,name])=>{
  let n=0,paare=0,gleich=0,besser=0,diff=0,clv=0,fertig=0,frueh=0,spaet=0
  for(const t of daten){
   if(!t.zukunft1.gruppen.includes(id))continue
   n++
   const a=kursPaar(t,kursBuch(t),d.kursverlauf?.[t.spiel]?.vorab)
   if(!a)continue
   paare++
   diff+=a.delta
   if(a.delta>0)besser++
   if(a.clv!==null){gleich++;clv+=a.clv}
   if(!Number.isFinite(t.wert))continue
   fertig++
   const saldo=(l,q)=>t.wert===l?0:t.wert>l?Math.round(cent*q)-cent:-cent
   frueh+=saldo(t.linie,t.zukunft1.quote)
   spaet+=saldo(a.linie,a.kurs)
  }
  return '<tr>'+[name,paare+'/'+n,besser+'/'+(paare-gleich),paare?zahl(diff/paare,2):'–',gleich?zahl(clv/gleich,2)+' % ('+gleich+')':'–',fertig,fertig?risikoGeld(frueh):'–',fertig?risikoGeld(spaet):'–'].map(x=>'<td>'+x+'</td>').join('')+'</tr>'
 })
 el('kursSaldo').innerHTML=daten.length?'<div class="strategieScroll"><table><thead><tr><th>Strategie</th><th>Paare / Tipps</th><th>Früh besser / geändert</th><th>Ø Linie spät − früh</th><th>Ø CLV (Anzahl)</th><th>Gewertet</th><th>Früh</th><th>Spät</th></tr></thead><tbody>'+zeilen.join('')+'</tbody></table></div>':'Noch keine gestarteten Goldwetten seit Beginn der Aufzeichnung.'
}
einsatzFeld(el('kursCent'),'nba.kurs.cent',kursBilanz,500)
