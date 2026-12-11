# skill-ticket

Paket von AIbex AIBOS mit dem Skill `ticket`, Version 0.1.0. Er setzt Tickets an AIBOS-Pakete ab, sammelt sie aus allen Workspaces ins Konzeptprojekt und zeigt die offenen.

- **Absetzen** (`/ticket new`): Ein Anwender setzt ein Ticket ab, ohne Rückfrage. Typ, Baustein und Version ergeben sich aus dem Satz. Das Ticket landet im verborgenen Postfach `<vault-root>/@/@!Ticket/`. Danach kommen eine kurze Zusammenfassung und die Frage „Ticket anschauen?“, die man übergehen kann.
- **Sammeln** (`/ticket collect`): Der Maintainer holt die offenen Tickets an seine Pakete aus den Postfächern **aller Workspaces des Rechners** in die Schublade `<konzeptprojekt>/@/@!Ticket/<workspace>/<projekt>/`. Im Original setzt er `status: aufgenommen` und `collected`; gelöscht und committet wird nichts. Hat ein Workspace kein Schreibrecht, wird nur kopiert, und der Bericht meldet das.
- **Übersicht** (`/ticket overview`): Die gesammelten, nicht abgearbeiteten Tickets nach Workspace und Projekt, mit Typ, Paket, Version, Datum, Autor und Titel.

Tickets haben die Typen Wunsch (`improvement`), Fehler (`bug`), Frage (`question`), Aufgabe (`task`) oder einen eigenen Typ. Das Format ist das von `skill-improve` 0.3.0.

## Voraussetzung

AIbex AIBOS ab 0.8 in einem aktivierten Vault, dazu `python3` ab 3.11. `collect` liest die Workspaces mit `aibos --workspaces --json` (ab AIBOS 0.8).

```bash
aibos --fetch skill-ticket
```

**Freigaben des Hosts:**

- `collect`, `overview` und `new` (für den freien Dateinamen) rufen das Skript `ticket.py` im Skill-Ordner auf (`python3 -I …/ticket.py`). AIBOS gibt nur Aufrufe von `aibos` ohne Rückfrage frei, deshalb fragt Claude Code beim Aufruf von `python3` nach. Wer das nicht will, gibt `python3 -I` mit dem Pfad des Skill-Ordners in seinen eigenen Einstellungen von Claude Code frei (`permissions.allow`). Das ist eine Einstellung des Anwenders, das Paket ändert sie nicht.
- `new` schreibt ins Postfach an der Vault-Root. Liegt sie außerhalb des Projekts, fragt Claude Code einmal nach.

## Aufruf

| Weg | Beispiel |
|---|---|
| Absetzen | `/ticket new Ich hab einen Verbesserungsvorschlag für Anja: …`, „Fehler melden an skill-memo: …“, „Ticket an assistant-anja: …“ |
| Sammeln | `/ticket collect`, `/ticket collect skill-memo`, „Sammle die Tickets“; nur im Konzeptprojekt eines Pakets |
| Übersicht | `/ticket overview`, `/ticket overview --type bug`, „Welche Tickets sind offen?“ |

**Sicherer Aufruf:** `/ticket …` als ganzer Prompt. Ist auch `skill-improve` geholt, reagieren beide auf ähnliche Sätze; nur so wird sicher `ticket` gewählt.

## Sammeln

Gesammelt wird nur in einem Konzeptprojekt: ein Projekt mit `@/`, einem zugeordneten Assistenten und mindestens einem Paket-Repo unter `@Package/<paket>/`. Gesammelt werden die offenen Tickets (ohne `status`) an diese Pakete, jeden Typ.

| Lage im Workspace | was `collect` tut | Bericht |
|---|---|---|
| Postfach beschreibbar | Kopie in die Schublade, Original mit `status: aufgenommen` und `collected` markiert | `collected` |
| kein Schreibrecht | nur Kopie, Original unverändert | `copy only` und die Meldung „Workspace <name> hat keine Schreibrechte für das Ticket-System, das sollte geändert werden“ |
| Kopie schon vorhanden | nicht noch einmal kopiert; das Original wird markiert, sobald es beschreibbar ist | `already copied` |
| Workspace fehlt oder nicht gebunden | nichts | „Workspace <name> ist nicht erreichbar (<state>)“ |

Die Kopie trägt dazu `workspace` und dieselben Zeilen `status` und `collected`. Wer ein Ticket abgearbeitet hat, setzt in der Kopie von Hand `status: erledigt`, `abgelehnt` oder `später`; danach zeigt `overview` sie nicht mehr. Das Original bleibt bei `aufgenommen`.

**Neben `skill-improve`:** Beide sammeln nur Tickets ohne `status`. Wer zuerst sammelt, markiert; der andere lässt das Ticket liegen. Den Modus IMPROVED und das Sammeln als Memos gibt es nur in `skill-improve`.

## Testhilfe

Ist die Umgebungsvariable `SKILL_TICKET_HOME` gesetzt, ruft `ticket.py` den Weiterleiter `$SKILL_TICKET_HOME/.aibos/bin/aibos` mit `HOME=$SKILL_TICKET_HOME` auf und liest so die Workspace-Liste eines Test-HOME. Sie dient nur Tests; im Alltag bleibt sie ungesetzt.

## Lizenz

Apache-2.0, siehe `LICENSE` und `NOTICE`.
