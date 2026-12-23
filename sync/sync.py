#!/usr/bin/env python3
"""Copy each tool's own skills into tools/<tool>/<skill>/.

The tool's repo is the original. This only ever copies one way, and it never
runs anything it copies. sync/sources.json lists the tools; every folder in a
"take" folder that holds a SKILL.md is copied, so a new skill is picked up on
its own.

Usage: python3 sync/sync.py [--check] [--message FILE]

  --check         change nothing, just say what would change
  --message FILE  write a commit message there when something changed

Exit code 0: all fine. 1: something needs a person. The rest is still synced,
and the last good copy of whatever failed is kept.
"""
import argparse
import filecmp
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = os.environ.get('SKILLS_SYNC_BASE', 'https://github.com/')
KEBAB = re.compile(r'[a-z0-9]+(-[a-z0-9]+)*')
FRONT = re.compile(r'\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)', re.S)
LEGAL = re.compile(r'(LICEN[SC]E|NOTICE|COPYING)([.-].*)?', re.I)


class Problem(Exception):
    pass


def git(*args, cwd=None):
    # No saved login is ever used, so a private repo fails here instead of
    # being copied somewhere it might be public.
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
    run = subprocess.run(['git', '-c', 'credential.helper=', '-c', 'core.autocrlf=false', *args],
                         cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8')
    if run.returncode:
        lines = run.stderr.strip().splitlines()
        raise Problem(lines[-1] if lines else 'git failed')
    return run.stdout


def fetch(repo, into):
    """Clone without files; return the commit and {path: mode}."""
    git('clone', '-q', '--depth', '1', '--filter=blob:none', '--no-checkout', BASE + repo, str(into))
    files = {}
    for row in git('ls-tree', '-r', '-z', 'HEAD', cwd=into).split('\0'):
        if row:
            meta, path = row.split('\t', 1)
            files[path] = meta.split()[0]
    return git('rev-parse', '--short', 'HEAD', cwd=into).strip(), files


def field(front, key):
    m = re.search(rf'^{key}:[ \t]*(.*)$', front, re.M)
    return m.group(1).strip() if m else ''


def plain(value):
    """A one-line YAML value as text."""
    if value[:1] == '"' and value[-1:] == '"' and len(value) > 1:
        try:
            return json.loads(value)
        except ValueError:
            return value[1:-1]
    if value[:1] == "'" and value[-1:] == "'" and len(value) > 1:
        return value[1:-1].replace("''", "'")
    return value


def prepare(text, where):
    """Return (name, description, text with the origin note), or raise."""
    text = text.replace('\r\n', '\n')
    m = FRONT.match(text)
    if not m:
        raise Problem('its SKILL.md has no header')
    front, body = m.group(1), text[m.end():]
    name, raw = plain(field(front, 'name')), field(front, 'description')
    if not KEBAB.fullmatch(name):
        raise Problem(f'its name {name!r} is not lowercase words joined by hyphens')
    if not raw:
        raise Problem('it has no description')
    description = '' if raw[0] in '|>' else plain(raw)
    # "Fallout: New Vegas" without quotes breaks the header, and installers
    # then skip the skill. Quote it here so that the copy works.
    if raw[0] not in '"\'|>' and re.search(r':(\s|$)|\s#', raw):
        front = front.replace(raw, json.dumps(raw, ensure_ascii=False), 1)
    note = f'<!-- Copied from {where}\n     Edit it there. The next sync overwrites any change made here. -->\n'
    return name, description, f'---\n{front}\n---\n{note}\n{body.lstrip(chr(10))}'


def collect(tool, src, stage, tmp):
    """Copy one tool's skills into stage; return commit, {name: description}, problems."""
    clone = tmp / 'clone' / tool
    commit, files = fetch(src['repo'], clone)
    legal = [p for p in files if '/' not in p and LEGAL.fullmatch(p)]
    if not any(not p.upper().startswith('NOTICE') for p in legal):
        raise Problem(f"{src['repo']} has no license file, so nothing was copied")
    folders = []
    for take in src['take']:
        take = take.strip('/')
        found = [p[:-len('/SKILL.md')] for p in files
                 if p.endswith('/SKILL.md') and p.rsplit('/', 2)[0] == take]
        if not found:
            raise Problem(f"{src['repo']} has no skills in {take}/ any more. If they moved, "
                          'change "take" in sync/sources.json')
        folders += sorted(found)
    git('checkout', '-q', 'HEAD', '--', *legal, *folders, cwd=clone)
    done, problems = {}, []
    for folder in folders:
        try:
            odd = [p for p, mode in files.items() if p.startswith(folder + '/') and not mode.startswith('100')]
            if odd:
                raise Problem(f'it holds a link or a submodule ({odd[0]}), which a copy would break')
            text = (clone / folder / 'SKILL.md').read_text(encoding='utf-8')
            where = f"https://github.com/{src['repo']}/tree/HEAD/{folder}"
            name, description, text = prepare(text, where)
            if name in done:
                raise Problem(f'two skills there are called {name}')
            dest = stage / tool / name
            shutil.copytree(clone / folder, dest)
            (dest / 'SKILL.md').write_text(text, encoding='utf-8', newline='\n')
            for p in legal:
                if not (dest / p).exists():
                    shutil.copyfile(clone / p, dest / p)
            done[name] = description
        except (Problem, OSError, UnicodeError) as exc:
            problems.append((folder, str(exc)))
    return commit, done, problems


def same(a, b):
    if not (a.is_dir() and b.is_dir()):
        return False
    listing = lambda d: sorted(p.relative_to(d).as_posix() for p in d.rglob('*') if p.is_file())
    names = listing(a)
    return names == listing(b) and all(filecmp.cmp(a / n, b / n, shallow=False) for n in names)


def skill_names(folder):
    return {p.name for p in folder.iterdir() if (p / 'SKILL.md').is_file()} if folder.is_dir() else set()


def describe(folder):
    m = FRONT.match((folder / 'SKILL.md').read_text(encoding='utf-8'))
    raw = field(m.group(1), 'description') if m else ''
    return '' if raw[:1] in ('|', '>') else plain(raw)


def short(text, limit=140):
    text = text.replace('|', '\\|').replace('<', '&lt;')
    first = re.split(r'(?<=[.!?])\s', text, maxsplit=1)[0]
    return first if len(first) <= limit else first[:limit].rsplit(' ', 1)[0] + '...'


def readme(tools, sources):
    out = ['<!-- Written by sync/sync.py. Changes here are overwritten. -->', '# Skills that belong to a tool', '',
           "Each of these is a copy. The tool's own repo is the original, so edit it there.",
           'They only help if you have the tool, so install them one tool at a time.', '']
    for tool, src in sources.items():
        names = sorted(skill_names(tools / tool))
        if not names:
            continue
        out += [f'## {tool}', '', f"Needs {src['needs']}. From [{src['repo']}](https://github.com/{src['repo']}).", '',
                '```sh', f'npx skills add tdotlab/skills/tools/{tool} -g', '```', '',
                '| Skill | What it says it is for |', '| --- | --- |']
        out += [f'| {n} | {short(describe(tools / tool / n))} |' for n in names] + ['']
    return '\n'.join(out)


def sync(root, check=False):
    sources = json.loads((root / 'sync' / 'sources.json').read_text(encoding='utf-8'))
    tools, problems, changes = root / 'tools', [], []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        stage, result = tmp / 'stage', tmp / 'result'
        result.mkdir()
        if tools.is_dir():
            shutil.copytree(tools, result, dirs_exist_ok=True)
        owner = {n: 'skills/' for n in skill_names(root / 'skills')}
        fresh = {}
        for tool, src in sources.items():
            try:
                fresh[tool] = collect(tool, src, stage, tmp)
                problems += [(tool, f'{folder}: {why}') for folder, why in fresh[tool][2]]
            except Problem as exc:
                problems.append((tool, str(exc)))
        # A name already taken keeps its place, so a newcomer can't push it out.
        for tool in sources:
            for name in skill_names(result / tool):
                owner.setdefault(name, tool)
        for tool, (commit, done, failed) in fresh.items():
            for name in sorted(done):
                if owner.setdefault(name, tool) != tool:
                    problems.append((tool, f'{name} was not copied: {owner[name]} already has a skill with that name'))
                    continue
                old = result / tool / name
                if not same(old, stage / tool / name):
                    changes.append((tool, commit, name, 'updated' if old.exists() else 'added'))
                    shutil.rmtree(old, ignore_errors=True)
                    shutil.copytree(stage / tool / name, old)
            stuck = {Path(folder).name for folder, _ in failed}
            for name in sorted(skill_names(result / tool) - set(done) - stuck):
                problems.append((tool, f"{name} is gone from {sources[tool]['repo']}. The last copy was kept. "
                                       f'If that was on purpose, delete tools/{tool}/{name}'))
        if result.is_dir():
            for extra in sorted(p.name for p in result.iterdir() if p.is_dir() and p.name not in sources):
                problems.append((extra, f'tools/{extra} is not in sync/sources.json, so nothing keeps it current'))
        page = readme(result, sources)
        (result / 'README.md').write_text(page, encoding='utf-8', newline='\n')
        if not check and not same(tools, result):
            shutil.rmtree(tools, ignore_errors=True)
            shutil.copytree(result, tools)
    return changes, problems


def message(changes):
    tools = sorted({t for t, *_ in changes})
    lines = ['Sync tool skills: ' + (', '.join(tools) if tools else 'list only'), '']
    return '\n'.join(lines + [f'{tool} {commit}: {what} {name}' for tool, commit, name, what in changes]) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--message', type=Path)
    args = ap.parse_args()
    changes, problems = sync(ROOT, args.check)
    for tool, commit, name, what in changes:
        print(f'{what:8}{tool}/{name} (from {commit})')
    if not changes:
        print('Every copy matches its original.' if not problems else 'Nothing copied.')
    if args.message:
        args.message.write_text(message(changes), encoding='utf-8')
    for tool, why in problems:
        print(f'::error title={tool}::{why}' if os.environ.get('GITHUB_ACTIONS') else f'PROBLEM {tool}: {why}')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
