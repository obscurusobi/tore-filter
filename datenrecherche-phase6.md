# Phase 6 · Historische Quoten und Rendite

Stand 18.12.2026 · Vorstudie ohne Abrufe mit API-Schlüssel

## Was bereits vorliegt

Im Stand `ceb390d` enthält [history.json](data/history.json) 25 Spiele, davon 22 mit Quote für Über 1,5 und 23 mit Quote für Über 2,5. Elf Partien haben einen Endstand und beide Quoten. Nur sechs dieser elf sind Über-2,5-Kandidaten. Eine verfügbare Quote allein macht ein Spiel nicht zum Tipp.

Es fehlen OddsPapi-Spiel-ID, Anbieter pro Eintrag und Quotenzeitpunkt. Die vorhandenen Preise erlauben eine vorläufige Rechnung, aber keine verifizierte Schlussquotenbilanz. [Rücktest](data/backtest.csv) und [Kontrolltest](data/kontrolltest.csv) enthalten 8.897 bzw. 250 Ergebniszeilen ohne Quoten. Die OpenLigaDB-Archive liefern Torfolgen für den Zwei-Tore-Vorsprung, jedoch keine Preise oder Teilnahmebedingungen.

## Quellen und Grenzen

- [OddsPapi-Historie](https://oddspapi.io/en/docs/get-historical-odds) ist die erste Wahl zum Prüfen. Laut Anbieter ab Januar 2026, im Gratiszugang nur für abgeschlossene Spiele mit Status 2. Der Abruf mit Spiel-ID und Anbieter belastet das Monatskontingent nicht. Mindestens drei Sekunden Abstand einhalten. Das ältere Datum in der Beispielantwort ist kein Nachweis für frühere Abdeckung.
- Die [Spielsuche](https://oddspapi.io/en/docs/get-fixtures) kann Kontingent kosten. Deshalb die schon in der normalen Quotensuche gefundene `fixtureId` künftig mitführen. Die football-data.org-ID ist eine andere Kennung. Keine automatische Nachsuche über alle alten Saisons.
- Ein [Beispiel für Winamax](https://oddspapi.io/blog/winamax-api-odds-access/) belegt einzelne Daten für `winamax.de`. Ob beide Torlinien und der Dreiweg-Siegmarkt für unsere Ligen durchgängig vorhanden sind, ist offen. Die französische Variante getrennt halten. [Nutzungsbedingungen](https://oddspapi.io/us/legal/terms) vor Veröffentlichung berücksichtigen. Keine kompletten Quotenverläufe ins öffentliche Repository übernehmen.
- [Football-Data.co.uk](https://www.football-data.co.uk/data.php) beschreibt in den [Spaltenerklärungen](https://www.football-data.co.uk/notes.txt) Siegquoten und Über/Unter 2,5. Kein gesicherter Ersatz für deutsche Winamax-Preise und Über 1,5. Wegen der Nutzungsbeschränkungen kein automatischer Import für die öffentliche Seite.
- [The Odds API](https://the-odds-api.com/historical-odds-data/) verlangt für historische Preise einen kostenpflichtigen Tarif.

## Empfohlener Pilot

1. Im normalen Lauf Spiel-ID, tatsächlichen Anbieter, Markt, Linie, Auswahl, Tippzeitpunkt und Preiszeitpunkt in UTC erfassen. Den ersten Tipp gegen späteres Überschreiben schützen. Die 1,5- und 2,5-Auswahl getrennt speichern.
2. Zehn abgeschlossene Spiele mit gespeicherter ID über mehrere Ligen prüfen. Je Markt die Zahl eindeutiger Zuordnungen, aktiver Preise und Lücken melden. Spielpaar, Heimrecht und Anstoß abgleichen. Verlegungen und unklare Zuordnungen separat prüfen. Keine echten Kontoschlüssel in Dateien oder Logs.
3. In der Historie je Auswahl die letzte Meldung bis zum Tippzeitpunkt und strikt vor Anpfiff suchen. Nach `createdAt` sortieren. Bei inaktivem Markt keinen älteren Preis übernehmen. Nur gültige Dezimalquoten über 1 verwenden. Eine getrennte Schlussquotenreihe darf keine späteren Preise in die Tippauswahl einfließen lassen.
4. Je gültigem Einzeltipp eine Einheit Einsatz. Gewinn netto gleich Quote minus eins, Verlust minus eins. Rendite (ROI) gleich Nettosumme geteilt durch eingesetzte Einheiten. Fehlende Preise, offene und annullierte Tipps gesondert zählen. Pro Markt Stichprobe und Abdeckung ausweisen. Kombis nur mit tatsächlich dokumentiertem Gesamtpreis separat abrechnen.
5. Für die längste Verlustserie abgeschlossene Tipps chronologisch ordnen und Gleichstände eindeutig auflösen. Für den maximalen Rückgang (Drawdown) den größten Abstand der kumulierten Bilanz vom bisherigen Höchststand einschließlich Startwert null messen. Gleichzeitige Abrechnungen gemeinsam verbuchen.
6. Bei Außenseitern zuerst nur den regulären Sieg nach 90 Minuten auswerten. Eine frühzeitige Auszahlung bei zwei Toren Vorsprung ist ein separates Szenario. Dafür müssen die für den konkreten Tipp geltenden Bedingungen, Wettbewerbe, Spielzeiten und Teilnahme belegt sein. Ohne Nachweis keine garantierte Auszahlung einrechnen.

Die Abdeckung des eigenen Gratiszugangs wurde nicht live getestet. In dieser Phase wurden weder eine Renditeberechnung noch zusätzliche API-Aufrufe aktiviert.

## Umsetzung in Phase 6.0

Ab dem nächsten regulären Fußballlauf speichert die App bei jeder erfolgreichen Zuordnung die OddsPapi-`fixtureId` im Spiel, auch bei ausgeschöpftem Quotenbudget nach der Spielplansuche. Für jeden gültigen Preis enthält `quote_quelle` bzw. `quote25_quelle` die zum Preis gehörende ID, Anbieter, Linie, Markt, Auswahl und den lokalen Abrufzeitpunkt. Die [OddsPapi-Preisfelder](https://oddspapi.io/en/docs/get-odds) `bookmakerChangedAt` und `changedAt` werden als `anbieterzeit` und `oddspapizeit` in UTC getrennt gespeichert. Unbekannte, ungültige oder nach dem Abruf liegende Zeiten bleiben leer.

`erste_tipps` friert Preis, Quelle, Anstoß und Speicherzeit beim ersten Auftreten der jeweiligen Auswahl ein. Für Über 2,5 muss die Kandidatenregel erfüllt sein. Auch ein fehlender Erstpreis bleibt erhalten. Bei erneut gefundenem Altbestand ist der ursprüngliche Tippzeitpunkt unbekannt und der Eintrag als `altbestand` markiert. Diese Fälle von späteren Renditerechnungen ausschließen. Die aktuellen Preisfelder dürfen sich vor Anpfiff weiter ändern. Die Erfassung benötigt keine zusätzlichen Anfragen.

## Phase 6.1 · Prüfung am 18.12.2026

Der [GitHub-Lauf](https://github.com/obscurusobi/tore-filter/actions/runs/50358271624) prüfte die zehn jüngsten abgeschlossenen Partien im damaligen Archiv. Sie stammen aus sieben Ligen und wurden am 13. und 14. Dezember gespielt. Alle zehn ließen sich anhand der Anstoßzeit und der Namen beider Mannschaften eindeutig zuordnen. Alle 50 geprüften Auswahlen waren beim letzten erfassten Stand vor Anpfiff aktiv. Geprüft wurden Über 1,5, Über 2,5, Heimsieg, Unentschieden und Auswärtssieg nach 90 Minuten bei winamax.de.

[Prüfbericht](data/quotenprobe.json) mit IDs und Verfügbarkeit je Spiel. Die Stichprobe stammt aus dem Über-Filter. Sie belegt weder die Abdeckung aller Spiele der drei deutschen Ligen noch die Teilnahme an einer vorzeitigen Auszahlung. Tippzeiten fehlen im Altbestand. Die Prüfung umfasst daher keine Rendite und ersetzt keine gespeicherten Tippquoten.

[quotenprobe.py](quotenprobe.py) vergleicht den Zeitstempel jeder Meldung mit dem früheren der geplanten und tatsächlichen Anstoßzeit, soweit verfügbar. Die letzte Meldung davor muss eindeutig und aktiv sein und einen endlichen Preis größer als eins haben. Eine Sperre schließt ältere Preise aus. Vollständige Quotenverläufe bleiben im Arbeitsspeicher.

Die Ersteinrichtung benötigte je einen Abruf für Marktkatalog und Spielplan. Beide sind im lokalen Monatszähler eingetragen. Die zehn [historischen Abfragen](https://oddspapi.io/en/docs/get-historical-odds) sind laut Anbieter kontingentfrei. Der manuelle Workflow verwendet für Wiederholungen ausschließlich die hinterlegten Spiel- und Markt-IDs. Sein Bericht ist sieben Tage als GitHub-Artefakt verfügbar. Es gibt keinen Zeitplan und keine automatische Änderung der Webseite.

## Phase 6.2 · Virtuelles Wettkonto

Unter Auswertung → Virtuelles Wettkonto wird jede Strategie separat mit 1.000 € Startkapital und 10 € Einsatz simuliert. Beide Werte sind frei einstellbar. Änderungen gelten lokal bis zum Neuladen. Es gibt keine Kontoverbindung und keinen zusätzlichen API-Abruf.

- Ersttipps nutzen den ersten archivierten Preis und die damals erfasste Auswahl. Anstoß, Abrufzeit, Tippzeit, Anbieter, Linie und Spiel-ID müssen zusammenpassen. Fehlende Preise werden nicht nachträglich ersetzt. Die Preisänderungszeit des Anbieters kann fehlen, der Abruf vor Anpfiff muss belegt sein.
- Der Altbestand ohne belegten Tippzeitpunkt wird getrennt zurückgerechnet. Bei Über 2,5 zählen nur Kandidaten. Kombinationen verwenden die archivierte Produktquote, jede Art und Länge hat eine eigene Bilanz. Es gibt keine Gesamtbilanz über sich überschneidende Strategien.
- Dezimalquoten werden mit dem Einsatz in Cent multipliziert. Die Auszahlung wird kaufmännisch auf volle Cent gerundet. Der ROI ist das Nettoergebnis geteilt durch den gesamten abgerechneten Einsatz. Ein Rückgang wird vom bisherigen Höchststand einschließlich Startkapital gemessen.
- Da keine Abrechnungszeiten vorliegen, dient der Anstoß als Zeitachse. Kombis werden erst nach Vorliegen aller Ergebnisse dem letzten Anstoß zugeordnet. Gleichzeitige Buchungen bilden einen Punkt. Für Serien gilt bei Gleichstand die alphabetische Reihenfolge der gespeicherten Kennungen.
- Die Simulation hält den Einsatz konstant und warnt bei rechnerisch zu geringem Guthaben. Sie reserviert kein Geld für zeitlich überlappende Spiele. Prognosen und tatsächliche Auszahlungen lassen sich daraus nicht ableiten.

## Phase 6.4 · Heimfilter 2026

Stand 30.12.2026. Von 383 Spielen des Heimfilters lagen 119 im Jahr 2026. Für 118 stimmten Anstoß und Mannschaften mit dem Spielplan überein. Für Aachen gegen Osnabrück fehlte die Zuordnung. 37 Historien lieferten HTTP 404. Bei zwei Spielen war die letzte Meldung vor Anpfiff inaktiv. Damit umfasst der Vergleich 79 Spiele. Die Dezember-Stichprobe ist bereits enthalten.

Die [Zuordnungen und Preisstände](data/sieg.json) stammen aus dem Winamax-DE-Markt 101, Auswahl 101 (Heimsieg). Die Grenze ist der frühere von geplantem und bekanntem tatsächlichem Anstoß. Ein historischer Preis ist keine belegte Tippquote. Die Modellrechnung verwendet dieselbe Quote und unterstellt die volle Auszahlung bei zwei Toren Vorsprung. Teilnahme und Aktionsquote sind unbekannt. Die Auswahl nach Punkteabstand wurde auf denselben Spielzeiten entwickelt, die Datenlücken sind möglicherweise systematisch.

Bei 10 € konstantem Einsatz ergeben sich regulär −71,30 € und im Szenario +14,70 €. Nur drei zusätzliche Treffer entscheiden über den Vorzeichenwechsel. Das Ergebnis erlaubt keine verlässliche Prognose. Der Abruf benötigte sechs Spielplananfragen inklusive der Zuordnungskorrektur. Es gibt keinen automatischen Nachabruf.

## Phase 6.5 · Paralleltest ab 30.12.2026

Der reguläre Fußballlauf erfasst neue Heim-Außenseiter vor Anpfiff im Archiv heimtest. Festgelegt sind 0,40 bis unter 0,70 Punkte Rückstand pro Spiel, Quotengrenzen von 2,50 und 3,50 sowie die Grenze von 1,50 Gegentoren des Gasts. Die Gruppen werden separat ausgewertet, ohne die Auswahl anhand der Ergebnisse zu verändern.

Auswahl und Abwehrwert stammen aus dem ersten Suchlauf. Die Winamax-Heimquote stammt aus demselben Lauf. Die Spielplansuche und verfügbare Preise werden wiederverwendet. Zusätzliche Quotenabrufe erfolgen erst nach den bisherigen Tipps innerhalb der bisherigen Obergrenzen. Fehlende Preise werden nicht nachgetragen. Die nächste reguläre Aktualisierung der OpenLigaDB-Daten liefert den Torverlauf. Abweichende Anstoßzeiten und unbrauchbare Torfolgen bleiben außerhalb der Geldbilanz.

Die Rückrechnung für 2026 und der neue Test werden getrennt angezeigt. Ein Spiel kann in mehreren Auswertungen erscheinen. Der Vergleich ohne höchsten Gewinn entfernt genau einen gewonnenen Tipp samt Einsatz. Die Saisonaufteilung ist beschreibend. Die 3. Liga enthält nur 26 historische Spiele mit Quote und weist erhebliche Datenlücken auf.

## Phase 6.6 · Variantenvergleich

Für die drei Quotenbereiche und zwei Abwehrgruppen gelten die Grenzen aus Phase 6.5. Ein zusätzlicher Vergleich unter 3,50 wurde nach Sichtung der Ergebnisse ergänzt, um die Abhängigkeit von den höchsten Quoten zu zeigen.

Der Ortsvergleich verlangt je fünf frühere Ligaspiele innerhalb von 365 Tagen, zu Hause beim Außenseiter und auswärts beim Favoriten. Der Außenseiter muss in dieser Auswahl mehr Punkte geholt haben. Unentschieden zählen einen Punkt. Der Vergleich gegen stärkere Teams verlangt mindestens sechs Begegnungen mit damals mindestens 0,40 Punkten stärkeren Gegnern unter den letzten 50 Spielen innerhalb von 730 Tagen. In mindestens der Hälfte muss der Außenseiter gepunktet haben. Die ursprüngliche Regel aus Phase 5 bleibt eine separate Variante.

Alle Merkmale werden vor dem untersuchten Spieltag berechnet. Das Archiv heimtest speichert sie beim ersten Auftreten. Ältere Paralleltesteinträge ohne diese Angaben werden nicht rückwirkend klassifiziert. Die Bilanz verwendet nur abgerechnete Tipps mit gültiger Quote. Überlappende Gruppen dürfen nicht addiert werden. Die Auswahl der regulären Tipps bleibt unverändert.

## Phase 6.7 · Rangliste und Datenprüfung am 30.12.2026

Die Rangliste verwendet jeweils nur die gewählte Datenbasis, Liga und Wertung. Standard ist die Anzahl abgerechneter Spiele mit Quote. Alternativ lässt sich nach ROI vor oder nach Weglassen des höchsten Nettogewinns sortieren. Dabei wird der Einsatz dieses Tipps aus dem Nenner entfernt. Bleibt kein Tipp, erscheint ein Strich. Der Vergleich ist ein Empfindlichkeitstest. Die Regel wurde auf denselben historischen Daten entwickelt.

Das 95-%-Wilson-Intervall beschreibt die statistische Unsicherheit der Trefferquote unter einem Binomialmodell. Variierende Quoten, gemeinsame Teams und mehrfach verglichene Varianten begrenzen seine Aussagekraft. Es ist kein Renditeintervall und kein Nachweis für zukünftige Gewinne. Die Grenze von 30 Spielen dient nur als Hinweis.

### Weitere europäische Ligen

Geprüft wurden öffentliche [OpenLigaDB-Daten](https://api.openligadb.de/getavailableleagues) mit derselben Prüfung der Torfolge wie im deutschen Archiv. Ein verwertbarer Verlauf muss zum Endstand passen. Die Vollständigkeit des gesamten Spielplans lässt sich daraus allein nicht ableiten.

| Wettbewerb | Gelistete Spiele | Als beendet markiert | Verwertbare Torfolgen |
|---|---:|---:|---:|
| [Eredivisie 2026/27](https://api.openligadb.de/getmatchdata/ere/2026) | 306 | 151 | 151 |
| [Premier League 2026/27](https://api.openligadb.de/getmatchdata/pl/2026) | 380 | 177 | 176 |
| [Super League Schweiz 2025/26](https://api.openligadb.de/getmatchdata/bsl/2025) | 198 | 161 | 158 |
| [Englische Liga unter epl 2025/26](https://api.openligadb.de/getmatchdata/epl/2025) | 1 | 0 | 0 |

Für pl und ere waren die Jahre 2024 und 2025 unter diesen Kürzeln leer. Für bsl fehlte 2026. Als erster Pilot bietet sich die Eredivisie an, mit getrennter Auswertung und ausreichend Vorlauf. Für jedes neue Team sind die Mindestzahlen der jeweiligen Form- und Gegnervergleiche einzuhalten. Vor Übernahme Team-IDs, Abdeckung der Spieltage und historische Winamax-Preise separat prüfen.

[football-data.org](https://www.football-data.org/coverage) führt unter anderem die Premier League, Eredivisie, La Liga und Serie A. Eine vollständige historische Torfolge im vorhandenen Zugang wurde dort nicht bestätigt. [Football-Data.co.uk](https://www.football-data.co.uk/notes.txt) dokumentiert Halbzeit- und Endstände sowie Quoten. Aus Halbzeit- und Endständen allein lässt sich eine zwischenzeitliche Zwei-Tore-Führung nicht zuverlässig rekonstruieren. Keine dieser Quellen wurde neu in den regulären Ablauf eingebunden.
