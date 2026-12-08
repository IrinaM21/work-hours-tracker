import datetime as dt
import streamlit as st

from planner import Planner
from workdata import WorkData
from settings import Settings
from weeklyreview import WeeklyReview
from assistant import Assistant
from utils import Utils, AREAS, GOALS, QUARTILES, CLASSES
from db import show

@st.cache_resource
def load_assistant():
    # load the llm once per server, not on every rerun
    return Assistant()

class App(Utils):
    def __init__(self):
        self.session = st.session_state
        self.settings = Settings()
        self.planner = None
        self.workdata = WorkData()
        wd = self.workdata
        wd.set_breaks()
        wd.load_rewards()

    def set_planner(self):
        # planner reads from the db, so a new one each run is cheap. plan, week: planned task ids
        self.planner = Planner()
        self.session.setdefault("plan", [])
        self.session.setdefault("week", [])
        self.session.setdefault("done_areas", set())

    def get_review(self):
        # one WeeklyReview per session, shared by review and assistant pages. rebuilt when a review is run
        if "wr" not in self.session:
            self.session.wr = WeeklyReview()
        return self.session.wr

    def time_input(self, label, default):
        # "HH:MM AM/PM" -> "HH:MM" (24h), None if invalid
        time = st.text_input(f"{label} (HH:MM AM/PM)", default).strip()
        try:
            if time[-2:].lower() not in ("am", "pm"):
                raise ValueError
            return self.planner.convert_24h(time)
        except ValueError:
            st.error(f"{label}: use HH:MM AM/PM, e.g. 5:30 PM")

    def pick(self, options, value):
        # selectbox index of value, first option if missing
        return options.index(value) if value in options else 0

    def datetime_input(self, day_label, time_label, value):
        # value 'YYYY-MM-DD HH:MM' -> date and time inputs -> same format, None if the time is invalid
        value = dt.datetime.fromisoformat(value)
        day = st.date_input(day_label, value.date(), format="MM/DD/YYYY")
        time = self.time_input(time_label, value.strftime("%I:%M %p"))
        return time and f"{day:%Y-%m-%d} {time}"

    def commitment_fields(self, c):
        # commitment form inputs, filled with c's values. returns name, start, duration
        return (st.text_input("commitment?", c["name"]),
                self.datetime_input("day", "time", c["start"]),
                st.number_input("duration (mins)?", min_value=0, step=15, value=c["duration"]))

    @staticmethod
    def blank_task():
        # defaults for a new task form, due tonight
        return {"task_name":"", "long_goal":"", "short_goal":"", "due":f"{dt.date.today():%Y-%m-%d} 23:59",
                "est_mins":0, "quartile":1, "mvp":"", "max":""}

    def task_fields(self, task):
        # task form inputs, filled with task's values (field -> value). due is None if the time is invalid
        return {
            "task_name": st.text_input("task_name", task["task_name"]),
            "long_goal": st.selectbox("long_goal", GOALS, index=self.pick(GOALS, task["long_goal"])),
            "short_goal": st.selectbox("short_goal", AREAS, index=self.pick(AREAS, task["short_goal"])),
            "due": self.datetime_input("due date", "due time", task["due"]),
            "est_mins": st.number_input("est_mins", min_value=0, step=15, value=int(task["est_mins"])),
            "quartile": st.selectbox("quartile", QUARTILES, index=self.pick(QUARTILES, str(task["quartile"]))),
            "mvp": st.text_input("mvp", task["mvp"]),
            "max": st.text_input("max", task["max"]),
        }

    @staticmethod
    def task_row(t):
        # task as a display row
        return {"task_name": t["task_name"], "long_goal": t["long_goal"], "short_goal": t["short_goal"], "due": show(t["due"]),
                "est_mins": t["est_mins"], "quartile": t["quartile"], "mvp": t["mvp"], "max": t["max"],
                "true_mins": t["true_mins"], "notes": t["notes"]}

    def get_page(self):
        return self.session.page

    def on_page(self, name):
        return self.get_page() == name

    def display_sidebar(self):
        # sidebar nav, one rounded button per page, current page highlighted
        # see assistant page comment
        #pages = ["dashboard", "notes", "tasks", "commitments", "assistant", "weekly review", "add past logs","settings"]
        pages = ["dashboard", "notes", "tasks", "commitments", "weekly review", "add past logs","settings"]
        icons = {"dashboard": "home", "notes": "edit_note", "tasks": "task_alt", "commitments": "event", "assistant": "smart_toy",
                 "weekly review": "insights", "add past logs": "history", "settings": "settings"}
        self.session.setdefault("page", pages[0])
        for name in pages:
            if st.sidebar.button(name, icon=f":material/{icons[name]}:", width="stretch", type="primary" if self.on_page(name) else "secondary"):
                self.session.page = name
                # assistant page comment below
                #if name == "assistant":
                #    a = load_assistant()
                #    a.notes, a.embed = None, None # rebuilt on the assistant page with current tasks, grades
                st.rerun()

    def add_from_input(self, t):
        if t == "c":
            with st.form("commitment", clear_on_submit=True):
                name, start, duration = self.commitment_fields({"name":"", "start":f"{dt.date.today():%Y-%m-%d} 09:00", "duration":0})
                if st.form_submit_button("add commitment") and name.strip() and start:
                    self.planner.add_commitment(name, start, duration)
                    self.session.commit_msg = f"added {name.strip()}"
                    st.rerun()
        else:
            with st.form("task", clear_on_submit=True):
                task = self.task_fields(self.blank_task())
                if st.form_submit_button("add task") and task["task_name"].strip() and task["due"]:
                    self.planner.add_task(task)
                    self.session.task_msg = f"added {task['task_name']}"
                    st.rerun()

    def select(self, t):
        # dropdown of unfinished commitments or tasks, returns the id
        if t == "c":
            commit = self.planner.commitments()
            return st.selectbox("commitment", list(commit), format_func=lambda i: f"{commit[i]['name']} ({show(commit[i]['start'])})")
        tasks = self.planner.tasks(open_only=True)
        return st.selectbox("task", list(tasks), format_func=lambda i: f"{tasks[i]['task_name']} (due {show(tasks[i]['due'])})")

    def edit_from_input(self, t, item_id):
        if t == "c":
            c = self.planner.commitment(item_id)
            with st.form("edit_commitment"):
                    name, start, duration = self.commitment_fields(c)
                    notes = st.text_area("notes", c["notes"])
                    if st.form_submit_button("update commitment") and name.strip() and start:
                        self.planner.update_commitment(item_id, name, start, duration, notes)
                        self.session.commit_msg = f"updated {name.strip()}"
                        st.rerun()
        else:
            old = self.planner.task(item_id)
            with st.form("edit"):
                task = self.task_fields(old)
                task["true_mins"] = st.number_input("true_mins", min_value=0, step=15, value=old["true_mins"])
                task["notes"] = st.text_area("notes", old["notes"])
                task["done"] = st.selectbox("done", ["N", "Y"], index=old["done"]) == "Y"
                if st.form_submit_button("update task") and task["task_name"].strip() and task["due"]:
                    self.planner.update_task(item_id, task)
                    self.session.task_msg = f"updated {task['task_name'].strip()}"
                    st.rerun()

    def delete_from_input(self, t, item_id):
        if t == "c":
            self.session.commit_msg = f"deleted {self.planner.commitment(item_id)['name']}"
            self.planner.delete_commitment(item_id)
            st.rerun()
        else:
            self.session.task_msg = f"deleted {self.planner.task(item_id)['task_name']}"
            self.planner.delete_task(item_id)
            # ids aren't reused, so just drop it from the plans
            self.session.plan = [j for j in self.session.plan if j != item_id]
            self.session.week = [j for j in self.session.week if j != item_id]
            st.rerun()

    def act(self, t):
        # t: "c" for commitments, "t" for tasks
        kind = "commitment" if t == "c" else "task"
        existing = self.planner.commitments() if t == "c" else self.planner.tasks(open_only=True) # unfinished only
        action = st.selectbox("action", ["add", "edit", "delete"])
        if action == "add":
            self.add_from_input(t)
        elif not existing:
            st.info(f"no {kind}s to {action}")
        else:
            old = self.select(t)
            if action == "edit":
                self.edit_from_input(t, old)
            elif st.button(f"delete {kind}", type="primary"):
                self.delete_from_input(t, old)

    def commitments(self):
        # create header
        st.header("Commitments")
        commit = self.planner.commitments() # done ones stay saved with their notes, just not shown
        if self.session.get("commit_msg"):
            st.success(self.session.pop("commit_msg"))

        # display unfinished commitments, soonest first
        if commit:
            st.dataframe([{"name": c["name"], "start": show(c["start"]), "duration": c["duration"], "notes": c["notes"]}
                          for c in commit.values()], hide_index=True)

        # actions: edit add or delete
        self.act('c') # specify commitment = c

    def tasks(self):

        # display header
        st.header("tasks")

        # show existing tasks
        tasks = self.planner.tasks(open_only=True)
        st.dataframe([self.task_row(t) for t in reversed(tasks.values())], hide_index=True) # most recently added first

        # cross off areas as they're covered
        cols = st.columns(len(AREAS))
        for col, area in zip(cols, AREAS):
            if col.checkbox(area, value=area in self.session.done_areas):
                self.session.done_areas.add(area)
            else:
                self.session.done_areas.discard(area)
        if len(self.session.done_areas) == len(AREAS):
            st.success("all areas covered")

        # display task message
        if self.session.get("task_msg"):
            st.success(self.session.pop("task_msg"))

        # actions: edit add or delete
        self.act('t') # specify task = t

    def notes_page(self):
        wd = self.workdata
        st.header("notes")

        # hours per day over the last 6 months, brightest at the daily hour goal
        st.plotly_chart(wd.hours_heatmap(week_start=self.settings["week_start"]), config={"displayModeBar": False})

        # hours, logs, and notes for any day up to today
        day = st.date_input("day", value="today", max_value="today", format="MM/DD/YYYY")
        if day:
            st.write(f"{wd.get_day_hrs(day):.2f} hours logged on {day:%m/%d/%Y}")
            st.dataframe(wd.get_day_logs(day), hide_index=True)

            # every note written that day, each labeled with when it was written and its task, commitment, or grade
            notes = [self.label_note(n) for n in wd.notes_on(day)]
            st.markdown("**notes:**  \n" + ("\n".join(f"- {n}" for n in notes) if notes else "none"))

            # add a note to the selected day. today's notes are stamped with the current time, past days take a time (default now)
            today = day == dt.date.today()
            with st.form("daily_note", clear_on_submit=True):
                # default kept fixed until a note is added, so a typed time isn't reset when the minute changes
                default = self.session.setdefault("note_time", dt.datetime.now().strftime("%I:%M %p"))
                time = None if today else self.time_input("time written", default)
                note = st.text_area("add notes")
                if st.form_submit_button("add note") and note.strip() and (today or time):
                    # stored as "HH:MM" (24h)
                    wd.add_daily_note(day, dt.datetime.now().strftime("%H:%M") if today else time, note)
                    self.session.pop("note_time")
                    st.rerun()

    @staticmethod
    def label_note(n):
        # note row from notes_on -> "[time] [task: name] note", no label for daily notes
        label = f"[{dt.datetime.strptime(n['time'], '%H:%M'):%I:%M %p}] " if n["time"] else "[no time] "
        if n["kind"] == "task":
            label += f"[task: {n['task_name']}] "
        elif n["kind"] == "commitment":
            label += f"[commitment: {n['commitment_name']}] "
        elif n["kind"] == "grade":
            score = "" if n["score"] is None else f", {n['score']:g}"
            label += f"[grade: {n['class']} {n['type']} {n['grade_name']}{score}] "
        return label + n["note"]

    # tasks due before a commitment starts are listed before it, otherwise plan order is kept
    def order(self, item, commits, tasks):
        kind, x = item
        starts = [dt.datetime.fromisoformat(c["start"]) for c in commits.values()]
        if kind == "commit":
            return (list(commits).index(x), 1)
        due = dt.datetime.fromisoformat(tasks[x]["due"])
        return (next((k for k, s in enumerate(starts) if due < s), len(starts)), 0)

    def dashboard(self):
        wd = self.workdata

        # display header
        st.header("dashboard")

        # get current totals, rewards info for display
        total = wd.get_total_hrs()
        ticks = wd.get_rewards_hours()[:5] # next 5 milestones not yet reached

        # total hours on a linear scale up to the 5th upcoming milestone, ticked at each
        if ticks:
            pct = lambda v: v / ticks[-1] * 100
            tick_html = "".join(
                f'<div style="position:absolute;left:{pct(t)}%;top:-4px;height:36px;'
                f'width:1px;background:#c3c2b7;"></div>'
                f'<div style="position:absolute;left:{pct(t)}%;top:34px;'
                f'transform:translateX(-50%);font-size:10px;color:#c3c2b7;">{t:g}</div>'
                for t in ticks
            )
            st.markdown(
                f'<div style="margin:1em 0 2.5em 0;">'
                f'<div style="font-size:0.9em;margin-bottom:6px;">'
                f'total hours worked: <b>{total:.2f}</b></div>'
                f'<div style="position:relative;height:28px;background:#2c2c2a;border-radius:4px;">'
                f'<div style="position:absolute;left:0;top:0;height:100%;width:{min(pct(total), 100)}%;'
                f'background:#3987e5;border-radius:4px;"></div>'
                f'{tick_html}</div></div>',
                unsafe_allow_html=True,
            )
        else:
            st.write(f"total hours worked: **{total:.2f}**")

        # plan today and the week ahead, work ends at the work day end setting
        if st.button("plan"):
            stop_time = dt.datetime.strptime(self.planner.convert_24h(self.settings["work_day_end"]), "%H:%M").time()
            # classes with lower estimated grades rank higher
            priorities = self.get_review().class_priorities(self.settings["grade_weights"])
            # today: only tasks that fit between now and the work day end, minus today's commitments
            self.session.plan = self.planner.plan(self.settings["hour_goal"], stop_time, one_day=True, priorities=priorities)
            # week ahead from now. stop time only used for today, later days start at midnight
            self.session.week = self.planner.plan(self.settings["hour_goal"], stop_time, one_day=False, priorities=priorities)
            st.rerun()

        # messages from the last log, kept across the rerun: finished item, reward/break. balloons on a reward milestone
        if self.session.get("done_msg"):
            st.toast(self.session.pop("done_msg"), icon=":material/check_circle:")
        if self.session.get("work_msg"):
            st.toast(self.session.pop("work_msg"), icon=":material/coffee:", duration="long")
        if self.session.pop("milestone", False):
            st.balloons()

        # show tasks
        tasks = self.planner.tasks()
        # today's plan: only tasks that fit between now and the day end, minus today's commitments. deleted tasks dropped
        plan = [i for i in self.session.plan if i in tasks]
        todo = [i for i in plan if not tasks[i]["done"]]
        today = f"{dt.date.today():%Y-%m-%d}"
        # today's unfinished commitments, soonest first
        commits = {i: c for i, c in self.planner.commitments().items() if c["start"][:10] == today}
        items = sorted([("task", i) for i in todo] + [("commit", c) for c in commits], key=lambda item: self.order(item, commits, tasks))

        # originally: progress bar for planned tasks completed. issue: plan regenerated (i.e. all complete) --> "progress" lost
        # if plan:
            # n_done = len(plan) - len(todo)
            # st.progress(n_done / len(plan), text=f"{n_done}} tasks done")
        # today's plan, in order
        if items:
            st.dataframe([{"name": commits[x]["name"], "kind": "commitment", "area": "", "est mins": commits[x]["duration"], "due": show(commits[x]["start"]), "mvp": ""}
                          if kind == "commit" else
                          {"name": tasks[x]["task_name"], "kind": "task", "area": tasks[x]["short_goal"], "est mins": tasks[x]["est_mins"],
                           "due": show(tasks[x]["due"]), "mvp": tasks[x]["mvp"]}
                          for kind, x in items], hide_index=True)
        elif plan:
            st.success("all planned tasks and commitments done")
        else:
            st.info("no tasks planned, click plan above")

        # search any unfinished task or today's commitment to log, planned items listed first
        options = items + [("task", i) for i, t in tasks.items() if not t["done"] and i not in todo]
        choice = st.selectbox("working on", options, index=None, placeholder="search tasks and commitments",
                              format_func=lambda it: f"{tasks[it[1]]['task_name']} (due {show(tasks[it[1]]['due'])})"
                              if it[0] == "task" else f"{commits[it[1]]['name']} (commitment)")
        if choice:
            kind, x = choice
            if kind == "task":
                t = tasks[x]
                name = t["task_name"]
                st.write(f"{t['short_goal']} · est {t['est_mins']} mins · due {show(t['due'])}")
                st.write(f"mvp: {t['mvp']}  \nmax: {t['max']}")
                if t["notes"]:
                    st.write(f"notes so far: {t['notes']} ({t['true_mins']} mins)")
            else:
                c = commits[x]
                name = c["name"]
                st.write(f"{c['start'][11:]} · {c['duration']} mins")
                if c["notes"]:
                    st.write(f"notes so far: {c['notes']}")
            with st.form("log", clear_on_submit=True):
                # commitments default to their scheduled duration
                mins = st.number_input("true mins", min_value=0, step=15, value=commits[x]["duration"] if kind == "commit" else 0)
                notes = st.text_area("notes")
                done = st.selectbox("done", ["N", "Y"]) == "Y"
                if st.form_submit_button("submit"):
                    if kind == "task":
                        self.planner.log_task(x, mins, notes, done)
                    else:
                        self.planner.log_commitment(x, notes, done)
                    if mins:
                        milestones = len(wd.get_rewards_hours())
                        self.session.work_msg = wd.log_time(mins, name)
                        self.session.milestone = len(wd.get_rewards_hours()) < milestones # log_time drops a reached milestone
                    if done:
                        self.session.done_msg = f"finished {name}"
                    st.rerun()

        # week ahead plan, collapsed
        if self.session.week:
            with st.expander("week ahead"):
                st.dataframe([self.task_row(tasks[i]) for i in self.session.week if i in tasks], hide_index=True)

    def add_past(self):
        # retroactive work logs, only written to the hours csv
        st.header("add past logs")

        with st.form("log info", clear_on_submit=True):
            task = self.task_fields(self.blank_task())
            name = task["task_name"].strip()
            task["true_mins"] = st.number_input("true_mins", min_value=0, step=15, value=0)
            task["notes"] = st.text_area("notes","")
            task["done"] = True
            if st.form_submit_button("log") and name and task["due"] and task["true_mins"]:
                t = dt.datetime.fromisoformat(task["due"]).timestamp()
                msg = self.workdata.log_time(task["true_mins"], name, t)
                self.planner.add_task(task)
                st.success(f"logged {task["true_mins"]} mins of {name} on {show(task["due"])}. {msg}")

        # retroactive grades, written to the grades csv
        st.subheader("grade")
        wr = self.get_review()
        types = wr.grade_types() # pick existing or type a new one
        with st.form("past grade", clear_on_submit=True):
            grade = {
                "name": st.text_input("name"),
                "class": st.selectbox("class", CLASSES),
                "type": st.selectbox("type", types, index=None, accept_new_options=True),
                "date": f"{st.date_input("date", max_value="today", format="MM/DD/YYYY"):%Y-%m-%d}",
                "score": st.number_input("score", min_value=0.0, step=1.0),
                "notes": st.text_area("notes"),
            }
            if st.form_submit_button("add grade") and grade["name"].strip() and grade["type"]:
                wr.add_grade(grade)
                st.success(f"added {grade['class']} {grade['type']} {grade['name']}: {grade['score']:g}")

    def settings_page(self):

        h = "hour goal"
        wo = "work day end time"
        we = "week start day"
        m = "min_work_session"
        gw = "grade weights"
        options = [h, wo, we, m, gw]
        keys = {h: "hour_goal", wo: "work_day_end", we: "week_start", m: "min_work_session"}
        # display header
        st.header(f"update settings: {', '.join(options)}")

        # choose the setting to update
        change = st.selectbox("select setting to change", options)
        if change == gw:
            self.grade_weights_form()
            return

        key = keys[change]
        old = self.settings[key]
        if change == wo:
            new_val = self.time_input(change, old)
            # stored as "HH:MM AM/PM"
            new_val = new_val and dt.datetime.strptime(new_val, "%H:%M").strftime("%I:%M %p")
        elif change == we:
            days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
            new_val = st.selectbox(change, days, index=self.pick(days, old))
        else:
            new_val = st.number_input(change, min_value=0, value=int(old))
        if st.button("update") and new_val is not None:
            self.settings.update(key, new_val)
            st.success(f"{change} set to {new_val}")

    def grade_weights_form(self):
        # weight % per assignment type for a class, must add up to 100
        course = st.selectbox("class", CLASSES)
        types = self.get_review().grade_types(course)
        if not types:
            st.info(f"no grades for {course} yet, add one on the add past logs page")
            return
        old = self.settings["grade_weights"].get(course, {})
        with st.form("grade_weights"):
            new = {t: st.number_input(f"{t} weight (%)", min_value=0.0, max_value=100.0, step=5.0, value=float(old.get(t, 0))) for t in types}
            if st.form_submit_button("update weights"):
                if abs(sum(new.values()) - 100) > 1e-6:
                    st.error(f"weights add up to {sum(new.values()):g}%, must be 100%")
                else:
                    self.settings.update("grade_weights", {**self.settings["grade_weights"], course: new})
                    st.success(f"{course} weights set to " + ", ".join(f"{t} {w:g}%" for t, w in new.items()))

    def grade_meters(self, wr):
        # one row per class: name, estimated grade as a bar out of 100%, figure + the task priority it adds
        weights = self.settings["grade_weights"]
        rows = ""
        for c in CLASSES:
            est = wr.estimate_grade(c, weights)
            if est is None:
                fill, figure = 0, '<span style="opacity:0.6;">no estimate, set weights in settings</span>'
            else:
                fill, figure = min(max(est, 0), 100), f"<b>{est:.1f}%</b> · priority +{max(0, (100 - est) / 25):.2f}"
            rows += (f'<div style="display:grid;grid-template-columns:8em 1fr 18em;gap:12px;align-items:center;margin:6px 0;">'
                     f'<div>{c}</div>'
                     f'<div style="height:10px;background:rgba(128,128,128,0.2);border-radius:4px;">'
                     f'<div style="height:100%;width:{fill}%;background:#3987e5;border-radius:4px;"></div></div>'
                     f'<div style="font-size:0.9em;">{figure}</div></div>')
        st.markdown(f'<div style="margin:0.5em 0 1.5em 0;">{rows}</div>', unsafe_allow_html=True)

    def review_week(self):
        # display header
        st.header("review past week")

        # keep the review up across reruns (e.g. changing the chart view)
        if st.button("run review"):
            self.session.review_summary = None
            self.session.review = True
            # rebuild from current tasks
            self.session.wr = WeeklyReview()

        if self.session.get("review"):

            wr = self.get_review()

            # Show week's grades for selected class, trends by assignment type
            st.subheader("Grades")
            self.grade_meters(wr)
            course = st.selectbox("Select class", CLASSES)
            if not wr.has_grades():
                st.info("no grades yet, add one on the add past logs page")
            elif course:
                estimate = wr.estimate_grade(course, self.settings["grade_weights"])
                if estimate is None:
                    st.info(f"set {course}'s assignment weights in settings to see a grade estimate")
                else:
                    st.metric(f"estimated {course} grade", f"{estimate:.1f}%")
                st.markdown("**Grades this week:**")
                st.dataframe(wr.get_week_grades(), hide_index=True)
                st.markdown("**Trends by assignment:**")
                figs = wr.grades_plots(course)
                if not figs:
                    st.info(f"no grades for {course} yet")
                for fig in figs:
                    st.markdown(f"**{fig[0]}s:**")
                    st.plotly_chart(fig[1])

            st.subheader("Data")
            st.markdown("**mins over days**")
            hours_fig = wr.get_hours_per_day()
            if hours_fig is None:
                st.info("no hours logged yet")
            else:
                st.plotly_chart(hours_fig)
            st.markdown("**true v est mins this week**")
            st.plotly_chart(wr.compare_mins())
            st.markdown("**mins error/time**")
            st.plotly_chart(wr.mins_error_over_time())
            st.markdown("**Efficiency/day:**")
            # select view for bar chart
            view = st.selectbox("choose view", ["long_goal", "short_goal"])
            # display bar chart of tasks and true mins for all days up to now
            st.plotly_chart(wr.get_bar(view))

            # see on_page --> assistant_page() comment below
            # display summary below with key points from notes and results
            #st.subheader("Summary")
            #if self.session.get("review_summary") is None:
            #    with st.spinner("summarizing notes (first run downloads the model)"):
            #        self.session.review_summary = load_assistant().summary(wr.get_week_from_df(), wr.get_week_grades(),
            #                                                               wr.get_week_daily_notes())
            #st.text(self.session.review_summary)

    def assistant_page(self):
        st.header("Assistant")
        a = load_assistant()
        with st.spinner("Reviewing notes..."):
            # notes are cleared each time the page is opened, so this runs once per visit
            if not a.notes:
                a.load_docs_for_retrieval(list(self.planner.tasks().values()), self.get_review().get_all_grades(), self.get_review().get_daily_notes())
            st.success("Done!")
        query = st.text_input("Ask a question")
        if query and st.button("Send"):
            with st.spinner("Thinking..."):
                st.text(a.assist(query))
    
    def run(self):
        self.set_planner()
        self.display_sidebar()

        if self.on_page("commitments"):
            self.commitments()

        elif self.on_page("tasks"):
            self.tasks()

        elif self.on_page("notes"):
            self.notes_page()

        elif self.on_page("dashboard"):
            self.dashboard()

        elif self.on_page("add past logs"):
            self.add_past()

        elif self.on_page("settings"):
            self.settings_page()

        elif self.on_page("weekly review"):
            self.review_week()
        
        # disabled, see README future work (chunking)
        #elif self.on_page("assistant"):
        #    self.assistant_page()
