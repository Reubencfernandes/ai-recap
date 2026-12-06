# AI Recap

**Your year of AI coding, wrapped.** AI Recap reads the logs that Claude Code, Codex, Cursor, Copilot and a dozen other coding agents already keep on your computer, and turns them into a tap-through year-in-review story, plus a poster you can share.

![The opening card](docs/intro.png)

- **Runs in your terminal**, or as a web page if you prefer.
- **Runs locally.** It opens your tools' logs read-only and uploads nothing.
- **Zero dependencies.** Standard library only. Python 3.8+ on Windows, macOS or Linux.
- **Works across devices.** Export a snapshot on your laptop and merge it on your desktop.

## Quick start

```bash
pip install -U ai-recap
ai-recap
```

That's it: your recap plays right there in the terminal. `-U` makes sure you get the newest version, not an old one you installed before.

**Prefer the web page?**

```bash
ai-recap --web
```

This opens the same recap in your browser, where you can also save the poster.

| Command | What you get |
|---|---|
| `ai-recap` | The recap in your terminal (the default) |
| `ai-recap --web` | The recap as a web page in your browser |
| `ai-recap --demo` | Either one with made-up sample data, to see it before using your own (`ai-recap --demo --web` for the page) |

Either way, the web page is also saved to `.ai-recap/recap.html` in your home folder.

### In Claude Code

AI Recap is also a Claude Code plugin. Inside Claude Code, run:

```
/plugin install ai-recap --marketplace Reubencfernandes/ai-recap
```

On Claude Code older than 2.1.275, add the marketplace first: `/plugin marketplace add Reubencfernandes/ai-recap`, then `/plugin install ai-recap@ai-recap`.

Then type `/ai-recap:recap`, or just ask Claude for your AI recap. The plugin brings its own copy of AI Recap, so it only needs Python 3.8 or newer. It takes the same options, such as `/ai-recap:recap --all` or `/ai-recap:recap --demo`.

Claude Code's shell isn't an interactive terminal, so the plugin opens the web page. Claude sees only the line per tool with session and prompt counts. It doesn't read the page or your prompts. For the tap-through version in your terminal, run `ai-recap` there.

### On a Mac

Macs block `pip install` into the system's Python, so use **pipx**, which gives `ai-recap` its own space. Open the Terminal app (or iTerm2) and run:

```bash
brew install pipx        # needs Homebrew: https://brew.sh
pipx ensurepath          # then close and reopen Terminal
pipx install ai-recap
ai-recap
```

Just like on Windows and Linux, `ai-recap` plays the recap right there in the terminal, and `ai-recap --web` opens the web page instead. To update later: `pipx upgrade ai-recap`.

No Homebrew? Use Apple's Python instead: `python3 -m pip install --user -U ai-recap`. If `ai-recap` then says "command not found", run it as `~/Library/Python/3.*/bin/ai-recap`, or add that folder to your PATH.

For the best colors, use iTerm2, Ghostty or another terminal with 24-bit color. Apple's Terminal app works too, with slightly fewer colors.

**Without installing:** clone the repo and run the file directly. It takes the same options.

```bash
git clone https://github.com/Reubencfernandes/ai-recap.git
cd ai-recap
python ai_recap.py            # macOS/Linux: python3 ai_recap.py
```

### Using the terminal recap

The same recap as the web page, drawn with colored block pixels: every card, the tool, time and energy details, the gradients, the stars and the pixel art. The backgrounds keep moving, like the page's.

- **Move:** ↑ ↓, Space, Page Up/Down or the mouse wheel
- **Pick and open:** ← → picks a tool or an hour, Enter opens its details, Esc closes them
- **Save the poster:** press `s` on the pixel-art card, or pick **Save poster** on the last card. It's saved as a PNG in your Downloads folder.
- **Open the web page:** `w`
- **Quit:** `q`

The window needs to be at least 50 columns by 16 rows, and bigger windows get bigger type and art. Use a terminal with 24-bit color, such as Windows Terminal, iTerm2 or most Linux terminals; set `AI_RECAP_COLORS=256` for one without. If it isn't running in an interactive terminal (for example, when its output is piped), it opens the web page instead.

## What's inside

The recap is a page of full-screen cards you scroll through. Each scroll, ↑ ↓ press, trackpad flick or swipe glides smoothly to the next card, and quick presses chain together. You can also jump from the progress bar at the top. As you scroll, the leaving card shrinks and fades while the next one's headline wipes up and its charts grow in, and on wide screens the flat pastel cards get giant outlined words drifting past in the margins. The gradient cards are left clean. Each card has its own animated background:

