import math

import streamlit as st

from backend import WorkData

title = "Work Hours Tracker"
st.set_page_config(page_title=title, page_icon="✨")
st.title(title)

wd = WorkData(break_path="breaks.txt", hours_path="hours.txt")
wd.get_breaks()
wd.load_rewards()
wd.get_hours()

TICKS = [10, 25, 50, 100, 200, 500, 1000, 2000, 5000, 10000]

def _pct(v: float) -> float:
    return math.log10(max(v, 1)) / math.log10(TICKS[-1]) * 100

fill_pct = min(_pct(wd.total_hours), 100)
tick_html = "".join(
    f'<div style="position:absolute;left:{_pct(t)}%;top:-4px;height:36px;'
    f'width:1px;background:#333;"></div>'
    f'<div style="position:absolute;left:{_pct(t)}%;top:34px;'
    f'transform:translateX(-50%);font-size:10px;color:#444;">{t}</div>'
    for t in TICKS
)
st.markdown(
    f'<div style="margin:1em 0 2.5em 0;">'
    f'<div style="font-size:0.9em;margin-bottom:6px;">'
    f'Total hours worked: <b>{wd.total_hours:.2f}</b></div>'
    f'<div style="position:relative;height:28px;background:#eee;border-radius:4px;">'
    f'<div style="position:absolute;left:0;top:0;height:100%;width:{fill_pct}%;'
    f'background:steelblue;border-radius:4px;"></div>'
    f'{tick_html}</div></div>',
    unsafe_allow_html=True,
)

day = st.date_input("Show hours for day", value=None, format="MM/DD/YYYY")
if day:
    key = day.strftime("%Y-%m-%d")
    total = 0
    for h, task in wd.entries_per_day.get(key, []):
        st.write(f"- {h:.2f}h — {task or '(no task)'}")
        total += h
    st.write(f"{total:.2f} hours logged on {day.strftime('%m/%d/%Y')}")

mins = st.number_input("Minutes worked", min_value=0, step=5, value=0)
task = st.text_input("Task", value="")
if st.button("Log") and mins > 0:
    result = wd.log_time(mins, task)
    if result:
        st.success(result)
    else:
        st.info(f"Logged {mins} minutes.")
