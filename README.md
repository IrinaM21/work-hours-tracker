# work-hours-tracker

A personal work-hours tracker and planner built with Streamlit. Logs minutes worked, plans day + week around deadlines and commitments. Includes plots for time-management analysis, and break suggestions, and milestone rewards for hours worked.

Made for one person's workflow (classes, areas, and goals are set in `utils.py`), not as a polished product.

## Features

- **Dashboard**: total hours worked on a progress bar ticked at your next reward milestones, a plan button, today's plan, and a searchable task/commitment picker to log work.
- **Notes**: a calendar heatmap of hours per day over the last 6 months (brightest at the daily hour goal). pick a date (MM/DD/YYYY) to see every session logged that day + notes, and add notes to that day (stamped now for today, or at a chosen time for past days).
- **Log time**: log minutes worked against a task, mark if the task is complete, and add notes on the work process.
- **Tasks**: add, edit, delete, and log tasks in app. tasks >= 2 hours are split into even blocks of about 1 hour, spread between now and the deadline.
- **Commitments**: fixed-time events (day, time, duration). their time is subtracted from available work time when planning.
- **Planning**: plan today and the week ahead from the dashboard, with work ending at the work day end setting. tasks are ordered by due day, then priority (quartile importance + grade priority, where classes with a lower estimated grade rank higher), and added until the daily hour goal or work day end is reached.
- **Weekly review**: analyze past trends to inform future planning. shows results (estimated grade per class as a bar with the task priority it adds, grade trends per class and assignment type). charts visualize time management: changes in productivity over time (hours per day with a 7 day rolling mean), which tasks took longer than expected (est vs true mins), how time is allocated (efficiency per day by long/short goal), and how much daily work deviates from the plan (estimate error over time). + LLM summary of daily notes (in progress)
- **Grades and daily notes**: add grades and timestamped daily notes in app (grades on add past logs, notes on the notes page). set each class's assignment type weights in settings to see an estimated grade on the weekly review page.
- **Add past logs**: log sessions retroactively.
- **Settings**: daily hour goal (default 8h), work day end, week start, min work session.
- **Break suggestions**: when the logged session is at least 25min, a random suggestion is drawn from `refs/breaks.txt`.
- **Milestone rewards**: when total hours cross a threshold in `refs/rewards.txt`, the reward is written to `refs/rewards-log.txt` and removed from the file (each reward fires once).
- **Assistant** (disabled in sidebar for now): RAG Q+A over task notes, grades, and daily notes. retrieves with BM25 + semantic search (all-MiniLM-L6-v2) and answers with a local Mistral-7B-Instruct (llama.cpp).

## Demo

Screenshots use generated demo data.

### Dashboard with total hours progress bar, today's plan with commitments, and the log form for the task being worked on
![Dashboard with total hours progress bar, today's plan with commitments, and the log form for the task being worked on](imgs/dashboard.png)

### Notes page with the hours heatmap, a day's logged sessions, and that day's notes
![Notes page with the hours heatmap, a day's logged sessions, and that day's notes](imgs/notes.png)

### Tasks page with the task table, area checkboxes, and add task form
![Tasks page with the task table, area checkboxes, and add task form](imgs/tasks.png)

### Commitments page with upcoming commitments and the add commitment form
![Commitments page with upcoming commitments and the add commitment form](imgs/commitments.png)

### Weekly review with estimated grades, grade trends, hours per day, est vs true mins, estimate error, and mins per day by goal
![Weekly review with estimated grades, grade trends, hours per day, est vs true mins, estimate error, and mins per day by goal](imgs/weekly_review.png)

### Add past logs page with forms for past work sessions and grades
![Add past logs page with forms for past work sessions and grades](imgs/add_past_logs.png)

### Settings page with assignment type weights for a class
![Settings page with assignment type weights for a class](imgs/settings.png)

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

To bring over data from before the switch to SQLite (`tasks.pkl`, `grades.csv`, `daily_notes.csv`, moved into `refs/`), run once:

```bash
python migrate.py
```

Then:

```bash
streamlit run main.py
```

## Data files

All data files are personal and gitignored. Tasks, commitments, grades, and notes are in `work.db` (SQLite); hours, rewards, breaks, and settings stay in their files. See [design-decisions/data.md](design-decisions/data.md) for the schema.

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

### `work.db`
SQLite, created on first run. Dates are ISO text (`YYYY-MM-DD`, `YYYY-MM-DD HH:MM`), shown as MM/DD/YYYY in the app.

- `items`: one id per task, commitment, or grade, so ids are unique across all three
- `tasks`: task_name, long_goal (from `GOALS`), short_goal (area), due, est_mins, quartile (Eisenhower, Urgent=[Q1,Q3], Important=[Q1,Q2]), mvp (minimum requirements), max (extra steps if time remains), true_mins, done (0/1)
- `commitments`: name, start, duration (mins), done (0/1)
- `grades`: name, class, type, date, score
- `notes`: notes on a task, commitment, or grade (`item_id`), or daily notes (`item_id` NULL), with the date and time written

### `refs/hours.csv`
Work log, one `unix time,mins,task or commitment name` per line.

### `refs/rewards-log.txt`
Earned rewards, one `hours:description` per line.

## Layout

- `main.py`: entry point
- `app.py`: Streamlit UI, one method per page
- `db.py`: SQLite connection and shared note/id helpers
- `queries.py`: schema and all SQL queries
- `migrate.py`: one-time move of old pkl/csv data into `work.db`
- `planner.py`: tasks, commitments, planning logic
- `workdata.py`: hour logs, notes, breaks, rewards
- `weeklyreview.py`: weekly review charts, grades
- `assistant.py`: retrieval + local LLM
- `settings.py`: settings load/save
- `utils.example.py`: template for `utils.py` (gitignored), with shared constants (areas, classes, goals, file paths) and file read/write helpers

## Future work

- Planner: refactor `plan()` to separate day and week planning, and add a work start time setting (week plans currently start each day at midnight)
- Assistant: chunk notes so retrieval fits the LLM context limit (currently exceeds it, so the page is disabled), and split into subagents
- Agent (tools: scrape tasks from user input websites, chat, custom visualizations, update tasks, better duration prediction and task recommendation)
- Smarter break suggestion (currently random)
- Smart reward suggestion (currently user generated)

## License

Licensed under the MIT License — see [LICENSE](LICENSE).
