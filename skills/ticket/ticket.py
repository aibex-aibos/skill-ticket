#!/usr/bin/env python3
"""ticket.py — new-path, collect, overview, try und retarget für den Skill ticket (skill-ticket, Spec 04).

Aufruf:
    python3 -I ticket.py new-path --vault-root <pfad> --stamp <YYYY-MM-DD-HHMM> --title <kurztitel>
    python3 -I ticket.py collect  --project <pfad> [--package <paket>]
    python3 -I ticket.py overview --project <pfad> [--type <typ>]
    python3 -I ticket.py try      --project <pfad> --package <paket>
    python3 -I ticket.py retarget --project <pfad> --ticket <ticket> --version <version> --plan|--yes
    python3 -I ticket.py status   --project <pfad> --ticket <ticket> --status <wert> [--adopted <text>] --plan|--yes
    python3 -I ticket.py list     --project <pfad> [--package <paket>] [--state open|deferred|closed] [--json]
    python3 -I ticket.py get      --project <pfad> --ticket <ticket> [--json]

Nur Standardbibliothek. Exit: 0 gelaufen, 2 Aufruf falsch, 3 Workspace-Liste nicht lesbar.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_WORKSPACES = 3

MAILBOX = Path("@") / "@!Ticket"

# Status-Werte ab 0.2.2 englisch (Memo 91); die deutschen aus 0.1–0.2.1 werden weiter gelesen.
STATUS_COLLECTED = "collected"
STATUS_SCHEDULED = "scheduled"  # zur Umsetzung eingeplant; gesetzt vom Assistenten, nicht vom Skript
STATUS_IMPLEMENTED = "implemented"  # umgesetzt, aber noch nicht veröffentlicht (Memo 94)
PENDING_STATUS = (STATUS_COLLECTED, STATUS_SCHEDULED, STATUS_IMPLEMENTED)  # in overview nicht abgearbeitet
STATUS_LEGACY = {"aufgenommen": "collected", "später": "deferred", "erledigt": "done", "abgelehnt": "rejected",
                 "umgesetzt": "implemented"}


def norm_status(value):
    """Status eines Tickets in der englischen Form; ohne Status ''."""
    value = (value or "").strip()
    return STATUS_LEGACY.get(value, value)


def emit(args, out, data):
    """Text für Menschen oder mit --json ein JSON-Objekt für Anwendungen (Memo 93)."""
    if getattr(args, "json", False):
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print("\n".join(out))


class Usage(Exception):
    """Aufruf falsch (Exit 2)."""


class WorkspaceListError(Exception):
    """Workspace-Liste nicht lesbar (Exit 3)."""


# ---------------------------------------------------------------- Frontmatter

def split_frontmatter(text):
    """Teilt einen Text in (Zeilen des Frontmatters, Index des schließenden ---).

    Gibt (lines, close) zurück; lines sind die Zeilen mit Zeilenende
    (keepends). Ohne Frontmatter: (lines, None).
    """
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n") != "---":
        return lines, None
    for i in range(1, len(lines)):
        if lines[i].rstrip("\r\n") == "---":
            return lines, i
    return lines, None


def parse_frontmatter(text):
    """Liest `schlüssel: wert` bis zum schließenden ---. Werte bleiben, wie sie sind.

    Gibt ein dict zurück oder None ohne Frontmatter.
    """
    lines, close = split_frontmatter(text)
    if close is None:
        return None
    fields = {}
    for line in lines[1:close]:
        raw = line.rstrip("\r\n")
        if not raw or raw[0] in " \t#" or ":" not in raw:
            continue
        key, _, value = raw.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def newline_of(lines):
    """Zeilenende der ersten Zeile, sonst \\n."""
    if lines and lines[0].endswith("\r\n"):
        return "\r\n"
    return "\n"


def insert_before_close(text, new_lines):
    """Fügt Zeilen direkt vor dem schließenden --- ein (Spec 02)."""
    lines, close = split_frontmatter(text)
    if close is None:
        raise ValueError("no frontmatter")
    nl = newline_of(lines)
    added = [f"{line}{nl}" for line in new_lines]
    return "".join(lines[:close] + added + lines[close:])


def read_text(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


# ---------------------------------------------------------------- Workspaces

def aibos_home():
    """HOME für den Aufruf von aibos: SKILL_TICKET_HOME (Testhilfe) oder das echte."""
    override = os.environ.get("SKILL_TICKET_HOME")
    if override:
        return Path(override)
    return Path.home()


def load_workspaces():
    """Workspace-Liste aus `aibos --workspaces --json` (Spec 04, *Workspace-Liste*)."""
    home = aibos_home()
    aibos = home / ".aibos" / "bin" / "aibos"
    if not aibos.exists():
        raise WorkspaceListError(f"aibos not found: {aibos}")
    env = dict(os.environ)
    if os.environ.get("SKILL_TICKET_HOME"):
        env["HOME"] = str(home)
    try:
        proc = subprocess.run(
            [str(aibos), "--workspaces", "--json"],
            capture_output=True, text=True, env=env, timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorkspaceListError(f"aibos failed: {exc}") from exc
    if proc.returncode != 0:
        message = (proc.stderr or proc.stdout).strip()
        raise WorkspaceListError(f"aibos --workspaces --json exit {proc.returncode}: {message}")
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise WorkspaceListError(f"aibos --workspaces --json: no JSON ({exc})") from exc
    if not isinstance(data, list):
        raise WorkspaceListError("aibos --workspaces --json: no list")
    return [w for w in data if isinstance(w, dict) and w.get("path") and w.get("name")]


# ---------------------------------------------------------------- Projekt

def check_project(path):
    project = Path(path)
    if not project.is_absolute():
        raise Usage(f"--project must be an absolute path: {path}")
    if not (project / "@").is_dir():
        raise Usage(f"not a project (no @/): {path}")
    return project


def project_packages(project):
    """`name` aus <projekt>/@Package/*/manifest.yaml, sortiert."""
    names = []
    base = project / "@Package"
    if not base.is_dir():
        return names
    for manifest in sorted(base.glob("*/manifest.yaml")):
        try:
            text = read_text(manifest)
        except OSError:
            continue
        for line in text.splitlines():
            if line.startswith("name:"):
                name = line.partition(":")[2].strip().strip("\"'")
                if name:
                    names.append(name)
                break
    return sorted(set(names))


