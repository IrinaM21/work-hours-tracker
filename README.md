# work-hours-tracker

A work-hours tracker built with Streamlit. Log minutes worked, see your daily history, watch a log-scale progress bar climb toward 10,000 hours, and earn break suggestions and milestone rewards along the way.

![App screenshot](./img/image1.png)

## Features

- **Log time** — enter minutes worked plus an optional task label.
- **Daily history** — pick a date (MM/DD/YYYY) to see every entry for that day.
- **Progress bar** — log-scale visualization from 10 → 10,000 total hours.
- **Break suggestions** — after any session of 25+ minutes, a random suggestion is drawn from `breaks.txt`.
- **Milestone rewards** — when total hours cross a threshold in `rewards.txt`, the matching reward is shown and removed from the file (each reward fires once).

## Setup

Requires Python 3.9+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
streamlit run app.py
```

## Data files

All three files must exist in the project root before launch. `hours.txt` may start empty; the other two should be populated with your own content.

### `breaks.txt`
One break suggestion per line e.g.

```
5min walk
5min stretch
clean room
```

### `rewards.txt`
One milestone per line in `hours:description` format. Rewards are consumed (removed from the file) once their hour threshold is crossed.

```
25:[your reward here]
50:[your reward here]
100:[your reward here]
```

### `hours.txt`
Auto-written by the app. Each line is `unix_timestamp,minutes,task`. Safe to leave empty initially; avoid hand-editing unless you know the format.

## Layout

- `app.py` — Streamlit UI
- `backend.py` — data loading, logging, and reward logic
- `breaks.txt` — break suggestions (user-provided)
- `rewards.txt` — milestone rewards (user-provided, consumed on hit)
- `hours.txt` — logged work entries (auto-written)

## Future work
- Smooth UI (remove "apply" button, reset form to default values after entering, etc)
- Enable entry deletion in app (currently: user must manually edit logs)
- Hour, task data visualization
- RAG-based Q+A about work data collected
- Smarter break suggestion (currently random)
- Smart reward suggestion (currently user generated)

## License

Licensed under the MIT License — see [LICENSE](LICENSE).
