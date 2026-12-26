"""Validate or prepare a versioned release without publishing it."""
import argparse
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
VERSION = ROOT / "VERSION"
BACKEND = ROOT / "backend/app/version.py"
NOTES = ROOT / "docs/release-notes"

def parse(value):
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", value):
        raise ValueError("Expected MAJOR.MINOR.PATCH")
    parts = tuple(map(int, value.split(".")))
    if parts[1] > 99 or parts[2] > 99:
        raise ValueError("Minor and patch must fit two-digit Android versionCode")
    return parts

def next_versions(current):
    a, b, c = parse(current)
    return {f"{a+1}.0.0", f"{a}.{b+1}.0", f"{a}.{b}.{c+1}"}

def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

def check(base):
    current = VERSION.read_text().strip()
    parse(current)
    if BACKEND.read_text().strip() != f'__version__ = "{current}"':
        raise ValueError("Backend and release versions differ")
    if not base:
        return
    previous = git("show", f"{base}:VERSION").strip()
    changed = git("diff", "--name-only", base, "HEAD").splitlines()
    prefixes = ("frontend/src/", "frontend/android/", "frontend/public/", "backend/app/", "backend/alembic/")
    app_changed = any(p.startswith(prefixes) or p == "frontend/capacitor.config.ts" or (p.startswith("worker/") and p.endswith(".py")) for p in changed)
    if current == previous:
        if app_changed:
            raise ValueError("App changes require a version bump and release notes")
        return
    if current not in next_versions(previous) or not (NOTES / f"v{current}.md").is_file():
        raise ValueError("Prepare the next semantic version and release notes")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check")
    c.add_argument("--base")
    p = sub.add_parser("prepare")
    p.add_argument("version")
    p.add_argument("notes", type=pathlib.Path)
    args = parser.parse_args()
    if args.command == "check":
        check(args.base)
    else:
        parse(args.version)
        if args.version not in next_versions(VERSION.read_text().strip()):
            raise ValueError("Prepare the next patch, minor or major version")
        content = args.notes.read_text(encoding="utf-8").strip()
        if not content:
            raise ValueError("Release notes cannot be empty")
        NOTES.mkdir(parents=True, exist_ok=True)
        (NOTES / f"v{args.version}.md").write_text(content + "\n", encoding="utf-8")
        VERSION.write_text(args.version + "\n", encoding="utf-8")
        BACKEND.write_text(f'__version__ = "{args.version}"\n', encoding="utf-8")

if __name__ == "__main__":
    main()
