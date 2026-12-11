#!/usr/bin/env python3
"""ticket.py — new-path, collect und overview für den Skill ticket (skill-ticket, Spec 04).

Aufruf:
    python3 -I ticket.py new-path --vault-root <pfad> --stamp <YYYY-MM-DD-HHMM> --title <kurztitel>
    python3 -I ticket.py collect  --project <pfad> [--package <paket>]
    python3 -I ticket.py overview --project <pfad> [--type <typ>]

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
    """Pfad der Kopie (Spec 02, *Ort der Kopie*) oder None, wenn er unsicher ist."""
    base = drawer / workspace_name
    if "/" in workspace_name or workspace_name in ("", ".", ".."):
        return None
    project = project_field.strip() or "."
    if project.startswith("/") or ".." in Path(project).parts:
        return None
    target = base if project == "." else base / project
    target = target / filename
    try:
        target.resolve().relative_to(base.resolve())
    except ValueError:
        return None
    return target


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
    mark_lines = ["status: aufgenommen", f"collected: {collected_at}"]

    out = [f"Collect {project.name} — {collected_at}", f"Packages: {', '.join(packages)}", ""]
    messages, notes = [], []
    totals = {"collected": 0, "copy only": 0, "already copied": 0}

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
            target = copy_target(drawer, name, fm.get("project", "."), path.name)
            if target is None:
                notes.append(f"{name}/{path.name}: unsafe project '{fm.get('project', '')}', skipped")
                continue

            copied_now = False
            if not target.exists():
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
            rel = target.relative_to(project)
            rows.append(f"  {label}  {fm['type']}  {fm['package']}  {path.stem}  -> {rel}")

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
    print("\n".join(out))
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
    groups = {}
    if drawer.is_dir():
        for path in sorted(drawer.rglob("*.md")):
            if not path.is_file():
                continue
            try:
                fm = parse_frontmatter(read_text(path))
            except (OSError, UnicodeDecodeError):
                continue
            if not fm or fm.get("status") != "aufgenommen":
                continue
            if args.type_ and fm.get("type") != args.type_:
                continue
            key = (fm.get("workspace", "?"), fm.get("project", ".") or ".")
            row = (fm.get("type", ""), fm.get("package", ""), fm.get("version", ""),
                   fm.get("date", ""), fm.get("author", ""), short_title(path.name))
            groups.setdefault(key, []).append((fm.get("date", ""), path.name, row))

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
    print("\n".join(out))
    return EXIT_OK


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Usage(message)


def build_parser():
    parser = Parser(prog="ticket.py", description="new-path, collect und overview für den Skill ticket")
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    p_new = sub.add_parser("new-path", help="freien Pfad für ein neues Ticket nennen")
    p_new.add_argument("--vault-root", required=True)
    p_new.add_argument("--stamp", required=True)
    p_new.add_argument("--title", required=True)
    p_collect = sub.add_parser("collect", help="Tickets ins Konzeptprojekt sammeln")
    p_collect.add_argument("--project", required=True)
    p_collect.add_argument("--package")
    p_overview = sub.add_parser("overview", help="nicht abgearbeitete Tickets zeigen")
    p_overview.add_argument("--project", required=True)
    p_overview.add_argument("--type", dest="type_")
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
        return cmd_overview(args)
    except Usage as exc:
        print(f"ticket.py: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except WorkspaceListError as exc:
        print(f"ticket.py: {exc}", file=sys.stderr)
        return EXIT_WORKSPACES


if __name__ == "__main__":
    sys.exit(main())
