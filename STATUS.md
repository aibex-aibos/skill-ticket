# skill-ticket 0.2.0 — Stand des Umsetzungsplans

Umsetzungsplan: Memo 66 im Konzeptprojekt `MST-Ticket`, freigegeben in Memo 67.

| # | Schritt | Stand | Ergebnis |
|---|---|---|---|
| 1 | Neue Version beginnen | ☑ | `manifest.yaml` und `SKILL.md` mit `version: 0.2.0`, `description` nach S50 |
| 2 | `ticket.py try` | ☑ | Vault-Root, Kette, aktive Version aus `lock.yaml`, Manifest (ohne `-rc`) oder Blueprint; wirksam/hinfällig; Ausgabe nach Spec 04; 14 Unit-Tests grün |
| 3 | `ticket.py retarget` | ☑ | Kopie per Pfad oder Dateiname, mehrdeutig mit `candidate:`, Version geprüft, Original über die Workspace-Liste, `--plan`/`--yes`, beide Meldungen; 15 Unit-Tests grün |
| 4 | Regression | ☑ | 44 Unit-Tests aus 0.1 unverändert grün; zusammen 73 (`MST-Ticket/@Test/test_ticket.py`) |
| 5 | `SKILL.md` | ☑ | `description` mit den Sätzen für `try` und `retarget`, Wege, Begriffe *aktive Version*, *wirksam*, *hinfällig*, Abschnitte `/ticket try` (Sperre, Ziel, Lauf, Auswahl, Anzeige, Zusammenfassung, Zurück) und `/ticket retarget` (Plan, Frage, Ausführen, Bericht), Grenzen 1–10 wörtlich; Abgleich mit Spec 01 und 03 ohne Fehlstelle |
| 6 | `README.md` | ☑ | Version 0.2.0, Probebetrieb und Neu platzieren in Zweck und Aufruf, Abschnitt *Probebetrieb* mit wirksam/hinfällig, Grenze 9 und dem Hinweis zu IMPROVED (S42) |
| 7 | `@Test/setup.py` (Konzeptprojekt) | ☑ | `§TestZwei`, T10–T15 mit Kandidat als Argument, Attrappe `improved-attrappe`, `--resume` (Konzept-Commit 8250e88); trocken im Scratchpad: `Result: setup ok`, 12 Tickets, vier Workspaces; `ticket.py try`, `collect`, `overview`, `retarget --plan` wie in Spec 05; echte `workspaces.yaml` und Postfächer unverändert |
| 8 | Gesamtprüfung, Probe und Release-Kandidat `v0.2.0-rc1` | ☑ | `anja-pruefen` über das ganze Paket, Maßstab AIBOS und Paket-Spec: ohne Befund; 73 Unit-Tests grün; `version: 0.2.0-rc1` im Manifest, `SKILL.md` bleibt bei 0.2.0; Tag `v0.2.0-rc1`; Probe mit `setup.py` im Bericht nach Schritt 8 (Konzeptprojekt) |

Nach der Abnahme von `v0.2.0-rc1` (Memo 74): Befunde B12 und B13 in `SKILL.md` behoben, H9 in `ticket.py` (eine Breite für *Effective* und *Stale*, Unit-Test) (Memo 75, F94–F96), Kandidat `v0.2.0-rc2`.

Nach der Abnahme von `v0.2.0-rc2` (Memo 76): Befund B14 in `SKILL.md` behoben, fester Satz „Nichts geändert: <Meldung des Skripts>“ bei Exit 2 von `retarget` (Memo 77, F97), Kandidat `v0.2.0-rc3`.
