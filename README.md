# elegoo-print-history

Saves the print history that Elegoo's Centauri Carbon and Centauri Carbon 2 keep on the printer to a JSON file: every
print the printer still remembers, with file name, start, end and whether it finished.

It talks to the printers over your local network, without Elegoo's cloud, and it only reads: nothing on the printer is
changed or deleted.

## Use

You need [uv](https://docs.astral.sh/uv/); it fetches Python and the two libraries by itself.

```bash
uv run printer_history.py --cc1 192.0.2.10 --cc2 192.0.2.11
```

Put in your printers' addresses, or leave out the printer you don't have. For a Carbon 2 the script asks for the access
code shown on the printer's screen (Settings > Network); leave it empty if there is none.

The result is `printer-history-<date>.json` in the current folder. `--out <file>` picks another name; an existing file is
never overwritten.

## The file

```json
{
  "format": "printer-history",
  "version": 1,
  "printers": [
    {
      "name": "Elegoo Centauri Carbon 2",
      "printer_id": "elegoo-centauricarbon2",
      "prints": [
        {
          "id": "…",
          "file": "bracket.gcode",
          "started": 1790000000,
          "ended": 1790003600,
          "complete": true,
          "raw": {}
        }
      ]
    }
  ]
}
```

- `started` and `ended` are Unix times from the printer's own clock, `0` if it gave none. If that clock is wrong, so are they.
- `complete` is `false` for prints that were stopped, failed or are still running.
- `raw` is the printer's answer for that print, unchanged.

The file names tell what you printed, so look through the file before you share it.

## When it doesn't work

| Message | Meaning |
| --- | --- |
| `timed out`, `refused` | No connection. Check the address; close the slicer and the printer's web page, which may use up its connections. |
| `didn't answer command 1` | The Carbon answers in a way this script doesn't know. |
| `didn't answer command 320` or `321` | The Carbon is connected but doesn't give out its history. Try again when it isn't printing. |
| `refused the connection` | The Carbon 2 didn't accept the access code. |

If one printer fails, the other one's history is still saved.

## Tested

- **Centauri Carbon 2**: with a real printer.
- **Centauri Carbon**: only against a stand-in so far. Reports are welcome.

The tests need no printer:

```bash
uv run --no-project --with websockets==17.4 --with paho-mqtt==2.2.0 python tests/test_printer_history.py Cc1
uv run --no-project --with websockets==15.0.1 --with paho-mqtt==2.2.0 --with amqtt==0.11.3 python tests/test_printer_history.py Cc2
```

## Thanks

The protocols aren't officially documented for this use. The Carbon 2 part follows the
[protocol notes](https://github.com/danielcherubini/elegoo-homeassistant/blob/main/docs/CC2_PROTOCOL.md) of the
elegoo-homeassistant project.

This is an independent project, not affiliated with Elegoo. [MIT license](LICENSE).

Made with 💚 by [Jani](https://jnnkls.dev) & Claude 🤖
