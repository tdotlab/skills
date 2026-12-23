#!/usr/bin/env python3
"""Find out which requests make an agent open a skill. Needs only Python 3.9 or later.

Usage: python3 tune_description.py SKILL REQUESTS.json --agent NAME
           [--description "a new line to try"] [--runs N] [--model NAME]

NAME is claude, codex, hermes, opencode or antigravity.

It sends each request to a real session of that agent, with a stand-in copy of the
skill that holds only the name and description, and stops the session as soon as the
skill is opened. Scores are kept next to REQUESTS.json, so runs with different
descriptions can be compared. See references/triggers.md.

Adapted from run_eval.py and run_loop.py in Anthropic's skill-creator (Apache 2.0).
Changed: works with several agents and doesn't rely on Unix, runs once per request, tells a run
that failed from a skill that wasn't opened, and leaves the rewriting to the agent
that uses this.
"""

import argparse
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True  # Leave no __pycache__ in the skill.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_skill import check, read_frontmatter  # noqa: E402

HOME = Path.home()
MAX_TOOLS = 6  # An agent that has used this many tools without opening the skill won't.


# ---------------------------------------------------------------------------
# One entry for each agent. To add an agent, copy one and change:
#   program  the command's name
#   command  the arguments for one request (the request goes in on stdin if stdin=True)
#   env      extra settings, used to keep the agent from changing anything
#   skills   where a skill goes inside the test folder, or skills_home for agents
#            that only trust their own folder
#   home     its own skill folders, checked for a copy that would spoil the test
#   read     turns one line of its output into ("tool", name, input), ("done",)
#            or ("error", message)
# ---------------------------------------------------------------------------

def read_claude(event):
    if event.get("type") == "assistant":
        for item in (event.get("message") or {}).get("content") or []:
            if item.get("type") == "tool_use":
                yield "tool", item.get("name"), item.get("input")
    elif event.get("type") == "result":
        if event.get("is_error"):
            yield "error", str(event.get("result") or event.get("subtype"))
        else:
            yield ("done",)


def read_codex(event):
    kind, item = event.get("type"), event.get("item") or {}
    # A failed command is reported by the item, so only count it once, when it starts.
    if kind == "item.started" and item.get("type") not in ("agent_message", "reasoning", "todo_list", "error"):
        yield "tool", item.get("type"), item
    elif kind == "turn.completed":
        yield ("done",)
    elif kind == "turn.failed":
        yield "error", str((event.get("error") or {}).get("message"))


def read_hermes(event):
    if event.get("type") == "tool_use":
        yield "tool", event.get("name"), event.get("input")
    elif event.get("type") == "result":
        if event.get("exit_code") or event.get("error"):
            yield "error", str(event.get("error") or f"exit code {event.get('exit_code')}")
        else:
            yield ("done",)


def read_opencode(event):
    part = event.get("part") or {}
    if event.get("type") == "tool_use":
        yield "tool", part.get("tool"), (part.get("state") or {}).get("input")
    elif event.get("type") == "step_finish" and part.get("reason") == "stop":
        yield ("done",)
    elif event.get("type") == "error":
        yield "error", json.dumps(event.get("error"))


def read_antigravity(event):
    info = event.get("tool_info")
    if event.get("type") == "step_update" and info:
        # One step can be reported more than once. Repeats are dropped by step number.
        yield "tool", info.get("name"), info.get("parameters")
    elif event.get("type") == "result":
        if event.get("status") == "SUCCESS":
            yield ("done",)
        else:
            yield "error", str(event.get("error") or event.get("status"))


def hermes_home():
    if os.environ.get("HERMES_HOME"):
        return Path(os.environ["HERMES_HOME"])
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "hermes"
    return HOME / ".hermes"


READ_ONLY = {"permission": {"*": "deny", "skill": "allow", "read": "allow", "glob": "allow", "grep": "allow"}}

