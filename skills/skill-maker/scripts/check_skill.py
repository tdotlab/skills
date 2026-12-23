#!/usr/bin/env python3
"""Check a skill folder for mistakes. Needs only Python 3.9 or later.

Usage: python3 check_skill.py path/to/skill-folder

Adapted from quick_validate.py in Anthropic's skill-creator (Apache 2.0).
Changed: no PyYAML, more checks, warnings kept apart from errors.
"""

import re
import sys
from pathlib import Path

# Agents that shorten descriptions to 60 characters show about 57 and then "...".
VISIBLE = 57
SPEC_FIELDS = {"name", "description", "license", "allowed-tools", "metadata", "compatibility"}
SECTIONS = ("Procedure", "Pitfalls", "Verification")
# Names of tools that exist in one agent and not in others.
TOOL_NAMES = re.compile(
    r"\b(TodoWrite|WebFetch|WebSearch|AskUserQuestion|NotebookEdit|present_files|"
    r"skill_view|skill_manage|web_extract|delegate_task|spawn_agent|apply_patch|update_plan)\b"
)


def read_frontmatter(text):
    """Return (fields, body, errors). Reads top-level fields only."""
    errors = []
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text, ["SKILL.md must start with a line holding only ---"]
    try:
        end = next(i for i, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration:
        return {}, text, ["The block at the top is never closed. Add a line holding only ---"]

    fields = {}
    key = None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.match(r"^([A-Za-z_][\w-]*):(?:\s+(.*))?$", line)
        if match:
            key, value = match.group(1), (match.group(2) or "").strip()
            if key in fields:
                errors.append(f"'{key}' appears twice at the top")
            fields[key] = value
        elif line[0] in " \t" and key:
            fields[key] = (fields[key] + "\n" + line.strip()).strip()
        else:
            errors.append(f"Can't read this line at the top: {line}")

    for key, value in fields.items():
        first, _, rest = value.partition("\n")
        if re.fullmatch(r"[|>][+-]?\d?", first):
            fields[key] = " ".join(rest.split())
        elif first[:1] in ("'", '"'):
            joined = " ".join(value.split())
            if len(joined) < 2 or joined[-1] != joined[0]:
                errors.append(f"'{key}' opens a quote and never closes it")
            fields[key] = joined.strip(joined[0])
        elif key in ("name", "description"):
            joined = " ".join(value.split())
            if re.search(r":(\s|$)|\s#", joined) or joined[:1] in tuple("[]{}&*!%@`,|>") or joined[:2] in ("- ", "? "):
                errors.append(
                    f"'{key}' has characters that break the file in some agents. "
                    "Take out ': ' and ' #', and start with a plain word"
                )
            fields[key] = joined
    return fields, "\n".join(lines[end + 1:]), errors


def preview(description):
    """What an agent that shortens descriptions to 60 characters would show."""
    if len(description) <= VISIBLE + 3:
        return description
    head = description[:VISIBLE + 1]
    cut = head.rfind(" ")
    return (head[:cut] if cut > 0 else head[:VISIBLE]).rstrip(" .,;:-(/") + "..."


def check(folder):
    folder = Path(folder).resolve()
    path = folder / "SKILL.md"
    if not path.is_file():
        return [f"No SKILL.md in {folder}"], [], ""
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ["SKILL.md isn't saved as UTF-8 text"], [], ""

    fields, body, errors = read_frontmatter(text)
    warnings = []

    name = fields.get("name", "")
    if not name:
        errors.append("'name' is missing")
    else:
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:
            errors.append(f"name '{name}' must be lowercase letters, digits and single hyphens, 64 at most")
        if name != folder.name:
            errors.append(f"name '{name}' must match the folder, '{folder.name}'")

    description = fields.get("description", "")
    if not description:
        errors.append("'description' is missing")
    else:
        if len(description) > 1024:
            errors.append(f"description is {len(description)} characters, and 1024 is the limit")
        if "<" in description or ">" in description:
            errors.append("description can't hold < or >")
        if "[" in description:
            warnings.append("description holds a [bracket]. Is that a blank left from the template?")
        if not description.lower().startswith("use when"):
            warnings.append("description doesn't start with 'Use when'")
        if len(description) > 500:
            warnings.append(f"description is {len(description)} characters. Aim for under 500")

    extra = sorted(set(fields) - SPEC_FIELDS)
    if extra:
        warnings.append(f"fields that some agents don't know: {', '.join(extra)}")

    if not body.strip():
        errors.append("there are no instructions under the top block")
    count = len(text.splitlines())
    if count > 500:
        warnings.append(f"SKILL.md is {count} lines. Move detail to references/")

    prose = re.sub(r"(`{3,})[\s\S]*?\1", "", body)
    headings = [h.strip() for h in re.findall(r"^#{2,3}\s+(.+)$", prose, re.M)]
    for section in SECTIONS:
        if section not in headings:
            warnings.append(f"no '## {section}' section")
    if any(h.lower().startswith("when to use") for h in headings):
        warnings.append("a 'When to use' section is read too late. Move it to the description")

    for tool in sorted(set(TOOL_NAMES.findall(prose))):
        warnings.append(f"'{tool}' is one agent's tool. Say what to do instead")

    # Files the text points to, in this skill's own folders.
    for ref in sorted(set(re.findall(r"(?:^|[\s`(/])((?:references|scripts|assets)/[\w./-]*\w)", prose))):
        if not (folder / ref).exists():
            errors.append(f"SKILL.md points to {ref}, which isn't there")
    for sub in ("references", "scripts", "assets"):
        if (folder / sub).is_dir():
            files = [f for f in (folder / sub).rglob("*") if f.is_file() and "__pycache__" not in f.parts]
            if not files:
                warnings.append(f"{sub}/ is empty")
    return errors, warnings, description


def main():
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2
    errors, warnings, description = check(sys.argv[1])
    for item in errors:
        print(f"ERROR: {item}")
    for item in warnings:
        print(f"WARNING: {item}")
    if description:
        print(f'Shortened, the description reads: "{preview(description)}"')
    print("Fix the errors above." if errors else "No errors.")
    return 1 if errors else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
