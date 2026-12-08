import datetime as dt

from utils import Utils
from db import get_conn, new_item, delete_item, add_note, set_notes, iso
from queries import queries as q

class Planner(Utils):
    '''
    Tasks and commitments, stored in sqlite (see db.py). Both are identified by id, unique across tasks, commitments, and grades.
    Rows come back as dicts, with due/start as 'YYYY-MM-DD HH:MM', done as 0/1, and notes joined by "; "
    '''
    def __init__(self):
        self.conn = get_conn()

    def rows(self, query, *args):
        # id -> row dict, in query order
        return {r["id"]: dict(r) for r in self.conn.execute(q[query], args)}

    def row(self, query, *args):
        r = self.conn.execute(q[query], args).fetchone()
        return dict(r) if r else None

    #### tasks ####

    def tasks(self, open_only=False):
        # id -> task, in the order added
        return self.rows("open_tasks" if open_only else "all_tasks")

    def task(self, task_id):
        return self.row("get_task", task_id)

    def add_task(self, task):
        # task: field -> value, due as 'YYYY-MM-DD HH:MM'. optional true_mins, done (bool), notes (past logs)
        # tasks >= 2 hours are broken into even blocks of about 1 hour, spread between now and the deadline
        now = dt.datetime.now()
        est = int(task.get("est_mins") or 0)
        deadline = dt.datetime.fromisoformat(task["due"])
        blocks = [est]
        if est >= 120 and now < deadline: # past tasks (retroactive logs) aren't split
            n = round(est / 60)
            size, extra = divmod(est, n)
            blocks = [size + (k < extra) for k in range(n)] # sizes differ by at most 1 min, sum to est
        step = (deadline - now) / len(blocks)
        ids = []
        with self.conn:
            for k, mins in enumerate(blocks):
                due = now + (k+1)*step
                i = new_item(self.conn, "task")
                self.conn.execute(q["add_task"], (i, task["task_name"].strip(), task.get("long_goal", ""), task.get("short_goal", ""),
                                                  iso(due), mins, int(task.get("quartile") or 4), task.get("mvp", "").strip(),
                                                  task.get("max", "").strip(), int(task.get("true_mins") or 0), int(bool(task.get("done")))))
                add_note(self.conn, i, task.get("notes", ""), min(due, now)) # past logs: dated when the work was done
                ids.append(i)
        return ids

    def update_task(self, task_id, task):
        # overwrite task's fields (as in add_task, plus true_mins, done, notes)
        with self.conn:
            self.conn.execute(q["update_task"], (task["task_name"].strip(), task["long_goal"], task["short_goal"], task["due"],
                                                 int(task["est_mins"]), int(task["quartile"]), task["mvp"].strip(), task["max"].strip(),
                                                 int(task["true_mins"]), int(bool(task["done"])), task_id))
            set_notes(self.conn, task_id, task["notes"])

    def delete_task(self, task_id):
        delete_item(self.conn, task_id)

    def log_task(self, task_id, mins, notes, done):
        # add to task's true mins and notes, done is bool
        with self.conn:
            self.conn.execute(q["log_task"], (int(mins), int(done), task_id))
            add_note(self.conn, task_id, notes)

    #### commitments ####

    def commitments(self):
        # id -> commitment not marked done, soonest first. done ones are kept with their notes, just hidden in the app
        return self.rows("open_commitments")

    def commitment(self, commit_id):
        return self.row("get_commitment", commit_id)

    def add_commitment(self, name, start, duration):
        # start 'YYYY-MM-DD HH:MM', duration in mins. returns its id (repeated names are fine, ids differ)
        with self.conn:
            i = new_item(self.conn, "commitment")
            self.conn.execute(q["add_commitment"], (i, name.strip(), start, int(duration)))
        return i

    def update_commitment(self, commit_id, name, start, duration, notes):
        with self.conn:
            self.conn.execute(q["update_commitment"], (name.strip(), start, int(duration), commit_id))
            set_notes(self.conn, commit_id, notes)

    def delete_commitment(self, commit_id):
        delete_item(self.conn, commit_id)

    def log_commitment(self, commit_id, notes, done):
        # add to commitment's notes, done is bool
        with self.conn:
            self.conn.execute(q["log_commitment"], (int(done), commit_id))
            add_note(self.conn, commit_id, notes)

    #### planning ####

    def rank(self, task, priorities):
        # due day first, then highest grade priority + importance (4 - quartile), then exact due time
        due = dt.datetime.fromisoformat(task["due"])
        priority = priorities.get(task["short_goal"], 0) + 4 - (task["quartile"] or 4)
        return (due.date(), -priority, due)

    def plan_one_day(self, now, hour_goal, stop_time, planned=(), priorities={}):
        # priorities: class -> grade priority, classes not in it count as 0. returns task ids
        s = now.replace(hour=stop_time.hour, minute=stop_time.minute, second=0, microsecond=0)
        left = s-now
        time = min(60*hour_goal, left.total_seconds()/60)
        # subtract the day's commitment mins
        time -= self.conn.execute(q["day_commitment_mins"], (now.strftime("%Y-%m-%d"),)).fetchone()[0]
        tasks = self.tasks(open_only=True)
        order = sorted(tasks.values(), key=lambda t: self.rank(t, priorities))
        task_ls = []
        # until we run out of time, add tasks in order ^, skipping ones planned on another day
        for t in order:
            if time > 0 and t["id"] not in planned:
                time -= t["est_mins"]
                task_ls.append(t["id"])
        return task_ls

    def plan(self, hour_goal, stop_time, one_day=True, priorities={}):

        now = dt.datetime.now()
        task_ls = self.plan_one_day(now, hour_goal, stop_time, priorities=priorities)

        # stop time is specified --> plan 1 day
        if one_day:
            return task_ls

        # for plan ahead (1 week)
        for i in range(1,7):
            # start from midnight
            next_day = (now + dt.timedelta(days=i)).replace(hour=0, minute=0, second=0, microsecond=0)
            task_ls += self.plan_one_day(next_day, hour_goal, stop_time, task_ls, priorities)

        return task_ls