AGENTS = {
    "claude": {
        "program": "claude",
        "command": ["-p", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
                    "--strict-mcp-config", "--tools", "Skill,Read,Glob,Grep"],
        "stdin": True,
        "skills": ".claude/skills",
        "home": [HOME / ".claude/skills"],
        "read": read_claude,
    },
    "codex": {
        "program": "codex",
        "command": ["exec", "--json", "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral", "-"],
        "stdin": True,
        "skills": ".agents/skills",
        "home": [HOME / ".agents/skills", HOME / ".codex/skills"],
        "read": read_codex,
    },
    "opencode": {
        "program": "opencode",
        "command": ["run", "--format", "json"],
        "stdin": True,
        "env": {"OPENCODE_CONFIG_CONTENT": json.dumps(READ_ONLY)},
        "skills": ".opencode/skills",
        "home": [HOME / ".config/opencode/skills", HOME / ".agents/skills", HOME / ".claude/skills"],
        "read": read_opencode,
    },
    "hermes": {
        "program": "hermes",
        "command": ["chat", "--query-file", "-", "--format", "stream-json", "--toolsets", "skills",
                    "--source", "tool"],
        "stdin": True,
        # Hermes ignores skills in a folder it hasn't been told to trust, so the copy
        # goes in its own skills folder, under this name, and is removed afterwards.
        "skills_home": hermes_home() / "skills" / "skill-maker-test",
        "home": [hermes_home() / "skills", HOME / ".agents/skills"],
        "read": read_hermes,
        # Its skill tools include one that edits skills, so stop at anything else.
        "stop_unless": ("skill_view", "skills_list"),
    },
    "antigravity": {
        "program": "agy",
        "command": ["--output-format", "stream-json", "--mode=accept-edits", "-p"],
        "stdin": False,
        "skills": ".agents/skills",
        "home": [HOME / ".gemini/config/skills", HOME / ".agents/skills"],
        "read": read_antigravity,
    },
}


def opens_skill(tool, tool_input, name):
    """True if this step opens the skill, with a skill tool or by reading its file."""
    text = json.dumps(tool_input or {}, ensure_ascii=False)
    text = re.sub(r"[\\/]+", "/", text)
    if f"/{name}/SKILL.md" in text or f'"{name}/SKILL.md' in text:
        return True
    if "skill" in str(tool or "").lower() and isinstance(tool_input, dict):
        return any(str(value).split(":")[-1].strip("/").split("/")[-1] == name
                   for value in tool_input.values() if isinstance(value, str))
    return False


def stop(process):
    """End the agent and anything it started."""
    if process.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=5)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                pass
        if process.poll() is None:
            process.kill()
    process.wait()


def run_once(agent, program, folder, request, name, model, timeout):
    """Return ("opened" | "not opened" | "failed", detail)."""
    command = [program, *agent["command"]]
    if model:
        command[-1:] = ["--model", model, command[-1]] if command[-1] in ("-", "-p") else [command[-1], "--model", model]
    if not agent["stdin"]:
        command.append(request)
    # Claude Code refuses to start inside itself while CLAUDECODE is set.
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    env["PWD"] = str(folder)  # OpenCode goes by this and not by the real folder.
    env.update(agent.get("env", {}))
    process = subprocess.Popen(
        command, cwd=folder, env=env,
        stdin=subprocess.PIPE if agent["stdin"] else subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        start_new_session=os.name != "nt",
    )
    # Threads, because Windows can't wait on a pipe with a time limit.
    lines, problems = queue.Queue(), []

    def read_output():
        for line in process.stdout:
            lines.put(line)
        lines.put(None)

    for target in (read_output, lambda: problems.extend(process.stderr)):
        threading.Thread(target=target, daemon=True).start()
    try:
        if agent["stdin"]:
            try:
                process.stdin.write(request.encode("utf-8"))
                process.stdin.close()
            except OSError:
                pass
        deadline = time.monotonic() + timeout
        tools, seen, other = 0, set(), ""
        while True:
            try:
                line = lines.get(timeout=max(0.01, deadline - time.monotonic()))
            except queue.Empty:
                return "failed", f"no answer in {timeout} seconds"
            if line is None:
                break
            text = line.decode("utf-8", errors="replace").strip()
            try:
                event = json.loads(text)
            except json.JSONDecodeError:
                other = text or other
                continue
            if not isinstance(event, dict):
                continue
            for result in agent["read"](event):
                if result[0] == "tool":
                    if opens_skill(result[1], result[2], name):
                        return "opened", ""
                    step = event.get("step_index")
                    if step is None or step not in seen:
                        tools += 1
                        seen.add(step)
                    allowed = agent.get("stop_unless")
                    if tools >= MAX_TOOLS or (allowed and result[1] not in allowed):
                        return "not opened", ""
                elif result[0] == "done":
                    return "not opened", ""
                else:
                    return "failed", result[1]
        process.wait(timeout=10)
        time.sleep(0.1)
        said = b"".join(problems).decode("utf-8", errors="replace").strip().splitlines()
        return "failed", (said[-1] if said else other) or f"it stopped with code {process.returncode} and said nothing"
    finally:
        stop(process)


