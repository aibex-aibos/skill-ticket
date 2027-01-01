# skill-ticket

Paket von AIbex AIBOS mit dem Skill `ticket`, Version 0.2.2. Er setzt Tickets an AIBOS-Pakete ab, sammelt sie aus allen Workspaces ins Konzeptprojekt, zeigt die offenen und probiert die wirksamen für eine Session aus.

- **Absetzen** (`/ticket new`): Ein Anwender setzt ein Ticket ab, ohne Rückfrage. Typ, Baustein und Version ergeben sich aus dem Satz. Das Ticket landet im verborgenen Postfach `<vault-root>/@/@!Ticket/`. Danach kommen eine kurze Zusammenfassung und die Frage „Ticket anschauen?“, die man übergehen kann.
- **Sammeln** (`/ticket collect`): Der Maintainer holt die offenen Tickets an seine Pakete aus den Postfächern **aller Workspaces des Rechners** in die Mappe `<konzeptprojekt>/@/@!Ticket/<workspace>-<projektordner>/` (eine Ebene; `<projektordner>` ist der letzte Teil des Projektpfads, an der Vault-Root nur `<workspace>/`). Im Original setzt er `status: collected` und `collected`; gelöscht und committet wird nichts. Hat ein Workspace kein Schreibrecht, wird nur kopiert, und der Bericht meldet das.
- **Übersicht** (`/ticket overview`): Die gesammelten, nicht abgearbeiteten Tickets nach Workspace und Projekt, mit Typ, Paket, Version, Datum, Autor und Titel.
- **Probebetrieb** (`/ticket try`): Die Wünsche an einen Baustein, die für seine aktive Version gelten, wirken für den Rest der Session wie eine Regel. Keine Datei ändert sich.
- **Neu platzieren** (`/ticket retarget`): Der Maintainer setzt ein Ticket auf eine neue Version, in der Kopie und im Original, nach Plan und Ja.
- **Status setzen** (`/ticket status`): Der Maintainer setzt den Status eines Tickets (`collected`, `scheduled`, `deferred`, `done`, `rejected`; deutsche Wörter werden übersetzt), in der Kopie und im Original, nach Plan und Ja. `scheduled` braucht `adopted` mit der Zielversion.

Der Status eines Tickets ist ab 0.2.2 englisch: `collected`, `scheduled` (zur Umsetzung eingeplant), `implemented` (umgesetzt, noch nicht veröffentlicht), `deferred`, `done`, `rejected`. Die deutschen Werte aus früheren Versionen (`aufgenommen`, `umgesetzt`, `später`, `erledigt`, `abgelehnt`) liest der Skill weiter; er schreibt nur die englischen.

Tickets haben die Typen Wunsch (`improvement`), Fehler (`bug`), Frage (`question`), Aufgabe (`task`) oder einen eigenen Typ. Das Format ist das von `skill-improve` 0.3.0.

## Voraussetzung

AIbex AIBOS ab 0.8 in einem aktivierten Vault, dazu `python3` ab 3.11. `collect` liest die Workspaces mit `aibos --workspaces --json` (ab AIBOS 0.8).

```bash
aibos --fetch skill-ticket
```

**Freigaben des Hosts:**

- Der Skill ruft das Skript über `aibos --run tickets …` auf (ab 0.2.2); AIBOS gibt das ohne Rückfrage frei. Nur wenn der Befehl fehlt, ruft er `python3 -I …/ticket.py` auf, und Claude Code fragt nach `python3`.
- `new` schreibt ins Postfach an der Vault-Root. Liegt sie außerhalb des Projekts, fragt Claude Code einmal nach.

## Aufruf

| Weg | Beispiel |
|---|---|
| Absetzen | `/ticket new Ich hab einen Verbesserungsvorschlag für Anja: …`, „Fehler melden an skill-memo: …“, „Ticket an assistant-anja: …“ |
| Sammeln | `/ticket collect`, `/ticket collect skill-memo`, „Sammle die Tickets“; nur im Konzeptprojekt eines Pakets |
| Übersicht | `/ticket overview`, `/ticket overview --type bug`, „Welche Tickets sind offen?“ |
| Probebetrieb | `/ticket try` (Assistent der Session), `/ticket try skill-memo`, „Wünsche an Anja ausprobieren“ |
| Neu platzieren | `/ticket retarget "2026-12-12-0900 Übersicht nach Datum.md" 0.3.0`, „Setz das Ticket … auf Version 0.3.0“; nur im Konzeptprojekt eines Pakets |
| Status setzen | `/ticket status "2026-12-12-0900 Übersicht nach Datum.md" done`, „Setz das Ticket … auf erledigt“; nur im Konzeptprojekt eines Pakets |

**Sicherer Aufruf:** `/ticket …` als ganzer Prompt. Ist auch `skill-improve` geholt, reagieren beide auf ähnliche Sätze; nur so wird sicher `ticket` gewählt.

## Sammeln

Gesammelt wird nur in einem Konzeptprojekt: ein Projekt mit `@/`, einem zugeordneten Assistenten und mindestens einem Paket-Repo unter `@Package/<paket>/`. Gesammelt werden die offenen Tickets (ohne `status`) an diese Pakete, jeden Typ.

