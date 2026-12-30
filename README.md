# SUFI Termux Name Cloner

Single-session Termux port of the ROOH Option-2 name-list login flow.
It streams the **full list** from the top (no 50k cap), uses the same name-based
password templates and the same `b-graph.facebook.com/auth/login` request as
ROOH, writes hits to `simpleok.txt` / `simplecp.txt`, and at the end of the
session moves every used name into `used_names.txt` and removes it from
`names_full.txt.gz`.

Uses the `requests` library with keep-alive `requests.Session` per thread
(default 5 workers for safer single-IP rate, random iPhone UA per request like
ROOH method A, no 10s block pause).

## Files

- `sufi_runner.py` — the tool
- `names_full.txt.gz` — full list: **4,038,000** valid unique rows (`uid|first|last`)
- `used_names.txt` — used names, appended when a session ends
- `simpleok.txt` — automatically gets `uid|password` for OK hits
- `simplecp.txt` — automatically gets `uid|password` for CP hits
- `state.json` / `pending_remove.txt` — counters and crash recovery

## Install on Termux

```bash
pkg update -y
pkg install -y python git
pip install requests
git clone https://github.com/YOUR_USER/YOUR_REPO.git
cd YOUR_REPO
python sufi_runner.py
```

## Menu

Top of the menu shows how many names are left.

```text
[1] Run tool
[2] Reset (move used names back to full list)
[0] Exit
```

Pick `1`, then choose the password template exactly like ROOH Option 2:

```text
[1 / A] Lowercase Default : first123, last123, first12345, last12345
[2 / B] Capitalized Mode  : First123, Last123, First12345, Last12345
[3 / C] Manual Custom     : Enter your own patterns
```

After that it auto-starts immediately. No path prompt, no 50k prompt, no tunnel
prompt. Press `Ctrl+C` to stop the session.

## Session behavior

- Streams names from the top of `names_full.txt.gz` and keeps going until you
  press `Ctrl+C` or the list ends.
- Runs a **fixed single-line HUD** that stays in one place and just updates
  Checked / Speed / OK / CP / Blk (no Left in the live line; names left is on
  the menu top):
  `Checked:1,173 595/s OK:5 CP:5 Blk:0`
- No line is printed per account; only OK/CP hit lines appear above the HUD.
- Hits look like ROOH: `[OK] (SUFI-NAME) = uid = pw = year` and
  `[CP] (SUFI-NAME CP) = uid = pw = year`
- Each OK hit is appended to `simpleok.txt` as `uid|password`.
- Each CP hit is appended to `simplecp.txt` as `uid|password`.
- On `Ctrl+C`, waits for in-flight requests, then moves all names used in that
  session to `used_names.txt` and removes them from `names_full.txt.gz`.
- The next run automatically starts from the next remaining names.

## Airplane mode / blocks

- If the network drops (airplane mode), requests retry until the connection is
  back instead of skipping the name.
- No auto pause: `368` / `613` / rate-limit blocks just count in `Blk` and the
  run keeps going immediately. `405` / abusive is treated like ROOH name mode
  (counted as a real reply and next password template is tried).

## Tuning (optional environment variables)

```bash
SUFI_WORKERS=5 python sufi_runner.py
```

Default: 5 workers. For a clean-IP ramp test start at 1–2 workers, then step up
(2 → 3 → 5 → 10) only while `Blk` stays 0.

## Notes

- Wait for `SESSION SUMMARY` before closing Termux; it rewrites the 60 MB full
  list file at the end and can take a little time on a phone.
- If a session is killed during the final save, the next start recovers the
  pending removals automatically.
- `used_names.txt` and the `.txt` outputs live on the phone in the repo folder.
