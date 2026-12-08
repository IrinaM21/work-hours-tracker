# --------------------------------------------------------------------------
#### Schema, run on every connect (tables kept if they exist, views rebuilt) ####
# --------------------------------------------------------------------------
# see design-decisions/data.md for why it looks this way

SCHEMA = """
-- every task, commitment, and grade gets its id here first, so ids are unique across all three.
-- AUTOINCREMENT: ids are never reused, even after a delete
CREATE TABLE IF NOT EXISTS items (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK (kind IN ('task', 'commitment', 'grade')),
    UNIQUE (id, kind)
);

-- (id, kind) -> items: an id can only belong to the table matching its kind
CREATE TABLE IF NOT EXISTS tasks (
    id         INTEGER PRIMARY KEY,
    kind       TEXT NOT NULL DEFAULT 'task' CHECK (kind = 'task'),
    task_name  TEXT NOT NULL,
    long_goal  TEXT NOT NULL DEFAULT '',
    short_goal TEXT NOT NULL DEFAULT '',
    due        TEXT NOT NULL,                -- 'YYYY-MM-DD HH:MM'
    est_mins   INTEGER NOT NULL DEFAULT 0,
    quartile   INTEGER,
    mvp        TEXT NOT NULL DEFAULT '',
    max        TEXT NOT NULL DEFAULT '',
    true_mins  INTEGER NOT NULL DEFAULT 0,
    done       INTEGER NOT NULL DEFAULT 0,   -- 0/1
    FOREIGN KEY (id, kind) REFERENCES items (id, kind) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS commitments (
    id       INTEGER PRIMARY KEY,
    kind     TEXT NOT NULL DEFAULT 'commitment' CHECK (kind = 'commitment'),
    name     TEXT NOT NULL,
    start    TEXT NOT NULL,                  -- 'YYYY-MM-DD HH:MM'
    duration INTEGER NOT NULL DEFAULT 0,     -- mins
    done     INTEGER NOT NULL DEFAULT 0,     -- 0/1
    FOREIGN KEY (id, kind) REFERENCES items (id, kind) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS grades (
    id    INTEGER PRIMARY KEY,
    kind  TEXT NOT NULL DEFAULT 'grade' CHECK (kind = 'grade'),
    name  TEXT NOT NULL,
    class TEXT NOT NULL,
    type  TEXT NOT NULL,
    date  TEXT NOT NULL,                     -- 'YYYY-MM-DD'
    score REAL,
    FOREIGN KEY (id, kind) REFERENCES items (id, kind) ON DELETE CASCADE
);

-- item_id NULL -> daily note, else a note on that task/commitment/grade
CREATE TABLE IF NOT EXISTS notes (
    id      INTEGER PRIMARY KEY,
    item_id INTEGER REFERENCES items (id) ON DELETE CASCADE,
    date    TEXT NOT NULL,                   -- 'YYYY-MM-DD' written (migrated notes: the item's date)
    time    TEXT,                            -- 'HH:MM' 24h, NULL if unknown
    note    TEXT NOT NULL
);

-- each table with its notes joined by "; " in the order written, as the app displays them
DROP VIEW IF EXISTS tasks_v;
CREATE VIEW tasks_v AS
SELECT t.*, COALESCE((SELECT group_concat(n.note, '; ' ORDER BY n.id) FROM notes n WHERE n.item_id = t.id), '') AS notes
FROM tasks t;

DROP VIEW IF EXISTS commitments_v;
CREATE VIEW commitments_v AS
SELECT c.*, COALESCE((SELECT group_concat(n.note, '; ' ORDER BY n.id) FROM notes n WHERE n.item_id = c.id), '') AS notes
FROM commitments c;

DROP VIEW IF EXISTS grades_v;
CREATE VIEW grades_v AS
SELECT g.*, COALESCE((SELECT group_concat(n.note, '; ' ORDER BY n.id) FROM notes n WHERE n.item_id = g.id), '') AS notes
FROM grades g;
"""

# --------------------------------------------------------------------------
#### Queries used in front end ####
# --------------------------------------------------------------------------
# sqlite3 placeholders are ? (not %s)

queries = {}

# --------------------------------------------------------------------------
# Items: shared ids for tasks, commitments, grades
# --------------------------------------------------------------------------
# Reserve a new id of the given kind ('task', 'commitment', 'grade'), before inserting its row
queries["new_item"] = "INSERT INTO items (kind) VALUES (?);"
# Delete an item. cascades to its task/commitment/grade row and its notes
queries["delete_item"] = "DELETE FROM items WHERE id = ?;"
# Check if anything is stored yet (migration refuses to run twice)
queries["count_items"] = "SELECT COUNT(*) FROM items;"

