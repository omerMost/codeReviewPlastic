# Plastic AI Review

An AI-powered code review tool for Plastic SCM. Select a workspace and changeset range, pick one or more AI agents, and get a full code review written directly to your output folder — no manual steps.

## What it does

1. Select a Plastic SCM workspace and a start/end changeset.
2. Optionally add review notes (what changed, areas to focus on).
3. Select one or more AI tools to run the review (Claude, Codex, Gemini).
4. The tool copies the repo, generates a diff, writes the AI instructions, and runs each agent independently.
5. Each agent produces its own `PRD-<Agent>.md` review file.

## Requirements

- Python 3.x
- Plastic SCM CLI (`cm`) available on `PATH`
- A diff tool for Plastic `cm patch`
  - Preferred: bundled `diff.exe` inside the packaged `.exe`
  - Fallback: Git for Windows installed, which provides `diff.exe`
  - Default location: `C:\Program Files\Git\usr\bin\diff.exe`
  - If missing at runtime, the app offers to install Git with `winget`
- Ripgrep (`rg`) is optional but recommended for faster Claude/Gemini repository searches
- At least one AI CLI tool installed and on `PATH` (optional — the tool works in export-only mode without them):
  - [Claude Code](https://claude.ai/code) — `claude`
  - [OpenAI Codex CLI](https://github.com/openai/codex) — `codex`
  - [Gemini CLI](https://github.com/google-gemini/gemini-cli) — `gemini`

## Run

```powershell
python plastic_tool.py
```

Or double-click `run_plastic_tool.pyw` on Windows.

## Build Windows EXE

Install build dependencies once:

```powershell
pip install pyinstaller pillow
```

One-command build:

```powershell
.\build.ps1
```

Or directly:

```powershell
python build_windows_app.py
```

Output: `dist\PlasticAIReview.exe`

The build script automatically:
- Converts `image.png` to `image.ico`
- Bundles `diff.exe` from the repo root or Git if found (users without Git can still run the packaged exe)
- Stamps the version date into the exe name and window title

## Install Or Update Local EXE

For day-to-day development, `run_plastic_tool.bat` still launches the Python source directly.

For the installed EXE workflow, use:

```powershell
.\update_installed_app.bat
```

That script:

- rebuilds `dist\PlasticAIReview.exe`
- installs it to `installed\PlasticAIReview.exe` inside this repo folder
- preserves the installed `plastic_tool_config.json`
- recreates Start Menu and Desktop shortcuts that always point to the installed EXE

After code changes, run `update_installed_app.bat` again. The shortcuts do not need to change.

To launch the repo-local installed EXE directly:

```bat
run_installed_app.bat
```

To build, install, and launch immediately:

```powershell
.\update_installed_app.bat -Launch
```

## Runtime Setup

The app shows a **Setup Status** panel for:

- Plastic CLI (`cm`)
- Diff tool (`diff.exe`)
- Ripgrep (`rg`)

`RUN AI CODE REVIEW` is blocked if Plastic CLI or diff support is missing. If `diff.exe` is missing, the app can:

- install Git for Windows with `winget install --id Git.Git -e --source winget`
- open the Git for Windows download page
- cancel the run without creating a broken package

## How To Use

1. **Select workspace** — click Browse and pick your Plastic SCM workspace folder.
2. **Select changesets** — choose start and end changesets using the filtered dropdowns. Type to search.
3. **Add notes** (optional) — describe what changed or which areas the AI should focus on.
4. **Select AI tools** — check one or more agents. The tool shows which agents are installed on your machine.
5. **Click Run** — the tool copies the repo, generates the diff, writes instructions, and runs each agent.
6. **Check output** — the destination folder is created automatically inside the folder you pick. If a folder with the same name already exists, a counter suffix is appended (`_1`, `_2`, …).

## Output structure

```
<destination-folder>\
  MyRepo_cs1234_to_cs1250\
    MyRepo\                        ← single-agent/export-only repo copy
    MyRepo_Claude\                 ← isolated Claude repo copy when multiple agents run
    MyRepo_Codex\                  ← isolated Codex repo copy when multiple agents run
    Changes_cs1234_to_cs1250.diff
    AI_markdown.md                 ← review instructions
    PRD-Claude.md                  ← review from Claude (if selected)
    PRD-Codex.md                   ← review from Codex (if selected)
    PRD-Gemini.md                  ← review from Gemini (if selected)
    Log-Claude.md                  ← raw Claude run log (if selected)
    Log-Codex.md                   ← raw Codex run log (if selected)
    Log-Gemini.md                  ← raw Gemini run log (if selected)
    PRD.md                         ← placeholder only (if no agents selected)
```

## Notes

- The repo copy skips `.plastic`, `.git`, `obj`, and `bin` folders.
- After selected AI agents finish, generated repo copies are deleted automatically unless **Keep copied repo for debugging** is checked. Repo copies are kept automatically when an agent fails or is canceled so the failure can be debugged.
- When multiple AI agents are selected, each agent gets its own isolated repo copy and all selected agents run at the same time.
- During a run, **Cancel Run** stops all active AI agent processes. The small **Stop** button beside each output terminal stops only that one AI tool.
- If no AI tools are selected, the package is exported without running any review (useful for manual review).
- The live output from each agent streams into the Review Output panel at the bottom of the app window.
