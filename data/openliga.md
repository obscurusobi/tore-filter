# Bundesliga-Torfolgen

Die aufbereitete Datenbank [openliga.csv](openliga.csv) enthält Informationen aus [OpenLigaDB](https://www.openligadb.de/) und wird unter der [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/) bereitgestellt.

Der Erstimport umfasst die Spielzeiten 2021/22 bis 2026/27. Die Quelle folgt dem Muster `https://api.openligadb.de/getmatchdata/bl1/2026`. Der reguläre Suchlauf aktualisiert die laufende Saison. Das Skript [aussenseiter.py](../aussenseiter.py) verarbeitet Team- und Spielkennungen, Namen, Anstoßzeiten, Endstände nach 90 Minuten und Zwischenstände. Die Anstoßzeit ist in UTC angegeben.

Die Spalte `folge` kodiert Heimtore mit H und Gasttore mit G. Die Zwischenstände werden nach der Gesamtzahl der Tore sortiert. Ein Platzhalter für den Stand 0:0 wird ignoriert. Jede Änderung muss genau einem Tor entsprechen und die Folge muss mit dem Endstand übereinstimmen. Ein Fragezeichen kennzeichnet eine unbrauchbare Folge. Gültige Endstände solcher Partien bleiben für die Punkteberechnung erhalten. Leere Ergebnisfelder bedeuten, dass noch kein Endstand vorliegt.

Der Test ist ein sportlicher Vergleich. Er enthält keine historischen Siegquoten und keine Prüfung der Teilnahmebedingungen von Buchmachern.
