(() => {
  const seite = document.getElementById('t-auswertung');
  const vergleich = seite?.querySelector('.compare');
  const titel = seite?.querySelector('.analysen');
  if (!vergleich || !titel) return;

  function bereich(name, hinweis) {
    const fach = document.createElement('details');
    fach.className = 'statistikfach';
    const kopf = document.createElement('summary');
    const text = document.createElement('span');
    const zusatz = document.createElement('small');
    text.textContent = name;
    zusatz.textContent = hinweis;
    kopf.append(text, zusatz);
    fach.append(kopf);
    return fach;
  }

  for (const box of seite.querySelectorAll('.overview .box')) {
    const markt = box.closest('#stat25') ? '2,5' : '1,5';
    const fach = bereich('Deine Treffer je Liga', 'Über ' + markt + ' · Gesamter Verlauf');
    box.replaceWith(fach);
    box.querySelector('h2')?.remove();
    box.querySelector('p.leise')?.remove();
    fach.append(box);
  }
  for (const [i, abschnitt] of [...vergleich.children].entries()) {
    const fach = bereich(i ? 'Teamform' : 'Ligavergleich', abschnitt.querySelector('h2').textContent.split(' · ').pop());
    abschnitt.querySelector('h2').remove();
    fach.append(abschnitt);
    vergleich.before(fach);
  }
  vergleich.remove();
  const tests = bereich('Weitere Analysen', 'Außenseiter und Filtertests');
  while (titel.nextSibling) tests.append(titel.nextSibling);
  titel.replaceWith(tests);
  seite.classList.add('diagrammansicht');
})();
