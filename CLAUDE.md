# elegoo-print-history

Saves the print history of Elegoo's Centauri Carbon (SDCP over WebSocket) and Carbon 2 (MQTT) to a JSON file. Read-only.

## Commands

- Run: `uv run printer_history.py --cc1 <address> --cc2 <address>`
- Tests: the two commands under "Tested" in `README.md` (they need different websockets versions)
- All gates at once: `wizard check --all`

## Architecture

`printer_history.py` is the whole program; its dependencies are pinned in the script header. `read_cc1` and `read_cc2`
each return a list of `entry()` dicts, `main` writes them to one file. The file format is read by other tools: raise
`version` when it changes. The tests talk to stand-ins that speak the printers' protocols.

## Status (2027-01-01)

- Works with a real Carbon 2. The Carbon is only tested against the stand-in.
- MIT license. Releases through release-please.

## Pitfalls
- Never read or write `.env*`, keys or `~/.ssh`; use the Secret Provider's run command (`wizard doctor` shows it; default `op run --`).
- Conventional Commits, English, signed, with `Co-Authored-By:` trailer.
- Same mistake twice: add a check (`rules/`, test), not another line here.

## Docs
- Specs: `docs/specs/`
- Decisions: `docs/decisions/`
