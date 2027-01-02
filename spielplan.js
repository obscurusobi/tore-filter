(()=>{
const tab=document.querySelector('#t-aktuell')
document.querySelector('.page').classList.add('neu')
for(const a of tab.querySelectorAll('article[data-art="ueber"]')){
 const old=a.querySelector('summary'),teams=old.querySelector('.teams'), names=teams.childNodes[1].textContent.trim().split(' – '),lists=[...a.querySelectorAll('ul')];
 if(names.length!==2||lists.length<2)continue;
 const mix=document.createElement('summary');mix.className='mix';
 const make=(tag,cls,txt,parent=mix)=>{let n=document.createElement(tag);n.className=cls;n.textContent=txt;parent.append(n);return n};
 make('time','',teams.firstChild.textContent.slice(0,5));
 const box=make('div','duell','');make('small','',a.dataset.liga,box);
 names.forEach((name,j)=>{
 const row=make('div','verein',name,box),serie=make('span','serie5','',row);
 for(const b of lists[j].querySelectorAll('li b')){let g=b.textContent.split(':')[0];make('i',+g?'tor':'',g,serie)}
 });
 for(const sign of teams.querySelectorAll('small:not(:first-child)'))make('small','marke',sign.textContent,box);
 const quote=(title,val)=>{const k=make('div','kurs'+(!val||val==='–'?' fehlt':''),'');make('small','',title,k);k.append(val||'–')};
 quote('Über 1,5',old.querySelector('.quote').lastChild.textContent.trim());
 quote('Über 2,5',[...a.querySelectorAll('.k25')].find(k=>k.textContent.startsWith('Über 2,5 möglich'))?.querySelectorAll('b')[1]?.textContent);
 old.replaceWith(mix);
}
})();
(()=>{
const logos=WAPPEN_JSON,tab=document.querySelector('#t-aktuell'),tools=document.createElement('div');
tools.className='werkzeuge';
const items=[...tab.children].filter(n=>n.matches('.day-pills,.filter,[data-bilanz]'));
tab.prepend(tools);tools.append(...items);
for(const el of tab.querySelectorAll('.verein')){
 const id=logos[el.firstChild.textContent.trim()];
 if(!id)continue;
 const img=document.createElement('img');
 img.src='https://crests.football-data.org/'+id+'.png';
 img.alt='';img.loading='lazy';img.referrerPolicy='no-referrer';img.setAttribute('onerror','this.remove()');el.prepend(img);
}
})();

document.querySelectorAll('#t-aktuell .day-head').forEach(head=>{
 for(const text of ['Über 1,5','Über 2,5']){
 const label=document.createElement('span');label.className='kopfquote';label.textContent=text;head.append(label)
 }
});



(()=>{
for(const a of document.querySelectorAll('#t-aktuell article')){
 const d=a.querySelector('details'),nodes=[...d.children].slice(1),werte=d.querySelector('.werte'),punkte=[...d.querySelectorAll('.punkte')];
 const box=document.createElement('div'),text=document.createElement('div'),more=document.createElement('div');
 box.className='kurzinfo';text.className='fazit';more.className='weiter';box.append(text,more);
 const groups=new Map();
 function add(title,n){
 if(!groups.has(title))groups.set(title,[]);
 groups.get(title).push(n)
 }
 const form='Letzte Spiele',duelle='Direkte Duelle',modell='Quoten & Modell',filter='Filter im Detail';
 if(werte&&punkte.length===2){
 const counts=punkte.map(p=>p.querySelectorAll('.an').length),v=werte.children[2],avg=v.lastChild.textContent;
 const least=Math.min(...counts);
 text.innerHTML=(least===5?'Jedes Team traf in <strong>jedem der letzten 5 Spiele</strong>.':least===4?'Jedes Team traf in <strong>mindestens 4 der letzten 5 Spiele</strong>.':'In den letzten 5 Spielen traf das Heimteam <strong>'+counts[0]+'-mal</strong>, das Gastteam <strong>'+counts[1]+'-mal</strong>.')+' In direkten Duellen fielen im Schnitt <strong>'+avg+' Tore</strong>.';
 let mode=filter;
 for(const n of nodes){
 if(n.querySelector('.punkte'))mode=form;
 if(n.textContent.startsWith('Direkte Duelle'))mode=duelle;
 add(n.matches('.k25')?modell:mode,n)
 }
 }else{
 for(const n of nodes){
 if(n.tagName==='UL'){add(n.previousElementSibling.textContent.startsWith('Direkte Duelle')?duelle:form,n)}
 else if(n.textContent.startsWith('Direkte Duelle'))add(duelle,n);
 else if(n.nextElementSibling?.tagName==='UL')add(form,n);
 else add(filter,n)
 }
 const first=groups.get(filter)?.[0];if(first)text.textContent=first.lastChild.textContent;
 }
 for(const key of [form,duelle,filter,modell]){
 if(!groups.has(key))continue;
 const panel=document.createElement('details'),title=document.createElement('summary'),inside=document.createElement('div');
 title.textContent=key;inside.className='inhalt';inside.append(...groups.get(key));panel.append(title,inside);more.append(panel);
 
 }
 d.append(box);
}
})();


