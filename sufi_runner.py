#!/usr/bin/env python3
"""
SUFI Termux Name Runner - single-session, dependency-free name-list queue.

Files (kept next to this script, on the phone itself):
  names_50k.txt  -> remaining names, one row per line: uid|first|last
  used_names.txt -> names that were used, appended automatically

When a name is used it is removed from names_50k.txt and appended to
used_names.txt. Everything persists locally on the phone.

NOTE: use_name() below is the hook where your account-check / API call goes.
Right now it only reports the row and marks it as used.
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
NAMES_FILE = BASE_DIR / "names_50k.txt"
USED_FILE = BASE_DIR / "used_names.txt"
USED_HEADER = "# Used names - appended by sufi_runner.py\n"
CHECKPOINT_EVERY = 250

QUIET = False


def parse_row(line):
    """Parse one uid|first|last line. Returns (uid, first, last) or None."""
    s = line.strip()
    if not s or s.startswith("#") or "|" not in s:
        return None
    parts = [p.strip() for p in s.split("|")]
    uid = parts[0] if parts else ""
    if not uid.isdigit():
        return None
    first = parts[1] if len(parts) >= 2 else ""
    last = parts[2] if len(parts) >= 3 else ""

    # Same cleanup rule as the main cloner.
    if first and not last and " " in first:
        sp = first.split()
        first, last = sp[0], sp[-1]
    if not first and last:
        first, last = last, ""
    if not first:
        return None
    return (uid, first, last)


def read_rows(path):
    rows = []
    seen = set()
    if not path.exists():
        return rows
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            row = parse_row(raw)
            if not row:
                continue
            if row[0] in seen:
                continue
            seen.add(row[0])
            rows.append(row)
    return rows


def write_names(rows):
    """Atomically rewrite names_50k.txt."""
    tmp = NAMES_FILE.with_name(NAMES_FILE.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        for uid, first, last in rows:
            f.write(f"{uid}|{first}|{last}\n")
    os.replace(tmp, NAMES_FILE)


def ensure_used_file():
    if not USED_FILE.exists() or USED_FILE.stat().st_size == 0:
        with open(USED_FILE, "w", encoding="utf-8", newline="\n") as f:
            f.write(USED_HEADER)


def append_used(rows):
    ensure_used_file()
    with open(USED_FILE, "a", encoding="utf-8", newline="\n") as f:
        for uid, first, last in rows:
            f.write(f"{uid}|{first}|{last}\n")


def reset_used_file():
    with open(USED_FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write(USED_HEADER)


def load_state():
    """Load list and remove anything already in used_names.txt."""
    ensure_used_file()
    names = read_rows(NAMES_FILE)
    used = read_rows(USED_FILE)
    used_uids = {r[0] for r in used}
    remaining = [r for r in names if r[0] not in used_uids]
    if len(remaining) != len(names):
        write_names(remaining)
    return remaining, used


# ---------------------------------------------------------------------------
# HOOK: put your authorized check / API call here.
# Return True  -> name is moved to used_names.txt
# Return False -> name stays in names_50k.txt for another attempt
# ---------------------------------------------------------------------------
def use_name(uid, first, last):
    if not QUIET:
        print(f"  -> USING: {uid} | {first} | {last}", flush=True)
    return True
# ---------------------------------------------------------------------------


def find_matches(rows, query):
    q = query.strip()
    ql = q.lower()
    if not q:
        return []

    # Exact UID has top priority.
    if q.isdigit():
        exact = [r for r in rows if r[0] == q]
        if exact:
            return exact

    # Exact name matches next.
    exact = []
    for r in rows:
        first_l = r[1].lower()
        last_l = r[2].lower()
        full = f"{r[1]} {r[2]}".strip().lower()
        if ql in (first_l, last_l, full):
            exact.append(r)
    if exact:
        return exact

    # Substring fallback: UID, first, last, or full name.
    return [
        r for r in rows
        if ql in r[0].lower()
        or ql in r[1].lower()
        or ql in r[2].lower()
        or ql in f"{r[1]} {r[2]}".lower()
    ]


def use_one(rows, used):
    query = input("\nEnter name to use (e.g. name123, first name, or UID): ").strip()
    if not query:
        return rows, used
    matches = find_matches(rows, query)
    if not matches:
        print(f"[!] No remaining name matches: {query}")
        input("Press Enter...")
        return rows, used

    if len(matches) == 1:
        chosen = matches[0]
    else:
        print(f"\n[+] {len(matches):,} matches for '{query}':")
        preview = matches[:20]
        for i, (uid, first, last) in enumerate(preview, 1):
            print(f"  {i:>2}. {uid} | {first} | {last}")
        if len(matches) > len(preview):
            print(f"  ... and {len(matches) - len(preview):,} more")
        sel = input(f"\nPick number 1-{len(preview)} (Enter to cancel): ").strip()
        if not sel:
            return rows, used
        if not sel.isdigit() or not (1 <= int(sel) <= len(preview)):
            print("[!] Invalid choice.")
            input("Press Enter...")
            return rows, used
        chosen = preview[int(sel) - 1]

    uid, first, last = chosen
    ans = input(f"\nUse '{uid} | {first} | {last}' ? [Y/n]: ").strip().lower()
    if ans in ("n", "no"):
        return rows, used

    global QUIET
    old_quiet = QUIET
    QUIET = False
    try:
        ok = use_name(uid, first, last)
    except KeyboardInterrupt:
        print("\n[!] Interrupted - name kept.")
        return rows, used
    except Exception as e:
        print(f"[!] Error while using name: {e}")
        input("Press Enter...")
        return rows, used
    finally:
        QUIET = old_quiet

    if ok:
        new_rows = [r for r in rows if r[0] != uid]
        append_used([chosen])
        write_names(new_rows)
        used = used + [chosen]
        print(f"[+] Moved to used_names.txt. Remaining: {len(new_rows):,}")
        rows = new_rows
    else:
        print("[!] Hook returned False - name kept for retry.")
    return rows, used


def use_all(rows, used):
    if not rows:
        print("[!] No remaining names.")
        return rows, used
    ans = input(f"\nUse ALL {len(rows):,} remaining names? [y/N]: ").strip().lower()
    if ans not in ("y", "yes"):
        return rows, used

    global QUIET
    QUIET = True
    total = len(rows)
    kept = []          # names that failed / were kept
    done = 0
    appended = 0
    interrupted = False

    print(f"\n[+] Running {total:,} names... (Ctrl+C to stop cleanly)\n")
    try:
        for idx, row in enumerate(rows):
            uid, first, last = row
            try:
                ok = use_name(uid, first, last)
            except KeyboardInterrupt:
                raise
            except Exception as e:
                print(f"[!] {uid} error: {e} - kept for retry", flush=True)
                ok = False

            if ok:
                append_used([row])
                used.append(row)
                done += 1
                appended += 1
            else:
                kept.append(row)

            processed = idx + 1
            if processed % CHECKPOINT_EVERY == 0:
                # Save current state: kept rows + all not-yet-processed rows.
                write_names(kept + rows[processed:])
                pct = processed * 100.0 / total
                print(f"  progress {processed:,}/{total:,} ({pct:.0f}%) | used this run: {done:,}", flush=True)
    except KeyboardInterrupt:
        interrupted = True
        print("\n[!] Stopped by user - saving progress...", flush=True)
        # We may not know exact idx if Ctrl+C landed inside hook; consumed rows
        # are already appended to used_names.txt, so startup reconcile fixes it.
    finally:
        QUIET = False

    # Final reconcile: anything appended to used_names is removed, everything
    # else stays in the remaining list.
    remaining, used = load_state()
    print(f"\n[+] Done. Used this run: {appended:,} | Remaining: {len(remaining):,} | Total used: {len(used):,}")
    if interrupted:
        print("[i] Progress saved. Run again to continue.")
    input("Press Enter...")
    return remaining, used


def reset_all(rows, used):
    if not used:
        print("[!] used_names.txt is already empty.")
        input("Press Enter...")
        return rows, used
    ans = input(f"\nMove {len(used):,} used names back into names_50k.txt? [y/N]: ").strip().lower()
    if ans not in ("y", "yes"):
        return rows, used

    combined = []
    seen = set()
    for r in used + rows:
        if r[0] in seen:
            continue
        seen.add(r[0])
        combined.append(r)
    write_names(combined)
    reset_used_file()
    print(f"[+] Restored. Remaining: {len(combined):,} | Used: 0")
    input("Press Enter...")
    return combined, []


def print_menu(rows, used):
    line = "=" * 54
    print("\033[2J\033[H", end="")  # clear screen on Termux/terminal
    print(line)
    print("           SUFI TERMUX NAME RUNNER")
    print(line)
    print(f"  Remaining names : {len(rows):,}")
    print(f"  Used names      : {len(used):,}")
    print(f"  List file       : {NAMES_FILE.name}")
    print(f"  Used file       : {USED_FILE.name}")
    print("-" * 54)
    print("  What do you want to use?")
    print("    [1] ONE name  (e.g. name123 or UID)")
    print("    [2] ALL remaining names")
    print("    [3] Show status / sample")
    print("    [4] Reset (move used back to list)")
    print("    [0] Exit")
    print(line)


def show_status(rows, used):
    print(f"\nRemaining: {len(rows):,} | Used: {len(used):,}")
    if rows:
        print("\nFirst 10 remaining:")
        for r in rows[:10]:
            print(f"  {r[0]} | {r[1]} | {r[2]}")
    if used:
        print("\nLast 10 used:")
        for r in used[-10:]:
            print(f"  {r[0]} | {r[1]} | {r[2]}")
    input("\nPress Enter...")


def main():
    global QUIET
    if not NAMES_FILE.exists():
        print(f"[!] Missing {NAMES_FILE.name}. Put it next to this script.")
        return 1
    rows, used = load_state()
    while True:
        print_menu(rows, used)
        try:
            choice = input("Choose [1/2/3/4/0]: ").strip().lower()
        except EOFError:
            print("\nBye.")
            break
        if not choice:
            continue
        if choice in ("0", "q", "exit"):
            print("Bye.")
            break
        elif choice in ("1", "one"):
            rows, used = use_one(rows, used)
        elif choice in ("2", "all"):
            rows, used = use_all(rows, used)
        elif choice in ("3", "status"):
            show_status(rows, used)
        elif choice in ("4", "reset"):
            rows, used = reset_all(rows, used)
        else:
            print("[!] Choose 1, 2, 3, 4 or 0.")
            input("Press Enter...")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nBye.")
        sys.exit(0)
