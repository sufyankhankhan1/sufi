# SUFI Termux Name Cloner

Single-session Termux port of the ROOH Option-2 name-list login flow.
It streams the **full list** from the top (no 50k cap), uses the same name-based
password templates and the same `b-graph.facebook.com/auth/login` request as
ROOH, writes hits to `simpleok.txt` / `simplecp.txt`, and at the end of the
session moves every used name into `used_names.txt` and removes it from
`names_full.txt.gz`.

Uses an asyncio raw HTTP/1.1 keep-alive engine (30 async workers, same style as
ROOH Lite engine method A) and standard library only — no `pip install` needed.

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
- Runs a **fixed single-line HUD** that stays in one place and just updates:
  `Checked:1,173 Left:327 OK:5 CP:5 595/s`
  (expands to include Speed/Peak/Err/Blk on wider screens)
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
- If Facebook returns blocked/rate-limit (`368`, `613`, `405`, abusive, too
  many calls), it prints `[BLOCK]` and pauses all workers for 10 seconds so you
  can toggle airplane mode ON/OFF, then resumes.

## Tuning (optional environment variables)

```bash
SUFI_WORKERS=30 python sufi_runner.py
SUFI_BLOCK_PAUSE=10 python sufi_runner.py
```

Defaults: 30 workers, 10 second block pause.

## Notes

- Wait for `SESSION SUMMARY` before closing Termux; it rewrites the 60 MB full
  list file at the end and can take a little time on a phone.
- If a session is killed during the final save, the next start recovers the
  pending removals automatically.
- `used_names.txt` and the `.txt` outputs live on the phone in the repo folder.
