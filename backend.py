import os
import random
import time

class WorkData:
    def __init__(self, break_path, hours_path):
        ''' 
        Initializes the WorkData class with paths to the breaks and hours files.
            - break_path: Path to the file containing break suggestions.
            - hours_path: Path to the file where work hours are logged.
        '''
        self.break_path = break_path
        self.hours_path = hours_path
        self.reward_path = "rewards.txt"  # Path to the file containing rewards for achieving certain hours milestones.
        self.reward_hours = []
    
    def load_rewards(self):
        '''
        Reads the rewards from the specified file and stores them in a dictionary.
        The rewards are expected to be in the format: "hours:reward_description".
        '''
        self.rewards = {}
        with open(self.reward_path, 'r') as f:
            for line in f:
                hours, reward_desc = line.strip().split(":")
                self.rewards[float(hours)] = reward_desc
                self.reward_hours.append(float(hours))
        self.reward_hours.sort()  # Ensure the reward hours are sorted for proper milestone tracking.
    
    def get_breaks(self):
        '''
        Reads the break suggestions from the specified file and stores them in a list.
        '''
        with open(self.break_path, 'r') as f:
            breaks = f.read().splitlines()
        self.breaks = breaks
    
    def get_hours(self):
        '''
        Reads the logged work entries from the specified file, groups them by day,
        and sums up the total hours.
        Entries_per_day to be used for future features like RL based task scheduling and break suggestions
        based on work patterns.
        Total_hours used for long-term rewards and tracking overall productivity.
        '''
        self.entries_per_day = {}
        with open(self.hours_path, 'r') as f:
            for line in f:
                t, mins, task = line.strip().split(',', 2)
                day = time.strftime("%Y-%m-%d", time.localtime(float(t)))
                self.entries_per_day.setdefault(day, []).append((float(mins) / 60, task))
        self.total_hours = sum(h for entries in self.entries_per_day.values() for h, _ in entries)

    def choose_break(self):
        num_breaks = len(self.breaks)
        if num_breaks > 0:
            chosen_break = random.choice(self.breaks)
        else:
            chosen_break = ""
        return chosen_break
    
    def log_time(self, mins_worked, task=""):
        chosen_break = ""

        self.total_hours += mins_worked / 60
        if self.total_hours >= self.reward_hours[0]:
            chosen_break = self.rewards[self.reward_hours[0]]
            # Remove the first reward from txt file as it's been achieved
            tmp_path = self.reward_path + ".tmp"
            with open(self.reward_path, 'r') as f:
                lines = f.readlines()
            with open(tmp_path, 'w') as f:
                for line in lines:
                    if float(line.strip().split(':')[0]) != self.reward_hours[0]:
                        f.write(line)
            os.replace(tmp_path, self.reward_path)

        elif mins_worked >= 25:
            chosen_break = self.choose_break()
        
        t = time.time()
        with open(self.hours_path, 'a') as f:
            f.write(f"{t},{mins_worked},{task}\n")
        return chosen_break
