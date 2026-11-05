# work-hours-tracker

A personal work-hours tracker and planner built with Streamlit. Logs minutes worked, plans day + week around deadlines and commitments. Includes plots for time-management analysis, and break suggestions, and milestone rewards for hours worked.

Made for one person's workflow (classes, areas, and goals are set in `utils.py`), not as a polished product.

## Features

- **Dashboard**: total hours worked on a progress bar ticked at your next reward milestones. pick a date (MM/DD/YYYY) to see every session logged that day + notes.
- **Log time**: log minutes worked against a task, mark if the task is complete, and add notes on the work process.
- **Tasks**: add, edit, delete, and log tasks in app. tasks >= 4 hours due within a week are split into 2 hour blocks spread between now and the deadline.
- **Commitments**: fixed-time events (day, time, duration). their time is subtracted from available work time when planning.
- **Planning**: plan today or the next week. tasks are ordered by Eisenhower quartile, then deadline, and added until the daily hour goal or work day end is reached.
- **Weekly review**: analyze past trends to inform future planning. shows results (grade trends per class and assignment type). charts visualize time management: changes in productivity over time (hours per day with a 7 day rolling mean), which tasks took longer than expected (est vs true mins), how time is allocated (efficiency per day by long/short goal), and how much daily work deviates from the plan (estimate error over time). + LLM summary of daily notes (in progress)
- **Grades and daily notes**: add grades and timestamped daily notes in app.
- **Add past logs**: log sessions retroactively.
- **Settings**: daily hour goal (default 8h), work day end, week start, min work session.
- **Break suggestions**: when the logged session is at least 25min, a random suggestion is drawn from `refs/breaks.txt`.
- **Milestone rewards**: when total hours cross a threshold in `refs/rewards.txt`, the reward is written to `refs/rewards-log.txt` and removed from the file (each reward fires once).
- **Assistant** (disabled in sidebar for now): RAG Q+A over task notes, grades, and daily notes. retrieves with BM25 + semantic search (all-MiniLM-L6-v2) and answers with a local Mistral-7B-Instruct (llama.cpp).

## Demo
### Dashboard with total hours progress bar, a day's logs and notes, and the current task log form
![Dashboard with total hours progress bar, a day's logs and notes, and the current task log form](imgs/dashboard.png)

### Plan page with the week's planned tasks ordered by quartile and deadline
![Plan page with the week's planned tasks ordered by quartile and deadline](imgs/plan.png)

### Tasks page with the task table, area checkboxes, and add task form
![Tasks page with the task table, area checkboxes, and add task form](imgs/tasks.png)

### Commitments page with today's and upcoming commitments
![Commitments page with today's and upcoming commitments](imgs/commitments.png)

### Weekly review with grade trends, hours per day, est vs true mins, estimate error, and mins per day by goal
![Weekly review with grade trends, hours per day, est vs true mins, estimate error, and mins per day by goal](imgs/weekly_review.png)

### Add past logs page with forms for past work sessions, daily notes, and grades
![Add past logs page with forms for past work sessions, daily notes, and grades](imgs/add_past_logs.png)

## Setup

Requires Python 3.12+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp utils.example.py utils.py
```

Then edit `AREAS`, `CLASSES`, and `GOALS` in `utils.py` to match your own. `utils.py` is gitignored so your personal values stay local.

## Run

```bash
streamlit run main.py
```

## Data files

All data files are personal and gitignored.

### `refs/breaks.txt`
One break suggestion per line.

### `refs/rewards.txt`
One milestone per line in `hours:description` format, ascending. Rewards are consumed (removed from the file) once their hour threshold is crossed. They are displayed with `st.success` and logged in rewards-log.txt (to save time recalling, planning etc).

```
25:[your reward here]
50:[your reward here]
100:[your reward here]
```

### `settings.json`
`hour_goal`, `work_day_end`, `week_start`, `min_work_session`.

### `tasks.pkl`
Pickled `{"task_dict": ..., "commitments": ...}`. All task values are stored as str.

Task attributes:
- task_name: the name of the task
- long_goal: associated long-term goal, from `GOALS`
- short_goal: associated short-term goal/area towards long_goal
- due MM/DD/YY: deadline date
- due HH:MM: deadline time (24h)
- est_mins: expected duration in minutes
- quartile: Eisenhower matrix quartile, where Urgent=[Q1,Q3], Important=[Q1,Q2]
- mvp: short description of minimum requirements
- max: short description of additional steps to complete if time remains
- true_mins: actual time spent on task in minutes, empty until first log
- done: "Y" or "N"
- notes: notes on work process, i.e. why true_mins > est_mins. appended with "; " on each log

Commitment attributes (keyed by name): day (MM/DD/YY), time (HH:MM, 24h), duration (mins), notes, done.

### `daily_notes.csv`
Columns `date,time,note`.

### `grades.csv`
Columns `name,class,type,date,score,notes`. created on first grade added.

### `refs/rewards-log.txt`
Earned rewards, one `hours:description` per line.

## Layout

- `main.py`: entry point
- `app.py`: Streamlit UI, one method per page
- `planner.py`: tasks, commitments, planning logic
- `workdata.py`: hour logs, daily notes, breaks, rewards
- `weeklyreview.py`: weekly review charts, grades
- `assistant.py`: retrieval + local LLM
- `settings.py`: settings load/save
- `utils.example.py`: template for `utils.py` (gitignored), with shared constants (columns, areas, classes, file paths) and file read/write helpers

## Future work

- Planner: refactor `plan()` to separate day and week planning, and add a work start time setting (week plans currently start each day at midnight)
- Dashboard: refactor how the top 5 focus tasks are picked
- Assistant: chunk notes so retrieval fits the LLM context limit (currently exceeds it, so the page is disabled), and split into subagents
- Agent (tools: scrape tasks from user input websites, chat, custom visualizations, update tasks, better duration prediction and task recommendation)
- Smarter break suggestion (currently random)
- Smart reward suggestion (currently user generated)

## License

Licensed under the MIT License — see [LICENSE](LICENSE).
