import datetime as dt

from utils import Utils, GRADES_PATH, GRADE_COLS, HOURS_PATH
from workdata import read_logs
import pandas as pd

import plotly.express as px

# from assistant import Assistant

class WeeklyReview(Utils):
    def __init__(self, td):
        # td: all tasks dict -> df: all tasks dataframe
        df = pd.DataFrame(data=td)
        # include only complete tasks, exclude N or empty
        df = df[df["done"] == "Y"].copy()
        # convert true, est mins to int (stored as str after text input, or empty if not logged)
        for col in ["true_mins", "est_mins"]:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
        # get due date as datetime
        df["due"] = [self.parse_due(d, t) for d, t in zip(df["due MM/DD/YY"], df["due HH:MM"])]
        # store as instance var
        self.df = df

        self.grade_df = None

    def get_week_range(self):
        # determine start, end times = start of this day last week, end of yesterday
        now = dt.datetime.now()
        end = (now - dt.timedelta(days=1)).replace(hour=23, minute=59, second=59)
        start = (now - dt.timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
        return start, end

    def get_week_from_df(self):
        start, end = self.get_week_range()
        # get all completed tasks due between start and end, inclusive
        return self.df[(self.df["due"] <= end) & (self.df["due"] >= start)]

    def get_week_grades(self):
        # grades dated this week, None if no grades file
        grades = self.grades()
        if grades is None:
            return None
        start, end = self.get_week_range()
        return grades[[start <= self.parse_due(d, "12:00") <= end for d in grades["date"]]]

    def get_week_daily_notes(self, daily_notes):
        # daily_notes: "MM/DD/YY" -> list of (time written, note). keep this week's days
        start, end = self.get_week_range()
        return {date: notes for date, notes in daily_notes.items() if start.date() <= self.parse_due(date, "12:00").date() <= end.date()}

    def compare_mins(self):
        week = self.get_week_from_df()
        return px.scatter(week, x="est_mins", y="true_mins", hover_name="task_name", trendline="ols")

    def mins_error_over_time(self):
        self.df = self.df.sort_values(by="due", ascending=True)
        # determine difference between true and est mins. goal is to get at least as fast as est
        self.df["mins_error"] = self.df["est_mins"] - self.df["true_mins"]
        return px.line(self.df, x="due", y="mins_error",hover_name="task_name")

    def get_bar(self, view):
        """
        Bar graph, shows relative contribution of short, long goals to true_mins/day
        """
        # sort x values (day) for graph
        self.df = self.df.sort_values(by="due", ascending=True)
        self.df["date"] = [self.parse_due(d, "12:00") for d in self.df["due MM/DD/YY"]]
        # self.df["date"] = [d[:-6] for d in self.df["due"]]

        # total true mins per day per goal, kept in day order
        day_groups = self.df.groupby(["date", view], sort=False)["true_mins"].sum().reset_index()

        # e_by_day = {}

        # calculates a few things, incl:
        # average minutes spent per task on this day for this area
        #days = self.wdf["due MM/DD/YY"].value_counts()
        #for day, n in days:
        #    d = df.loc[df["due MM/DD/YY"] == day]
        #    e_by_day[day] = {}
        #    for a in AREAS:
        #        m = sum(d["est_mins"])
        #        e_by_day[day][a] = m/n

        # self.df["due"] = [self.parse_due(d, "12:00") for d in class_df["date"]]
        return px.bar(day_groups, x="date", y="true_mins", color=view)

    def get_hours_per_day(self):
        df = self.readwrite('read', HOURS_PATH, read_logs)
        if df.empty: # nothing logged yet
            return None
        df["day"] = pd.to_datetime(df["datetime"], unit="s").dt.normalize()
        # df["day"] = [self.parse_due(d, "12:00") for d in df["datetime"]]
        # days = df["datetime"].map(lambda t: dt.datetime.fromtimestamp(t).strftime("%Y-%m-%d"))
        # logs = df.rename(columns={"datetime": "day"})
        # df["day"] = days
        df = df.sort_values(by="day", ascending=True)
        day_groups = (df.groupby(["day"], sort=False)["mins"].sum()/60).reset_index().rename(columns={"mins": "hrs"})
        return px.scatter(day_groups, x="day", y="hrs", trendline="rolling", trendline_options=dict(function="mean", window=7), trendline_color_override="white")
    
    @staticmethod
    def read_grades(f):
        # class read as str to match AREAS. drop empty trailing columns
        return pd.read_csv(f, dtype={"class": str}).dropna(axis=1, how="all")

    @staticmethod
    def no_grades(e):
        return None

    def grades(self):
        # getter/setter for grades
        # load grades if we didn't run weekly review
        if self.grade_df is None:
            self.grade_df = self.readwrite('read', GRADES_PATH, self.read_grades, self.no_grades)
        return self.grade_df

    def write_grades(self, f):
        self.grade_df.to_csv(f, index=False, float_format="%g") # 97 not 97.0

    def add_grade(self, grade):
        # grade: col -> value for GRADE_COLS. rewrite the whole file to keep it current
        grades = self.grades()
        if grades is None: # no grades file yet
            self.grade_df = pd.DataFrame([grade], columns=GRADE_COLS)
        else:
            self.grade_df = pd.concat([grades, pd.DataFrame([grade])], ignore_index=True)
        self.readwrite('write', GRADES_PATH, self.write_grades)

    def grades_plots(self, course):
        # returns (assignment type, fig) per type for course
        grades = self.grades()
        class_df = grades[grades["class"] == course].copy()
        # set all times to 12:00, assumes no course has multiple same type assignments due on same day
        class_df["due"] = [self.parse_due(d, "12:00") for d in class_df["date"]]
        class_df = class_df.sort_values(by="due", ascending=True)
        figs = []
        types = class_df["type"].unique()
        for t in types:
            type_df = class_df[class_df["type"] == t]
            figs += [(t, px.line(type_df, x="due", y="score", hover_name="notes"))]
        return figs
