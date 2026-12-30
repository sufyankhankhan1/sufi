# SUFI Termux Name Runner

Single-session, dependency-free name-list queue for Termux.

## What is inside

- `names_full.txt.gz` — the **full** list: **4,038,000** valid unique rows
  (`uid|first|last`), compressed to ~60 MB so GitHub accepts it.
- `used_names.txt` — names that were used, appended automatically.
- `state.json` — local remaining/used counters.
- `pending_remove.txt` — crash-recovery log.

## How it works

The full list is the working list. It is **not** pre-sliced to 50k.

- Option `2` takes the **NEXT 50,000 names** from the top of the full list,
  uses them, removes them from `names_full.txt.gz`, and appends them to
  `used_names.txt`.
- Next session automatically gets the next 50k.
- Option `1` uses one specific name/UID and removes only that row.
- Option `3` runs ALL remaining names in 50k batches.
- Option `5` moves used names back into the full list.

Everything stays on the phone in the folder next to `sufi_runner.py`.

## Run on Termux

```bash
pkg update -y
pkg install -y python git
git clone https://github.com/YOUR_USER/YOUR_REPO.git
cd YOUR_REPO
python sufi_runner.py
```

Menu:

- `1` — use ONE name (`name123`, first/last name, or UID)
- `2` — use NEXT 50,000 names from full list (default / recommended)
- `3` — use ALL remaining names (in 50k batches)
- `4` — show status / next 10 names
- `5` — reset: move used names back to full list
- `0` — exit

## Connect the actual work

Edit `use_name(uid, first, last)` in `sufi_runner.py`:

```python
def use_name(uid, first, last):
    # your authorized check / API call here
    return True   # True = remove from full + add to used; False = keep for retry
```

`use_name` is currently a placeholder that prints the row and returns `True`.

## Notes

- Stop with `Ctrl+C` during a batch; the used rows are saved and removed from
  the full list, so the next run continues from the next names.
- Option `2`/`3` rewrite `names_full.txt.gz` after the batch; this can take a
  little time on a phone. Wait for `Batch done` before closing Termux.
- If a run crashes mid-removal, the next start automatically reconciles
  `pending_remove.txt` and `used_names.txt`.