# ---------------------------------------------------------------- Befehle

def write_atomic(path, text, mode=None):
    """Schreibt über eine temporäre Datei im selben Ordner und os.replace (Spec 04)."""
    path = Path(path)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def copy_target(drawer, workspace_name, project_field, filename):
    """Pfad der Kopie in einer Ebene (Spec 02, *Ort der Kopie*, ab 0.2.1) oder None, wenn er unsicher ist.

    project: .      -> <drawer>/<workspace>/<datei>
    project: a/b/X  -> <drawer>/<workspace>-X/<datei>
    """
    if "/" in workspace_name or workspace_name in ("", ".", ".."):
        return None
    project = project_field.strip() or "."
    if project.startswith("/") or ".." in Path(project).parts:
        return None
    if project == ".":
        folder = workspace_name
    else:
        last = Path(project).name
        if last in ("", ".", ".."):
            return None
        folder = f"{workspace_name}-{last}"
    target = drawer / folder / filename
    try:
        target.resolve().relative_to(drawer.resolve())
    except ValueError:
        return None
    if target.parent.parent != drawer:
        return None
    return target


def legacy_copy_target(drawer, workspace_name, project_field, filename):
    """Alter, tiefer Ort aus 0.1 und 0.2.0: <drawer>/<workspace>/<project>/<datei> (S63)."""
    project = project_field.strip() or "."
    if project == ".":
        return None
    return drawer / workspace_name / project / filename


MSG_NO_WRITE = "Workspace {name} hat keine Schreibrechte für das Ticket-System, das sollte geändert werden"
MSG_UNREACHABLE = "Workspace {name} ist nicht erreichbar ({state})"