def stand_in(folder, name, description):
    """A copy that holds only what the agent sees in its list of skills."""
    target = folder / name
    target.mkdir(parents=True)
    (target / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {json.dumps(description, ensure_ascii=False)}\n---\n\n"
        f"# {name}\n\nThis is a test copy. Reply only with: opened.\n", encoding="utf-8")


def held_back(tests):
    """Every third request of each kind. Their details stay hidden, so that nobody fits the wording to them."""
    hidden = set()
    for kind in (True, False):
        numbers = [i for i, test in enumerate(tests) if test["should_open"] is kind]
        hidden.update(numbers[2::3])
    return hidden


def load_requests(path):
    try:
        tests = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        sys.exit(f"No file at {path}. references/triggers.md shows how to write it")
    except json.JSONDecodeError as error:
        sys.exit(f"{path} isn't valid JSON: {error}")
    if not isinstance(tests, list) or not tests:
        sys.exit("The requests file must be a list")
    for i, test in enumerate(tests, 1):
        if not isinstance(test, dict) or not str(test.get("request", "")).strip() \
                or test.get("should_open") not in (True, False):
            sys.exit(f'Entry {i} needs "request" (text) and "should_open" (true or false)')
    return tests


def main():
    parser = argparse.ArgumentParser(description="Find out which requests make an agent open a skill")
    parser.add_argument("skill", type=Path)
    parser.add_argument("requests", type=Path)
    parser.add_argument("--agent", choices=sorted(AGENTS))
    parser.add_argument("--description", help="try this line without changing the skill")
    parser.add_argument("--runs", type=int, default=1, help="times to send each request (default 1)")
    parser.add_argument("--model", help="the model to use, as that agent names it")
    parser.add_argument("--timeout", type=int, default=120, help="seconds for each run (default 120)")
    parser.add_argument("--jobs", type=int, default=2, help="runs at the same time (default 2)")
    parser.add_argument("--installed", action="store_true",
                        help="test the copy that's already installed, as it is")
    args = parser.parse_args()

    here = [name for name, agent in AGENTS.items() if shutil.which(agent["program"])]
    if not args.agent:
        sys.exit("Add --agent. Found on this computer: " + (", ".join(here) or "none") +
                 ". With none of them, do the check by hand, as references/triggers.md says")
    agent = AGENTS[args.agent]
    program = shutil.which(agent["program"])
    if not program:
        sys.exit(f"The '{agent['program']}' command isn't on this computer. Found: {', '.join(here) or 'none'}")

    skill = args.skill.resolve()
    errors, _, _ = check(skill)
    if errors:
        sys.exit("Fix these first:\n" + "\n".join(errors))
    fields, _, _ = read_frontmatter((skill / "SKILL.md").read_text(encoding="utf-8"))
    name = fields["name"]
    description = " ".join((args.description or fields["description"]).split())
    if len(description) > 1024 or "<" in description or ">" in description:
        sys.exit("The description must be under 1024 characters, with no < or >")
    tests = load_requests(args.requests)
    if args.runs < 1 or args.jobs < 1:
        sys.exit("--runs and --jobs must be 1 or more")

    skills_home = agent.get("skills_home")
    if skills_home and skills_home.exists() and not args.installed:
        shutil.rmtree(skills_home)  # Left by an earlier test that was cut off.
    installed = [path.parent for folder in agent["home"] if folder.is_dir()
                 for depth in ("", "*/", "*/*/") for path in folder.glob(f"{depth}{name}/SKILL.md")]
    if installed and args.installed and args.description:
        sys.exit("--installed tests the skill as it is, so it can't go with --description")
    if installed and not args.installed:
        sys.exit(f"'{name}' is already installed for {args.agent}, and the two copies would get mixed up:\n"
                 + "\n".join(map(str, installed))
                 + "\nAdd --installed to test that copy as it is. To try new wording, ask the user "
                   "whether you may move it out of that folder for the test.")
    if args.installed and not installed:
        sys.exit(f"'{name}' isn't installed for {args.agent}")

    total = len(tests) * args.runs
    print(f"{len(tests)} requests x {args.runs} = {total} short {args.agent} sessions. "
          "They count toward that agent's usage.", flush=True)
    jobs = [(i, test) for i, test in enumerate(tests) for _ in range(args.runs)]
    answers = {i: [] for i in range(len(tests))}
    failures = []
    work = Path(tempfile.mkdtemp(prefix="skill-maker-"))
    try:
        if not args.installed:
            stand_in(skills_home or work / agent["skills"], name, description)
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = pool.map(lambda job: run_once(agent, program, work, job[1]["request"], name,
                                                    args.model, args.timeout), jobs)
            for count, ((i, _), (outcome, detail)) in enumerate(zip(jobs, results), 1):
                if outcome == "failed":
                    failures.append(detail)
                else:
                    answers[i].append(outcome == "opened")
                print(f"  {count} of {total} done", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
        if skills_home and not args.installed:
            shutil.rmtree(skills_home, ignore_errors=True)

    if failures:
        print(f"\n{len(failures)} of {total} runs failed and aren't counted. The last one said: {failures[-1]}")
    if not any(answers.values()):
        sys.exit("Nothing to score. Check that the agent is signed in and works on its own")

    hidden = held_back(tests)
    score = {"practice": [0, 0], "held back": [0, 0]}
    print("\nPractice requests:")
    for i, test in enumerate(tests):
        if not answers[i]:
            continue
        # Opened in at least half of its runs counts as opened.
        opened = sum(answers[i]) * 2 >= len(answers[i])
        right = opened is test["should_open"]
        group = score["held back" if i in hidden else "practice"]
        group[0] += right
        group[1] += 1
        if i not in hidden:
            print(f"  {'right' if right else 'WRONG'}: {'opened' if opened else 'not opened'}  {' '.join(test['request'].split())[:90]}")
    print(f"\nRight: {score['practice'][0]} of {score['practice'][1]} practice, "
          f"{score['held back'][0]} of {score['held back'][1]} held back")

    log = args.requests.with_suffix(".scores.json")
    history = json.loads(log.read_text(encoding="utf-8")) if log.exists() else []
    history.append({"description": description, "agent": args.agent, "model": args.model or "default",
                    "runs": args.runs, "failed_runs": len(failures), "requests": len(tests),
                    "practice": score["practice"], "held_back": score["held back"]})
    log.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    same = [h for h in history if (h["agent"], h["model"], h["requests"]) ==
            (args.agent, args.model or "default", len(tests)) and not h["failed_runs"]]
    if len(same) > 1:
        def rate(pair):
            return pair[0] / pair[1] if pair[1] else 0
        best = max(same, key=lambda h: (rate(h["held_back"]), rate(h["practice"])))
        print(f"Best of {len(same)} so far, by the held-back requests: {best['description']}")
    print(f"Scores saved in {log}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
