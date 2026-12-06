# AI Recap for Claude

Your year of AI coding, wrapped. This plugin lets you ask Claude for your AI Recap, or run `/ai-recap:recap`, and it opens the recap as a web page.

AI Recap reads the logs that Claude Code, Codex, Cursor, Copilot and a dozen other coding agents already keep on your computer. It runs locally, opens those logs read-only and uploads nothing. Claude sees only the line per tool with session and prompt counts, never the page or your prompts.

## Before you use it

The plugin runs the `ai-recap` command, so install AI Recap first by following the [install steps](https://github.com/Reubencfernandes/ai-recap#quick-start). It needs Python 3.8 or newer.

## Using it

- `/ai-recap:recap` for this year
- `/ai-recap:recap --all` for everything on disk, or `--days 90` for the last 90 days
- `/ai-recap:recap --demo` to see a sample with made-up data

For the full tap-through recap in your terminal, run `ai-recap` there.

More: https://github.com/Reubencfernandes/ai-recap