def cmd_collect(args):
    project = check_project(args.project)
    packages = project_packages(project)
    if not packages:
        raise Usage(f"no package under {project / '@Package'}")
    if args.package:
        if args.package not in packages:
            raise Usage(f"no package {args.package} under {project / '@Package'}")
        packages = [args.package]
    workspaces = load_workspaces()

    collected_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    collected_at = f"{collected_at[:-2]}:{collected_at[-2:]}"
    drawer = project / MAILBOX
    mark_lines = [f"status: {STATUS_COLLECTED}", f"collected: {collected_at}"]

    out = [f"Collect {project.name} — {collected_at}", f"Packages: {', '.join(packages)}", ""]
    messages, notes = [], []
    totals = {"collected": 0, "copy only": 0, "already copied": 0}
    tickets = []

    for ws in workspaces:
        name = str(ws["name"])
        state = str(ws.get("state", ""))
        box = Path(ws["path"]) / MAILBOX
        if state != "ok":
            messages.append(MSG_UNREACHABLE.format(name=name, state=state or "unknown"))
            continue
        if not box.exists():
            continue
        try:
            files = sorted(p for p in box.iterdir() if p.suffix == ".md" and p.is_file())
        except OSError as exc:
            messages.append(MSG_UNREACHABLE.format(name=name, state=f"unreadable: {exc.strerror}"))
            continue

        rows, counts, no_write = [], {k: 0 for k in totals}, False
        box_writable = os.access(box, os.W_OK)
        for path in files:
            try:
                text = read_text(path)
            except (OSError, UnicodeDecodeError) as exc:
                notes.append(f"{name}/{path.name}: unreadable ({exc}), skipped")
                continue
            fm = parse_frontmatter(text)
            if not fm or not fm.get("type") or not fm.get("package"):
                continue
            if "status" in fm or fm["package"] not in packages:
                continue
            writable = box_writable and os.access(path, os.W_OK)
            proj = fm.get("project", ".")
            target = copy_target(drawer, name, proj, path.name)
            if target is None:
                notes.append(f"{name}/{path.name}: unsafe project '{fm.get('project', '')}', skipped")
                continue
            if target.exists():
                try:
                    there = parse_frontmatter(read_text(target)) or {}
                except (OSError, UnicodeDecodeError):
                    there = {}
                if (there.get("project", ".").strip() or ".") != (proj.strip() or "."):
                    notes.append(f"{name}/{path.name}: {target.relative_to(project)} holds a copy "
                                 f"from project '{there.get('project', '')}', skipped")
                    continue
            legacy = legacy_copy_target(drawer, name, proj, path.name)

            copied_now = False
            if not target.exists() and not (legacy is not None and legacy.is_file()):
                target.parent.mkdir(parents=True, exist_ok=True)
                copy = insert_before_close(text, [f"workspace: {name}"] + mark_lines)
                write_atomic(target, copy)
                copied_now = True

            marked = False
            if writable:
                try:
                    mode = stat_mode(path)
                    write_atomic(path, insert_before_close(text, mark_lines), mode)
                    marked = True
                except OSError:
                    marked = False
            if not marked:
                no_write = True

            if not copied_now:
                label = "already copied"
            elif marked:
                label = "collected"
            else:
                label = "copy only"
            counts[label] += 1
            shown = target if target.exists() or legacy is None or not legacy.is_file() else legacy
            rel = shown.relative_to(project)
            rows.append(f"  {label}  {fm['type']}  {fm['package']}  {path.stem}  -> {rel}")
            tickets.append({"workspace": name, "result": label, "type": fm["type"], "package": fm["package"],
                            "title": path.stem, "copy": str(rel), "original": str(path)})

        if rows:
            out.append(f"Workspace {name}: {counts['collected']} collected, "
                       f"{counts['copy only']} copy only, {counts['already copied']} already copied")
            out.extend(rows)
            for k in totals:
                totals[k] += counts[k]
        if no_write:
            messages.append(MSG_NO_WRITE.format(name=name))

    if out[-1] != "":
        out.append("")
    if messages:
        out.append("Messages")
        out.extend(f"- {m}" for m in messages)
        out.append("")
    if notes:
        out.append("Notes")
        out.extend(f"- {n}" for n in notes)
        out.append("")
    total = sum(totals.values())
    elapsed = time.monotonic() - args.start
    out.append(f"Result: {total} tickets ({totals['collected']} collected, "
               f"{totals['copy only']} copy only, {totals['already copied']} already copied) "
               f"in {elapsed:.2f} s")
    emit(args, out, {"command": "collect", "project": str(project), "collected_at": collected_at,
                     "packages": packages, "tickets": tickets, "totals": totals, "messages": messages,
                     "notes": notes, "seconds": round(elapsed, 2)})
    return EXIT_OK


def stat_mode(path):
    return os.stat(path).st_mode & 0o7777


STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}-\d{4}$")
TITLE_MAX = 60
FREE_TRIES = 1000


def cmd_new_path(args):
    """Erster freier Pfad für ein neues Ticket im Postfach (Spec 02, *Dateiname*; Memo 38, B10).

    Schreibt nichts. Der Kurztitel bleibt wörtlich (NFC), mit Umlauten und ß.
    """
    root = Path(args.vault_root)
    if not root.is_absolute():
        raise Usage(f"--vault-root must be an absolute path: {args.vault_root}")
    if not root.is_dir():
        raise Usage(f"not a folder: {args.vault_root}")
    if not STAMP.match(args.stamp):
        raise Usage(f"--stamp must look like YYYY-MM-DD-HHMM: {args.stamp}")
    title = unicodedata.normalize("NFC", " ".join(args.title.split()))
    if not title:
        raise Usage("--title is empty")
    if len(title) > TITLE_MAX:
        raise Usage(f"--title has more than {TITLE_MAX} characters")
    if "/" in title or "\\" in title or "\0" in title or title.startswith("."):
        raise Usage(f"--title is not usable in a file name: {args.title}")
    box = root / MAILBOX
    base = f"{args.stamp} {title}"
    for n in range(1, FREE_TRIES + 1):
        name = f"{base}.md" if n == 1 else f"{base} {n}.md"
        path = box / name
        if not path.exists():
            print(path)
            return EXIT_OK
    raise Usage(f"no free name for {base}")


