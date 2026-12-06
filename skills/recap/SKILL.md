---
name: recap
description: Make the user's AI Recap, a year-in-review of their AI coding from the logs Claude Code, Codex, Cursor, Copilot and other agents keep on this computer, and open it as a web page. Use when the user asks for their AI recap, AI wrapped, or year in AI coding.
argument-hint: "[--year 2025 | --days 90 | --all] [--demo]"
allowed-tools: Bash(python3 *) Bash(python *) Bash(py *)
---

Run AI Recap from this plugin with the Bash tool. It needs only Python 3.8 or newer:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/ai_recap.py" --web $ARGUMENTS
```

If `python3` is not found (as on many Windows computers), run the same command with `python`, then with `py -3`. If none of them works, tell the user AI Recap needs Python 3.8 or newer from https://www.python.org/downloads/ and stop.

The script reads the logs read-only, writes the page to `.ai-recap/recap.html` in the home folder and opens it in the browser. It prints one line per tool with its session and prompt counts.

When it finishes:

- Reply in two or three short lines: the page is open in their browser, where it was saved, and which tools it found, from the printed lines.
- Do not open, read or summarize `recap.html` or any stats file. They hold the user's project names and prompt words, and AI Recap promises to keep those on this computer.
- If it says no logs were found, suggest `/ai-recap:recap --all` for everything on disk, or `/ai-recap:recap --demo` to see a sample.
- Mention once that the full tap-through recap also plays in their own terminal with `python3 "${CLAUDE_PLUGIN_ROOT}/ai_recap.py"`, or `ai-recap` after `pipx install ai-recap`, because Claude Code's tool shell is not an interactive terminal.
