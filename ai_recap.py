#!/usr/bin/env python3
"""AI Recap: a Wrapped-style year in review of your AI coding tools.

Reads the local logs that Claude Code, Codex, Cursor, Copilot, OpenCode, Kiro,
Gemini CLI and other coding agents keep on disk and renders one self-contained
HTML page. Nothing is uploaded; all databases are opened read-only.

    python ai_recap.py                  # this calendar year
    python ai_recap.py --year 2025
    python ai_recap.py --all            # everything on disk
    python ai_recap.py --days 90        # rolling window
    python ai_recap.py --demo           # sample data, no logs needed
    python ai_recap.py --export laptop.snapshot.json    # on another computer...
    python ai_recap.py --merge laptop.snapshot.json     # ...then combine them here
"""
import argparse
import collections
import datetime as dt
import json
import os
import re
import shutil
import sqlite3
import sys
import time
import urllib.parse
import webbrowser
from pathlib import Path

HOME = Path.home()
APPDATA = Path(os.environ.get("APPDATA", HOME / "AppData" / "Roaming"))
HERE = Path(__file__).resolve().parent
# From a checkout the page goes next to the code (it's in .gitignore). Once installed,
# that would be inside site-packages, so it goes in the home folder instead.
OUT_DIR = HERE if (HERE / "pyproject.toml").exists() else Path.home() / ".ai-recap"

IDLE_GAP = 10 * 60  # a pause longer than this ends an "active" stretch
TOOL_META = {
    "claude": ("Claude Code", "#e8825f"),
    "codex": ("Codex", "#3ddc97"),
    "cursor": ("Cursor", "#a98bff"),
    "copilot": ("GitHub Copilot", "#f472b6"),
    "opencode": ("OpenCode", "#22d3ee"),
    "kiro": ("Kiro", "#9ae65c"),
    "gemini": ("Gemini CLI", "#f6c445"),
    "antigravity": ("Antigravity", "#5aa9ff"),
    "qwen": ("Qwen Code", "#818cf8"),
    "cline": ("Cline", "#f87171"),
    "roo": ("Roo Code", "#fb923c"),
    "kilo": ("Kilo Code", "#e879f9"),
    "continue": ("Continue", "#5eead4"),
    "aider": ("Aider", "#a3b8cc"),
    "crush": ("Crush", "#ff6ad5"),
    "windsurf": ("Windsurf", "#2dd4bf"),
    "grok": ("Grok CLI", "#d4d4d8"),
    "goose": ("Goose", "#fde68a"),
    "amp": ("Amp", "#f97316"),
    "copilot_cli": ("Copilot CLI", "#ec4899"),
    "trae": ("Trae", "#32e07b"),
}
KNOWN_DIRS = set()  # project folders seen by any tool; Aider and Crush keep their logs inside them
ACTION_LABELS = {
    "read": "Files read",
    "edit": "Edits & writes",
    "shell": "Shell commands",
    "search": "Code searches",
    "web": "Web lookups",
    "mcp": "MCP tool calls",
    "agents": "Sub-agents spawned",
    "plan": "To-do & plan updates",
}
STOPWORDS = set("""
a about above after again all also am an and any are as at be because been before being
below between both but by can could did do does doing don done down during each few for
from further get got had has have having he her here hers him his how i if in into is it
its itself just let like make me more most my no nor not now of off on once only or other
our out over own same she should so some such than that the their them then there these
they this those through to too under until up us very was we were what when where which
while who whom why will with would you your yours im ive dont its thats also want need
use using used one two new way still yes ok okay go see now well get getting really
thing things something make sure lets can't cant isnt doesnt wont should could would
""".split())


# ---------------------------------------------------------------- helpers

def parse_iso(s):
    if not s or not isinstance(s, str):
        return None
    # Python < 3.11 only accepts 3 or 6 fractional digits and no "Z"
    s = re.sub(r"(\.\d{6})\d+", r"\1", s.strip()).replace("Z", "+00:00")
    s = re.sub(r"\.(\d{1,5})(?=[+-]|$)", lambda m: "." + m.group(1).ljust(6, "0"), s)
    try:
        return dt.datetime.fromisoformat(s).timestamp()
    except ValueError:
        return None


def ro_connect(path):
    return sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)


def project_name(cwd):
    if not cwd:
        return None
    cwd = str(cwd).replace("\\\\?\\", "").rstrip("\\/")
    KNOWN_DIRS.add(cwd)
    name = re.split(r"[\\/]", cwd)[-1]
    if not name or re.fullmatch(r"[A-Za-z]:", name):
        return None
    if name.lower() in (HOME.name.lower(), "users", "desktop", "downloads", "documents"):
        return None
    return name


_WRAPPER = re.compile(r"""(?:powershell(?:\.exe)?"?|pwsh(?:\.exe)?"?|bash|sh|zsh|cmd(?:\.exe)?)\s+(?:-\w+\s+)*(?:-Command|-c|-lc|/c)\s+(['"]?)(.*)""", re.I | re.S)


def first_command(cmd):
    """The program a shell command starts with: 'git', 'npm', 'flutter', ..."""
    if not cmd or not isinstance(cmd, str):
        return None
    for _ in range(3):  # peel off nested shell wrappers
        m = _WRAPPER.search(cmd)
        if not m:
            break
        cmd = m.group(2)
    cmd = re.sub(r"^\s*(?:cd\s+\S+\s*(?:&&|;)\s*)+", "", cmd.strip())
    cmd = re.sub(r"^(?:\w+=\S+\s+)+", "", cmd)  # FOO=bar cmd
    tok = re.split(r"[\s;|&]+", cmd.strip().lstrip("&").strip(" '\"("), maxsplit=1)[0]
    tok = tok.strip("'\"").replace("\\", "/").split("/")[-1].lower()
    tok = re.sub(r"\.(exe|cmd|bat|ps1)$", "", tok)
    if not tok or not re.match(r"^[a-z0-9][\w.+-]*$", tok) or len(tok) > 24:
        return None
    return tok


def plus_lines(diff):
    if not diff:
        return 0
    lines = diff.splitlines()
    if not any(l.startswith(("@@", "+++", "---")) for l in lines[:6]):
        return len(lines)  # a new file: every line is added
    return sum(1 for l in lines if l.startswith("+") and not l.startswith("+++"))


class Tool:
    def __init__(self, key):
        self.key = key
        self.name, self.color = TOOL_META[key]
        self.prompts = []  # (ts, text)
        self.sessions = {}
        self.models = collections.Counter()
        self.actions = collections.Counter()
        self.commands = collections.Counter()
        self.tokens = 0          # everything the model read or wrote, cache reads included
        self.output_tokens = 0   # generated, reasoning included
        self.input_tokens = 0    # fresh (uncached) input
        self.cache_read = 0
        self.cache_write = 0     # whatever's left of `tokens` is input the tool logs without a cache split
        self.lines = 0
        self.cost = 0.0
        self.extra = collections.Counter()
        self.model_tokens = collections.Counter()  # model -> tokens; "" when the tool doesn't say which model
        self.all_tokens = 0      # every token the logs record, from any date: the all-time total
        self.all_model_tokens = collections.Counter()
        self.sessions_only = False  # True when a tool's logs expose sessions but not prompts

    def lifetime(self, n, model=None):
        """Count tokens toward the all-time total, whatever their date."""
        self.all_tokens += n
        self.all_model_tokens[model or ""] += n

    def session(self, sid, ts=None, project=None, title=None):
        s = self.sessions.get(sid)
        if s is None:
            s = self.sessions[sid] = {"times": [], "project": None, "title": None, "prompts": 0}
        if ts is not None:
            s["times"].append(ts)
        if project and not s["project"]:
            s["project"] = project
        if title and not s["title"]:
            s["title"] = title
        return s

    def prompt(self, sid, ts, text, model=None):
        self.prompts.append((ts, text or ""))
        s = self.session(sid, ts)
        s["prompts"] += 1
        if text and not text.startswith("/") and not s.get("first"):
            s["first"] = re.sub(r"\s+", " ", text).strip()[:70]
        if model:
            self.models[model] += 1
        else:
            self._awaiting = getattr(self, "_awaiting", set()) | {sid}

    def reply_model(self, sid, model):
        """Credit a prompt to whichever model answered it, so every tool counts models per prompt."""
        awaiting = getattr(self, "_awaiting", set())
        if sid in awaiting:
            awaiting.discard(sid)
            self.models[model] += 1


def is_prose(line):
    """True for lines you typed, False for pasted code, paths, logs and stack traces."""
    if not line.strip() or re.search(r"[/\\{}<>=;$|`]|\w\.\w|^(\s{4}|\t|\s*#)|^\s*(at|File|PS|>>>)\s", line):
        return False
    return sum(c.isalpha() or c.isspace() for c in line) / len(line) > 0.88


def active_seconds(times):
    times = sorted(times)
    return sum(min(b - a, IDLE_GAP) for a, b in zip(times, times[1:]))


# ---------------------------------------------------------------- collectors

def claude_category(name):
    if name.startswith("mcp__"):
        return "mcp"
    return {
        "Read": "read", "NotebookRead": "read", "Edit": "edit", "MultiEdit": "edit",
        "Write": "edit", "NotebookEdit": "edit", "Bash": "shell", "PowerShell": "shell",
        "BashOutput": "shell", "Grep": "search", "Glob": "search", "LS": "search",
        "WebFetch": "web", "WebSearch": "web", "Task": "agents", "Agent": "agents",
        "TodoWrite": "plan", "TaskCreate": "plan", "TaskUpdate": "plan",
    }.get(name)


