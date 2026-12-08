
import random
import time
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime, date, timedelta

from utils import Utils, HOURS_PATH, REWARDS_PATH, BREAKS_PATH, REWARDS_LOG_PATH
from settings import Settings
from db import get_conn, add_note
from queries import queries as q

LOG_COLS = ["datetime", "mins", "task"]

def read_logs(f):
    # no header row, first line is a log entry. empty file -> no logs (older pandas raises on empty)
    try:
        return pd.read_csv(f, header=None, names=LOG_COLS)
    except pd.errors.EmptyDataError:
        return pd.DataFrame(columns=LOG_COLS)

class WorkData(Utils):
    def __init__(self):
        '''
        Initializes WorkData object
            - rhr: hour milestones from REWARDS_PATH, used in break suggestion logic (int list)
            - breaks: break options from BREAKS_PATH (str list)
            - daily_goal: From settings hour_goal, goal total hr/day
            - logs_df: Load work logs from HOURS_PATH (pandas DataFrame)
        '''
        self.breaks = []
        self.rhr = []
        self.daily_goal = Settings()["hour_goal"]
        self.logs_df = self.readwrite('read', HOURS_PATH, read_logs, self.create_logs)

    def create_logs(self, e):
        # missing file -> create it empty, start with no logs
        if not isinstance(e, FileNotFoundError):
            raise e # else -> unexpected exception, raise
        self.readwrite('write', HOURS_PATH, lambda f: None)
        return pd.DataFrame(columns=LOG_COLS)

    def add_daily_note(self, day, time_written, note):
        # day datetime.date, time_written "HH:MM" (24h)
        conn = get_conn()
        with conn:
            add_note(conn, None, note, datetime.combine(day, datetime.strptime(time_written, "%H:%M").time()))

    def notes_on(self, day):
        # every note written on day (datetime.date): daily notes and notes on tasks, commitments, grades
        return [dict(r) for r in get_conn().execute(q["notes_on_day"], (day.strftime("%Y-%m-%d"),))]

    def load_rewards(self):
        '''
        Reads the rewards from the specified file and stores them in a dictionary.
        The rewards are expected to be in the format: "hours:reward_description".
        '''
        self.rewards = {}
        self.readwrite('read', REWARDS_PATH, self.read_rewards)
        self.rhr.sort()  # Sort asc for proper milestone tracking.

    def read_rewards(self, f):
        for line in f:
            try:
                hours, reward_desc = line.strip().split(":")
            except:
                raise Exception("Invalid line")
            self.rewards[float(hours)] = reward_desc
            self.rhr.append(float(hours))

    def get_rewards_hours(self):
        return self.rhr

    def set_breaks(self):
        '''
        Load from breaks.txt
        '''
        self.breaks = self.readwrite('read', BREAKS_PATH, lambda f: [l.strip() for l in f]) # list of break strings

    def get_day_logs(self, day):
        # day is a datetime.date, logs are unix timestamps. returns that day's logs with time as "HH:MM AM/PM"
        days = self.logs_df["datetime"].map(lambda t: datetime.fromtimestamp(t).date())
        logs = self.logs_df.loc[days == day].rename(columns={"datetime": "time"})
        logs["time"] = logs["time"].map(lambda t: datetime.fromtimestamp(t).strftime("%I:%M %p"))
        return logs

    def get_day_hrs(self, day):
        return self.get_day_logs(day)["mins"].sum()/60

    def get_first_day(self):
        # returns datetime.date, today if nothing logged yet
        if self.logs_df.empty:
            return datetime.now().date()
        return datetime.fromtimestamp(self.logs_df["datetime"].min()).date()

    def hours_heatmap(self, weeks=26, week_start="Sun"):
        '''
        Calendar heatmap of hours per day, one column per week, one row per weekday, ending this week
        Color (dark theme): none logged -> gray, then dark -> bright blue up to the daily hour goal (more than the goal stays brightest)
        '''
        days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
        days = days[days.index(week_start):] + days[:days.index(week_start)]
        today = date.today()
        first = today - timedelta(days=days.index(today.strftime("%a")) + 7*(weeks-1)) # start of first week
        logged = self.logs_df["datetime"].map(lambda t: datetime.fromtimestamp(t).date())
        hours = (self.logs_df["mins"].groupby(logged).sum() / 60).to_dict()

        # future days this week stay empty
        z = [[None]*weeks for _ in days]
        text = [[""]*weeks for _ in days]
        ticks = {}
        for k in range((today - first).days + 1):
            d = first + timedelta(days=k)
            z[k % 7][k // 7] = hours.get(d, 0)
            text[k % 7][k // 7] = f"{d:%m/%d/%Y}: {hours.get(d, 0):.2f} hrs"
            # label the first week of each month, and the first column if the next label isn't right beside it
            if k % 7 == 0 and (d.day <= 7 or (k == 0 and d.day <= 14)):
                ticks[k // 7] = d.strftime("%b")

        goal = max(self.daily_goal, 1)
        fig = go.Figure(go.Heatmap(
            z=z, text=text, hovertemplate="%{text}<extra></extra>", xgap=3, ygap=3, zmin=0, zmax=goal,
            colorscale=[[0, "rgba(128,128,128,0.15)"], [1e-6, "#184f95"], [0.25, "#256abf"], [0.5, "#3987e5"], [0.75, "#6da7ec"], [1, "#b7d3f6"]],
            colorbar=dict(title="hrs", thickness=10, len=0.9),
        ))
        fig.update_layout(height=230, margin=dict(l=0, r=0, t=10, b=0), plot_bgcolor="rgba(0,0,0,0)")
        fig.update_xaxes(tickvals=list(ticks), ticktext=list(ticks.values()), showgrid=False, zeroline=False)
        fig.update_yaxes(tickvals=list(range(7)), ticktext=days, autorange="reversed", showgrid=False, zeroline=False, scaleanchor="x")
        return fig

    def get_total_hrs(self):
        return self.logs_df["mins"].sum()/60

    def choose_break(self):
        if len(self.breaks):
            return random.choice(self.breaks)
        return "Break: 5-15mins" # if no breaks pre-written

    def log_time(self, mins_worked, task, t=None):
        # t is a unix timestamp, defaults to now (set for retroactive logs)

        # actually log the time, regardless of time worked
        t = t or time.time()
        # start on a new line if the file doesn't end with one
        newline = self.readwrite('read', HOURS_PATH, lambda f: f.read()[-1:] not in ("", "\n"))
        self.readwrite('append', HOURS_PATH, lambda f: f.write(("\n" if newline else "") + f"{t},{mins_worked},{task}\n"))

        # break choice logic - depends on time worked
        reward = ""
        chosen_break = ""

        if self.rhr and (self.get_total_hrs() + mins_worked / 60) >= self.rhr[0]:
            h = self.rhr[0]
            # reward for h hour milestone earned
            try: # automatically write rewards down (to remember later + preserve focus now)
                self.readwrite('append', REWARDS_LOG_PATH, lambda f: f.write(f"{h}:{self.rewards[h]}\n"))
                reward = f"Worked {h}hrs! See {REWARDS_LOG_PATH}. "
            except:
                reward = f"Worked {h}hrs! Earned {self.rewards[h]}. "

            self.rhr = self.rhr[1:] # remove milestone
            # Remove the first reward from txt file as it's been achieved
            lines = self.readwrite('read', REWARDS_PATH, lambda f: f.readlines())
            self.readwrite('write', REWARDS_PATH, lambda f: f.writelines(lines[1:])) # just write the next i+1 lines

        # separate, expect milestone rewards to be too time-consuming to replace breaks
        elif mins_worked >= 25:
            chosen_break = self.choose_break()

        self.logs_df.loc[len(self.logs_df)] = [t, mins_worked, task]
        return reward + chosen_break
