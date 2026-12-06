# Privacy policy

AI Recap, including its Claude plugin, runs on your own computer. Its author collects nothing: there is no account, no analytics, no telemetry and no server.

## What it reads

AI Recap opens the logs and history files that your AI coding tools (Claude Code, Codex, Cursor, GitHub Copilot and others) already keep on your computer. It opens them read-only and never changes them. It doesn't read credentials or API keys.

## What it writes

- The recap page, `.ai-recap/recap.html` in your home folder. It contains project names, your longest session's title, the words you use most and usage stats, but not your prompts.
- A snapshot file or stats file, only if you ask for one with `--export` or `--json`. Snapshots include prompt text. Treat them as private files.

Nothing it writes leaves your computer unless you share it yourself.

## What leaves your computer

- **Fonts.** When you open the web page, your browser loads fonts from Google Fonts. Google receives your IP address and the font request, under [Google's privacy policy](https://policies.google.com/privacy). No recap data is sent.
- **In Claude.** When Claude runs AI Recap through the plugin, Claude sees what the command prints: one line per tool with its session and prompt counts. That output becomes part of your conversation, which Anthropic handles under [its privacy policy](https://www.anthropic.com/legal/privacy). The plugin tells Claude not to open the page or any stats file.

## Questions

Open an issue at https://github.com/Reubencfernandes/ai-recap/issues.
