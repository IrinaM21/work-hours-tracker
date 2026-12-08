"""
SQLite connection and shared helpers. All data lives in one file, DB_PATH. SQL is in queries.py.
See design-decisions/data.md for the schema and why it looks this way.
"""
import sqlite3
import datetime as dt

from queries import SCHEMA, queries as q

DB_PATH = "./work.db"

_conn = None

def get_conn():
    # one connection per server process, shared by streamlit's session threads. single user, so no contention
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA foreign_keys = ON") # off by default in sqlite, needed for cascades and kind checks
        _conn.executescript(SCHEMA)
    return _conn

def new_item(conn, kind):
    # reserve an id for a new task/commitment/grade. call inside the transaction that inserts its row
    return conn.execute(q["new_item"], (kind,)).lastrowid

def delete_item(conn, item_id):
    # cascades to the item's row and its notes
    with conn:
        conn.execute(q["delete_item"], (item_id,))

def add_note(conn, item_id, note, when=None, timed=True):
    # item_id None -> daily note. when: datetime, defaults to now. timed=False -> date only. blank notes are skipped
    note = note.strip()
    if note:
        when = when or dt.datetime.now()
        conn.execute(q["add_note"], (item_id, when.strftime("%Y-%m-%d"), when.strftime("%H:%M") if timed else None, note))

def set_notes(conn, item_id, text):
    # from an edit form: replace the item's notes with text, if it changed
    old = conn.execute(q["item_notes"], (item_id,)).fetchone()[0] or ""
    if text.strip() != old:
        conn.execute(q["delete_item_notes"], (item_id,))
        add_note(conn, item_id, text)

def iso(when):
    # datetime -> 'YYYY-MM-DD HH:MM', the stored format
    return when.strftime("%Y-%m-%d %H:%M")

def show(value):
    # stored 'YYYY-MM-DD HH:MM' or 'YYYY-MM-DD' -> 'MM/DD/YYYY HH:MM' or 'MM/DD/YYYY' for display
    when = dt.datetime.fromisoformat(value)
    return when.strftime("%m/%d/%Y %H:%M" if len(value) > 10 else "%m/%d/%Y")
