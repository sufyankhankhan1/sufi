#!/usr/bin/env python3
"""
SUFI Termux Name Runner - single-session, dependency-free name-list queue.

Files kept next to this script, on the phone itself:
  names_full.txt.gz  -> FULL remaining name list (uid|first|last), compressed
  used_names.txt     -> used names, appended automatically
  pending_remove.txt -> crash-safety log of rows appended to used but not yet
                        removed from names_full.txt.gz
  state.json         -> cached remaining/used counters

Behavior:
  - Option [2] takes the NEXT 50,000 names from the top of the FULL list.
  - Every used row is appended to used_names.txt AND removed from
    names_full.txt.gz, so the next session gets the next 50k.
  - Option [3] can run ALL remaining names in 50k batches.
  - Option [1] uses one specific name/UID and removes just that row.

NOTE: use_name() below is the hook where your account-check / API call goes.
Right now it only reports/marks the row as used.
"""

import gzip
import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
FULL_FILE = BASE_DIR / "names_full.txt.gz"
USED_FILE = BASE_DIR / "used_names.txt"
PENDING_FILE = BASE_DIR / "pending_remove.txt"
STATE_FILE = BASE_DIR / "state.json"
USED_HEADER = "# Used names - appended by sufi_runner.py\n"
BATCH_SIZE = 50000
PROGRESS_EVERY = 1000

QUIET = False


def parse_row(line):
    """Parse one uid|first|last line. Returns (uid, first, last) or None."""
    s = line.strip().lstrip("\ufeff")
    if not s or s.startswith("#") or "|" not in s:
        return None
    parts = [p.strip() for p in s.split("|")]
    uid = parts[0] if parts else ""
    if not uid.isdigit():
        return None
    first = parts[1] if len(parts) >= 2 else ""
    last = parts[2] if len(parts) >= 3 else ""
    if first and not last and " " in first:
        sp = first.split()
        first, last = sp[0], sp[-1]
    if not first and last:
        first, last = last, ""
    if not first:
        return None
    return (uid, first, last)


def row_line(row):
    return f"{row[0]}|{row[1]}|{row[2]}\n"


def read_rows(path):
    rows = []
    seen = set()
    if not path.exists():
        return rows
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            row = parse_row(raw)
            if not row or row[0] in seen:
                continue
            seen.add(row[0])
            rows.append(row)
    return rows


def count_rows(path):
    if not path.exists():
        return 0
    n = 0
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            s = raw.strip().lstrip("\ufeff")
            if s and not s.startswith("#"):
                n += 1
    return n


def ensure_used_file():
    if not USED_FILE.exists() or USED_FILE.stat().st_size == 0:
        with open(USED_FILE, "w", encoding="utf-8", newline="\n") as f:
            f.write(USED_HEADER)