| Lage im Workspace | was `collect` tut | Bericht |
|---|---|---|
| Postfach beschreibbar | Kopie in die Mappe `@/@!Ticket/`, Original mit `status: collected` und `collected` markiert | `collected` |
| kein Schreibrecht | nur Kopie, Original unverändert | `copy only` und die Meldung „Workspace <name> hat keine Schreibrechte für das Ticket-System, das sollte geändert werden“ |
| Kopie schon vorhanden | nicht noch einmal kopiert; das Original wird markiert, sobald es beschreibbar ist | `already copied` |
| Workspace fehlt oder nicht gebunden | nichts | „Workspace <name> ist nicht erreichbar (<state>)“ |

Die Kopie trägt dazu `workspace` und dieselben Zeilen `status` und `collected`. Wer ein Ticket abgearbeitet hat, setzt in der Kopie von Hand `status: done`, `rejected` oder `deferred`; danach zeigt `overview` sie nicht mehr. Ist ein Ticket zur Umsetzung eingeplant, steht in der Kopie `status: scheduled` mit `adopted`; `overview` zeigt es weiter. Das Original bleibt bei `collected`.

**Neben `skill-improve`:** Beide sammeln nur Tickets ohne `status`. Wer zuerst sammelt, markiert; der andere lässt das Ticket liegen. Das Sammeln als Memos gibt es nur in `skill-improve`.

## Probebetrieb

Ein Ticket ist **wirksam**, wenn es ein Wunsch (`improvement`) im Postfach der eigenen Vault-Root ist, ohne `status` oder mit `collected` bzw. `deferred`, und seine `version` genau der aktiven Version des Bausteins entspricht. Die aktive Version steht in der ersten `.aibos/lock.yaml` der Kette, bei einem Paket im Konzeptprojekt in seinem Manifest, bei einem lokalen Blueprint in seinem Frontmatter. Ein Ticket mit anderer Version oder ohne Version ist **hinfällig**. Beispiel: Ist `assistant-anja` 0.10.0 geholt, gilt ein Wunsch an 0.9.1 nicht mehr. Soll er weiter gelten, setzt ihn der Maintainer mit `/ticket retarget` auf 0.10.0.

`/ticket try` zeigt die wirksamen und hinfälligen Tickets und fragt, welche geladen werden. Danach trägt jede Antwort 🏗️ am Prefix des Assistenten oder, ohne Prefix, die Zeile `TRY: <paket> <version>`. Abschalten geht nur mit einer neuen Session.

**Nach einer Zusammenfassung:** Nach einer Zusammenfassung des Chats wirkt der Probebetrieb aus der Zusammenfassung weiter. Ob die Tickets neu gelesen werden, ist nicht sicher. Ein neuer Stand eines Tickets oder eine neue Version des Bausteins gilt ab der nächsten Session.

**IMPROVED:** In einer Session gilt entweder IMPROVED von `skill-improve` oder der Probebetrieb von `skill-ticket`, nicht beides. Ist IMPROVED an, lehnt `/ticket try` ab.

## Für Anwendungen

Anwendungen wie das AIBOS-Studio rufen das Skript ohne Skill auf, über den Befehl des Pakets:

```bash
aibos --run tickets collect  --project "<projekt>" --json
aibos --run tickets overview --project "<projekt>" --json
aibos --run tickets list     --project "<projekt>" [--package <paket>] [--state open|deferred|closed] --json
aibos --run tickets get      --project "<projekt>" --ticket "<kopie>" --json
aibos --run tickets status   --project "<projekt>" --ticket "<kopie>" --status done --plan|--yes --json
```

`aibos --run` fragt nicht nach (Spec 06 von AIBOS, *Laufzeit eines Befehls*); ein schreibender Aufruf wie `status --yes` gilt damit als Entscheidung der Anwendung. Mit `--json` kommt ein JSON-Objekt auf stdout, mit `command` und den Feldern des Befehls (`tickets`, `totals`, `messages`, `notes` bei `collect`; `tickets` mit `status`, `adopted`, `copy` bei `overview`; `status_old`, `status_new`, `copy_changed`, `original_changed`, `result` bei `status`; `tickets` mit `source` (`mailbox` oder `copy`), `status`, `state` (`open`, `deferred`, `closed`) bei `list`; dieselben Felder für ein Ticket und `original_status` bei `get`). Bei Exit 2 steht dort `{"error": …, "exit": 2}`. Die Hülle `commands/tickets` nimmt das neueste `python3.13` bis `python3.11` im `PATH`, sonst `python3`.

## Testhilfe

Ist die Umgebungsvariable `SKILL_TICKET_HOME` gesetzt, ruft `ticket.py` den Weiterleiter `$SKILL_TICKET_HOME/.aibos/bin/aibos` mit `HOME=$SKILL_TICKET_HOME` auf und liest so die Workspace-Liste eines Test-HOME. Sie dient nur Tests; im Alltag bleibt sie ungesetzt.

## Lizenz

Apache-2.0, siehe `LICENSE` und `NOTICE`.
