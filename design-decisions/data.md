# Data storage: SQLite

## Summary

Tasks, commitments, grades, and all notes moved from `tasks.pkl`, `grades.csv`, and `daily_notes.csv` into one SQLite file, `work.db` (`DB_PATH` in `db.py`). SQLite is a library, not a server: the whole database is that one local file (plus a short-lived `work.db-journal` during writes). Backing up means copying the file. It is gitignored (`*.db`, `*.db-journal`).

Unchanged, still in their own files:
- `refs/hours.csv`: the work log. No `work_logs` table. A log line still names the task or commitment it was for, as before.
- `refs/rewards.txt`, `refs/rewards-log.txt`, `refs/breaks.txt`
- `settings.json`

The old `tasks.pkl`, `grades.csv`, and `daily_notes.csv` were moved into `refs/` as a backup. `migrate.py` reads them from there, once.

## Files

- `queries.py`: the schema (`SCHEMA`) and every SQL query, in one `queries` dict, each with a comment on what it's for. Placeholders are `?` (sqlite3's style, not `%s`).
- `db.py`: the connection (`get_conn`) and the shared helpers: reserving an id, deleting an item, adding/replacing notes, date formatting.
- `migrate.py`: one-time move of the old files into the db. Runs in one transaction, refuses to run if the db already has data.

## Schema

```
items        (id PK AUTOINCREMENT, kind 'task'|'commitment'|'grade', UNIQUE(id, kind))
tasks        (id PK, kind='task',       task_name, long_goal, short_goal, due, est_mins, quartile, mvp, max, true_mins, done)
commitments  (id PK, kind='commitment', name, start, duration, done)
grades       (id PK, kind='grade',      name, class, type, date, score)
notes        (id PK, item_id -> items NULL = daily note, date, time, note)
```

Views `tasks_v`, `commitments_v`, `grades_v` add a `notes` column: the item's notes joined by `"; "` in the order written, which is how the app displays them.

No indices beyond the primary keys and the `UNIQUE (id, kind)` constraint, for now.

## Decisions

### Ids unique across tasks, commitments, and grades
Every new task, commitment, or grade first inserts a row into `items`, and its own row uses that id. So no task, commitment, and grade ever share an id, and `notes.item_id` can point at any of them with one column and a real foreign key.

The database enforces this, it isn't only a convention:
- `tasks`, `commitments`, `grades` each have a `kind` column fixed by `CHECK` (e.g. `kind = 'task'`), and a foreign key `(id, kind) -> items (id, kind)`. A grade can't take an id reserved as a task, and no row can exist without an `items` row.
- `AUTOINCREMENT` means ids are never reused, even after a delete. A stale id (in a session's plan, or a note) can't silently point at a different item later.
- Deleting from `items` cascades to the item's row and its notes (`ON DELETE CASCADE`, with `PRAGMA foreign_keys = ON` set on every connection, as SQLite leaves it off by default).

### Tasks and commitments identified by id, not position or name
Before, tasks were identified by their position in the pickled lists, so deleting one meant shifting every planned index after it. Commitments were keyed by name, so repeated names got a count appended ("meeting 2"). Now both use their id: plans are lists of task ids, and repeated commitment names are fine.

### One notes table
Task, commitment, and grade notes, and daily notes, are all rows in `notes`. `item_id` says what a note is on, or NULL for a daily note. Each note has the date and time it was written (`time` NULL when unknown, e.g. migrated notes, grade notes).
- Logging a task or commitment adds a note row instead of appending to a string.
- The notes page shows every note written on the selected day, labeled with its task, commitment, or grade. Before, task notes showed on the task's due day. Migrated notes are dated with the old day (task due day, commitment day, grade date), so old notes still show where they used to.
- Edit forms still show one text box with the notes joined by `"; "`. Saving a changed box replaces the item's notes with one note written now.

### Dates as ISO text
`due` and `start` are `'YYYY-MM-DD HH:MM'`, `grades.date` and `notes.date` are `'YYYY-MM-DD'`, `notes.time` is `'HH:MM'` (24h). ISO text sorts and compares correctly as plain strings, so `ORDER BY` and `BETWEEN` work, and SQLite's `date()` reads it. The app shows dates as MM/DD/YYYY (`db.show`).

### Real types
`est_mins`, `true_mins`, `duration`, `quartile` are integers, `score` is real, and `done` is 0/1 instead of `"Y"`/`"N"`. This removes the old `int(x or 0)` and `pd.to_numeric(..., errors="coerce")` conversions. The "N"/"Y" dropdowns are converted at the form.

### Pandas only at the charting edge
Filtering, grouping, and lookups are SQL (e.g. grade estimates use `AVG(score) ... GROUP BY type`). Pandas is used only to hand rows to plotly charts and `st.dataframe` (`pd.read_sql_query`) in `weeklyreview.py`. Tables built from row dicts don't use pandas. The hours log (`workdata.py`, `get_hours_per_day`) still uses pandas, since it stayed a file.

### One connection
One module-level connection per server process (`check_same_thread=False`), shared by Streamlit's session threads. Fine for a single-user local app. Each write runs in a `with conn:` transaction, so it's saved immediately. There's no separate `save()` step anymore.

## Requirements
- SQLite 3.44+ for `group_concat(... ORDER BY ...)` in the views. Python's bundled SQLite is newer than this in current releases.

## Not changed yet
- `assistant.py` (disabled) still expects the old task dict and grades dataframe. Update it when the page is turned back on.
- `refs/hours.csv` could become a table referencing item ids later, instead of names.
