# skill-ticket 0.1.0 — Stand des Umsetzungsplans

Umsetzungsplan: Memo 20 im Konzeptprojekt `MST-Ticket`, freigegeben in Memo 21.

| # | Schritt | Stand | Ergebnis |
|---|---|---|---|
| 1 | Paket-Repo anlegen | ☑ | `manifest.yaml`, `LICENSE`, `NOTICE`, `README.md` (Gerüst), `STATUS.md`; `/@Package/` in der `.gitignore` des Konzeptprojekts |
| 2 | `ticket.py`: Grundlagen | ☑ | Argumente, Frontmatter, Workspace-Liste mit Umlenkung, Exit 2/3; 14 Unit-Tests grün (`MST-Ticket/@Test/test_ticket.py`) |
| 3 | `ticket.py collect` | ☑ | Markieren, Kopie, Ort, unsichere Pfade, Schreibrecht, `os.replace`, Bericht mit Laufzeit; 27 Unit-Tests grün |
| 4 | `ticket.py overview` | ☑ | Gruppen, Spalten, Kürzen auf 45 Zeichen, Sortierung, `--type`, `Result`; 36 Unit-Tests grün |
| 5 | `SKILL.md` | ☑ | Frontmatter, Fragen (R10), `aibos` (R9), Skript mit wörtlichem Pfad, `new` mit S15, `collect` mit C1–C3, `overview`, Grenzen 1–7 wörtlich; Abgleich mit Spec 01 ohne Fehlstelle |
| 6 | `README.md` | ☑ | Zweck, Voraussetzung, Holen, Freigaben des Hosts (`python3 -I`), Aufrufe, Sammeln mit Tabelle, neben `skill-improve`, Testhilfe `SKILL_TICKET_HOME`, Lizenz |
| 7 | `@Test/setup.py` (Konzeptprojekt) | ☑ | `setup`, `fetch`, `cleanup` (Konzept-Commit 8ee838c); trocken im Scratchpad: Schritt 1 des Abnahmetests erfüllt, echte `workspaces.yaml` und Postfächer unverändert |
| 8 | Gesamtprüfung | ☑ | `anja-pruefen` über das ganze Paket, Maßstab AIBOS und Paket-Spec: ein Fund, behoben (`__pycache__` seit Schritt 2 mitcommittet, entfernt in 3ace5fd; Ursache im Unit-Test behoben); danach ohne Befund, 36 Unit-Tests grün |
| 9 | Probe und Release-Kandidat `v0.1.0-rc1` | ☑ | `version: 0.1.0-rc1` im Manifest, `SKILL.md` bleibt bei 0.1.0; Tag `v0.1.0-rc1`; Probe mit `setup.py` im Bericht nach Schritt 9 (Konzeptprojekt) |

Nach der Abnahme von `v0.1.0-rc1` (Memo 30): Befunde B3, B4, B7 in `SKILL.md` behoben (Memo 31, F43), Kandidat `v0.1.0-rc2`.
Nach der Abnahme von `v0.1.0-rc2` (Memo 33): Befund B8 in `SKILL.md` behoben (Memo 34, F47), Kandidat `v0.1.0-rc3`.
Nach der Abnahme von `v0.1.0-rc3` (Memo 35): Befund B9 in `SKILL.md` behoben (Memo 36, F48), Kandidat `v0.1.0-rc4`.
Nach der Abnahme von `v0.1.0-rc4` (Memo 37): Befund B10 behoben, `ticket.py new-path` bestimmt den freien Dateinamen (Memo 38, F49), Kandidat `v0.1.0-rc5`.
Nach der Abnahme von `v0.1.0-rc5` (Memo 39): Befund B11 in `SKILL.md` behoben, feste Reihenfolge der Fundorte in `new` Schritt 1 (Memo 40, F50), Kandidat `v0.1.0-rc6`.
