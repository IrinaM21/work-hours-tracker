import pickle as pkl
import datetime as dt

from utils import Utils, COLS, TASKS_PATH

class Planner(Utils):
    def __init__(self, path=TASKS_PATH):
        self.path = path
        self.state = self.load()

    def save(self, path=None, state=None):
        path = path or self.path
        state = state or self.state
        if not state or "task_dict" not in state:
            raise Exception("invalid state. must be {'task_dict':task_dict}")

        self.readwrite('write', path, lambda f: pkl.dump(state, f))

    @staticmethod
    def new_state(e):
        # missing, empty, or unreadable file -> start with no tasks
        if not isinstance(e, (FileNotFoundError, EOFError, pkl.UnpicklingError)):
            raise e # else -> unexpected exception, raise
        return {"task_dict":{col: [] for col in COLS}}

    def load(self, path=None):
        path = path or self.path
        state = self.readwrite('read', path, pkl.load, self.new_state)
        state.setdefault("commitments", {})
        self.state = state
        return state

    def add_task(self, task):
        # task: col -> value, missing cols are left blank
        # tasks >= 4 hours due within a week are broken into 2 hour blocks spread between now and the deadline
        now = dt.datetime.now()
        td = self.state["task_dict"]
        est = int(task["est_mins"])
        deadline = self.parse_due(task["due MM/DD/YY"], task["due HH:MM"])
        blocks = [est]
        if est >= 240 and now < deadline <= now + dt.timedelta(weeks=1): # past tasks (retroactive logs) aren't split
            blocks = [120] * int(est / 120) + ([est % 120] if est % 120 else [])
        step = (deadline - now) / len(blocks)
        for k, mins in enumerate(blocks):
            due = now + (k+1)*step
            block = {**task, "est_mins":mins, "due MM/DD/YY":due.strftime("%m/%d/%y"), "due HH:MM":due.strftime("%H:%M")}
            for col in COLS:
                td[col] += [str(block.get(col, "")).strip()]
        return td

    def add_commitment(self, name, day, time, duration):
        # day "MM/DD/YY", time "HH:MM" (24h), duration in mins. returns the name it was saved under
        commit = self.state["commitments"]
        name = name.strip()
        if name in commit:
            # repeated name -> append count of ones with that name so none are overwritten
            name = f"{name} {sum(name in c for c in commit)}"
        commit[name] = {"day":day, "time":time, "duration":int(duration)}
        return name

    def update_task(self, i, task):
        # overwrite task i's fields with task (col -> value)
        td = self.state["task_dict"]
        for col in COLS:
            td[col][i] = str(task[col]).strip()

    def delete_task(self, i):
        td = self.state["task_dict"]
        for col in COLS:
            td[col].pop(i)

    def log_task(self, i, mins, notes, done):
        # add to task i's true mins and notes, done is "Y"/"N"
        td = self.state["task_dict"]
        td["true_mins"][i] = str(int(td["true_mins"][i] or 0) + int(mins)) # blank until first log
        td["notes"][i] = "; ".join(n for n in [td["notes"][i], notes.strip()] if n)
        td["done"][i] = done

    def update_commitment(self, old_name, name, day, time, duration, notes):
        # replace commitment old_name, name can change
        self.delete_commitment(old_name)
        name = self.add_commitment(name, day, time, duration)
        self.state["commitments"][name]["notes"] = notes.strip()
        return name

    def delete_commitment(self, name):
        del self.state["commitments"][name]

    def log_commitment(self, name, notes, done):
        # add to commitment's notes, done is "Y"/"N". done commitments are kept with their notes, just hidden in the app
        commit = self.state["commitments"]
        commit[name]["notes"] = "; ".join(n for n in [commit[name].get("notes", ""), notes.strip()] if n)
        commit[name]["done"] = done

    def open_commitments(self):
        # commitments not marked done. older ones have no done flag
        return {name: c for name, c in self.state["commitments"].items() if c.get("done") != "Y"}

    def plan_one_day(self, now, hour_goal, stop_time, planned=[]):
        s = now.replace(hour=stop_time.hour, minute=stop_time.minute, second=0, microsecond=0)
        left = s-now
        time = min(60*hour_goal, left.total_seconds()/60)
        today = now.strftime("%m/%d/%y")
        commit_today = [c for c in self.state["commitments"].values() if c["day"] == today]
        # subtract today's commitment mins
        time -= sum([c["duration"] for c in commit_today])
        td = self.state["task_dict"]
        # sort by quartile, then due date and time
        order = sorted(range(len(td["task_name"])), key=lambda i: (td["quartile"][i], self.parse_due(td["due MM/DD/YY"][i], td["due HH:MM"][i])))
        task_ls = []
        # until we run out of time, add tasks in order ^
        for i in order:
            # check time left, not done, and not planned on another day, if applicable
            if time > 0 and td["done"][i] != "Y" and i not in planned:
                time -= int(td["est_mins"][i])
                task_ls.append(i)
        return task_ls
    
    def plan(self, hour_goal,stop_time,one_day=True):
        
        now = dt.datetime.now()
        task_ls = self.plan_one_day(now, hour_goal, stop_time)
        
        # stop time is specified --> plan 1 day
        if one_day:
            return task_ls
        
        # for plan ahead (1 week)
        for i in range(1,7):
            # start from midnight
            next_day = (now + dt.timedelta(days=i)).replace(hour=0, minute=0, second=0, microsecond=0)
            task_ls += self.plan_one_day(next_day, hour_goal, stop_time, task_ls)
        
        return task_ls