STAMP_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}-\d{4} ")
TITLE_WIDTH = 45
COLUMNS = ("Type", "Package", "Version", "Date", "Author", "Title")


def short_title(filename):
    """Dateiname ohne Zeitstempel und .md, gekürzt auf 45 Zeichen mit … (Spec 04)."""
    title = STAMP_PREFIX.sub("", Path(filename).stem)
    if len(title) > TITLE_WIDTH:
        title = title[:TITLE_WIDTH - 1] + "…"
    return title


def cmd_overview(args):
    project = check_project(args.project)
    drawer = project / MAILBOX
    groups, items = {}, []
    if drawer.is_dir():
        for path in sorted(drawer.rglob("*.md")):
            if not path.is_file():
                continue
            try:
                fm = parse_frontmatter(read_text(path))
            except (OSError, UnicodeDecodeError):
                continue
            if not fm or norm_status(fm.get("status")) not in PENDING_STATUS:
                continue
            if args.type_ and fm.get("type") != args.type_:
                continue
            key = (fm.get("workspace", "?"), fm.get("project", ".") or ".")
            row = (fm.get("type", ""), fm.get("package", ""), fm.get("version", ""),
                   fm.get("date", ""), fm.get("author", ""), short_title(path.name))
            groups.setdefault(key, []).append((fm.get("date", ""), path.name, row))
            items.append({"workspace": key[0], "project": key[1], "status": norm_status(fm.get("status")),
                          "type": row[0], "package": row[1], "version": row[2], "date": row[3],
                          "author": row[4], "title": path.stem, "adopted": fm.get("adopted", ""),
                          "copy": str(path.relative_to(project))})

    rows = [r for items in groups.values() for _, _, r in items]
    widths = [max([len(c)] + [len(r[i]) for r in rows]) for i, c in enumerate(COLUMNS)]

    def line(cells):
        return "  " + "  ".join(c.ljust(w) for c, w in zip(cells, widths)).rstrip()

    out = [f"Tickets in {project.name} — {time.strftime('%Y-%m-%d')}", ""]
    for (workspace, proj) in sorted(groups):
        label = f"{workspace} (Vault-Root)" if proj == "." else f"{workspace} / {proj}"
        out.append(label)
        out.append(line(COLUMNS))
        for _, _, row in sorted(groups[(workspace, proj)]):
            out.append(line(row))
        out.append("")

    counts = {}
    for r in rows:
        counts[r[0]] = counts.get(r[0], 0) + 1
    if rows:
        detail = ", ".join(f"{n} {t}" for t, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
        out.append(f"Result: {len(rows)} not processed ({detail})")
    else:
        out.append("Result: 0 not processed")
    items.sort(key=lambda i: (i["workspace"], i["project"], i["date"], i["copy"]))
    emit(args, out, {"command": "overview", "project": str(project), "tickets": items,
                     "counts": counts, "total": len(rows)})
    return EXIT_OK


# ---------------------------------------------------------------- try (Spec 02, *Aktive Version*; Spec 04, *try*)

EFFECTIVE_STATUS = ("", "collected", "scheduled", "implemented", "deferred")


def unquote(value):
    value = (value or "").strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def find_vault_root(project):
    """Vom Projekt aufwärts: erster Ordner mit .aibos/workspace.yaml, sonst mit aibos: in .aibos/config.yaml."""
    folders = [project, *project.parents]
    for folder in folders:
        if (folder / ".aibos" / "workspace.yaml").is_file():
            return folder
    for folder in folders:
        config = folder / ".aibos" / "config.yaml"
        try:
            text = read_text(config)
        except (OSError, UnicodeDecodeError):
            continue
        if any(line.startswith("aibos:") for line in text.splitlines()):
            return folder
    return None


def chain_of(project, root):
    """Projekt und jeder Ordner mit @/ darüber bis zur Vault-Root, vom Projekt aus."""
    chain = []
    for folder in [project, *project.parents]:
        if folder == project or (folder / "@").is_dir():
            chain.append(folder)
        if folder == root:
            break
    return chain


def lock_version(lock, package):
    """version des Pakets aus einer lock.yaml (packages: / <paket>: / version:), sonst None."""
    try:
        text = read_text(lock)
    except (OSError, UnicodeDecodeError):
        return None
    in_packages, in_package = False, False
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        key, _, value = raw.strip().partition(":")
        if indent == 0:
            in_packages, in_package = key == "packages", False
        elif in_packages and indent == 2:
            in_package = unquote(key) == package
        elif in_package and indent == 4 and key == "version":
            return unquote(value) or None
    return None


def manifest_version(manifest, package):
    """version aus einem Manifest mit diesem name, ohne -rc<n> (wie new, Memo 18, F32)."""
    try:
        fields = parse_frontmatter("---\n" + read_text(manifest) + "\n---\n") or {}
    except (OSError, UnicodeDecodeError):
        return None
    if unquote(fields.get("name")) != package:
        return None
    version = unquote(fields.get("version"))
    return re.sub(r"-rc\d+$", "", version) or None


def active_version(chain, package):
    """(version, quelle, pfad) nach Spec 02, *Aktive Version*, oder (None, None, None)."""
    if package.startswith("local:"):
        name = package[len("local:"):]
        for folder in chain:
            for blueprint in (folder / "@" / "@!Skill" / name / "SKILL.md",
                              folder / "@" / "@!Assistant" / name / "ASSISTANT.md"):
                try:
                    fields = parse_frontmatter(read_text(blueprint))
                except (OSError, UnicodeDecodeError):
                    continue
                if fields is not None:
                    return unquote(fields.get("version")) or None, "blueprint", blueprint
        return None, None, None
    for folder in chain:
        lock = folder / ".aibos" / "lock.yaml"
        version = lock_version(lock, package)
        if version:
            return version, "lock", lock
    for folder in chain:
        manifest = folder / "@Package" / package / "manifest.yaml"
        version = manifest_version(manifest, package)
        if version:
            return version, "manifest", manifest
    return None, None, None


def cmd_try(args):
    project = check_project(args.project)
    package = args.package.strip()
    if not package:
        raise Usage("--package is empty")
    root = find_vault_root(project)
    if root is None:
        raise Usage(f"no vault root above {project}")
    version, source, where = active_version(chain_of(project, root), package)

    effective, stale = [], []
    box = root / MAILBOX
    files = sorted(p for p in box.iterdir() if p.suffix == ".md" and p.is_file()) if box.is_dir() else []
    for path in files:
        try:
            fm = parse_frontmatter(read_text(path))
        except (OSError, UnicodeDecodeError):
            continue
        if not fm or fm.get("type") != "improvement" or unquote(fm.get("package")) != package:
            continue
        status = norm_status(fm.get("status"))
        if status not in EFFECTIVE_STATUS:
            continue
        ticket_version = unquote(fm.get("version"))
        if version and ticket_version == version:
            effective.append((status or "open", path))
        else:
            stale.append((ticket_version or "(none)", path))

    if version:
        rel = where.relative_to(root) if where.is_relative_to(root) else where
        head = f"Try {package} — active {version} ({source}: {rel})"
    else:
        head = f"Try {package} — active: none"
    out = [head, ""]
    # eine Breite für beide Abschnitte, wie im Beispiel von Spec 04 (Memo 75, F96)
    width = max((len(c) for c, _ in effective + stale), default=0)
    for label, rows in (("Effective", effective), ("Stale", stale)):
        if not rows:
            continue
        out.append(label)
        out.extend(f"  {c.ljust(width)}  {p.stem}  -> {p}" for c, p in rows)
    if effective or stale:
        out.append("")
    out.append(f"Result: {len(effective)} effective, {len(stale)} stale")
    print("\n".join(out))
    return EXIT_OK


# ---------------------------------------------------------------- retarget (Spec 04, *retarget*)

VERSION = re.compile(r"^\d+\.\d+\.\d+(-rc\d+)?$")
MSG_ORIGINAL_GONE = "Das Original von {file} liegt nicht mehr in {workspace}; geändert ist nur die Kopie."


def find_copy(drawer, ticket):
    """Kopie in der Mappe @/@!Ticket/: Pfad relativ zur Mappe, sonst Dateiname (S39)."""
    if not ticket.strip():
        raise Usage("--ticket is empty")
    candidate = drawer / ticket
    try:
        inside = candidate.resolve().is_relative_to(drawer.resolve())
    except OSError:
        inside = False
    if inside and candidate.is_file():
        return candidate
    if "/" in ticket:
        raise Usage(f"no copy {ticket}")
    names = {ticket, f"{ticket}.md"}
    found = sorted(p for p in drawer.rglob("*.md") if p.is_file() and p.name in names) if drawer.is_dir() else []
    if not found:
        raise Usage(f"no copy {ticket}")
    if len(found) > 1:
        for p in found:
            print(f"candidate: {p.relative_to(drawer)}")
        raise Usage(f"{len(found)} copies named {ticket}, name one by its path")
    return found[0]


def set_field(text, key, value):
    """Setzt die Zeile <key> im Frontmatter; fehlt sie, kommt sie vor das schließende --- (Spec 02)."""
    lines, close = split_frontmatter(text)
    if close is None:
        raise ValueError("no frontmatter")
    nl = newline_of(lines)
    for i in range(1, close):
        raw = lines[i].rstrip("\r\n")
        if raw.startswith(f"{key}:"):
            ending = lines[i][len(raw):] or nl
            lines[i] = f"{key}: {value}{ending}"
            return "".join(lines)
    return insert_before_close(text, [f"{key}: {value}"])


def set_version(text, version):
    return set_field(text, "version", version)


def locate_original(copy, workspace, messages):
    """Original einer Kopie im Postfach ihres Workspace: (pfad, text, grund); grund None = beschreibbar."""
    ws = next((w for w in load_workspaces() if str(w["name"]) == workspace), None) if workspace else None
    if ws is None or str(ws.get("state", "")) != "ok" or not (Path(ws["path"]) / MAILBOX / copy.name).is_file():
        messages.append(MSG_ORIGINAL_GONE.format(file=copy.name, workspace=workspace or "?"))
        return None, None, "gone"
    original = Path(ws["path"]) / MAILBOX / copy.name
    try:
        original_text = read_text(original)
    except (OSError, UnicodeDecodeError):
        original_text = None
    if original_text is None or parse_frontmatter(original_text) is None:
        return original, None, "unreadable"
    if not (os.access(original.parent, os.W_OK) and os.access(original, os.W_OK)):
        messages.append(MSG_NO_WRITE.format(name=workspace))
        return original, original_text, "no write permission"
    return original, original_text, None


def load_copy(project, ticket):
    drawer = project / MAILBOX
    copy = find_copy(drawer, ticket)
    copy_text = read_text(copy)
    copy_fm = parse_frontmatter(copy_text)
    if copy_fm is None:
        raise Usage(f"no frontmatter in {copy.relative_to(drawer)}")
    return drawer, copy, copy_text, copy_fm


def cmd_retarget(args):
    project = check_project(args.project)
    drawer, copy, copy_text, copy_fm = load_copy(project, args.ticket)
    if not VERSION.match(args.version):
        raise Usage(f"--version must look like x.y.z or x.y.z-rc<n>: {args.version}")
    new = args.version
    workspace = copy_fm.get("workspace", "")

    messages = []
    original, original_text, reason = locate_original(copy, workspace, messages)

    def old_of(text):
        return unquote((parse_frontmatter(text) or {}).get("version")) or "(none)"

    copy_old = old_of(copy_text)
    copy_same = copy_old == new
    orig_old = old_of(original_text) if reason is None else None
    orig_same = orig_old == new

    rel = copy.relative_to(project)
    out = [f"Retarget {copy.relative_to(drawer)} -> {new}", ""]
    out.append(f"copy: {rel} unchanged ({new})" if copy_same else f"copy: {rel} {copy_old} -> {new}")
    if reason is not None:
        out.append(f"original: not changed ({reason})")
    elif orig_same:
        out.append(f"original: {original} unchanged ({new})")
    else:
        out.append(f"original: {original} {orig_old} -> {new}")

    if args.plan:
        result = "Result: plan only, nothing written"
    else:
        if not copy_same:
            write_atomic(copy, set_version(copy_text, new), stat_mode(copy))
        orig_state = "not changed"
        if reason is None and orig_same:
            orig_state = "unchanged"
        elif reason is None:
            try:
                write_atomic(original, set_version(original_text, new), stat_mode(original))
                orig_state = "changed"
            except OSError:
                messages.append(MSG_NO_WRITE.format(name=workspace))
        result = f"Result: copy {'unchanged' if copy_same else 'changed'}, original {orig_state}"

    out.append("")
    if messages:
        out.append("Messages")
        out.extend(f"- {m}" for m in messages)
        out.append("")
    out.append(result)
    print("\n".join(out))
    return EXIT_OK


# ---------------------------------------------------------------- status (Memo 92)

STATUS_VALUES = ("collected", "scheduled", "implemented", "deferred", "done", "rejected")
STATUS_INPUT = dict(STATUS_LEGACY, eingeplant="scheduled", gesammelt="collected")


def cmd_status(args):
    project = check_project(args.project)
    drawer, copy, copy_text, copy_fm = load_copy(project, args.ticket)
    value = args.status.strip().lower()
    new = STATUS_INPUT.get(value, value)
    if new not in STATUS_VALUES:
        raise Usage(f"--status must be one of {', '.join(STATUS_VALUES)}: {args.status}")
    adopted = (args.adopted or "").strip()
    if new == STATUS_SCHEDULED and not adopted and not copy_fm.get("adopted"):
        raise Usage("--status scheduled needs --adopted \"<version>, Memo NN\"")
    workspace = copy_fm.get("workspace", "")

    messages = []
    original, original_text, reason = locate_original(copy, workspace, messages)

    def old_of(text):
        return norm_status((parse_frontmatter(text) or {}).get("status")) or "(none)"

    def raw_of(text):
        return ((parse_frontmatter(text) or {}).get("status") or "").strip()

    copy_old = old_of(copy_text)
    copy_same = raw_of(copy_text) == new and (not adopted or copy_fm.get("adopted") == adopted)
    orig_old = old_of(original_text) if reason is None else None
    orig_same = reason is None and raw_of(original_text) == new

    rel = copy.relative_to(project)
    out = [f"Status {copy.relative_to(drawer)} -> {new}", ""]
    out.append(f"copy: {rel} unchanged ({new})" if copy_same else f"copy: {rel} {copy_old} -> {new}")
    if adopted and copy_fm.get("adopted") != adopted:
        out.append(f"adopted: {copy_fm.get('adopted') or '(none)'} -> {adopted}")
    if reason is not None:
        out.append(f"original: not changed ({reason})")
    elif orig_same:
        out.append(f"original: {original} unchanged ({new})")
    else:
        out.append(f"original: {original} {orig_old} -> {new}")

    orig_state = ""
    if args.plan:
        result = "Result: plan only, nothing written"
    else:
        if not copy_same:
            text = set_field(copy_text, "status", new)
            if adopted:
                text = set_field(text, "adopted", adopted)
            write_atomic(copy, text, stat_mode(copy))
        orig_state = "not changed"
        if reason is None and orig_same:
            orig_state = "unchanged"
        elif reason is None:
            try:
                write_atomic(original, set_field(original_text, "status", new), stat_mode(original))
                orig_state = "changed"
            except OSError:
                messages.append(MSG_NO_WRITE.format(name=workspace))
        result = f"Result: copy {'unchanged' if copy_same else 'changed'}, original {orig_state}"

    out.append("")
    if messages:
        out.append("Messages")
        out.extend(f"- {m}" for m in messages)
        out.append("")
    out.append(result)
    data = {"command": "status", "mode": "plan" if args.plan else "yes", "copy": str(rel),
            "status_old": copy_old, "status_new": new, "adopted": adopted or copy_fm.get("adopted", ""),
            "original": str(original) if original else "", "original_reason": reason or "",
            "copy_changed": (not args.plan) and not copy_same,
            "original_changed": (not args.plan) and orig_state == "changed",
            "messages": messages, "result": result.removeprefix("Result: ")}
    emit(args, out, data)
    return EXIT_OK


# ---------------------------------------------------------------- list und get (Memo 94)

def ticket_state(status, source):
    """open, deferred oder closed: offen ohne Status, als Kopie auch collected/scheduled/implemented."""
    if not status:
        return "open"
    if status == "deferred":
        return "deferred"
    if source == "copy" and status in PENDING_STATUS:
        return "open"
    return "closed"


def ticket_record(path, fm, source, base):
    status = norm_status(fm.get("status"))
    return {"source": source, "path": str(path), "file": str(path.relative_to(base)),
            "status": status, "state": ticket_state(status, source),
            "type": fm.get("type", ""), "package": unquote(fm.get("package")), "version": unquote(fm.get("version")),
            "date": fm.get("date", ""), "author": fm.get("author", ""), "project": fm.get("project", "."),
            "workspace": fm.get("workspace", ""), "title": path.stem, "adopted": fm.get("adopted", ""),
            "collected": fm.get("collected", "")}


def read_records(folder, source, recursive, package=None):
    records = []
    if not folder.is_dir():
        return records
    paths = folder.rglob("*.md") if recursive else folder.glob("*.md")
    for path in sorted(paths):
        if not path.is_file() or any(part.startswith(".") for part in path.relative_to(folder).parts):
            continue
        try:
            fm = parse_frontmatter(read_text(path))
        except (OSError, UnicodeDecodeError):
            continue
        if not fm or not fm.get("type") or not fm.get("package"):
            continue
        if package and unquote(fm.get("package")) != package:
            continue
        records.append(ticket_record(path, fm, source, folder))
    return records


def cmd_list(args):
    project = check_project(args.project)
    root = find_vault_root(project)
    mailbox = (root / MAILBOX) if root else None
    records = read_records(mailbox, "mailbox", False, args.package) if mailbox else []
    records += read_records(project / MAILBOX, "copy", True, args.package)
    if args.state:
        records = [r for r in records if r["state"] == args.state]
    records.sort(key=lambda r: (r["date"], r["title"]), reverse=True)
    counts = {}
    for r in records:
        counts[r["state"]] = counts.get(r["state"], 0) + 1
    out = [f"Tickets of {project.name} — mailbox {mailbox if mailbox else '(none)'}", ""]
    for r in records:
        out.append(f"  {r['state']:<8}  {r['status'] or '-':<11}  {r['source']:<7}  {r['type']:<11}  "
                   f"{r['package']}  {r['title']}")
    if records:
        out.append("")
    detail = ", ".join(f"{n} {s}" for s, n in sorted(counts.items()))
    out.append(f"Result: {len(records)} tickets" + (f" ({detail})" if detail else ""))
    emit(args, out, {"command": "list", "project": str(project), "mailbox": str(mailbox) if mailbox else "",
                     "tickets": records, "counts": counts, "total": len(records)})
    return EXIT_OK


def cmd_get(args):
    project = check_project(args.project)
    drawer, copy, copy_text, copy_fm = load_copy(project, args.ticket)
    messages = []
    original, original_text, reason = locate_original(copy, copy_fm.get("workspace", ""), messages)
    if reason == "no write permission":
        reason = None  # lesen geht
        messages = [m for m in messages if m != MSG_NO_WRITE.format(name=copy_fm.get("workspace", ""))]
    rec = ticket_record(copy, copy_fm, "copy", drawer)
    orig_status = norm_status((parse_frontmatter(original_text) or {}).get("status")) if original_text else ""
    out = [f"Ticket {rec['file']}", "",
           f"copy: {rec['status'] or '(none)'} ({rec['state']})" + (f", adopted {rec['adopted']}" if rec["adopted"] else ""),
           f"original: {orig_status or '(none)'}" if reason is None else f"original: not read ({reason})"]
    if messages:
        out += ["", "Messages"] + [f"- {m}" for m in messages]
    emit(args, out, dict(rec, command="get", original=str(original) if original else "",
                         original_status=orig_status, original_reason=reason or "", messages=messages))
    return EXIT_OK


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Usage(message)


def build_parser():
    parser = Parser(prog="ticket.py", description="new-path, collect, overview, try, retarget und status für den Skill ticket")
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    p_new = sub.add_parser("new-path", help="freien Pfad für ein neues Ticket nennen")
    p_new.add_argument("--vault-root", required=True)
    p_new.add_argument("--stamp", required=True)
    p_new.add_argument("--title", required=True)
    p_collect = sub.add_parser("collect", help="Tickets ins Konzeptprojekt sammeln")
    p_collect.add_argument("--project", required=True)
    p_collect.add_argument("--package")
    p_collect.add_argument("--json", action="store_true")
    p_overview = sub.add_parser("overview", help="nicht abgearbeitete Tickets zeigen")
    p_overview.add_argument("--project", required=True)
    p_overview.add_argument("--type", dest="type_")
    p_overview.add_argument("--json", action="store_true")
    p_try = sub.add_parser("try", help="wirksame und hinfällige Tickets an einen Baustein zeigen")
    p_try.add_argument("--project", required=True)
    p_try.add_argument("--package", required=True)
    p_re = sub.add_parser("retarget", help="ein Ticket auf eine neue Version setzen")
    p_re.add_argument("--project", required=True)
    p_re.add_argument("--ticket", required=True)
    p_re.add_argument("--version", required=True)
    mode = p_re.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--yes", action="store_true")
    p_li = sub.add_parser("list", help="alle Tickets aus Postfach und Mappe mit Status")
    p_li.add_argument("--project", required=True)
    p_li.add_argument("--package")
    p_li.add_argument("--state", choices=("open", "deferred", "closed"))
    p_li.add_argument("--json", action="store_true")
    p_get = sub.add_parser("get", help="den Status eines Tickets lesen")
    p_get.add_argument("--project", required=True)
    p_get.add_argument("--ticket", required=True)
    p_get.add_argument("--json", action="store_true")
    p_st = sub.add_parser("status", help="den Status eines Tickets setzen")
    p_st.add_argument("--project", required=True)
    p_st.add_argument("--ticket", required=True)
    p_st.add_argument("--status", required=True)
    p_st.add_argument("--adopted")
    p_st.add_argument("--json", action="store_true")
    mode = p_st.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--yes", action="store_true")
    return parser


def main(argv=None):
    start = time.monotonic()
    try:
        args = build_parser().parse_args(argv)
        args.start = start
        if args.command == "new-path":
            return cmd_new_path(args)
        if args.command == "collect":
            return cmd_collect(args)
        if args.command == "try":
            return cmd_try(args)
        if args.command == "retarget":
            return cmd_retarget(args)
        if args.command == "status":
            return cmd_status(args)
        if args.command == "list":
            return cmd_list(args)
        if args.command == "get":
            return cmd_get(args)
        return cmd_overview(args)
    except Usage as exc:
        print(f"ticket.py: {exc}", file=sys.stderr)
        if "--json" in (argv if argv is not None else sys.argv[1:]):
            print(json.dumps({"error": str(exc), "exit": EXIT_USAGE}, ensure_ascii=False))
        return EXIT_USAGE
    except WorkspaceListError as exc:
        print(f"ticket.py: {exc}", file=sys.stderr)
        return EXIT_WORKSPACES


if __name__ == "__main__":
    sys.exit(main())
