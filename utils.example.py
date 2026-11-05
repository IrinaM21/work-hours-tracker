# copy to utils.py and fill in your own areas and classes:
#   cp utils.example.py utils.py

import datetime as dt

COLS = ["task_name","long_goal","short_goal","due MM/DD/YY","due HH:MM","est_mins","quartile","mvp","max","true_mins","done","notes"]
# short-term goals / areas tasks belong to. include your CLASSES here
AREAS = ["class1","class2","area1","area2"]
GRADE_COLS = ["name", "class", "type", "date", "score", "notes"]
# classes you track grades for, matched as str
CLASSES = ["class1", "class2"]
GOALS = ["goal1", "goal2", "goal3"]
QUARTILES = ["1", "2", "3", "4"]

# file paths, all read/written through Utils.readwrite
TASKS_PATH = "./tasks.pkl"
SETTINGS_PATH = "./settings.json"
GRADES_PATH = "./grades.csv"
DAILY_NOTES_PATH = "./daily_notes.csv"
HOURS_PATH = "refs/hours.csv"
REWARDS_PATH = "refs/rewards.txt"
BREAKS_PATH = "refs/breaks.txt"
REWARDS_LOG_PATH = "refs/rewards-log.txt"

class Utils:

    @staticmethod
    def get_readwrite_action(action, path):
        """
        Determine if/how to read/write based on action and path extension
        Args:   action (str) expects only 'read', 'write', or 'append'
                path (str)  file path
        Returns: str, i.e. 'rb' for .pkl
        """
        act = {"read": "r", "write": "w", "append": "a"}[action]
        if path.endswith('.pkl'):
            act += "b"
        return act

    def readwrite(self, action, path, do_if_path, handle_except=None):
        """
        Attempt to read a file and perform operations as necessary, handle exceptions
        Args:   path (str) the path to the file
                do_if_path (func) operations on the file if it exists
                handle_except (func) what to do if it doesn't
        Returns: output of do_if_path or handle_except
        """
        a = self.get_readwrite_action(action, path)
        try:
            with open(path, a) as f:
                return do_if_path(f)
        except Exception as e:
            # handle exception as specified. if not, raise bc this was unexpected
            if handle_except:
                return handle_except(e)
            raise e

    @staticmethod
    def parse_due(day, time):
        # "MM/DD/YY", "HH:MM" -> datetime
        return dt.datetime.strptime(day + " " + time, "%m/%d/%y %H:%M")

    @staticmethod
    def convert_24h(time):
        # "HH:MM XM" -> "HH:MM"
        hh, mm = time[:-2].strip().split(":")
        hh = int(hh) % 12
        if time[-2:].lower() == "pm":
            hh += 12
        return f"{hh:02d}:{mm}"