(()=>{
const add=(el,tag,cls,txt)=>{const n=document.createElement(tag);n.className=cls;n.textContent=txt;el.append(n);return n};
for(const panel of document.querySelectorAll('.weiter details')){
 const title=panel.querySelector('summary').textContent,duell=title==='Direkte Duelle';
 if(!duell&&title!=='Letzte Spiele')continue;
 const old=panel.querySelector('.inhalt'),out=document.createElement('div');out.className='inhalt formverlauf';
 for(const ul of old.querySelectorAll('ul')){
 const group=add(out,'div','block'+(duell?' duelle':''),'');
 const prev=ul.previousElementSibling;
 if(!duell){
 const name=prev?.querySelector('b')?.textContent||'';
 const h=add(group,'h4','',name);
 const logo=[...panel.closest('article').querySelectorAll('.verein')].find(v=>v.textContent.startsWith(name))?.querySelector('img');
 if(logo)h.prepend(logo.cloneNode());
 if(prev&&!prev.querySelector('.punkte')){const note=prev.textContent.slice(name.length).replace(/^ · /,'');add(group,'div','hinweis',note)}
 }else if(prev?.textContent.includes('Ø'))add(group,'h4','',prev.textContent);
 for(const li of ul.children){
 const val=li.textContent.trim();
 const match=duell?val.match(/^(\d{4})-(\d\d)-(\d\d) (.+?) (\d+):(\d+) (.+)$/):val.match(/^(\d\d\.\d\d\.) · (\d+):(\d+) gegen (.+)$/);
 if(!match){add(group,'div','',val);continue}
 const [date,left,a,b,right]=duell?[match[3]+'.'+match[2]+'.'+match[1].slice(2),match[4],+match[5],+match[6],match[7]]:[match[1],match[4],+match[2],+match[3],''];
 const row=add(group,'div','spiel'+(duell?'':a>b?' sieg':a<b?' niederlage':''),'');
 add(row,'time','',date);add(row,'span',duell&&a>b?'gewonnen':'',left);add(row,'div','stand',a+':'+b);
 if(duell)add(row,'span',b>a?'gewonnen':'',right);else add(row,'em','',a>b?'S':a<b?'N':'U');
 }
 }
 if(!out.children.length)continue;
 add(out,'div','hinweis',duell?'Heimteam links · Gastteam rechts':'Eigene Tore zuerst · S Sieg · U Unentschieden · N Niederlage');
 old.replaceWith(out);
}
})();


(()=>{
 const laufend=new WeakMap();
 function wechseln(d,zeigen){
  const aktiv=laufend.get(d);
  if(!aktiv&&d.open===zeigen)return;
  const start=d.getBoundingClientRect().height;
  if(aktiv){aktiv.anim.cancel();laufend.delete(d)}
  if(zeigen)d.open=true;
  const kopf=d.querySelector(':scope > summary');
  const ziel=zeigen?d.getBoundingClientRect().height:kopf.getBoundingClientRect().height;
  const anim=d.animate([{height:start+'px',overflow:'hidden'},{height:ziel+'px',overflow:'hidden'}],{duration:zeigen?250:220,easing:'cubic-bezier(.25,.75,.3,1)'});
  laufend.set(d,{anim,zeigen});
  anim.onfinish=()=>{
   if(laufend.get(d)?.anim!==anim)return;
   d.open=zeigen;laufend.delete(d)
  };
 }
 document.querySelectorAll('#t-aktuell .spiele details').forEach(d=>{
  d.querySelector(':scope > summary').addEventListener('click',e=>{
   e.preventDefault();
   const zeigen=!(laufend.get(d)?.zeigen??d.open);
   if(d.parentElement.classList.contains('weiter')){
    const aussen=d.parentElement.closest('details');
    const aktiv=laufend.get(aussen);
    if(aktiv?.zeigen){aktiv.anim.cancel();laufend.delete(aussen)}
    if(zeigen)for(const andere of d.parentElement.children)if(andere!==d&&andere.open)wechseln(andere,false)
   }
   wechseln(d,zeigen)
  })
 })
})();