- **liquid gradients:** they move faster and wilder the more you used AI
- **a thermal heat map** for your hours
- **a pixel-staircase frame** in your top tool's colors
- **a night sky** with twinkling sparkles for your streak and personality
- **electric arcs** behind the energy your tokens used
- **your prompt count** stacked in sliding colored bands
- **neon squiggles** for your words
- **starbursts** around the summary
- **flat pastels** for the rest

It works the same on a phone.

**It opens on your title:** AI Recap and the year, with how many tools, prompts and active days it covers. Tap any tool in the lineup to open its details: prompts, sessions, hours, tokens, go-to model, top project, peak hour, busiest day, and tokens by model.

**Tap your time for the detail:** the hours number opens a breakdown of your usage time, with hours by tool, a 24-hour chart split by tool, the week, and your longest session. On the peak-hour card, tap any hour to see which tools you used then.

<p>
  <img src="docs/card-stack.png" width="160" alt="Prompts as a number stack">
  <img src="docs/card-tokens.png" width="160" alt="Tokens by model">
  <img src="docs/card-energy.png" width="160" alt="Energy used, over electric arcs">
  <img src="docs/card-stars.png" width="160" alt="Streak under a night sky">
  <img src="docs/card-tool.png" width="160" alt="A tool's details">
  <img src="docs/card-summary.png" width="160" alt="Summary with starbursts">
</p>

**The cards cover:**

- prompts, sessions and active hours
- your lineup of tools and devices
- a calendar colored by each day's top tool
- your peak hour, busiest weekday and longest streak
- tokens processed, all time, and which models consumed them, with how many of them were from this period
- the energy behind them: an estimate of the electricity and GPU-hours your tokens took, in phone charges, km in an electric car and kettles boiled. Tap it for the breakdown by kind of token and by tool, plus CO₂, cooling water and how it's worked out
- what your agents did: lines written, edits, file reads, shell commands and your go-to command
- the words you use most
- a coding personality
- "Your year in pixels", dithered art drawn from your usage. Each tool is a stroke: thicker for more use, longer the longer it stayed in your rotation, placed left to right by when you used it and top to bottom by time of day, tilted up if your use grew and curlier if you used it at all hours. Heavier years glitter more.

**Save art / Save poster** draws a 1080×1920 image you can post. It has your pixel art, your prompts, active hours, all-time tokens and energy, and the model that used the most tokens. It's drawn on a canvas in your browser, with no upload and no third-party script.

<img src="docs/poster.png" width="360" alt="The shareable poster">

## Supported tools

| Tool | Where it reads from | Status |
|---|---|---|
| Claude Code | `~/.claude/projects/**/*.jsonl`, plus `~/.claude/history.jsonl` and `stats-cache.json` for older use | ✅ tested |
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
| Trae | `Trae/User/workspaceStorage/*/state.vscdb` | ✅ tested (no tokens) |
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
ai-recap [--web] [--year 2025 | --days 90 | --all]
         [--merge FILE ...] [--export FILE] [--device NAME]
         [--scan DIR ...] [--out recap.html] [--json stats.json]
         [--demo] [--no-open]
