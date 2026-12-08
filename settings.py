from utils import Utils, SETTINGS_PATH
import json

class Settings(Utils):

    @staticmethod
    def read_existing_settings(f):
        return json.load(f)

    def write_settings(self, f):
        json.dump(self.settings, f, indent=4)

    def create_new_settings(self, e):
        # if cannot read, must be an empty or missing file
        if not isinstance(e, (FileNotFoundError, EOFError, json.JSONDecodeError)):
            raise e # else -> unexpected exception, raise
        self.settings = {
            "hour_goal":8,
            "work_day_end":'11:59 PM',
            "week_start":'Sun',
            "min_work_session":25,
            "grade_weights":{} # class -> {assignment type -> weight %}, empty until set in settings
            }
        self.readwrite('write', SETTINGS_PATH, self.write_settings)
        return self.settings

    def __init__(self):
        # init with settings that are annoying to reset yourself on start
        self.settings = self.readwrite('read', SETTINGS_PATH, self.read_existing_settings, self.create_new_settings)
        self.settings.setdefault("grade_weights", {}) # settings files from before grade weights

    def __getitem__(self, setting):
        return self.settings[setting]

    #### settings updates. write on every update to keep current, do not expect freq updates ####

    def update(self, setting, new_val):
        self.settings[setting] = new_val
        self.readwrite('write', SETTINGS_PATH, self.write_settings) # no error handling, expect file exists (created for new users on init)
