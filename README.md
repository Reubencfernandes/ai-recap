# AI Recap

**Your year of AI coding, wrapped.** AI Recap reads the logs that Claude Code, Codex, Cursor, Copilot and a dozen other coding agents already keep on your computer, and turns them into a scrollable, shareable year-in-review page.

![Intro slide](docs/intro.png)

- **Runs locally.** It opens your tools' logs read-only, writes one HTML file, and uploads nothing.
- **Zero dependencies.** One Python file, standard library only. Python 3.8+ on Windows, macOS or Linux.
- **Works across devices.** Export a snapshot on your laptop and merge it on your desktop.

## Quick start

```bash
git clone https://github.com/Reubencfernandes/ai-recap.git
cd ai-recap
python ai_recap.py            # macOS/Linux: python3 ai_recap.py
```

Your recap opens in the browser. To see what it looks like before running it on your own data:

```bash
python ai_recap.py --demo
```

## What's inside

The whole recap looks like a poster: flat pastel sections alternate with live fluid gradients, the type is big and black, and panels are white with hard shadows. The gradients move faster and wilder the more you used AI (Base, Push or All-Out).

**The opening:** an arc of glowing app-icon tiles with each tool's real logo, your most-used tool at the top. Tap a logo to swing it to the top. The background takes on that tool's colors, and you see its story: prompts, sessions, hours, go-to model, top project, peak hour and busiest day.

**Story mode:** a tap-through recap in vertical cards, like a year-end story. Tap or use the arrow keys to move, hold or press space to pause, and Esc to close. "Your year in pixels" draws dithered art from your numbers that you can save as a PNG. The last card is a summary you can share.

<p>
  <img src="docs/story-prompts.png" width="190" alt="Prompts card">
  <img src="docs/story-intensity.png" width="190" alt="Intensity card">
  <img src="docs/story-lineup.png" width="190" alt="Lineup card">
  <img src="docs/story-pixels.png" width="190" alt="Pixel art card">
  <img src="docs/story-summary.png" width="190" alt="Summary card">
</p>

**The full breakdown:** scroll down for the detailed sections.

| | |
|---|---|
| ![Lineup](docs/lineup.png) | ![Calendar](docs/calendar.png) |
| ![Clock](docs/clock.png) | ![Intensity](docs/intensity.png) |
| ![Pixel art](docs/pixels.png) | ![Share card](docs/card.png) |

Your recap covers:

- prompts, sessions and active hours
- your lineup of tools and a per-device breakdown
- a calendar heatmap colored by your top tool each day
- your longest streak, peak hour and busiest weekday
- tokens processed and API-equivalent cost
- a ranking of the models you used
- what your agents did: edits, file reads, shell commands and your go-to command
- top projects
- the words you use most, and how often you say please
- a coding personality
- a share card you can save as a PNG

## Supported tools

| Tool | Where it reads from | Status |
|---|---|---|
| Claude Code | `~/.claude/projects/**/*.jsonl` | ✅ tested |
| Codex (CLI, IDE, app) | `~/.codex/state_*.sqlite`, `thread_history_*.sqlite` | ✅ tested |
| Cursor | `Cursor/User/globalStorage/state.vscdb` | ✅ tested |
| GitHub Copilot Chat (VS Code) | `Code/User/workspaceStorage/*/chatSessions` | ✅ tested |
| OpenCode | `~/.local/share/opencode/opencode.db` (and the older JSON storage) | ✅ tested |
| Kiro | `Kiro/User/globalStorage/kiro.kiroagent` | ✅ tested |
| Gemini CLI | `~/.gemini/tmp/*/logs.json`, `chats/*.json` | ✅ tested |
| Antigravity | `~/.gemini/antigravity/brain` | ✅ tested (sessions only) |
| Cline, Roo Code, Kilo Code | `<editor>/User/globalStorage/<extension>/tasks` in VS Code, Cursor, Windsurf and other forks | 🧪 untested |
| Qwen Code | `~/.qwen/tmp` (Gemini CLI format) | 🧪 untested |
| Continue | `~/.continue/sessions` | 🧪 untested |
| Aider | `.aider.input.history` in your project folders | 🧪 untested |
| Crush | `.crush/crush.db` in your project folders | 🧪 untested |
| Windsurf | `~/.codeium/windsurf/cascade` | 🧪 untested (sessions only) |
| Grok CLI, Goose, Amp, Copilot CLI | their session folders, read with a generic chat-log parser | 🧪 untested |