```

- `--web` opens the web page instead of the terminal recap. Add `--no-open` to only save it.
- The default period is the current calendar year.
- `python ai_recap.py` takes the same options.

## Privacy

- Databases are opened with SQLite's read-only mode. Nothing is modified.
- The generated page contains project names, your longest session's title, the words you use most and usage stats. It does **not** contain your prompts. Snapshots *do* include prompt text, so the words can be recounted when merging. Treat snapshots like private files.
- `recap.html`, snapshots and stats files are in `.gitignore`.
- The page loads fonts from Google Fonts. Everything else, including tool logos and the poster renderer, is inside the file.

## How numbers are counted

- **Prompts** are messages you typed. Tool results, background notifications, automation heartbeats and auto-review threads are excluded.
- **Active hours** add up the time between events in a session, but count at most 10 minutes for any single gap, so a session left open overnight doesn't count as hours of work.
- **Models** are ranked by how many of your prompts each one answered.
- **Tokens** include cache reads, so they are large. That's how much context your agents actually processed. Each tool's tokens are credited to the model that used them. Claude Code and Gemini CLI log this per reply, while Codex, OpenCode and Crush log it per session. Cline-style extensions don't record the model, so their tokens show as "Model not recorded". Cursor, Copilot, Kiro and Trae don't log tokens at all.
- **All-time tokens** count every token your tools have logged, from any date, so the tokens card, the summary and the poster show your lifetime total. The tokens card also says how many were from this period. The energy card and each tool's details use this period's tokens.
- **Older Claude Code use:** Claude Code deletes its transcripts after 30 days, but keeps every prompt in `~/.claude/history.jsonl` and its all-time token totals per model in `~/.claude/stats-cache.json`. AI Recap reads both, so prompts from before the last 30 days still count. Those prompts are grouped into sessions by project, with a new session after a 2-hour break.

### Energy

Labs don't publish how much electricity a token takes, so the energy card is a ballpark. Each kind of token gets a rate, in Wh per million tokens:

| Fresh input | Output (reasoning included) | Cache read | Cache write | Logged as one total |
|---|---|---|---|---|
| 390 | 1,950 | 39 | 490 | 60 |

- **Where the rates come from:** they follow [Simon P. Couch's estimate for coding agents](https://simonpcouch.com/blog/2026-01-20-cc-impact/). It starts from [Epoch AI's](https://epoch.ai/gradient-updates/how-much-energy-does-chatgpt-use) figure for a long (100k-token) query and splits it in the 1 : 5 : 0.1 : 1.25 ratio of API prices for input, output, cache reads and cache writes.
- **Why cache reads still add up:** agents re-read their whole context on every step, so cache reads are most of an agent's tokens even though each one is cheap.
- **Tools that log one total:** Codex logs a single total and Crush doesn't record caching. Their tokens get a typical agent mix of 60 Wh per million. For comparison, Claude Code logs work out to about 52, and Couch's median session to about 69.
- **The range:** with shorter contexts the rates are about half, and the sheet shows that range.
- **The comparisons:** a GPU-hour is a busy datacenter GPU drawing about 1 kW with its share of the server. CO₂ uses a world-average grid of about 470 g per kWh ([Ember](https://ember-energy.org/latest-insights/global-electricity-review-2025/)). Cooling water is about 1.1 L per kWh, from [Google's Gemini measurements](https://arxiv.org/abs/2508.15734). A typical chatbot question is about 0.3 Wh.
- **What's not counted:** training the models, your own computer and the network.

The rates are in `WH_PER_MTOK` in `ai_recap.py` if you want to plug in your own.

## Project layout

| File | What it does |
|---|---|
| `ai_recap.py` | Finds and reads each tool's logs, computes the stats, and writes the page |
| `template.html` | The page shell and shared helpers |
| `story.js`, `story.css` | The recap itself: the cards and player, the WebGL gradient, the pixel-art generator and the poster |
| `logos.svg` | The tool logos as one SVG sprite |
| `scripts/build_logos.py` | Rebuilds `logos.svg` from a pinned release of the logo set, keeping only safe drawing elements |
| `.claude-plugin/`, `skills/recap/` | The Claude Code plugin marketplace, its icon (drawn by `scripts/make_icon.py`) and the `/ai-recap:recap` skill. Bump `version` in `plugin.json` with each release so installed plugins update |
| `plugin/` | The Markdown-only version submitted to Claude's plugin directory, which accepts no scripts from unverified publishers. Its skill runs the installed `ai-recap` command |

`ai_recap.py` inlines `logos.svg`, `story.css`, `story.js` and your stats into `template.html`, so the result is a single file you can open or share, even offline.

## Adding a tool

Each tool is one `collect_<name>(win)` function in `ai_recap.py` that returns a `Tool`. Call `t.prompt(session_id, ts, text, model)` for each thing you typed, `t.session(session_id, ts, project, title)` for any other activity, and count `t.actions`, `t.tokens` and so on. Then add it to `TOOL_META` and `COLLECTORS`. To give it a logo, add the tool's [LobeHub icon](https://lobehub.com/icons) slug to `LOGOS` in `scripts/build_logos.py` and run `python scripts/build_logos.py`. Pull requests are welcome.

## Credits

Tool logos come from [LobeHub Icons](https://github.com/lobehub/lobe-icons) (MIT). Continue, Aider and Crush aren't in that set, and Trae hasn't been added yet, so they get letter tiles. All product names and logos are trademarks of their respective owners. They're used here only to label your own usage of each tool. AI Recap isn't affiliated with any of them.

## License

MIT