def append_used(rows):
    ensure_used_file()
    with open(USED_FILE, "a", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(row_line(row))


def reset_used_file():
    with open(USED_FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write(USED_HEADER)


def clear_pending():
    with open(PENDING_FILE, "w", encoding="utf-8", newline="\n") as f:
        pass


def ensure_files():
    ensure_used_file()
    if not PENDING_FILE.exists():
        clear_pending()


def save_state(remaining, used):
    tmp = STATE_FILE.with_name(STATE_FILE.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"remaining": int(remaining), "used": int(used)}, f)
    os.replace(tmp, STATE_FILE)


def count_full():
    n = 0
    with gzip.open(FULL_FILE, "rt", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            if raw.strip():
                n += 1
    return n


def rewrite_full_excluding(exclude_uids):
    """Rewrite names_full.txt.gz without the given UIDs. Returns new row count."""
    tmp = FULL_FILE.with_name(FULL_FILE.name + ".tmp")
    kept = 0
    with gzip.open(FULL_FILE, "rt", encoding="utf-8", errors="ignore") as fi, \
            gzip.open(tmp, "wt", encoding="utf-8", errors="ignore", newline="\n", compresslevel=6) as fo:
        for raw in fi:
            s = raw.strip()
            if not s or s.startswith("#"):
                continue
            uid = s.split("|", 1)[0].strip()
            if uid in exclude_uids:
                continue
            fo.write(s + "\n")
            kept += 1
    os.replace(tmp, FULL_FILE)
    return kept


def rewrite_full_with_restore(used_rows):
    """Put used rows back at the front of names_full.txt.gz, then current rows."""
    tmp = FULL_FILE.with_name(FULL_FILE.name + ".tmp")
    seen = set()
    total = 0
    with gzip.open(tmp, "wt", encoding="utf-8", errors="ignore", newline="\n", compresslevel=6) as fo:
        for row in used_rows:
            uid = row[0]
            if uid in seen:
                continue
            seen.add(uid)
            fo.write(row_line(row))
            total += 1
        with gzip.open(FULL_FILE, "rt", encoding="utf-8", errors="ignore") as fi:
            for raw in fi:
                s = raw.strip()
                if not s or s.startswith("#"):
                    continue
                uid = s.split("|", 1)[0].strip()
                if uid in seen:
                    continue
                seen.add(uid)
                fo.write(s + "\n")
                total += 1
    os.replace(tmp, FULL_FILE)
    return total


def load_state():
    """Recover any pending removals, then return (remaining_count, used_count)."""
    ensure_files()

    pending = read_rows(PENDING_FILE)
    if pending:
        print("[i] Recovering last run's pending removals...", flush=True)
        pending_uids = {r[0] for r in pending}
        used_rows = read_rows(USED_FILE)
        have = {r[0] for r in used_rows}
        missing = [r for r in pending if r[0] not in have]
        if missing:
            append_used(missing)
        remaining = rewrite_full_excluding(pending_uids)
        clear_pending()
        used_count = len(have) + len(missing)
        save_state(remaining, used_count)
        return remaining, used_count

    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                st = json.load(f)
            rem = int(st["remaining"])
            used = int(st["used"])
            if rem >= 0 and used >= 0:
                actual_used = count_rows(USED_FILE)
                if actual_used != used:
                    save_state(rem, actual_used)
                return rem, actual_used
        except Exception:
            pass

    remaining = count_full()
    used_count = count_rows(USED_FILE)
    save_state(remaining, used_count)
    return remaining, used_count


def select_batch(limit=None, exclude=None):
    """Stream the full list and return the next `limit` rows (None = all)."""
    batch = []
    with gzip.open(FULL_FILE, "rt", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            row = parse_row(raw)
            if not row:
                continue
            if exclude and row[0] in exclude:
                continue
            batch.append(row)
            if limit is not None and len(batch) >= limit:
                break
    return batch


# ---------------------------------------------------------------------------
# HOOK: put your authorized check / API call here.
# Return True  -> name is removed from full list and appended to used_names.txt
# Return False -> name stays in full list for another attempt
# ---------------------------------------------------------------------------
def use_name(uid, first, last):
    if not QUIET:
        print(f"  -> USING: {uid} | {first} | {last}", flush=True)
    return True
# ---------------------------------------------------------------------------


def record_pending_and_used(row):
    """Crash-safe: pending first, then used, so a crash never loses a used row."""
    line = row_line(row)
    with open(PENDING_FILE, "a", encoding="utf-8", newline="\n") as pf:
        pf.write(line)
        pf.flush()
        with open(USED_FILE, "a", encoding="utf-8", newline="\n") as uf:
            uf.write(line)
            uf.flush()


def find_matches(query):
    """Search the full list by UID or name. Returns (preview_rows, total_matches)."""
    q = query.strip()
    ql = q.lower()
    if not q:
        return [], 0

    uid_exact = None
    exact = []
    exact_count = 0
    sub_preview = []
    sub_count = 0

    with gzip.open(FULL_FILE, "rt", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            row = parse_row(raw)
            if not row:
                continue
            uid, first, last = row
            if q.isdigit() and uid == q:
                uid_exact = row
                break
            first_l = first.lower()
            last_l = last.lower()
            full_l = f"{first} {last}".strip().lower()
            if ql in (first_l, last_l, full_l):
                exact_count += 1
                if len(exact) < 20:
                    exact.append(row)
            elif ql in uid or ql in first_l or ql in last_l or ql in full_l:
                sub_count += 1
                if len(sub_preview) < 20:
                    sub_preview.append(row)

    if uid_exact:
        return [uid_exact], 1
    if exact_count:
        return exact, exact_count
    return sub_preview, sub_count


def use_one(state):
    query = input("\nEnter name to use (e.g. name123, first name, or UID): ").strip()
    if not query:
        return
    print("[i] Searching full list...", flush=True)
    matches, total = find_matches(query)
    if not matches:
        print(f"[!] No remaining name matches: {query}")
        input("Press Enter...")
        return

    if total == 1:
        chosen = matches[0]
    else:
        print(f"\n[+] {total:,} matches for '{query}':")
        for i, (uid, first, last) in enumerate(matches, 1):
            print(f"  {i:>2}. {uid} | {first} | {last}")
        if total > len(matches):
            print(f"  ... and {total - len(matches):,} more")
        sel = input(f"\nPick number 1-{len(matches)} (Enter to cancel): ").strip()
        if not sel:
            return
        if not sel.isdigit() or not (1 <= int(sel) <= len(matches)):
            print("[!] Invalid choice.")
            input("Press Enter...")
            return
        chosen = matches[int(sel) - 1]

    uid, first, last = chosen
    ans = input(f"\nUse '{uid} | {first} | {last}' ? [Y/n]: ").strip().lower()
    if ans in ("n", "no"):
        return

    global QUIET
    old_quiet = QUIET
    QUIET = False
    try:
        ok = use_name(uid, first, last)
    except KeyboardInterrupt:
        print("\n[!] Interrupted - name kept.")
        return
    except Exception as e:
        print(f"[!] Error while using name: {e}")
        input("Press Enter...")
        return
    finally:
        QUIET = old_quiet

    if not ok:
        print("[!] Hook returned False - name kept for retry.")
        return

    print("[i] Removing from full list...", flush=True)
    record_pending_and_used(chosen)
    remaining = rewrite_full_excluding({uid})
    clear_pending()
    state["remaining"] = remaining
    state["used"] = state["used"] + 1
    save_state(remaining, state["used"])
    print(f"[+] Removed from full list and added to used_names.txt.")
    print(f"    Remaining: {remaining:,} | Used: {state['used']:,}")


def run_batch(state, limit, exclude=None, auto_confirm=False, all_mode=False):
    """
    Take the next `limit` rows from the full list, run the hook on each, then
    rewrite the full list without the used rows. Returns
    (selected, appended, failed_uids_set, interrupted).
    """
    batch = select_batch(limit=limit, exclude=exclude)
    if not batch:
        if not all_mode:
            print("\n[!] No remaining names.")
            input("Press Enter...")
        return 0, 0, set(), False

    total = len(batch)
    if not auto_confirm:
        label = f"NEXT {total:,} names" if limit is not None else f"ALL {total:,} names"
        ans = input(f"\nUse {label} from the full list? [y/N]: ").strip().lower()
        if ans not in ("y", "yes"):
            return 0, 0, set(), False

    print(f"\n[+] Running {total:,} names... (Ctrl+C to stop cleanly)\n", flush=True)

    global QUIET
    old_quiet = QUIET
    QUIET = True
    appended_uids = set()
    failed_uids = set()
    appended = 0
    interrupted = False

    ensure_files()
    try:
        with open(PENDING_FILE, "a", encoding="utf-8", newline="\n") as pf, \
                open(USED_FILE, "a", encoding="utf-8", newline="\n") as uf:
            for idx, row in enumerate(batch):
                uid, first, last = row
                try:
                    ok = use_name(uid, first, last)
                except KeyboardInterrupt:
                    interrupted = True
                    break
                except Exception as e:
                    print(f"[!] {uid} error: {e} - kept for retry", flush=True)
                    ok = False

                if ok:
                    line = row_line(row)
                    pf.write(line)
                    pf.flush()
                    uf.write(line)
                    uf.flush()
                    appended_uids.add(uid)
                    appended += 1
                else:
                    failed_uids.add(uid)

                processed = idx + 1
                if processed % PROGRESS_EVERY == 0:
                    pct = processed * 100.0 / total
                    print(f"  progress {processed:,}/{total:,} ({pct:.0f}%) | used: {appended:,}", flush=True)
    finally:
        QUIET = old_quiet

    if appended_uids:
        print("[i] Removing used names from full list...", flush=True)
        remaining = rewrite_full_excluding(appended_uids)
        clear_pending()
        state["remaining"] = remaining
        state["used"] = state["used"] + appended
        save_state(remaining, state["used"])
    else:
        remaining = state["remaining"]

    print(f"\n[+] Batch done. Used this run: {appended:,} | Failed/kept: {len(failed_uids):,}")
    print(f"    Remaining: {remaining:,} | Total used: {state['used']:,}")
    if interrupted:
        print("[i] Stopped early - progress saved. Run again to continue from the next names.")

    if not all_mode:
        input("\nPress Enter...")
    return total, appended, failed_uids, interrupted


def use_all(state):
    if state["remaining"] <= 0:
        print("\n[!] No remaining names.")
        input("Press Enter...")
        return
    ans = input(f"\nUse ALL {state['remaining']:,} remaining names in {BATCH_SIZE:,}-name batches? [y/N]: ").strip().lower()
    if ans not in ("y", "yes"):
        return

    failed = set()
    total_appended = 0
    batch_no = 0
    try:
        while True:
            batch_no += 1
            print(f"\n===== ALL MODE: BATCH {batch_no} =====", flush=True)
            selected, appended, failed_now, interrupted = run_batch(
                state, limit=BATCH_SIZE, exclude=failed,
                auto_confirm=True, all_mode=True
            )
            if selected == 0:
                break
            failed |= failed_now
            total_appended += appended
            if interrupted:
                break
    except KeyboardInterrupt:
        print("\n[!] Stopped by user.")
        # Anything already appended is in used_names.txt; pending recovery on next start.

    print(f"\n[+] ALL finished. Used this run: {total_appended:,} | Remaining: {state['remaining']:,}")
    if failed:
        print(f"[i] {len(failed):,} names were kept for retry (hook returned False/error).")
    input("Press Enter...")


def reset_all(state):
    if state["used"] <= 0 and not read_rows(USED_FILE):
        print("\n[!] used_names.txt is already empty.")
        input("Press Enter...")
        return
    ans = input(f"\nMove {state['used']:,} used names back to the full list? [y/N]: ").strip().lower()
    if ans not in ("y", "yes"):
        return

    print("[i] Rebuilding full list...", flush=True)
    used_rows = read_rows(USED_FILE)
    remaining = rewrite_full_with_restore(used_rows)
    reset_used_file()
    clear_pending()
    state["remaining"] = remaining
    state["used"] = 0
    save_state(remaining, 0)
    print(f"[+] Restored. Remaining: {remaining:,} | Used: 0")
    input("Press Enter...")


def show_status(state):
    print(f"\nRemaining: {state['remaining']:,} | Used: {state['used']:,}")
    sample = select_batch(limit=10)
    if sample:
        print("\nNext 10 names in the full list:")
        for r in sample:
            print(f"  {r[0]} | {r[1]} | {r[2]}")
    else:
        print("\nFull list is empty.")
    input("\nPress Enter...")


def print_menu(state):
    line = "=" * 58
    print("\033[2J\033[H", end="")
    print(line)
    print("             SUFI TERMUX NAME RUNNER")
    print(line)
    print(f"  Remaining in full list : {state['remaining']:,}")
    print(f"  Used names             : {state['used']:,}")
    print(f"  Full list              : {FULL_FILE.name} ({FULL_FILE.stat().st_size / 1048576:.1f} MB)")
    print(f"  Used list              : {USED_FILE.name}")
    print("-" * 58)
    print("  What do you want to use?")
    print(f"    [1] ONE name  (e.g. name123 or UID)")
    print(f"    [2] NEXT {BATCH_SIZE:,} names from the full list  (recommended)")
    print(f"    [3] ALL remaining names (in {BATCH_SIZE:,} batches)")
    print(f"    [4] Show status / next 10 names")
    print(f"    [5] Reset (move used names back to full list)")
    print(f"    [0] Exit")
    print(line)


def main():
    if not FULL_FILE.exists():
        print(f"[!] Missing {FULL_FILE.name}. Put it next to this script.")
        return 1

    print("[i] Loading name list state...", flush=True)
    rem, used = load_state()
    state = {"remaining": rem, "used": used}

    while True:
        print_menu(state)
        try:
            choice = input("Choose [1/2/3/4/5/0] [Default: 2]: ").strip().lower()
        except EOFError:
            print("\nBye.")
            break
        if not choice:
            choice = "2"
        if choice in ("0", "q", "exit"):
            print("Bye.")
            break
        elif choice in ("1", "one"):
            use_one(state)
        elif choice in ("2", "next"):
            run_batch(state, limit=BATCH_SIZE)
        elif choice in ("3", "all"):
            use_all(state)
        elif choice in ("4", "status"):
            show_status(state)
        elif choice in ("5", "reset"):
            reset_all(state)
        else:
            print("[!] Choose 1, 2, 3, 4, 5 or 0.")
            input("Press Enter...")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nBye.")
        sys.exit(0)