# --------------------------------------------------------------------------
# Notes
# --------------------------------------------------------------------------
# Add a note on an item, or a daily note if item_id is NULL
queries["add_note"] = "INSERT INTO notes (item_id, date, time, note) VALUES (?, ?, ?, ?);"
# An item's notes joined by "; " in the order written, NULL if none
queries["item_notes"] = "SELECT group_concat(note, '; ' ORDER BY id) FROM notes WHERE item_id = ?;"
# Clear an item's notes, before replacing them from an edit form
queries["delete_item_notes"] = "DELETE FROM notes WHERE item_id = ?;"
# All notes written on a day, labeled with the item they're on (if any). timed notes first, in order
queries["notes_on_day"] = """
SELECT n.time, n.note, i.kind, t.task_name, c.name AS commitment_name, g.name AS grade_name, g.class, g.type, g.score
FROM notes n
LEFT JOIN items i ON i.id = n.item_id
LEFT JOIN tasks t ON t.id = n.item_id
LEFT JOIN commitments c ON c.id = n.item_id
LEFT JOIN grades g ON g.id = n.item_id
WHERE n.date = ?
ORDER BY n.time IS NULL, n.time, n.id;"""
# Daily notes (not on an item) between two days, inclusive
queries["daily_notes_between"] = "SELECT date, time, note FROM notes WHERE item_id IS NULL AND date BETWEEN ? AND ? ORDER BY date, time, id;"

# --------------------------------------------------------------------------
# Tasks
# --------------------------------------------------------------------------
# Create a task with the id from new_item
queries["add_task"] = """
INSERT INTO tasks (id, task_name, long_goal, short_goal, due, est_mins, quartile, mvp, max, true_mins, done)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);"""
# Overwrite all of a task's fields (notes are separate)
queries["update_task"] = """
UPDATE tasks SET task_name = ?, long_goal = ?, short_goal = ?, due = ?, est_mins = ?, quartile = ?, mvp = ?, max = ?,
                 true_mins = ?, done = ?
WHERE id = ?;"""
# Log time on a task: add to its true mins, set done
queries["log_task"] = "UPDATE tasks SET true_mins = true_mins + ?, done = ? WHERE id = ?;"
# One task with its notes
queries["get_task"] = "SELECT * FROM tasks_v WHERE id = ?;"
# All tasks with notes, in the order added
queries["all_tasks"] = "SELECT * FROM tasks_v ORDER BY id;"
# Unfinished tasks with notes, in the order added
queries["open_tasks"] = "SELECT * FROM tasks_v WHERE done = 0 ORDER BY id;"
# Finished tasks with notes, by due, for the weekly review charts
queries["done_tasks"] = "SELECT * FROM tasks_v WHERE done = 1 ORDER BY due;"

# --------------------------------------------------------------------------
# Commitments
# --------------------------------------------------------------------------
# Create a commitment with the id from new_item
queries["add_commitment"] = "INSERT INTO commitments (id, name, start, duration) VALUES (?, ?, ?, ?);"
# Overwrite a commitment's fields (notes are separate)
queries["update_commitment"] = "UPDATE commitments SET name = ?, start = ?, duration = ? WHERE id = ?;"
# Mark a commitment done or not
queries["log_commitment"] = "UPDATE commitments SET done = ? WHERE id = ?;"
# One commitment with its notes
queries["get_commitment"] = "SELECT * FROM commitments_v WHERE id = ?;"
# Unfinished commitments with notes, soonest first. done ones are kept, just hidden in the app
queries["open_commitments"] = "SELECT * FROM commitments_v WHERE done = 0 ORDER BY start, id;"
# Total mins of commitments on a day (done or not), taken out of that day's plan
queries["day_commitment_mins"] = "SELECT COALESCE(SUM(duration), 0) FROM commitments WHERE date(start) = ?;"

# --------------------------------------------------------------------------
# Grades
# --------------------------------------------------------------------------
# Create a grade with the id from new_item
queries["add_grade"] = "INSERT INTO grades (id, name, class, type, date, score) VALUES (?, ?, ?, ?, ?, ?);"
# Check if any grades exist
queries["count_grades"] = "SELECT COUNT(*) FROM grades;"
# A class's grades with notes, oldest first, for the trend charts
queries["class_grades"] = "SELECT * FROM grades_v WHERE class = ? ORDER BY date, id;"
# Grades with notes between two days, inclusive
queries["grades_between"] = "SELECT * FROM grades_v WHERE date BETWEEN ? AND ? ORDER BY date, id;"
# Every assignment type used so far, to pick from when adding a grade
queries["grade_types"] = "SELECT DISTINCT type FROM grades ORDER BY type;"
# A class's assignment types, to set weights for
queries["class_grade_types"] = "SELECT DISTINCT type FROM grades WHERE class = ? ORDER BY type;"
# A class's average score per assignment type, types without scores left out
queries["class_type_means"] = "SELECT type, AVG(score) AS mean FROM grades WHERE class = ? AND score IS NOT NULL GROUP BY type;"
