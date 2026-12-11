#!/usr/bin/env python3
"""ticket.py — collect und overview für den Skill ticket (skill-ticket, Spec 04).

Aufruf:
    python3 -I ticket.py collect  --project <pfad> [--package <paket>]
    python3 -I ticket.py overview --project <pfad> [--type <typ>]

Nur Standardbibliothek. Exit: 0 gelaufen, 2 Aufruf falsch, 3 Workspace-Liste nicht lesbar.
"""

import argparse
import json
import os
import subprocess
import sys
import time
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

def cmd_collect(args):
    raise Usage("collect: not implemented yet")


def cmd_overview(args):
    raise Usage("overview: not implemented yet")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Usage(message)


def build_parser():
    parser = Parser(prog="ticket.py", description="collect und overview für den Skill ticket")
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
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
