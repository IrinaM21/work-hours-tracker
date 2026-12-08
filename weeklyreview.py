import datetime as dt

from utils import Utils, HOURS_PATH
from workdata import read_logs
from db import get_conn, new_item, add_note
from queries import queries as q
import pandas as pd

import plotly.express as px

# from assistant import Assistant

class WeeklyReview(Utils):
    '''
    Weekly review charts and grades. Grades are in sqlite (see db.py), pandas is only used to hand rows to charts/tables
    '''
    def __init__(self):
        self.conn = get_conn()
        # all finished tasks, by due, for the task charts
        df = pd.read_sql_query(q["done_tasks"], self.conn)
        df["due"] = pd.to_datetime(df["due"])
        self.df = df

    def get_week_range(self):
        # determine start, end times = start of this day last week, end of yesterday
        now = dt.datetime.now()
        end = (now - dt.timedelta(days=1)).replace(hour=23, minute=59, second=59)
        start = (now - dt.timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
        return start, end

    def get_week_days(self):
        # week range as stored days, 'YYYY-MM-DD'
        start, end = self.get_week_range()
        return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")

    def get_week_from_df(self):
        start, end = self.get_week_range()
        # get all completed tasks due between start and end, inclusive
        return self.df[(self.df["due"] <= end) & (self.df["due"] >= start)]

    def get_week_grades(self):
        # grades dated this week, for display, dates as MM/DD/YYYY
        df = pd.read_sql_query(q["grades_between"], self.conn, params=self.get_week_days())
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%m/%d/%Y")
        return df.drop(columns=["id", "kind"])

    def get_daily_notes(self, start="0000-01-01", end="9999-12-31"):
        # daily notes between days 'YYYY-MM-DD' (default all), "YYYY-MM-DD" -> list of (time written, note)
        daily_notes = {}
        for r in self.conn.execute(q["daily_notes_between"], (start, end)):
            daily_notes.setdefault(r["date"], []).append((r["time"] or "", r["note"]))
        return daily_notes

    def get_week_daily_notes(self):
        return self.get_daily_notes(*self.get_week_days())

    def get_all_grades(self):
        # every grade with notes, as row dicts
        return [dict(r) for r in self.conn.execute(q["grades_between"], ("0000-01-01", "9999-12-31"))]

    def compare_mins(self):
        week = self.get_week_from_df()
        return px.scatter(week, x="est_mins", y="true_mins", hover_name="task_name", trendline="ols")

    def mins_error_over_time(self):
        # determine difference between true and est mins. goal is to get at least as fast as est. df is already by due
        self.df["mins_error"] = self.df["est_mins"] - self.df["true_mins"]
        return px.line(self.df, x="due", y="mins_error",hover_name="task_name")

    def get_bar(self, view):
        """
        Bar graph, shows relative contribution of short, long goals to true_mins/day
        """
        # day of each task, df is already by due so days stay in order
        self.df["date"] = self.df["due"].dt.normalize()

        # total true mins per day per goal, kept in day order
        day_groups = self.df.groupby(["date", view], sort=False)["true_mins"].sum().reset_index()
        return px.bar(day_groups, x="date", y="true_mins", color=view)

    def get_hours_per_day(self):
        df = self.readwrite('read', HOURS_PATH, read_logs)
        if df.empty: # nothing logged yet
            return None
        df["day"] = pd.to_datetime(df["datetime"], unit="s").dt.normalize()
        df = df.sort_values(by="day", ascending=True)
        day_groups = (df.groupby(["day"], sort=False)["mins"].sum()/60).reset_index().rename(columns={"mins": "hrs"})
        return px.scatter(day_groups, x="day", y="hrs", trendline="rolling", trendline_options=dict(function="mean", window=7), trendline_color_override="white")

    def has_grades(self):
        return self.conn.execute(q["count_grades"]).fetchone()[0] > 0

    def grade_types(self, course=None):
        # assignment types used so far, for course if given
        if course is None:
            return [r["type"] for r in self.conn.execute(q["grade_types"])]
        return [r["type"] for r in self.conn.execute(q["class_grade_types"], (course,))]

    def add_grade(self, grade):
        # grade: name, class, type, date 'YYYY-MM-DD', score, notes
        with self.conn:
            i = new_item(self.conn, "grade")
            self.conn.execute(q["add_grade"], (i, grade["name"].strip(), grade["class"], grade["type"], grade["date"], grade["score"]))
            add_note(self.conn, i, grade.get("notes", ""), dt.datetime.fromisoformat(grade["date"]), timed=False) # grades have no time
        return i

    def estimate_grade(self, course, weights):
        """
        Weighted average of course's per-type average scores (scores in %)
        Args:   course (str) class name
                weights (dict) class -> {type -> weight %}, from settings
        Returns: float, or None if no weights/grades, or a graded type has no weight
        """
        w = weights.get(course)
        if not w:
            return None
        means = {r["type"]: r["mean"] for r in self.conn.execute(q["class_type_means"], (course,))}
        if not means or any(t not in w for t in means): # new type since weights were saved
            return None
        # types without grades yet are left out, remaining weights rescaled to 100%
        total = sum(w[t] for t in means)
        return sum(means[t] * w[t] for t in means) / total if total else None

    def class_priorities(self, weights):
        # class -> grade priority, (100 - estimate) / 25. classes without an estimate are left out (priority 0)
        estimates = {c: self.estimate_grade(c, weights) for c in weights}
        return {c: max(0, (100 - g) / 25) for c, g in estimates.items() if g is not None}

    def grades_plots(self, course):
        # returns (assignment type, fig) per type for course, oldest first
        class_df = pd.read_sql_query(q["class_grades"], self.conn, params=(course,))
        class_df["date"] = pd.to_datetime(class_df["date"])
        figs = []
        for t in class_df["type"].unique():
            type_df = class_df[class_df["type"] == t]
            figs += [(t, px.line(type_df, x="date", y="score", hover_name="notes"))]
        return figs
