---
name: recap
description: Make the user's AI Recap, a year-in-review of their AI coding from the logs Claude Code, Codex, Cursor, Copilot and other agents keep on this computer, and open it as a web page. Use when the user asks for their AI recap, AI wrapped, or year in AI coding.
argument-hint: "[--year 2025 | --days 90 | --all] [--demo]"
---

AI Recap is a command-line program the user installs themselves. Run it with the Bash tool:

```bash
ai-recap --web $ARGUMENTS
```

It reads the logs read-only, writes the page to `.ai-recap/recap.html` in the home folder and opens it in the browser. It prints one line per tool with its session and prompt counts.

If the command is not found, do not install anything. Tell the user AI Recap isn't installed yet, point them to the install steps at https://github.com/Reubencfernandes/ai-recap#quick-start, and ask them to try again once it is installed.

When it finishes:

- Reply in two or three short lines: the page is open in their browser, where it was saved, and which tools it found, from the printed lines.
- Do not open, read or summarize `recap.html` or any stats file. They hold the user's project names and prompt words, and AI Recap promises to keep those on this computer.
- If it says no logs were found, suggest `/ai-recap:recap --all` for everything on disk, or `/ai-recap:recap --demo` to see a sample.
- Mention once that the full tap-through recap plays in their own terminal with `ai-recap`, because Claude Code's tool shell is not an interactive terminal.
