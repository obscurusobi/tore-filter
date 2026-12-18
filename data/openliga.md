# Torfolgen und Torminuten der deutschen Ligen

Die aufbereiteten Datenbanken enthalten Informationen aus [OpenLigaDB](https://www.openligadb.de/) und werden unter der [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/) bereitgestellt.

| Archiv | Kürzel | Beginn der Daten | Beginn des Rücktests |
|---|---|---|---|
| [Bundesliga](openliga.csv) | bl1 | 2021/22 | 2023/24 |
| [2. Bundesliga](openliga-bl2.csv) | bl2 | 2021/22 | 2023/24 |
| [3. Liga](openliga-bl3.csv) | bl3 | 2023/24 | 2024/25 |

Die Quelle folgt dem Muster `https://api.openligadb.de/getmatchdata/bl1/2026`. Der reguläre Suchlauf ruft pro Liga einmal die laufende Saison ab. Ist ein Abruf fehlerhaft oder unvollständig, bleibt der letzte Stand dieser Liga erhalten. Die Auswertung nennt das Datum des jüngsten gespeicherten Endstands je Liga. Die Daten für 2022/23 in der 3. Liga waren unvollständig. Deshalb beginnt ihr Archiv später.

## Verarbeitung

[aussenseiter.py](../aussenseiter.py) verarbeitet Team- und Spielkennungen, Namen, Anstoßzeiten, Endstände nach 90 Minuten und Zwischenstände. Die Anstoßzeit ist in UTC angegeben. Für den Tageswechsel gilt Berliner Zeit.

Die Spalte `folge` kodiert Heimtore mit H und Gasttore mit G. Die Zwischenstände werden nach der Gesamtzahl der Tore sortiert. Ein Platzhalter für den Stand 0:0 wird ignoriert. Jede Änderung muss genau einem Tor entsprechen. Die Folge muss mit dem Endstand übereinstimmen. Ein Fragezeichen kennzeichnet eine unbrauchbare Folge. Gültige Endstände solcher Partien bleiben für die Punkteberechnung erhalten. Leere Ergebnisfelder bedeuten, dass noch kein Endstand vorliegt.

Die Spalte `minuten` enthält die Spielminuten in Reihenfolge der Tore, getrennt durch Semikola. Bei einem 0:0 bleiben beide Verlaufsfelder leer. Fehlen Torminuten oder widersprechen sie der Torfolge, steht in der Minutenspalte ein Fragezeichen. Dann entfällt das Spiel für beide Mannschaften nur bei den zeitabhängigen Kennzahlen. Die Zeitabdeckung kann je Liga und Spielzeit stark schwanken und die Ergebnisse verzerren.

## Vergleich

[torverlauf.py](../torverlauf.py) verwendet dieselben sportlichen Rollen wie Phase 5. Der Punkteabstand beträgt mindestens 0,40 pro Spiel, berechnet aus den letzten 10 bis 20 Spielen derselben Liga in den 365 Tagen vor dem Spieltag. Daten anderer Spielklassen werden bei Auf- und Abstieg nicht übertragen. Alle Partien eines Tages fließen erst nach diesem Tag in die Form ein.

- Ein Außenseiter, der das 1:0 erzielt, bringt den Favoriten zuerst in Rückstand. Eine Führung nach dem 0:1 zählt nur bei „irgendwann vorn“. Jedes Ereignis zählt höchstens einmal pro Begegnung.
- „Früh“ bedeutet ein eigenes Tor bis einschließlich Minute 15 oder 30, unabhängig vom Spielstand. Die Ranglisten zählen nur Spiele in der jeweiligen Rolle und verlangen mindestens zehn verwertbare Spiele. Für frühe Tore müssen mindestens 80 Prozent der betreffenden Partien Zeitangaben haben.
- Vorabmerkmale nutzen je Team die letzten 20 Partien in 365 Tagen unabhängig von der damaligen Rolle. Pro Merkmal müssen mindestens zehn Spiele und mindestens 80 Prozent der vorhandenen Spiele auswertbar sein. „Häufig früh“ bedeutet mindestens 20 Prozent bis Minute 15 oder mindestens ein Drittel bis Minute 30. Für den ersten Rückstand des Favoriten gilt die Hälfte als Schwelle. Diese Grenzen sind Forschungsannahmen.
- Für den ursprünglichen Filtervergleich braucht es sechs frühere Spiele pro Gegnergruppe in den letzten 50 Spielen innerhalb von 730 Tagen. Der Schnitt gegen stärkere Teams muss den gegen schwächere um mindestens 0,30 Punkte übersteigen. Die übrigen Spiele mit ausreichender Vorgeschichte bilden die Vergleichsgruppe.
- Die Vorschau berücksichtigt Spiele im normalen Suchfenster. Sie ist eine Momentaufnahme. Die getrennte Bundesliga-Vorabstatistik aus Phase 5 bleibt unverändert.

Der Test ist ein sportlicher Vergleich. Er enthält keine historischen Siegquoten und keine Prüfung der Teilnahmebedingungen von Buchmachern.

## Phase 5.2 · Vergleich über die Spielzeiten

Die zusätzliche Spalte `pause` enthält die Torzahl beim Halbzeitpfiff. Der entsprechende Anfang der Torfolge muss mit beiden Torzahlen des gemeldeten Halbzeitstands übereinstimmen. Fehlende oder widersprüchliche Angaben ergeben `?`, offene Spiele bleiben leer. Maßgeblich ist der erste Vorsprung von zwei Toren, auch wenn er noch vor der Pause verloren geht. Der Nenner umfasst alle Spiele mit verwertbarer Halbzeitangabe.

Der Vergleich umfasst alle sportlichen Außenseiter mit gültiger Torfolge. Die Abwehr des Favoriten wird vor dem Spiel anhand seiner letzten 10 bis 20 Ligaspiele innerhalb von 365 Tagen beurteilt. Die Schwelle liegt bei 1,5 Gegentoren pro Spiel. Für frühe Gegentore gelten die bisherigen Zeitgrenzen und Anforderungen an die Datenabdeckung. Auch Gegentore nach eigener Führung zählen. Fehlende Minuten beeinflussen den Gegentorschnitt nicht.

Für die Bereinigung werden Spiele nach Liga, Saison, Spielort und Differenz der Punkte pro Spiel gruppiert. Die Grenzen des Formabstands liegen bei 0,4, 0,7 und 1,0. Das untersuchte Merkmal selbst entfällt bei der Gruppierung. Pro Gruppe mit beiden Vergleichsseiten wird die Differenz der Anteile mit der kleineren Fallzahl gewichtet. Beim Formabstand werden die beiden äußeren Bereiche verglichen. Das ist eine beschreibende Auswertung wiederkehrender Teams, kein unabhängiger Wirksamkeitsnachweis. Alle Schwellen sind Forschungsannahmen.

## Phase 5.3 · Heim-Außenseiter

Die feste Regel verlangt Heimrecht und einen Rückstand von mindestens 0,40 und weniger als 0,70 Punkten pro Spiel. Sie gilt unabhängig vom ursprünglichen Gegnervergleich. Vergleichsgruppen sind Heim-Außenseiter mit größerem Abstand und Auswärts-Außenseiter mit demselben kleinen Abstand. Vier Zielgrößen trennen Führung, Sieg, Führung ohne Sieg und die Vereinigungsmenge aus Sieg und Führung. Ein Spiel kann in dieser letzten Kennzahl nur einmal zählen.

Die Grenzen stammen aus der vorherigen Untersuchung derselben Daten. Der Saisonvergleich ist eine Rückschau. Die Kennzeichnung in der Vorschau ändert keine Tipps und ist keine Zusage einer vorzeitigen Auszahlung.
