# AGENTS.md

Instructions for AI coding agents working in `windowcon`.

## Environment
- OS: Windows 11 (PowerShell 5.1 shell; do not assume bash syntax or `&&` in PS 5.1).
- Hardware constraint: laptop GPU (RTX 3050 6GB) — keep wallpaper/widget defaults lightweight and battery-aware.

## Working Rules
- Read [PROJECT.md](./PROJECT.md) and [DECISIONS.md](./DECISIONS.md) before making architectural changes.
- Log non-trivial decisions in `DECISIONS.md`.
- Do not push to GitHub, modify global system configs, or install global tools without explicit user approval.
- One module/checkpoint at a time; verify each step before expanding scope.
- Do not copy proprietary code or assets. Use `reverse-engineer-anything` only for lawful analysis and interoperability/behavior understanding.
- Distinguish verified runtime tests from unverified code/agent-reported checks.

## Repo Skills
- `.agents/skills/reverse-engineer-anything` — pulled from `morluto/rea`.