**Tested** means the parser was checked against real logs. **Untested** parsers follow each tool's known storage format but haven't been run on real data yet. If one misses your data, please open an issue with the folder layout (not the contents).

Aider and Crush keep logs inside each project, so AI Recap checks every folder your other tools worked in, plus common code folders. To search somewhere else, add `--scan ~/work ~/side-projects`.

## Combine multiple computers

On each extra machine:

```bash
python3 ai_recap.py --export macbook.snapshot.json
```

Copy the snapshot to your main computer (AirDrop, USB or cloud drive), then:

```bash
python ai_recap.py --merge macbook.snapshot.json
```

You can merge as many snapshots as you like. Each one becomes a device in the recap. Name machines with `--device "Work laptop"`.

## Options

```
python ai_recap.py [--year 2025 | --days 90 | --all]
                   [--merge FILE ...] [--export FILE] [--device NAME]
                   [--scan DIR ...] [--out recap.html] [--json stats.json]
                   [--demo] [--no-open]
```

The default period is the current calendar year.

## Privacy

- Databases are opened with SQLite's read-only mode. Nothing is modified.
- The generated page contains project names, your longest session's title, the words you use most and usage stats. It does **not** contain your prompts. Snapshots *do* include prompt text, so the words can be recounted when merging. Treat snapshots like private files.
- `recap.html`, snapshots and stats files are in `.gitignore`.
- The page loads fonts from Google Fonts. "Save image" loads html2canvas from cdnjs when you click it. Tool logos are bundled into the page.

## How numbers are counted

- **Prompts** are messages you typed. Tool results, background notifications, automation heartbeats and auto-review threads are excluded.
- **Active hours** add up the time between events in a session, but count at most 10 minutes for any single gap, so a session left open overnight doesn't count as hours of work.
- **Models** are ranked by how many of your prompts each one answered.
- **Tokens** include cache reads, so they are large. That's how much context your agents actually processed.

## Project layout

| File | What it does |
|---|---|
| `ai_recap.py` | Finds and reads each tool's logs, computes the stats, and writes the page |
| `template.html` | The page: the logo arc and the scrolling sections |
| `story.js`, `story.css` | Story mode, plus the shared visuals: the WebGL gradient, the pixel-art generator and the summary card |
| `logos.svg` | The tool logos as one SVG sprite |
| `scripts/build_logos.py` | Rebuilds `logos.svg` from a pinned release of the logo set, keeping only safe drawing elements |

`ai_recap.py` inlines `logos.svg`, `story.css`, `story.js` and your stats into `template.html`, so the result is a single file you can open or share, even offline.

## Adding a tool

Each tool is one `collect_<name>(win)` function in `ai_recap.py` that returns a `Tool`. Call `t.prompt(session_id, ts, text, model)` for each thing you typed, `t.session(session_id, ts, project, title)` for any other activity, and count `t.actions`, `t.tokens` and so on. Then add it to `TOOL_META` and `COLLECTORS`. To give it a logo, add the tool's [LobeHub icon](https://lobehub.com/icons) slug to `LOGOS` in `scripts/build_logos.py` and run `python scripts/build_logos.py`. Pull requests are welcome.

## Credits

Tool logos come from [LobeHub Icons](https://github.com/lobehub/lobe-icons) (MIT). Continue, Aider and Crush aren't in that set, so they get letter tiles. All product names and logos are trademarks of their respective owners. They're used here only to label your own usage of each tool. AI Recap isn't affiliated with any of them.

## License

MIT
