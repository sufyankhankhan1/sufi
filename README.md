# SUFI Termux Name Runner

Single-session, dependency-free name-list queue for Termux.

It does **not** need a server, database, or extra packages. Everything stays in
two local files next to `sufi_runner.py`:

- `names_50k.txt` — remaining names (`uid|first|last`)
- `used_names.txt` — names already used, appended automatically

When a name is used it is removed from `names_50k.txt` and added to
`used_names.txt` on the phone itself.

## Run on Termux

```bash
pkg update -y
pkg install -y python git
git clone https://github.com/YOUR_USER/YOUR_REPO.git
cd YOUR_REPO
python sufi_runner.py
```

Menu:

- `1` — use ONE name (type `name123`, a first/last name, or a UID)
- `2` — use ALL remaining names
- `3` — show status and samples
- `4` — reset: move used names back into `names_50k.txt`
- `0` — exit

## Connect the actual work

Open `sufi_runner.py` and edit `use_name(uid, first, last)`:

```python
def use_name(uid, first, last):
    # your authorized check / API call here
    return True   # True = move to used_names.txt, False = keep for retry
```

`use_name` is currently a placeholder that prints the row and returns `True`.

## Notes

- Stop with `Ctrl+C` during option `2`; progress is saved.
- `used_names.txt` is appended before the main list is rewritten, so a crash
  will not lose the fact that a row was used. On next start it is reconciled.
- Both `.txt` files are tracked by git, so cloning gives you the starting list.
  On the phone, the script modifies the local copies only.
