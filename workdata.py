
import csv
import random
import time
import pandas as pd
from datetime import datetime

from utils import Utils, DAILY_NOTES_PATH, HOURS_PATH, REWARDS_PATH, BREAKS_PATH, REWARDS_LOG_PATH
from settings import Settings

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
            - daily_notes: "MM/DD/YY" -> list of (time written, note) that day, from DAILY_NOTES_PATH
        '''
        self.breaks = []
        self.rhr = []
        self.daily_goal = Settings()["hour_goal"]
        self.logs_df = self.readwrite('read', HOURS_PATH, read_logs, self.create_logs)
        self.daily_notes = {}
        self.load_daily_notes()

    def create_logs(self, e):
        # missing file -> create it empty, start with no logs
        if not isinstance(e, FileNotFoundError):
            raise e # else -> unexpected exception, raise
        self.readwrite('write', HOURS_PATH, lambda f: None)
        return pd.DataFrame(columns=LOG_COLS)

    @staticmethod
    def read_daily_notes(f):
        # one row per note -> "MM/DD/YY" -> list of (time written "HH:MM AM/PM", note)
        daily_notes = {}
        for row in csv.DictReader(f):
            daily_notes.setdefault(row["date"], []).append((row.get("time") or "", row["note"])) # older rows have no time
        return daily_notes

    def write_daily_notes(self, f):
        writer = csv.writer(f)
        writer.writerow(["date", "time", "note"])
        for date, notes in self.daily_notes.items():
            for time_written, note in notes:
                writer.writerow([date, time_written, note])

    def create_daily_notes(self, e):
        # if cannot read, must be a missing file -> create with just the header
        if not isinstance(e, FileNotFoundError):
            raise e # else -> unexpected exception, raise
        self.daily_notes = {}
        self.readwrite('write', DAILY_NOTES_PATH, self.write_daily_notes)
        return self.daily_notes

    def load_daily_notes(self):
        self.daily_notes = self.readwrite('read', DAILY_NOTES_PATH, self.read_daily_notes, self.create_daily_notes)
        return self.daily_notes

    def add_daily_note(self, date, time_written, note):
        # date "MM/DD/YY", time_written "HH:MM AM/PM". rewrite the whole file to keep it current
        self.daily_notes.setdefault(date, []).append((time_written, note.strip()))
        self.readwrite('write', DAILY_NOTES_PATH, self.write_daily_notes)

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
