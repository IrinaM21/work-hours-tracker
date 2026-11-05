import datetime as dt
import pandas as pd
import streamlit as st

from planner import Planner
from workdata import WorkData
from settings import Settings
from weeklyreview import WeeklyReview
from assistant import Assistant
from utils import Utils, COLS, AREAS, GOALS, QUARTILES, CLASSES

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
        if not isinstance(self.session.get("planner"), Planner):
            self.session.planner = Planner()
            self.session.plan = []
            self.session.week = []
        self.session.setdefault("plan", [])
        self.session.setdefault("week", [])
        self.session.setdefault("done_areas", set())
        self.planner = self.session.planner

    def get_review(self):
        # one WeeklyReview per session, shared by review and assistant pages. rebuilt when a review is run
        if "wr" not in self.session:
            self.session.wr = WeeklyReview(self.planner.state["task_dict"])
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

    def commitment_fields(self, name, c):
        # commitment form inputs, filled with name and c's values. returns name, day, time, duration
        return (st.text_input("commitment?", name),
                st.date_input("day", dt.datetime.strptime(c["day"], "%m/%d/%y"), format="MM/DD/YYYY").strftime("%m/%d/%y"),
                self.time_input("time", dt.datetime.strptime(c["time"], "%H:%M").strftime("%I:%M %p")),
                st.number_input("duration (mins)?", min_value=0, step=15, value=c["duration"]))

    def task_fields(self, task):
        # task form inputs, filled with task's values (col -> value)
        return {
            "task_name": st.text_input("task_name", task["task_name"]),
            "long_goal": st.selectbox("long_goal", GOALS, index=self.pick(GOALS, task["long_goal"])),
            "short_goal": st.selectbox("short_goal", AREAS, index=self.pick(AREAS, task["short_goal"])),
            "due MM/DD/YY": st.date_input("due date", dt.datetime.strptime(task["due MM/DD/YY"], "%m/%d/%y"), format="MM/DD/YYYY").strftime("%m/%d/%y"),
            "due HH:MM": self.time_input("due time", dt.datetime.strptime(task["due HH:MM"], "%H:%M").strftime("%I:%M %p")),
            "est_mins": st.number_input("est_mins", min_value=0, step=15, value=int(task["est_mins"])),
            "quartile": st.selectbox("quartile", QUARTILES, index=self.pick(QUARTILES, task["quartile"])),
            "mvp": st.text_input("mvp", task["mvp"]),
            "max": st.text_input("max", task["max"]),
        }

    def get_page(self):
        return self.session.page

    def on_page(self, name):
        return self.get_page() == name

    def display_sidebar(self):
        # sidebar nav, one rounded button per page, current page highlighted
        # see assistant page comment
        #pages = ["dashboard", "plan", "tasks", "commitments", "assistant", "weekly review", "add past logs","settings"]
        pages = ["dashboard", "plan", "tasks", "commitments", "weekly review", "add past logs","settings"]
        self.session.setdefault("page", pages[0])
        for name in pages:
            if st.sidebar.button(name, width="stretch", type="primary" if self.on_page(name) else "secondary"):
                self.session.page = name
                # assistant page comment below
                #if name == "assistant":
                #    a = load_assistant()
                #    a.notes, a.embed = None, None # rebuilt on the assistant page with current tasks, grades
                st.rerun()

    def add_from_input(self, t):
        if t == "c":
            with st.form("commitment", clear_on_submit=True):
                name, day, time, duration = self.commitment_fields("", {"day":dt.date.today().strftime("%m/%d/%y"), "time":"09:00", "duration":0})
                if st.form_submit_button("add commitment") and name and time:
                    name = self.planner.add_commitment(name, day, time, duration) # may get a count appended
                    self.planner.save()
                    self.session.commit_msg = f"added {name}"
                    st.rerun()
        else:
            with st.form("task", clear_on_submit=True):
                new = {"task_name":"", "long_goal":"", "short_goal":"", "due MM/DD/YY":dt.date.today().strftime("%m/%d/%y"),
                    "due HH:MM":"23:59", "est_mins":0, "quartile":1, "mvp":"", "max":""}
                task = self.task_fields(new)
                if st.form_submit_button("add task") and task["task_name"] and task["due HH:MM"]:
                    self.planner.add_task(task)
                    self.planner.save()
                    self.session.task_msg = f"added {task['task_name']}"
                    st.rerun()

    def select(self, t):
        # dropdown of existing commitments (returns name) or tasks (returns index)
        if t == "c":
            commit = self.planner.open_commitments()
            return st.selectbox("commitment", list(commit), format_func=lambda c: f"{c} ({commit[c]['day']} {commit[c]['time']})")
        td = self.planner.state["task_dict"]
        return st.selectbox("task", [i for i in range(len(td["task_name"])) if td["done"][i] != "Y"], # skip done tasks
                            format_func=lambda i: f"{td['task_name'][i]} (due {td['due MM/DD/YY'][i]} {td['due HH:MM'][i]})")

    def edit_from_input(self, t, old):
        if t == "c":
            commit = self.planner.state["commitments"]
            with st.form("edit_commitment"):
                    name, day, time, duration = self.commitment_fields(old, commit[old])
                    notes = st.text_area("notes", commit[old].get("notes", ""))
                    if st.form_submit_button("update commitment") and name and time:
                        name = self.planner.update_commitment(old, name, day, time, duration, notes) # may get a count appended
                        self.planner.save()
                        self.session.commit_msg = f"updated {name}"
                        st.rerun()
        else:
            td = self.planner.state["task_dict"]
            i = old
            old = {col: td[col][i] for col in COLS}
            with st.form("edit"):
                task = self.task_fields(old)
                task["true_mins"] = st.number_input("true_mins", min_value=0, step=15, value=int(old["true_mins"] or 0)) # blank until first log
                task["notes"] = st.text_area("notes", old["notes"])
                task["done"] = st.selectbox("done", ["N", "Y"], index=self.pick(["N", "Y"], old["done"]))
                if st.form_submit_button("update task") and task["task_name"] and task["due HH:MM"]:
                    self.planner.update_task(i, task)
                    self.planner.save()
                    self.session.task_msg = f"updated {task['task_name']}"
                    st.rerun()

    def delete_from_input(self, t, old):
        if t == "c":
            self.planner.delete_commitment(old)
            self.planner.save()
            self.session.commit_msg = f"deleted {old}"
            st.rerun()
        else:
            td = self.planner.state["task_dict"]
            i = old
            self.session.task_msg = f"deleted {td['task_name'][i]}"
            self.planner.delete_task(i)
            self.planner.save()
            # shift planned task indices past the deleted one
            self.session.plan = [j - (j > i) for j in self.session.plan if j != i]
            self.session.week = [j - (j > i) for j in self.session.week if j != i]
            st.rerun()

    def act(self, t):
        # t: "c" for commitments, "t" for tasks
        kind = "commitment" if t == "c" else "task"
        existing = self.planner.open_commitments() if t == "c" else [d for d in self.planner.state["task_dict"]["done"] if d != "Y"] # unfinished only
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
        commit = self.planner.open_commitments() # done ones stay saved with their notes, just not shown
        if self.session.get("commit_msg"):
            st.success(self.session.pop("commit_msg"))

        # display unfinished commitments as df
        if commit:
            st.dataframe(commit)

        # actions: edit add or delete
        self.act('c') # specify commitment = c

    def tasks(self):

        # display header
        st.header("tasks")

        # show existing tasks
        td = self.planner.state["task_dict"]
        st.dataframe(td)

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

    def plan_page(self):
        # header
        st.header("plan")

        # display plan as dataframe
        td = self.planner.state["task_dict"]
        if self.session.week:
            st.dataframe({col: [td[col][i] for i in self.session.week] for col in td})
        else:
            st.info("no tasks planned")

        # form - create a new plan
        stop_time = self.time_input("when should work end today?", self.settings["work_day_end"])
        if st.button("plan") and stop_time:
            # plan today only using current time, stop time, hour goal - originally on plan page, now only dashboard
            # (focus on today's tasks but enable planning head - previous assumes perfect day-to-day execution)
            stop_time = dt.datetime.strptime(stop_time, "%H:%M").time()
            self.session.plan = self.planner.plan(self.settings["hour_goal"], stop_time, one_day=True)
            # plan week ahead from now - displayed on plan page. stop time omitted - only used for w/in day calcs
            self.session.week = self.planner.plan(self.settings["hour_goal"], stop_time, one_day=False)
            st.rerun()

    # tasks due before a commitment starts are listed before it, otherwise plan order is kept
    def order(self, item, commits, td, starts):
        kind, x = item
        if kind == "commit":
            return (commits.index(x), 1)
        due = self.planner.parse_due(td["due MM/DD/YY"][x], td["due HH:MM"][x])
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
                f'width:1px;background:#333;"></div>'
                f'<div style="position:absolute;left:{pct(t)}%;top:34px;'
                f'transform:translateX(-50%);font-size:10px;color:#444;">{t:g}</div>'
                for t in ticks
            )
            st.markdown(
                f'<div style="margin:1em 0 2.5em 0;">'
                f'<div style="font-size:0.9em;margin-bottom:6px;">'
                f'total hours worked: <b>{total:.2f}</b></div>'
                f'<div style="position:relative;height:28px;background:#eee;border-radius:4px;">'
                f'<div style="position:absolute;left:0;top:0;height:100%;width:{min(pct(total), 100)}%;'
                f'background:steelblue;border-radius:4px;"></div>'
                f'{tick_html}</div></div>',
                unsafe_allow_html=True,
            )
        else:
            st.write(f"total hours worked: **{total:.2f}**")

        # hours for any day from the first entry to today
        day = st.date_input("show hours for day", value=None, min_value=wd.get_first_day(), max_value="today", format="MM/DD/YYYY")
        if day:
            date = day.strftime('%m/%d/%y')
            st.write(f"{wd.get_day_hrs(day):.2f} hours logged on {date}")
            st.dataframe(wd.get_day_logs(day), hide_index=True)

            # that day's notes: daily notes, notes on tasks due that day, grades from that day
            td = self.planner.state["task_dict"]
            # each labeled with when it was written, its task, or its grade
            notes = [f"[{time_written or 'no time'}] {note}" for time_written, note in wd.daily_notes.get(date, [])]
            notes += [f"[task: {td['task_name'][i]}] {td['notes'][i]}" for i in range(len(td["task_name"]))
                      if td["due MM/DD/YY"][i] == date and td["notes"][i]]
            grades = self.get_review().grades()
            if grades is not None:
                notes += [f"[grade: {g['class']} {g['type']} {g['name']}, {g['score']}] {g['notes']}" for _, g in grades.iterrows()
                          if self.parse_due(g["date"], "12:00").date() == day]
            st.markdown("**notes:**  \n" + ("\n".join(f"- {n}" for n in notes) if notes else "none"))

            # add to today's notes
            if day == dt.date.today():
                with st.form("daily_note", clear_on_submit=True):
                    note = st.text_area("add notes")
                    if st.form_submit_button("add note") and note.strip():
                        wd.add_daily_note(date, dt.datetime.now().strftime("%I:%M %p"), note)
                        st.rerun()

        # reward/break message from the last log, kept across the rerun
        if self.session.get("work_msg"):
            st.success(self.session.pop("work_msg"))

        # show tasks
        td = self.planner.state["task_dict"]
        commit = self.planner.state["commitments"]
        plan = self.session.week
        todo = [i for i in plan if td["done"][i] != "Y"]
        today = dt.date.today().strftime("%m/%d/%y")
        commits = sorted([c for c in self.planner.open_commitments() if commit[c]["day"] == today], key=lambda c: commit[c]["time"])
        starts = [self.planner.parse_due(today, commit[c]["time"]) for c in commits]
        top_todo = todo[:5] # top 5 tasks for focus
        items = sorted([("task", i) for i in top_todo] + [("commit", c) for c in commits], key=lambda item: self.order(item, commits, td, starts))

        # originally: progress bar for planned tasks completed. issue: plan regenerated (i.e. all complete) --> "progress" lost
        # if plan:
            # n_done = len(plan) - len(todo)
            # st.progress(n_done / len(plan), text=f"{n_done}} tasks done")
        if items:
            kind, x = st.selectbox("working on", items, format_func=lambda it: td["task_name"][it[1]] if it[0] == "task" else f"{it[1]} (commitment)")
            if kind == "task":
                name = td["task_name"][x]
                st.write(f"{td['short_goal'][x]} · est {td['est_mins'][x]} mins · due {td['due MM/DD/YY'][x]} {td['due HH:MM'][x]}")
                st.write(f"mvp: {td['mvp'][x]}  \nmax: {td['max'][x]}")
                if td["notes"][x]:
                    st.write(f"notes so far: {td['notes'][x]} ({td['true_mins'][x]} mins)")
            else:
                name = x
                st.write(f"{commit[x]['time']} · {commit[x]['duration']} mins")
                if commit[x].get("notes"):
                    st.write(f"notes so far: {commit[x]['notes']}")
            with st.form("log", clear_on_submit=True):
                # commitments default to their scheduled duration
                mins = st.number_input("true mins", min_value=0, step=15, value=commit[x]["duration"] if kind == "commit" else 0)
                notes = st.text_area("notes")
                done = st.selectbox("done", ["N", "Y"])
                if st.form_submit_button("submit"):
                    if kind == "task":
                        self.planner.log_task(x, mins, notes, done)
                    else:
                        self.planner.log_commitment(x, notes, done)
                    self.planner.save()
                    if mins:
                        self.session.work_msg = wd.log_time(mins, name)
                    st.rerun()
        elif plan:
            st.success("all planned tasks and commitments done")
        else:
            st.info("no tasks planned, make a plan on the plan page")

    def add_past(self):
        # retroactive work logs, only written to the hours csv
        st.header("add past logs")

        with st.form("log info", clear_on_submit=True):
            new = {"task_name":"", "long_goal":"", "short_goal":"", "due MM/DD/YY":dt.date.today().strftime("%m/%d/%y"),
                    "due HH:MM":"23:59", "est_mins":0, "quartile":1, "mvp":"", "max":""}
            task = self.task_fields(new)
            name = task["task_name"].strip()
            task["true_mins"] = st.number_input("true_mins", min_value=0, step=15, value=0)
            task["notes"] = st.text_area("notes","")
            task["done"] = "Y"
            if st.form_submit_button("log") and name and task["due HH:MM"] and task["true_mins"]:
                t = self.planner.parse_due(task["due MM/DD/YY"], task["due HH:MM"]).timestamp()
                msg = self.workdata.log_time(task["true_mins"], name, t)
                self.planner.add_task(task)
                self.planner.save()
                st.success(f"logged {task["true_mins"]} mins of {name} on {task["due MM/DD/YY"]} at {task["due HH:MM"]}. {msg}")

        # retroactive daily notes, only written to the daily notes csv
        st.subheader("daily note")
        with st.form("past note", clear_on_submit=True):
            date = st.date_input("date", max_value="today", format="MM/DD/YYYY").strftime("%m/%d/%y")
            time = self.time_input("time written", "12:00 PM")
            note = st.text_area("note")
            if st.form_submit_button("add note") and time and note.strip():
                # stored as "HH:MM AM/PM", like notes added on the dashboard
                time = dt.datetime.strptime(time, "%H:%M").strftime("%I:%M %p")
                self.workdata.add_daily_note(date, time, note)
                st.success(f"added note for {date} at {time}")

        # retroactive grades, written to the grades csv
        st.subheader("grade")
        wr = self.get_review()
        types = [] if wr.grades() is None else list(wr.grades()["type"].unique()) # pick existing or type a new one
        with st.form("past grade", clear_on_submit=True):
            grade = {
                "name": st.text_input("name"),
                "class": st.selectbox("class", CLASSES),
                "type": st.selectbox("type", types, index=None, accept_new_options=True),
                "date": st.date_input("date", max_value="today", format="MM/DD/YYYY").strftime("%m/%d/%y"),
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
        options = [h, wo, we, m]
        keys = {h: "hour_goal", wo: "work_day_end", we: "week_start", m: "min_work_session"}
        # display header
        st.header(f"update settings: {', '.join(options)}")

        # choose the setting to update
        change = st.selectbox("select setting to change", options)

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

    def review_week(self):
        # display header
        st.header("review past week")

        # keep the review up across reruns (e.g. changing the chart view)
        if st.button("run review"):
            self.session.review_summary = None
            self.session.review = True
            # rebuild from current tasks
            self.session.wr = WeeklyReview(self.planner.state["task_dict"])

        if self.session.get("review"):

            wr = self.get_review()

            # Show week's grades for selected class, trends by assignment type
            st.subheader("Grades")
            course = st.selectbox("Select class", CLASSES)
            if wr.grades() is None:
                st.info("no grades.csv found")
            elif course:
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
            #                                                               wr.get_week_daily_notes(self.workdata.daily_notes))
            #st.text(self.session.review_summary)

    def assistant_page(self):
        st.header("Assistant")
        a = load_assistant()
        with st.spinner("Reviewing notes..."):
            # notes are cleared each time the page is opened, so this runs once per visit
            if not a.notes:
                a.load_docs_for_retrieval(self.planner.state["task_dict"], self.get_review().grades(), self.workdata.daily_notes)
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

        elif self.on_page("plan"):
            self.plan_page()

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