_REMINDER = re.compile(r"<(system-reminder|local-command-\w+|command-message|command-args)>.*?</\1>", re.S)


def claude_prompt_text(content):
    if isinstance(content, list):
        if any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
            return None
        content = "\n".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
    if not isinstance(content, str):
        return None
    cmd = re.search(r"<command-name>(.*?)</command-name>", content)
    if cmd:
        return cmd.group(1).strip()
    text = _REMINDER.sub("", content).strip()
    if not text or text.startswith(("[Request interrupted", "<", "Caveat:")):
        return None
    return text


def collect_claude(win):
    root = HOME / ".claude" / "projects"
    if not root.is_dir():
        return None
    t = Tool("claude")
    seen, cost, lines, by_day, all_days = set(), {}, {}, {}, {}
    wanted = tuple('{"type":"%s"' % w for w in ("user", "assistant", "cost-state", "ai-title"))
    for f in root.rglob("*.jsonl"):
        sub = "subagents" in f.parts
        with open(f, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                # Records that lead with "type" are bookkeeping (often huge request blobs);
                # message records lead with parentUuid and carry "type" after the body.
                if line.startswith('{"type":"') and not line.startswith(wanted):
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                typ, sid = d.get("type"), d.get("sessionId")
                if typ == "ai-title":
                    if sid in t.sessions:
                        t.sessions[sid]["title"] = d.get("aiTitle")
                    else:
                        t.extra.setdefault("_titles", {})[sid] = d.get("aiTitle")
                    continue
                if typ == "cost-state":
                    if ((d.get("startTime") or 0) / 1000) in win:
                        cost[sid] = max(cost.get(sid, 0), d.get("totalCostUSD") or 0)
                        lines[sid] = max(lines.get(sid, 0), d.get("totalLinesAdded") or 0)
                    continue
                ts = parse_iso(d.get("timestamp"))
                if ts is None or typ not in ("user", "assistant"):
                    continue
                msg = d.get("message") or {}
                if ts not in win:
                    if typ == "assistant":
                        claude_usage(t, msg, d, ts, seen, all_days)
                    continue
                if typ == "user":
                    if sub or d.get("isSidechain") or d.get("isMeta") or d.get("isCompactSummary"):
                        continue
                    t.session(sid, ts, project_name(d.get("cwd")))
                    text = claude_prompt_text(msg.get("content"))
                    if text:
                        t.prompt(sid, ts, text)
                    continue
                if not sub:
                    t.session(sid, ts, project_name(d.get("cwd")))
                for c in msg.get("content") or []:
                    if not isinstance(c, dict) or c.get("type") != "tool_use":
                        continue
                    name = c.get("name") or ""
                    cat = claude_category(name)
                    if cat:
                        t.actions[cat] += 1
                    if cat == "shell":
                        cmd = first_command((c.get("input") or {}).get("command"))
                        if cmd:
                            t.commands[cmd] += 1
                u = claude_usage(t, msg, d, ts, seen, all_days)
                if u:
                    fresh, out, cr, cw, n, model = u
                    t.tokens += n
                    t.output_tokens += out
                    t.input_tokens += fresh
                    t.cache_write += cw
                    t.cache_read += cr
                    day = dt.datetime.fromtimestamp(ts).date().isoformat()
                    by_day.setdefault(day, collections.Counter())
                    by_day[day].update({"input": fresh, "output": out, "cache_read": cr, "cache_write": cw, "@" + model: n})
                    if model:
                        t.model_tokens[model] += n
                        if not sub:
                            t.reply_model(sid, model)
    for sid, title in t.extra.pop("_titles", {}).items():
        if sid in t.sessions and not t.sessions[sid]["title"]:
            t.sessions[sid]["title"] = title
    t.cost = sum(cost.values())
    t.lines = sum(lines.values())
    claude_history(t, win)
    if t.sessions:
        use_claude_stats(t, win, by_day)
    claude_lifetime(t, all_days)
    return t if t.sessions or t.all_tokens else None


def claude_usage(t, msg, d, ts, seen, all_days):
    """One reply's tokens, counted once (a reply is logged once per content block). Adds them to the
    all-time total and returns (fresh, output, cache read, cache write, total, model), or None."""
    mid = msg.get("id") or d.get("requestId")
    if not mid or mid in seen:
        return None
    seen.add(mid)
    u = msg.get("usage") or {}
    out = u.get("output_tokens") or 0
    fresh, cw, cr = (u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    n = fresh + cw + cr + out
    model = msg.get("model") or ""
    model = "" if model.startswith("<") else model
    t.lifetime(n, model)
    day = dt.datetime.fromtimestamp(ts).date().isoformat()
    all_days.setdefault(day, collections.Counter())[model] += n
    return fresh, out, cr, cw, n, model


def claude_history(t, win):
    """Prompts from ~/.claude/history.jsonl, Claude Code's prompt history (what ↑ recalls).

    Claude Code deletes session logs after 30 days unless told otherwise, but keeps this file, so it
    holds the prompts whose logs are gone. Where a session log still covers a moment, the log counts
    and the history line is skipped. The rest are grouped into sessions by project, splitting at gaps
    of over 2 hours (closest to Claude Code's own session count), and credited to the model that did the most work that day (stats-cache.json)."""
    try:
        fh = open(HOME / ".claude" / "history.jsonl", encoding="utf-8", errors="replace")
    except OSError:
        return
    spans = collections.defaultdict(list)  # project -> the time spans session logs cover
    for s in t.sessions.values():
        if s["times"]:
            spans[s["project"]].append((min(s["times"]) - 120, max(s["times"]) + 120))
    try:
        stats = json.loads((HOME / ".claude" / "stats-cache.json").read_text(encoding="utf-8"))
        daily = {r["date"]: r["tokensByModel"] for r in stats.get("dailyModelTokens") or []}
    except (OSError, ValueError, KeyError, TypeError):
        daily = {}
    entries = []
    with fh:
        for line in fh:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict) or not isinstance(d.get("display"), str) or not d["display"].strip():
                continue
            ts = to_seconds(d.get("timestamp"))
            if ts is None or ts not in win:
                continue
            project = project_name(d.get("project"))
            if not any(a <= ts <= b for a, b in spans.get(project, ())):
                entries.append((ts, project, d["display"].strip()))
    last = {}
    for ts, project, text in sorted(entries):
        sid, prev = last.get(project, (None, None))
        if prev is None or ts - prev > 7200:
            sid = f"history:{project}:{int(ts)}"
        last[project] = (sid, ts)
        t.session(sid, ts, project)
        by_model = daily.get(dt.datetime.fromtimestamp(ts).date().isoformat()) or {}
        t.prompt(sid, ts, text, max(by_model, key=lambda m: by_model[m] or 0) if by_model else None)
    if entries:
        t.extra["history_prompts"] += len(entries)


def claude_lifetime(t, all_days):
    """All-time tokens: Claude Code's own running totals (stats-cache.json) plus the logs since its
    last update. Without the cache, the logs alone (already counted)."""
    try:
        stats = json.loads((HOME / ".claude" / "stats-cache.json").read_text(encoding="utf-8"))
        last, usage = stats["lastComputedDate"], stats.get("modelUsage") or {}
    except (OSError, ValueError, KeyError, TypeError):
        return
    models = collections.Counter({m: sum(u.get(k) or 0 for _, k in CLAUDE_SPLIT) for m, u in usage.items()})
    for day, by_model in all_days.items():
        if day > last:
            models.update(by_model)
    if sum(models.values()) > t.all_tokens:
        t.all_tokens, t.all_model_tokens = sum(models.values()), models


CLAUDE_SPLIT = (("input", "inputTokens"), ("output", "outputTokens"),
                ("cache_read", "cacheReadInputTokens"), ("cache_write", "cacheCreationInputTokens"))


def use_claude_stats(t, win, by_day):
    """Report Claude's tokens the way Claude Code's own /stats does.

    Claude Code keeps running totals in ~/.claude/stats-cache.json, and those survive after old session
    logs are cleaned up, so they're the full count. Days the cache covers come from it; days after its last
    update (usually today) come from the logs. Left untouched when the cache is missing or unreadable.
    """
    try:
        stats = json.loads((HOME / ".claude" / "stats-cache.json").read_text(encoding="utf-8"))
        last = stats["lastComputedDate"]
        daily = {r["date"]: r["tokensByModel"] for r in stats.get("dailyModelTokens") or []}
        usage = stats.get("modelUsage") or {}
        first = parse_iso(stats.get("firstSessionDate"))
    except (OSError, ValueError, KeyError, TypeError):
        return

    def in_win(day):
        start = dt.datetime.fromisoformat(day).timestamp()
        return start in win and (start + 86399) in win

    whole = first is not None and first in win and in_win(last) and usage
    models, split = collections.Counter(), collections.Counter()
    if whole:  # the window covers every day Claude has counted: use its exact totals and split
        for m, u in usage.items():
            models[m] += sum(u.get(k) or 0 for _, k in CLAUDE_SPLIT)
            for ours, theirs in CLAUDE_SPLIT:
                split[ours] += u.get(theirs) or 0
    else:  # part of the history: daily totals, split in Claude's overall proportions
        for day, by_model in daily.items():
            if day <= last and in_win(day):
                models.update({m: n or 0 for m, n in by_model.items()})
        total_all = sum(u.get(k) or 0 for u in usage.values() for _, k in CLAUDE_SPLIT)
        for ours, theirs in CLAUDE_SPLIT:
            share = sum(u.get(theirs) or 0 for u in usage.values()) / total_all if total_all else 0
            split[ours] = round(sum(models.values()) * share)
    if not models:
        return
    for day, c in by_day.items():  # newer than the cache: count from the logs
        if day > last:
            for k, n in c.items():
                if k.startswith("@"):
                    models[k[1:]] += n
                else:
                    split[k] += n
    total = sum(models.values())
    if total <= t.tokens:
        return
    t.tokens = total
    t.input_tokens, t.output_tokens = split["input"], split["output"]
    t.cache_read, t.cache_write = split["cache_read"], split["cache_write"]
    t.model_tokens = collections.Counter({m: n for m, n in models.items() if m})
    t.model_tokens[""] += models.get("", 0)


def _latest(root, pattern):
    files = sorted(root.glob(pattern), key=lambda p: [int(x) for x in re.findall(r"\d+", p.stem)] or [0])
    return files[-1] if files else None


_CONTEXT_BLOCK = re.compile(r"<([a-z][\w-]*)(?:\s[^>]*)?>.*?</\1>", re.S)


def codex_prompt_text(item):
    """Your words from a Codex userMessage, or None when an automation sent it."""
    text = "\n".join(c.get("text", "") for c in item.get("content") or [] if isinstance(c, dict))
    if text.lstrip().startswith("<heartbeat>"):
        return None  # scheduled automation check-ins, not prompts
    m = re.search(r"^## My request(?: for Codex)?:\s*(.*)", text, re.S | re.M)
    if m:
        text = m.group(1)
    elif text.lstrip().startswith("# Context from my IDE setup"):
        return ""
    return _CONTEXT_BLOCK.sub("", text).strip()  # drop injected browser/IDE context


def collect_codex(win):
    root = HOME / ".codex"
    state = _latest(root, "state_*.sqlite")
    if not state:
        return None
    t = Tool("codex")
    con = ro_connect(state)
    cols = {r[1] for r in con.execute("PRAGMA table_info(threads)")}
    model_col = "model" if "model" in cols else "NULL"
    threads = {}
    for tid, created, source, cwd, title, model, tokens in con.execute(
            f"SELECT id, created_at, source, cwd, title, {model_col}, tokens_used FROM threads"):
        t.lifetime(tokens or 0, model)
        if created not in win:
            continue
        # Every thread's tokens count, Codex's own reviewers included: they ran on your account too.
        t.tokens += tokens or 0
        t.model_tokens[model or ""] += tokens or 0
        if "guardian" in (source or ""):
            t.extra["auto_reviews"] += 1  # Codex's own approval reviewer, not you
            continue
        is_sub = (source or "").startswith("{")
        if is_sub:
            t.extra["subagents"] += 1
            t.actions["agents"] += 1
        else:
            t.session(tid, created, project_name(cwd), title)
        threads[tid] = (model, is_sub)
    con.close()

    hist = _latest(root, "thread_history_*.sqlite")
    if hist:
        con = ro_connect(hist)
        for tid, ms, typ, raw in con.execute(
                "SELECT thread_id, created_at_ms, item_type, item_json FROM thread_items"):
            if tid not in threads:
                continue
            model, is_sub = threads[tid]
            ts = ms / 1000
            if not is_sub:
                t.session(tid, ts)
            if typ == "userMessage":
                if not is_sub:
                    try:
                        text = codex_prompt_text(json.loads(raw))
                    except ValueError:
                        text = ""
                    if text is None:
                        t.extra["automation_runs"] += 1
                        continue
                    t.prompt(tid, ts, text, model if model and model != "codex-auto-review" else None)
            elif typ == "commandExecution":
                t.actions["shell"] += 1
                try:
                    cmd = first_command(json.loads(raw).get("command"))
                except ValueError:
                    cmd = None
                if cmd:
                    t.commands[cmd] += 1
            elif typ == "fileChange":
                try:
                    changes = json.loads(raw).get("changes") or []
                except ValueError:
                    changes = []
                t.actions["edit"] += max(1, len(changes))
                t.lines += sum(plus_lines(c.get("diff")) for c in changes if isinstance(c, dict))
            elif typ == "mcpToolCall":
                t.actions["mcp"] += 1
            elif typ == "webSearch":
                t.actions["web"] += 1
            elif typ == "imageView":
                t.actions["read"] += 1
            elif typ == "plan":
                t.actions["plan"] += 1
        con.close()
    else:  # older Codex: prompts only, from history.jsonl
        h = root / "history.jsonl"
        if h.exists():
            for line in open(h, encoding="utf-8", errors="replace"):
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("ts") in win:
                    t.prompt(d.get("session_id"), d["ts"], d.get("text"))
    return t if t.sessions or t.all_tokens else None


def cursor_category(name):
    n = name.lower()
    if "read_file" in n or n == "read":
        return "read"
    if any(k in n for k in ("edit", "search_replace", "apply_patch", "write", "delete_file", "create_file")):
        return "plan" if "todo" in n else "edit"
    if "terminal" in n or n == "shell":
        return "shell"
    if any(k in n for k in ("grep", "search", "glob", "list_dir", "codebase")):
        return "web" if "web" in n else "search"
    if "web" in n or "fetch" in n:
        return "web"
    if "todo" in n or "plan" in n:
        return "plan"
    if "mcp" in n:
        return "mcp"
    if "task" in n or "agent" in n:
        return "agents"
    return None


def app_support():
    if sys.platform == "darwin":
        return HOME / "Library" / "Application Support"
    return APPDATA if os.name == "nt" else Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config"))


def xdg_data():
    return Path(os.environ.get("XDG_DATA_HOME", HOME / ".local" / "share"))


EDITORS = ("Code", "Code - Insiders", "VSCodium", "Cursor", "Windsurf", "Kiro", "Trae", "Antigravity", "Void")


def editor_user_dirs():
    """User folders of VS Code and its forks, where extensions keep their data."""
    for name in EDITORS:
        d = app_support() / name / "User"
        if d.is_dir():
            yield name, d


def cursor_db():
    return app_support() / "Cursor" / "User" / "globalStorage" / "state.vscdb"


def collect_cursor(win):
    db = cursor_db()
    if not db.exists():
        return None
    t = Tool("cursor")
    con = ro_connect(db)
    composers = {}
    for key, value in con.execute("SELECT key, value FROM cursorDiskKV WHERE key LIKE 'composerData:%'"):
        try:
            d = json.loads(value)
        except (ValueError, TypeError):
            continue
        created = (d.get("createdAt") or 0) / 1000
        users = sum(1 for h in d.get("fullConversationHeadersOnly") or [] if h.get("type") == 1)
        if created not in win or not users:
            continue
        model = (d.get("modelConfig") or {}).get("modelName")
        model = {"default": "Cursor Auto", None: None}.get(model, model)
        cid = d.get("composerId") or key.split(":", 1)[1]
        last = (d.get("lastUpdatedAt") or 0) / 1000
        s = t.session(cid, created, title=d.get("name"))
        if last and last - created < 4 * 3600:
            s["times"].append(last)
        composers[cid] = {"model": model, "created": created, "users": users, "found": 0}
        t.lines += d.get("totalLinesAdded") or 0
        t.extra["mode_" + (d.get("unifiedMode") or "chat")] += 1

    for key, value in con.execute("SELECT key, value FROM cursorDiskKV WHERE key LIKE 'bubbleId:%'"):
        parts = key.split(":")
        c = composers.get(parts[1]) if len(parts) > 2 else None
        if not c:
            continue
        try:
            d = json.loads(value)
        except (ValueError, TypeError):
            continue
        ts = parse_iso(d.get("createdAt")) or c["created"]
        if d.get("type") == 1:
            c["found"] += 1
            t.prompt(parts[1], ts, d.get("text"), c["model"])
            continue
        t.session(parts[1], ts)
        tf = d.get("toolFormerData") or {}
        name = tf.get("name")
        if not name:
            continue
        cat = cursor_category(name)
        if cat:
            t.actions[cat] += 1
        if cat == "shell":
            try:
                cmd = first_command(json.loads(tf.get("rawArgs") or "{}").get("command"))
            except (ValueError, AttributeError):
                cmd = None
            if cmd:
                t.commands[cmd] += 1
    for cid, c in composers.items():  # chats whose bubbles were pruned still count
        for _ in range(c["users"] - c["found"]):
            t.prompt(cid, c["created"], "", c["model"])

    for key, value in con.execute("SELECT key, value FROM ItemTable WHERE key LIKE 'aiCodeTracking.dailyStats%'"):
        try:
            d = json.loads(value)
            day = dt.datetime.strptime(d["date"], "%Y-%m-%d").timestamp()
        except (ValueError, KeyError, TypeError):
            continue
        if day in win:
            t.extra["tab_lines"] += d.get("tabAcceptedLines") or 0
    con.close()
    return t if t.sessions else None


def collect_gemini(win, key="gemini", root=HOME / ".gemini" / "tmp"):
    if not root.is_dir():
        return None
    t = Tool(key)
    for f in list(root.glob("*/logs.json")) + list(root.glob("*/chats/*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8", errors="replace"))
        except ValueError:
            continue
        msgs = data.get("messages", []) if isinstance(data, dict) else data
        for m in msgs if isinstance(msgs, list) else []:
            if not isinstance(m, dict) or m.get("type") not in ("user", "gemini"):
                continue
            ts = parse_iso(m.get("timestamp"))
            if ts is None:
                continue
            tk = m.get("tokens") if m["type"] == "gemini" else None
            if isinstance(tk, dict):
                num = lambda k: tk.get(k) if isinstance(tk.get(k), (int, float)) else 0
                out, cached = num("output") + num("thoughts"), num("cached")
                n = num("total") or num("input") + num("tool") + out
                t.lifetime(n, m.get("model"))
            if ts not in win:
                continue
            sid = m.get("sessionId") or (data.get("sessionId") if isinstance(data, dict) else None) or f.stem
            if m["type"] == "user":
                text = m.get("message") or m.get("content")
                t.prompt(sid, ts, text if isinstance(text, str) else "")
            else:
                t.session(sid, ts)
                if m.get("model"):
                    t.reply_model(sid, m["model"])
                if isinstance(tk, dict):
                    t.tokens += n
                    t.output_tokens += out
                    t.cache_read += min(cached, max(0, n - out))
                    t.input_tokens += max(0, n - out - cached)
                    t.model_tokens[m.get("model") or ""] += n
                for tc in m.get("toolCalls") or []:
                    cat = cursor_category(tc.get("name") or "")
                    if cat:
                        t.actions[cat] += 1
    return t if t.sessions or t.all_tokens else None


def collect_antigravity(win):
    """Conversations are opaque protobuf, and their file dates get reset by backups and
    restores. Each conversation's brain/ folder holds artifacts with real timestamps:
    `updatedAt` in *.metadata.json and epoch-ms screenshot names (media__1772970902911.png)."""
    root = HOME / ".gemini" / "antigravity" / "brain"
    if not root.is_dir():
        return None
    t = Tool("antigravity")
    t.sessions_only = True
    for d in root.iterdir():
        if not d.is_dir():
            continue
        times, title = [], None
        for f in d.iterdir():
            m = re.search(r"(1[6-9]\d{11})", f.name)
            if m:
                times.append(int(m.group(1)) / 1000)
            if f.name.endswith(".metadata.json"):
                try:
                    ts = parse_iso(json.loads(f.read_text(encoding="utf-8")).get("updatedAt"))
                except (ValueError, OSError):
                    ts = None
                if ts:
                    times.append(ts)
            if not title and f.suffix == ".md":
                try:
                    head = f.read_text(encoding="utf-8", errors="replace")[:300]
                    title = (re.search(r"^#\s+(.+)$", head, re.M) or [None, None])[1]
                except OSError:
                    pass
        times = [x for x in times if x in win]
        if times:
            s = t.session(d.name, title=title)
            s["times"].extend(times)
    return t if t.sessions else None


def to_seconds(v):
    """Epoch seconds from seconds, milliseconds or an ISO string."""
    if isinstance(v, str):
        if re.fullmatch(r"\d+(\.\d+)?", v):
            v = float(v)
        else:
            return parse_iso(v)
    if isinstance(v, (int, float)) and v > 0:
        return v / 1000 if v > 1e11 else float(v)
    return None


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(text_of(c) for c in content if c)
    if isinstance(content, dict):
        return content.get("text") or text_of(content.get("data") or content.get("content") or "")
    return ""


def model_basename(m):
    return m.rsplit("/", 1)[-1] if isinstance(m, str) and m else None


# Copilot Chat writes each session as a JSON-patch log: kind 0 is the initial state,
# kind 1 sets the value at path k, kind 2 appends to the array at path k.
def replay_chat_session(path):
    if path.suffix == ".json":
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    state = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            op = json.loads(line)
        except ValueError:
            continue
        kind, keys, val = op.get("kind"), op.get("k") or [], op.get("v")
        if kind == 0:
            state = val if isinstance(val, dict) else {}
            continue
        target = state
        try:
            for k in keys[:-1]:
                target = target[k]
            last = keys[-1] if keys else None
            if kind == 1 and last is not None:
                target[last] = val
            elif kind == 2 and last is not None:
                arr = target.setdefault(last, []) if isinstance(target, dict) else target[last]
                if isinstance(op.get("i"), int):
                    del arr[op["i"]:]
                arr.extend(val if isinstance(val, list) else [val])
        except (KeyError, IndexError, TypeError):
            continue
    return state


def collect_copilot(win):
    t = Tool("copilot")
    for editor, user in editor_user_dirs():
        if editor == "Cursor":
            continue
        files = list((user / "workspaceStorage").glob("*/chatSessions/*.json*")) + \
            list((user / "globalStorage" / "emptyWindowChatSessions").glob("*.json*"))
        for f in files:
            project = None
            ws = f.parent.parent / "workspace.json"
            if ws.exists():
                try:
                    folder = json.loads(ws.read_text(encoding="utf-8")).get("folder", "")
                    from urllib.parse import unquote
                    project = project_name(re.sub(r"^file:///?", "", unquote(folder)))
                except ValueError:
                    pass
            try:
                state = replay_chat_session(f)
            except (ValueError, OSError):
                continue
            sid = f"{editor}:{f.stem}"
            seen = set()
            for r in reversed(state.get("requests") or []):  # later copies of a request win
                if not isinstance(r, dict) or r.get("requestId") in seen:
                    continue
                seen.add(r.get("requestId"))
                ts = to_seconds(r.get("timestamp"))
                if ts is None or ts not in win:
                    continue
                t.session(sid, ts, project, state.get("customTitle"))
                t.prompt(sid, ts, (r.get("message") or {}).get("text"), model_basename(r.get("modelId")))
                for part in r.get("response") or []:
                    if isinstance(part, dict) and part.get("kind") == "toolInvocationSerialized":
                        cat = cursor_category(str(part.get("toolId") or ""))
                        if cat:
                            t.actions[cat] += 1
    return t if t.sessions else None


OPENCODE_TOOLS = {"read": "read", "edit": "edit", "write": "edit", "patch": "edit", "multiedit": "edit",
                  "bash": "shell", "grep": "search", "glob": "search", "list": "search",
                  "webfetch": "web", "websearch": "web", "task": "agents", "todowrite": "plan"}


def collect_opencode(win):
    root = xdg_data() / "opencode"
    db = root / "opencode.db"
    t = Tool("opencode")
    sessions, msgs, parts = [], [], []
    if db.exists():
        con = ro_connect(db)
        cols = {r[1] for r in con.execute("PRAGMA table_info(session)")}
        tok = [c if c in cols else "0" for c in ("tokens_input", "tokens_output", "tokens_reasoning", "tokens_cache_read", "tokens_cache_write")]
        model_col = "model" if "model" in cols else "NULL"
        for row in con.execute(f"SELECT id, parent_id, directory, title, time_created, cost, {', '.join(tok)}, {model_col} FROM session"):
            sessions.append(row)
        msgs = con.execute("SELECT session_id, id, time_created, data FROM message").fetchall()
        parts = con.execute("SELECT session_id, message_id, data FROM part").fetchall()
        con.close()
    else:  # older releases: one JSON file per session, message and part
        st = root / "storage"
        for f in st.glob("session/*/*.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                continue
            sessions.append((d.get("id"), d.get("parentID"), d.get("directory"), d.get("title"),
                             (d.get("time") or {}).get("created"), 0, 0, 0, 0, 0, 0, None))
        for f in st.glob("message/*/*.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                continue
            msgs.append((d.get("sessionID"), d.get("id"), (d.get("time") or {}).get("created"), json.dumps(d)))
        for f in st.glob("part/*/*.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                continue
            parts.append((d.get("sessionID"), d.get("messageID"), json.dumps(d)))
    keep = {}
    for sid, parent, directory, title, created, cost, fresh, out, reasoning, cr, cw, model in sessions:
        fresh, out, cr, cw = fresh or 0, (out or 0) + (reasoning or 0), cr or 0, cw or 0
        total = fresh + out + cr + cw
        try:
            model = json.loads(model).get("id") if model else None
        except (ValueError, AttributeError):
            model = None
        t.lifetime(total, model_basename(model))
        ts = to_seconds(created)
        if ts is None or ts not in win:
            continue
        keep[sid] = parent
        if parent:
            t.actions["agents"] += 1
        else:
            t.session(sid, ts, project_name(directory), title)
        t.tokens += total
        t.output_tokens += out
        t.input_tokens += fresh
        t.cache_read += cr
        t.cache_write += cw
        t.cost += cost or 0
        t.model_tokens[model_basename(model) or ""] += total
    texts = collections.defaultdict(list)
    for sid, mid, raw in parts:
        if sid not in keep:
            continue
        try:
            d = json.loads(raw)
        except ValueError:
            continue
        if d.get("type") == "text" and not d.get("synthetic"):
            texts[mid].append(d.get("text") or "")
        elif d.get("type") == "tool":
            cat = OPENCODE_TOOLS.get(str(d.get("tool")).lower())
            if cat:
                t.actions[cat] += 1
            if cat == "shell":
                cmd = first_command(((d.get("state") or {}).get("input") or {}).get("command"))
                if cmd:
                    t.commands[cmd] += 1
    for sid, mid, created, raw in msgs:
        if sid not in keep or keep[sid]:
            continue
        ts = to_seconds(created)
        if ts is None or ts not in win:
            continue
        try:
            d = json.loads(raw)
        except ValueError:
            continue
        if d.get("role") == "user":
            text = "\n".join(texts.get(mid, []))
            if text:
                t.prompt(sid, ts, text, model_basename((d.get("model") or {}).get("modelID")))
        else:
            t.session(sid, ts)
    return t if t.sessions or t.all_tokens else None


def continue_style(t, index_files, win):
    """Continue and Kiro (built on Continue) keep sessions.json plus one <id>.json per chat."""
    for idx in index_files:
        try:
            entries = json.loads(idx.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        for e in entries if isinstance(entries, list) else []:
            created = to_seconds(e.get("dateCreated"))
            if created is None or created not in win:
                continue
            sid = e.get("sessionId")
            f = idx.parent / f"{sid}.json"
            try:
                data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
            except ValueError:
                data = {}
            model = data.get("selectedModel") or data.get("defaultModelTitle")
            t.session(sid, created, project_name(e.get("workspaceDirectory")), e.get("title"))
            for h in data.get("history") or []:
                m = h.get("message") or {}
                if m.get("role") == "user":
                    t.prompt(sid, created, text_of(m.get("content")), model if isinstance(model, str) else None)


def collect_kiro(win):
    root = app_support() / "Kiro" / "User" / "globalStorage" / "kiro.kiroagent"
    if not root.is_dir():
        return None
    t = Tool("kiro")
    continue_style(t, root.glob("workspace-sessions/*/sessions.json"), win)
    # Each agent execution (*.chat) has real start/end times: credit it to the latest chat opened before it
    starts = sorted((min(s["times"]), sid) for sid, s in t.sessions.items() if s["times"])
    import bisect
    for f in root.glob("*/*.chat"):
        try:
            md = json.loads(f.read_text(encoding="utf-8", errors="replace")).get("metadata") or {}
        except (ValueError, OSError):
            continue
        st, en = to_seconds(md.get("startTime")), to_seconds(md.get("endTime"))
        if st is None or st not in win or not starts:
            continue
        i = bisect.bisect_right(starts, (st, "\uffff")) - 1
        if i >= 0:
            t.sessions[starts[i][1]]["times"] += [x for x in (st, en) if x]
            t.extra["agent_runs"] += 1
    return t if t.sessions else None


def collect_continue(win):
    t = Tool("continue")
    continue_style(t, [HOME / ".continue" / "sessions" / "sessions.json"], win)
    return t if t.sessions else None


CLINE_TOOLS = {"readFile": "read", "editedExistingFile": "edit", "newFileCreated": "edit", "appliedDiff": "edit",
               "searchFiles": "search", "listFilesTopLevel": "search", "listFilesRecursive": "search",
               "listCodeDefinitionNames": "search", "codebaseSearch": "search", "webFetch": "web",
               "newTask": "agents", "updateTodoList": "plan"}


def cline_tasks(key, ext_id, win):
    """Cline and its forks (Roo Code, Kilo Code) keep tasks/<id>/ui_messages.json in any VS Code-family editor."""
    t = Tool(key)
    for editor, user in editor_user_dirs():
        for f in (user / "globalStorage" / ext_id / "tasks").glob("*/ui_messages.json"):
            try:
                msgs = json.loads(f.read_text(encoding="utf-8", errors="replace"))
            except (ValueError, OSError):
                continue
            sid = f"{editor}:{f.parent.name}"
            for m in msgs if isinstance(msgs, list) else []:
                ts = to_seconds(m.get("ts"))
                if ts is None:
                    continue
                say, ask, text = m.get("say"), m.get("ask"), m.get("text") or ""
                if say == "api_req_started":
                    try:
                        u = json.loads(text)
                    except ValueError:
                        u = None
                    if isinstance(u, dict):
                        t.lifetime(sum(u.get(k) or 0 for k in ("tokensIn", "tokensOut", "cacheWrites", "cacheReads")))
                if ts not in win:
                    continue
                if say in ("task", "user_feedback"):
                    t.prompt(sid, ts, text)
                    if say == "task":
                        t.sessions[sid]["title"] = text[:70]
                    continue
                t.session(sid, ts)
                if say == "api_req_started":
                    try:
                        u = json.loads(text)
                    except ValueError:
                        continue
                    n = sum(u.get(k) or 0 for k in ("tokensIn", "tokensOut", "cacheWrites", "cacheReads"))
                    t.tokens += n
                    t.model_tokens[""] += n
                    t.output_tokens += u.get("tokensOut") or 0
                    t.input_tokens += u.get("tokensIn") or 0
                    t.cache_write += u.get("cacheWrites") or 0
                    t.cache_read += u.get("cacheReads") or 0
                    t.cost += u.get("cost") or 0
                elif ask == "tool":
                    try:
                        cat = CLINE_TOOLS.get(json.loads(text).get("tool"))
                    except (ValueError, AttributeError):
                        cat = None
                    if cat:
                        t.actions[cat] += 1
                elif ask == "command":
                    t.actions["shell"] += 1
                    cmd = first_command(text)
                    if cmd:
                        t.commands[cmd] += 1
    return t if t.sessions or t.all_tokens else None


def collect_cline(win):
    return cline_tasks("cline", "saoudrizwan.claude-dev", win)


def collect_roo(win):
    return cline_tasks("roo", "rooveterinaryinc.roo-cline", win)


def collect_kilo(win):
    return cline_tasks("kilo", "kilocode.kilo-code", win)


def collect_qwen(win):
    return collect_gemini(win, "qwen", HOME / ".qwen" / "tmp")


def collect_windsurf(win):
    t = Tool("windsurf")
    t.sessions_only = True  # Cascade history is protobuf; file times are the only signal
    for root in (HOME / ".codeium" / "windsurf" / "cascade", HOME / ".codeium" / "windsurf-next" / "cascade"):
        for f in root.glob("*.pb"):
            ts = f.stat().st_mtime
            if ts in win:
                t.session(f.stem, ts)
    return t if t.sessions else None


_TS_KEYS = ("timestamp", "created_at", "createdAt", "created", "time", "ts", "date")


def generic_chat_logs(key, roots, win):
    """Best effort for tools that store chats as JSON/JSONL: any record with a user or
    assistant role counts, timed by its own timestamp or else by the file's."""
    t = Tool(key)
    for root in roots:
        if not root.is_dir():
            continue
        for f in list(root.rglob("*.jsonl")) + list(root.rglob("*.json")):
            try:
                if f.stat().st_size > 50_000_000:
                    continue
                raw = f.read_text(encoding="utf-8", errors="replace")
                records = [json.loads(l) for l in raw.splitlines() if l.strip()] if f.suffix == ".jsonl" else [json.loads(raw)]
            except (ValueError, OSError):
                continue
            fallback = f.stat().st_mtime
            stack, found = list(records), []
            while stack and len(found) < 20000:
                r = stack.pop()
                if isinstance(r, list):
                    stack.extend(r)
                elif isinstance(r, dict):
                    role = r.get("role") or r.get("type")
                    if role in ("user", "human", "assistant", "model", "ai") and ("content" in r or "text" in r or "message" in r):
                        found.append(r)
                    else:
                        stack.extend(v for v in r.values() if isinstance(v, (list, dict)))
            sid = str(f.relative_to(root))
            for r in found:
                ts = next((to_seconds(r[k]) for k in _TS_KEYS if k in r and to_seconds(r[k])), None) or fallback
                if ts not in win:
                    continue
                if (r.get("role") or r.get("type")) in ("user", "human"):
                    text = text_of(r.get("content") or r.get("text") or r.get("message"))
                    if text and not text.lstrip().startswith("<"):
                        t.prompt(sid, ts, text)
                else:
                    t.session(sid, ts)
                    if isinstance(r.get("model"), str):
                        t.reply_model(sid, model_basename(r["model"]))
    return t if t.sessions else None


def collect_grok(win):
    return generic_chat_logs("grok", [HOME / ".grok"], win)


def collect_goose(win):
    return generic_chat_logs("goose", [xdg_data() / "goose" / "sessions", app_support() / "Block" / "goose" / "sessions",
                                       APPDATA / "Block" / "goose" / "data" / "sessions"], win)


def collect_amp(win):
    return generic_chat_logs("amp", [xdg_data() / "amp" / "threads", HOME / ".amp" / "threads"], win)


def collect_copilot_cli(win):
    return generic_chat_logs("copilot_cli", [HOME / ".copilot" / "session-state", HOME / ".copilot" / "history-session-state"], win)


EXTRA_DIRS = []  # from --scan


def project_dirs():
    """Folders that might hold per-project logs: ones other tools worked in, plus common code roots."""
    dirs = {Path(d) for d in KNOWN_DIRS} | {Path(d) for d in EXTRA_DIRS}
    for base in [HOME] + [HOME / n for n in ("code", "Code", "projects", "Projects", "dev", "src", "repos", "git", "Documents/GitHub")]:
        if base.is_dir():
            try:
                dirs.update(p for p in base.iterdir() if p.is_dir() and not p.name.startswith("."))
            except OSError:
                pass
    return [d for d in dirs if d.is_dir()]


def collect_aider(win):
    t = Tool("aider")
    for d in project_dirs():
        f = d / ".aider.input.history"
        if not f.is_file():
            continue
        ts, buf, last, sid = None, [], 0, None

        def flush():
            nonlocal last, sid
            if ts is not None and buf and ts in win:
                if ts - last > 3600:  # an hour of silence starts a new session
                    sid = f"{d}:{int(ts)}"
                t.session(sid, ts, project_name(str(d)))
                t.prompt(sid, ts, "\n".join(buf))
                last = ts
        for line in open(f, encoding="utf-8", errors="replace"):
            m = re.match(r"# (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(?:\.\d+)?)", line)
            if m:
                flush()
                ts, buf = dt.datetime.fromisoformat(m.group(1)).timestamp(), []
            elif line.startswith("+"):
                buf.append(line[1:].rstrip("\n"))
        flush()
    return t if t.sessions else None


def collect_crush(win):
    t = Tool("crush")
    session_tokens, session_model = {}, {}
    for d in project_dirs():
        db = d / ".crush" / "crush.db"
        if not db.is_file():
            continue
        con = ro_connect(db)
        try:
            for sid, title, created, pt, ct, cost in con.execute(
                    "SELECT id, title, created_at, prompt_tokens, completion_tokens, cost FROM sessions"):
                ts = to_seconds(created)
                t.lifetime((pt or 0) + (ct or 0))
                if ts in win:
                    t.session(f"{d}:{sid}", ts, project_name(str(d)), title)
                    t.tokens += (pt or 0) + (ct or 0)
                    t.output_tokens += ct or 0
                    t.cost += cost or 0
                    session_tokens[f"{d}:{sid}"] = (pt or 0) + (ct or 0)
            for sid, role, parts, model, created in con.execute(
                    "SELECT session_id, role, parts, model, created_at FROM messages"):
                ts, key = to_seconds(created), f"{d}:{sid}"
                if ts not in win or key not in t.sessions:
                    continue
                if role == "user":
                    try:
                        text = text_of(json.loads(parts))
                    except (ValueError, TypeError):
                        text = ""
                    t.prompt(key, ts, text, model_basename(model))
                else:
                    t.session(key, ts)
                    if model:
                        session_model.setdefault(key, model_basename(model))
        except sqlite3.Error:
            pass
        con.close()
    for key, n in session_tokens.items():
        t.model_tokens[session_model.get(key, "")] += n
    return t if t.sessions or t.all_tokens else None


def collect_trae(win):
    """Trae, a VS Code fork, keeps each workspace's agent chats in its state.vscdb, under
    memento/icube-ai-agent-storage: sessions with their messages. It doesn't log tokens."""
    t = Tool("trae")
    for name in ("Trae", "Trae CN"):
        for db in (app_support() / name / "User" / "workspaceStorage").glob("*/state.vscdb"):
            project = None
            try:
                folder = json.loads((db.parent / "workspace.json").read_text(encoding="utf-8")).get("folder") or ""
                project = project_name(urllib.parse.unquote(urllib.parse.urlparse(folder).path).lstrip("/") or None)
            except (OSError, ValueError, AttributeError):
                pass
            try:
                con = ro_connect(db)
                row = con.execute("SELECT value FROM ItemTable WHERE key = 'memento/icube-ai-agent-storage'").fetchone()
                con.close()
                data = json.loads(row[0]) if row and row[0] else {}
            except (sqlite3.Error, ValueError, TypeError):
                continue
            for s in data.get("list") or [] if isinstance(data, dict) else []:
                sid = f"{db.parent.name}:{s.get('sessionId')}"
                for m in s.get("messages") or []:
                    ts = to_seconds(m.get("timestamp"))
                    if ts is None or ts not in win:
                        continue
                    if m.get("role") == "user":
                        t.session(sid, ts, project, s.get("title") or s.get("name"))
                        content = m.get("content")
                        t.prompt(sid, ts, content if isinstance(content, str) else text_of(content))
                    elif m.get("role") == "assistant":
                        t.session(sid, ts, project)
                        info = m.get("modelInfo") if isinstance(m.get("modelInfo"), dict) else {}
                        model = info.get("config_name") or info.get("display_model_name")
                        if model:
                            t.reply_model(sid, model)
    return t if t.sessions else None


# Aider and Crush go last: they search folders that the other tools reported.
COLLECTORS = [collect_claude, collect_codex, collect_cursor, collect_copilot, collect_opencode, collect_kiro,
              collect_continue, collect_cline, collect_roo, collect_kilo, collect_gemini, collect_qwen,
              collect_antigravity, collect_windsurf, collect_trae, collect_grok, collect_goose, collect_amp,
              collect_copilot_cli, collect_aider, collect_crush]


# ---------------------------------------------------------------- devices
# A snapshot is one machine's collected data. Export it on each computer, then
# merge them all on one to get a single recap across devices.

SNAPSHOT_FORMAT = "ai-recap-snapshot/1"


# Electricity per million tokens, in Wh. A ballpark: labs don't publish this. These follow Simon P. Couch's
# estimate for coding agents (simonpcouch.com/blog/2026-01-20-cc-impact), which starts from Epoch AI's
# figure for a 100k-token GPT-4o query and splits it by the 1 : 5 : 0.1 : 1.25 ratio of API prices for
# input, output, cache reads and cache writes. "unsplit" is for tools that log one total: a typical agent
# mix, which is mostly cache reads (about 52 Wh/MTok in the author's own Claude Code logs, 69 in Couch's).
WH_PER_MTOK = {"input": 390, "output": 1950, "cache_read": 39, "cache_write": 490, "unsplit": 60}


def token_mix(t):
    known = t.input_tokens + t.output_tokens + t.cache_read + t.cache_write
    return {"input": t.input_tokens, "output": t.output_tokens, "cache_read": t.cache_read,
            "cache_write": t.cache_write, "unsplit": max(0, t.tokens - known)}


def energy_wh(mix):
    return sum(n * WH_PER_MTOK[k] for k, n in mix.items()) / 1e6


SUMMED = ("tokens", "output_tokens", "input_tokens", "cache_read", "cache_write", "lines", "cost", "all_tokens")
COUNTED = ("models", "actions", "commands", "extra", "model_tokens", "all_model_tokens")


def tool_to_dict(t):
    return {
        "key": t.key, "sessions_only": t.sessions_only,
        "prompts": [[ts, (text or "")[:4000]] for ts, text in t.prompts],
        "sessions": t.sessions, "models": t.models, "actions": t.actions, "commands": t.commands,
        "model_tokens": t.model_tokens, "all_model_tokens": t.all_model_tokens, "all_tokens": t.all_tokens,
        "tokens": t.tokens, "output_tokens": t.output_tokens, "input_tokens": t.input_tokens,
        "cache_read": t.cache_read, "cache_write": t.cache_write, "lines": t.lines, "cost": t.cost,
        "extra": {k: v for k, v in t.extra.items() if isinstance(v, int)},
    }


def tool_from_dict(d):
    t = Tool(d["key"])
    t.sessions_only = d.get("sessions_only", False)
    t.prompts = [tuple(p) for p in d.get("prompts", [])]
    t.sessions = d.get("sessions", {})
    for attr in COUNTED:
        setattr(t, attr, collections.Counter(d.get(attr, {})))
    for attr in SUMMED:
        setattr(t, attr, d.get(attr, 0))
    return t


def load_snapshot(path, win):
    snap = json.loads(Path(path).read_text(encoding="utf-8"))
    if snap.get("format") != SNAPSHOT_FORMAT:
        sys.exit(f"{path} is not an AI Recap snapshot.")
    tools = [tool_from_dict(d) for d in snap["tools"] if d.get("key") in TOOL_META]
    for t in tools:  # prompts and sessions re-filter cleanly; totals were fixed at export time
        t.prompts = [p for p in t.prompts if p[0] in win]
        for s in t.sessions.values():
            s["times"] = [x for x in s["times"] if x in win]
        t.sessions = {k: s for k, s in t.sessions.items() if s["times"]}
    return snap.get("device") or Path(path).stem, snap.get("label"), tools  # tools with no sessions left still have all-time tokens


def merge_devices(groups):
    """groups: [(device, [Tool])] -> one Tool per key, plus a per-device summary."""
    merged, devices = {}, []
    for device, tools in groups:
        devices.append({"name": device, "tools": [t.key for t in tools],
                        "sessions": sum(len(t.sessions) for t in tools),
                        "prompts": sum(len(t.prompts) for t in tools),
                        "tokens": sum(t.tokens for t in tools)})
        for t in tools:
            m = merged.get(t.key)
            if m is None:
                m = merged[t.key] = Tool(t.key)
                m.sessions_only = t.sessions_only
            m.prompts += t.prompts
            m.sessions.update({f"{device}:{sid}": s for sid, s in t.sessions.items()})
            for attr in COUNTED:
                getattr(m, attr).update(getattr(t, attr))
            for attr in SUMMED:
                setattr(m, attr, getattr(m, attr) + getattr(t, attr))
    return list(merged.values()), devices


def demo_devices(win, seed=7):
    """Believable fake data for trying the page (and for screenshots) without real logs."""
    import random
    rnd = random.Random(seed)
    projects = ["orbit-cms", "pixel-forge", "tidepool-api", "lumen-notes", "kite-mobile", "atlas-docs"]
    asks = ["fix the login redirect bug please", "add dark mode to the settings page",
            "why is the build failing on CI", "write tests for the payment service",
            "refactor the auth middleware so it is easier to read", "make the chart animate on load",
            "continue", "can you explain how the cache invalidation works",
            "the upload button does nothing on mobile, please fix it", "thanks, now deploy it to staging",
            "add pagination to the search results", "clean up the onboarding flow copy",
            "migrate the database schema and keep the old data", "profile why the dashboard is slow"]
    plan = {  # tool: (models, share of days, prompts per session, commands)
        "claude": (["claude-opus-5-5", "claude-sonnet-5-5"], .55, (3, 18), ["git", "npm", "pytest", "rg"]),
        "codex": (["gpt-6.1-sol", "gpt-5.5"], .35, (2, 12), ["npm", "git", "python", "cargo"]),
        "cursor": (["composer-2", "claude-sonnet-5-5"], .25, (2, 8), ["npm", "git", "node"]),
        "antigravity": ([], .08, (1, 1), []),
        "copilot": (["claude-sonnet-5-5", "gpt-5.5"], .12, (1, 6), ["npm", "git"]),
        "gemini": (["gemini-3.1-pro"], .08, (1, 5), ["npm"]),
        "opencode": (["kimi-k2"], .06, (2, 8), ["git", "bun"]),
    }
    end = min(win.end, time.time())
    start = max(win.start, end - 365 * 86400)
    groups = []
    for device, device_tools in (("Studio PC", ("claude", "codex", "antigravity", "gemini", "opencode")),
                                 ("MacBook Pro", ("claude", "cursor", "copilot"))):
        tools = []
        for key in device_tools:
            models, share, (lo, hi), cmds = plan[key]
            t = Tool(key)
            t.sessions_only = key == "antigravity"
            day = start
            while day < end:
                busy = 1.6 if (day - start) / (end - start) > .7 else 1  # ramping up lately
                if rnd.random() < share * busy * (.6 if device == "MacBook Pro" else 1):
                    for _ in range(rnd.choice((1, 1, 1, 2, 3))):
                        hour = rnd.choice((10, 11, 14, 15, 16, 20, 21, 22, 23, 23, 0, 1))
                        ts = day + hour * 3600 + rnd.randint(0, 3000)
                        sid = f"{key}-{int(ts)}"
                        t.session(sid, ts, rnd.choice(projects[:4] if rnd.random() < .7 else projects), rnd.choice(asks).capitalize())
                        model = rnd.choice(models + models[:1]) if models else None
                        for _ in range(rnd.randint(lo, hi)):
                            ts += rnd.randint(40, 420)
                            if t.sessions_only:
                                t.sessions[sid]["times"].append(ts)
                                continue
                            t.prompt(sid, ts, rnd.choice(asks), model)
                            t.sessions[sid]["times"].append(ts + rnd.randint(20, 300))
                            for cat, p in (("read", 2.5), ("edit", 1.6), ("shell", 1.2), ("search", .6), ("web", .15), ("mcp", .3)):
                                n = int(p * rnd.random() * 2)
                                t.actions[cat] += n
                                if cat == "shell" and n:
                                    t.commands[rnd.choice(cmds)] += n
                            n, out = rnd.randint(30_000, 400_000), rnd.randint(500, 6000)
                            t.tokens += n + out
                            t.model_tokens[model or ""] += n + out
                            if key != "codex":
                                t.output_tokens += out
                                t.cache_read += int(n * .95)
                                t.cache_write += int(n * .04)
                                t.input_tokens += n - int(n * .95) - int(n * .04)
                            t.lines += rnd.randint(0, 40)
                day += 86400
            if key == "claude":
                t.cost = t.tokens / 1e6 * .9
            t.all_tokens = round(t.tokens * 1.35)  # the sample's older history
            t.all_model_tokens = collections.Counter({m: round(n * 1.35) for m, n in t.model_tokens.items()})
            if t.sessions:
                tools.append(t)
        groups.append((device, tools))
    return groups


def default_device_name():
    import platform
    name = re.sub(r"\.local$", "", platform.node() or "This computer")
    return name.replace("-", " ") if sys.platform == "darwin" else name


# ---------------------------------------------------------------- stats

class Window:
    def __init__(self, start, end):
        self.start, self.end = start, end

    def __contains__(self, ts):
        return isinstance(ts, (int, float)) and self.start <= ts < self.end


def day_of(ts):
    return dt.datetime.fromtimestamp(ts).date()


def archetype(hours, weekdays, actions, prompts, tool_prompts, avg_len):
    total = max(1, sum(hours))
    night = sum(hours[h] for h in (22, 23, 0, 1, 2, 3)) / total
    early = sum(hours[h] for h in (5, 6, 7, 8)) / total
    weekend = (weekdays[5] + weekdays[6]) / max(1, sum(weekdays))
    act = max(1, sum(actions.values()))
    shares = sorted((v / max(1, prompts) for v in tool_prompts.values()), reverse=True)
    traits = []
    if night > 0.28:
        traits.append(("The Night Owl", "Your best ideas show up after 10 PM. {:.0%} of your prompts were sent in the dark.".format(night)))
    if early > 0.2:
        traits.append(("The Early Bird", "You ship before breakfast: {:.0%} of your prompts landed between 5 and 9 AM.".format(early)))
    if len(tool_prompts) >= 3 and shares and shares[0] < 0.6:
        traits.append(("The Polyglot", "No single assistant owns you. You spread the work across {} tools.".format(len(tool_prompts))))
    if weekend > 0.33:
        traits.append(("The Weekend Warrior", "Saturdays and Sundays are build days. {:.0%} of your activity happened on weekends.".format(weekend)))
    if actions.get("shell", 0) / act > 0.4:
        traits.append(("The Terminal Conjurer", "Your agents live in the shell, with {:,} commands run on your behalf.".format(actions["shell"])))
    if actions.get("edit", 0) / act > 0.3:
        traits.append(("The Builder", "Less talk, more diff. Edits made up {:.0%} of everything your agents did.".format(actions["edit"] / act)))
    if avg_len > 400:
        traits.append(("The Storyteller", "A typical prompt of yours runs {:,} characters. You give your agents the whole picture.".format(int(avg_len))))
    elif 0 < avg_len < 90:
        traits.append(("The Minimalist", "A typical prompt of yours is just {} characters. Why say more?".format(int(avg_len))))
    if not traits:
        traits.append(("The Steady Shipper", "Consistent, focused, and always moving the work forward."))
    return {"title": traits[0][0], "blurb": traits[0][1], "traits": [x[0] for x in traits[1:4]]}


def lifetime_of(t):
    """A tool's all-time tokens and tokens by model: never less than this period's."""
    if t.all_tokens >= t.tokens:
        return t.all_tokens, t.all_model_tokens
    return t.tokens, t.model_tokens


def build_stats(tools, win, label, devices=(), past=()):
    """`past`: tools with nothing in this period, whose older tokens still count toward all time."""
    keys = [t.key for t in tools]
    daily = collections.defaultdict(lambda: collections.Counter())
    hours = {k: [0] * 24 for k in keys}
    weekdays = {k: [0] * 7 for k in keys}
    projects = collections.defaultdict(lambda: {"by_tool": collections.Counter(), "sessions": 0})
    words = collections.Counter()
    lengths, all_prompts = [], 0
    please = thanks = cont = 0
    sessions_out, tool_rows = [], []
    actions_total, commands = collections.Counter(), collections.Counter()

    for t in tools:
        for ts, text in t.prompts:
            d = dt.datetime.fromtimestamp(ts)
            daily[d.date().isoformat()][t.key] += 1
            hours[t.key][d.hour] += 1
            weekdays[t.key][d.weekday()] += 1
            if text:
                lengths.append(len(text))
                low = text.lower()
                please += len(re.findall(r"\bplease\b|\bpls\b|\bplz\b", low))
                thanks += len(re.findall(r"\bthanks?\b|\bthank you\b|\bthx\b|\bty\b", low))
                if re.fullmatch(r"\W*(continue|go on|keep going|go ahead|proceed)\W*", low):
                    cont += 1
                if len(text) < 4000:  # skip pasted logs and files
                    words.update(w for line in low.splitlines() if is_prose(line)
                                 for w in re.findall(r"[a-z][a-z'-]{2,}", line)
                                 if w not in STOPWORDS and not w.startswith("'"))
        all_prompts += len(t.prompts)
        hrs = 0.0
        tool_projects = collections.Counter()
        for sid, s in t.sessions.items():
            if not s["times"]:
                continue
            if s["project"]:
                tool_projects[s["project"]] += s["prompts"] or 1
            if t.sessions_only:  # one activity unit per conversation
                d = dt.datetime.fromtimestamp(min(s["times"]))
                daily[d.date().isoformat()][t.key] += 1
                hours[t.key][d.hour] += 1
                weekdays[t.key][d.weekday()] += 1
            sec = active_seconds(s["times"])
            hrs += sec / 3600
            if s["project"]:
                p = projects[s["project"]]
                p["by_tool"][t.key] += s["prompts"] or 1
                p["sessions"] += 1
            sessions_out.append({"tool": t.key, "title": s["title"] or s.get("first"), "project": s["project"],
                                 "hours": sec / 3600, "prompts": s["prompts"],
                                 "date": day_of(min(s["times"])).isoformat()})
        actions_total.update(t.actions)
        commands.update(t.commands)
        dates = [day_of(ts) for ts, _ in t.prompts] or [day_of(min(s["times"])) for s in t.sessions.values() if s["times"]]
        top_model = t.models.most_common(1)
        top_day = collections.Counter(dates).most_common(1)
        tool_rows.append({
            "key": t.key, "name": t.name, "color": t.color,
            "sessions": len(t.sessions), "prompts": len(t.prompts), "sessions_only": t.sessions_only,
            "hours": round(hrs, 1), "tokens": t.tokens, "lifetime_tokens": lifetime_of(t)[0], "output_tokens": t.output_tokens,
            "wh": round(energy_wh(token_mix(t)), 1), "unsplit_tokens": token_mix(t)["unsplit"],
            "lines": t.lines, "cost": round(t.cost, 2),
            "top_model": top_model[0][0] if top_model else None,
            "actions": dict(t.actions), "extra": {k: v for k, v in t.extra.items() if isinstance(v, int)},
            "first": min(dates).isoformat() if dates else None,
            "last": max(dates).isoformat() if dates else None,
            "active_days": len(set(dates)),
            "top_project": tool_projects.most_common(1)[0][0] if tool_projects else None,
            "top_command": t.commands.most_common(1)[0][0] if t.commands else None,
            "busiest_day": [top_day[0][0].isoformat(), top_day[0][1]] if top_day else None,
            "model_tokens": [[m, n] for m, n in t.model_tokens.most_common(6) if m and n],
        })

    active_days = sorted(daily)
    longest = cur = 0
    best = (None, None)
    run_start = prev = None
    for ds in active_days:
        d = dt.date.fromisoformat(ds)
        if prev and (d - prev).days == 1:
            cur += 1
        else:
            cur, run_start = 1, d
        if cur > longest:
            longest, best = cur, (run_start.isoformat(), d.isoformat())
        prev = d
    end_day = min(dt.date.today(), day_of(win.end - 1))
    current = cur if prev and (end_day - prev).days <= 1 else 0

    busiest = max(daily.items(), key=lambda kv: sum(kv[1].values()), default=(None, {}))
    longest_session = max(sessions_out, key=lambda s: s["hours"], default=None)
    top_projects = sorted(projects.items(), key=lambda kv: -sum(kv[1]["by_tool"].values()))[:6]
    by_model = collections.Counter()
    for t in list(tools) + list(past):
        by_model.update({(m, t.key): n for m, n in lifetime_of(t)[1].items() if m and n})
    lifetime_models = [{"name": m, "tool": k, "tokens": n} for (m, k), n in by_model.most_common()]
    model_tokens = sorted(({"name": m, "tool": t.key, "tokens": n} for t in tools for m, n in t.model_tokens.items() if m and n),
                          key=lambda m: -m["tokens"])
    unattributed = sum(t.tokens for t in tools) - sum(m["tokens"] for m in model_tokens)
    models = sorted(({"name": m, "tool": t.key, "count": n, "tokens": t.model_tokens.get(m, 0)}
                     for t in tools for m, n in t.models.items()),
                    key=lambda m: -m["count"])[:8]
    mix = collections.Counter()
    for t in tools:
        mix.update(token_mix(t))
    sum_hours = [sum(hours[k][h] for k in keys) for h in range(24)]
    sum_week = [sum(weekdays[k][d] for k in keys) for d in range(7)]
    avg_len = sorted(lengths)[len(lengths) // 2] if lengths else 0  # median: pasted files skew a mean

    return {
        "label": label,
        "generated": dt.datetime.now().isoformat(timespec="minutes"),
        "range": [day_of(win.start).isoformat(), day_of(win.end - 1).isoformat()],
        "tools": sorted(tool_rows, key=lambda r: -(r["prompts"] or r["sessions"])),
        "totals": {
            "sessions": sum(r["sessions"] for r in tool_rows),
            "prompts": all_prompts,
            "hours": round(sum(r["hours"] for r in tool_rows), 1),
            "tokens": sum(r["tokens"] for r in tool_rows),
            "lifetime_tokens": sum(lifetime_of(t)[0] for t in list(tools) + list(past)),
            "output_tokens": sum(r["output_tokens"] for r in tool_rows),
            "lines": sum(r["lines"] for r in tool_rows),
            "cost": round(sum(r["cost"] for r in tool_rows), 2),
            "active_days": len(active_days),
            "actions": dict(actions_total),
        },
        "daily": {d: dict(c) for d, c in daily.items()},
        "hours": hours, "weekdays": weekdays,
        "streak": {"longest": longest, "start": best[0], "end": best[1], "current": current},
        "busiest_day": {"date": busiest[0], "count": sum(busiest[1].values()), "by_tool": dict(busiest[1])},
        "longest_session": longest_session,
        "projects": [{"name": n, "prompts": sum(p["by_tool"].values()), "sessions": p["sessions"],
                      "by_tool": dict(p["by_tool"])} for n, p in top_projects],
        "models": models,
        "model_tokens": model_tokens[:12],
        "lifetime_model_tokens": lifetime_models[:12],
        "lifetime_unattributed_tokens": max(0, sum(lifetime_of(t)[0] for t in list(tools) + list(past)) - sum(by_model.values())),
        "unattributed_tokens": max(0, unattributed),
        "energy": {"wh": round(energy_wh(mix), 1), "mix": {k: mix[k] for k in WH_PER_MTOK}, "rates": WH_PER_MTOK},
        "commands": commands.most_common(8),
        "words": words.most_common(28),
        "talk": {"please": please, "thanks": thanks, "continue": cont, "avg_chars": round(avg_len),
                 "longest_chars": max(lengths, default=0)},
        "archetype": archetype(sum_hours, sum_week, actions_total, all_prompts,
                               {r["key"]: r["prompts"] or r["sessions"] for r in tool_rows}, avg_len),
        "action_labels": ACTION_LABELS,
        "devices": list(devices),
    }


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--year", type=int, help="calendar year to recap (default: this year)")
    g.add_argument("--days", type=int, help="recap the last N days instead")
    g.add_argument("--all", action="store_true", help="everything on disk")
    ap.add_argument("--out", metavar="FILE", default=str(OUT_DIR / "recap.html"), help="where to save the page (default: %(default)s)")
    ap.add_argument("--json", help="also write the raw stats here")
    ap.add_argument("--web", action="store_true", help="open the recap as a web page in your browser instead of the terminal")
    ap.add_argument("--no-open", action="store_true", help="with --web: save the page without opening it")
    ap.add_argument("--terminal", action="store_true", help=argparse.SUPPRESS)  # the default now; kept so old commands still work
    ap.add_argument("--export", metavar="FILE", help="save this computer's data as a snapshot to merge elsewhere, then exit")
    ap.add_argument("--merge", metavar="FILE", nargs="+", default=[], help="snapshots from other computers to include")
    ap.add_argument("--device", default=default_device_name(), help="name for this computer (default: its hostname)")
    ap.add_argument("--demo", action="store_true", help="render with made-up sample data instead of your logs")
    ap.add_argument("--scan", metavar="DIR", nargs="+", default=[], help="extra project folders to search for Aider/Crush logs")
    args = ap.parse_args()
    command = "python ai_recap.py" if ap.prog.endswith(".py") else ap.prog
    EXTRA_DIRS.extend(args.scan)

    now = time.time()
    if args.all:
        win, label = Window(0, now + 86400), "All time"
    elif args.days:
        win, label = Window(now - args.days * 86400, now + 1), f"Last {args.days} days"
    else:
        y = args.year or dt.date.today().year
        win = Window(dt.datetime(y, 1, 1).timestamp(), dt.datetime(y + 1, 1, 1).timestamp())
        label = str(y)

    # the terminal recap shows one line that updates as it goes, instead of the list of tools
    terminal = not args.web  # the recap shows in the terminal unless you ask for the web page
    quiet = terminal and not args.export and sys.stdin.isatty() and sys.stdout.isatty()
    say = (lambda *a, **k: None) if quiet else print
    past = []  # tools with nothing in this period, kept for their all-time tokens
    if args.demo:
        groups = demo_devices(win)
    else:
        say(f"{args.device}:")
        tools = []
        for collect in COLLECTORS:
            name = collect.__name__.replace("collect_", "")
            if quiet:
                status(f"Reading your AI tools… {TOOL_META.get(name, (name,))[0]}")
            t0 = time.time()
            try:
                t = collect(win)
            except Exception as e:  # one broken log format shouldn't sink the whole recap
                if quiet:
                    status()
                print(f"  {name:<15} skipped ({type(e).__name__}: {e})", file=sys.stderr)
                continue
            if t and t.sessions:
                tools.append(t)
                say(f"  {t.name:<15} {len(t.sessions):>5} sessions  {len(t.prompts):>6} prompts  ({time.time() - t0:.1f}s)")
            elif t:  # only older history: its tokens still count toward the all-time total
                past.append(t)
                say(f"  {t.name:<15} none this period, {t.all_tokens:,} tokens before it")
            else:
                say(f"  {TOOL_META.get(name, (name,))[0]:<15} none found")

        if args.export:
            snap = {"format": SNAPSHOT_FORMAT, "device": args.device, "label": label,
                    "generated": dt.datetime.now().isoformat(timespec="minutes"),
                    "tools": [tool_to_dict(t) for t in tools + past]}
            Path(args.export).write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
            print(f"\nSaved snapshot to {Path(args.export).resolve()}\n"
                  f"Copy it to your main computer and run:  {command} --merge {Path(args.export).name}")
            return

        groups = [(args.device, tools)] if tools else []
        for path in args.merge:
            device, snap_label, snap_tools = load_snapshot(path, win)
            if snap_label != label:
                print(f"  note: {path} was exported for '{snap_label}', this recap is '{label}'. "
                      f"Token and line totals from it cover '{snap_label}'.", file=sys.stderr)
            past += [t for t in snap_tools if not t.sessions]
            snap_tools = [t for t in snap_tools if t.sessions]
            say(f"{device} (from {Path(path).name}): " + ", ".join(
                f"{t.name} {len(t.prompts) or len(t.sessions)}" for t in snap_tools))
            groups.append((device, snap_tools))

    if quiet:
        status()
    tools, devices = merge_devices(groups)
    if not tools:
        sys.exit("No AI tool logs found for this period. Try --all, or --demo to see a sample.")

    stats = build_stats(tools, win, label, devices if len(devices) > 1 else (), past)
    data = json.dumps(stats, ensure_ascii=False).replace("</", "<\\/")
    html = (HERE / "template.html").read_text(encoding="utf-8")
    html = re.sub(r"/\*@include ([\w.-]+)\*/", lambda m: (HERE / m.group(1)).read_text(encoding="utf-8"), html)
    html = html.replace("/*__RECAP_DATA__*/null", data)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    if args.json:
        Path(args.json).write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    say(f"\nWrote {out.resolve()}")
    if terminal:
        if load_terminal().run(stats, out.resolve()):
            print("The same recap as a web page:", out.resolve().as_uri(), f"(or run `{command} --web`)")
            return
        print("The terminal recap needs an interactive terminal, so here's the web page instead.")
    if not args.no_open:
        webbrowser.open(out.resolve().as_uri())


def status(text=""):
    """One line that rewrites itself in place; with no text it clears itself."""
    width = max(10, shutil.get_terminal_size((80, 24)).columns - 1)
    sys.stdout.write("\r" + text[:width].ljust(width) + "\r")
    sys.stdout.flush()


def load_terminal():
    try:
        from . import terminal  # installed: ai_recap.terminal
    except ImportError:
        import terminal  # run from a checkout: python ai_recap.py
    return terminal


if __name__ == "__main__":
    main()
