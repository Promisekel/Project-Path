# Project Path

A local Streamlit app for planning and reviewing four 6-hour work quarters per day. Data is stored in `progress_tracker.db` beside the app.

## Run

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

The active-quarter clock uses the `Africa/Accra` timezone. SQLite is included with Python; no separate database setup is needed.

## Pages

- **Dashboard:** Active quarter, daily totals, Day/Night actual-hour donuts, and quarter status.
- **Daily plan:** Save focus area, optional project tag, deliverable, and 0–6 planned hours for each quarter.
- **Check-in:** Save actual hours, status, and blockers without changing the plan.
- **Weekly review:** Monday–Sunday focus-area totals and daily planned-versus-actual review.
- **Templates:** Save a day as a named template and apply it across any date range. Existing quarter plans are preserved unless overwrite is selected.
- **Projects & activity:** Create a project with a daily hours goal, define ordered workflow stages and tasks, track each task’s status, and log dated work sessions against tasks. Project activity is reported separately from quarter check-ins.

The sidebar groups saved projects under each focus category and shows completion progress. Upload an `.xlsx`, `.xlsm`, `.xls`, or `.csv` task schedule from the chosen category. Project stages, task fields, and extra columns are detected from each file, so schedules do not need to use one fixed template. Tasks unlock one at a time; overdue work remains visible until completed. Each imported project keeps its own tasks and stage grouping.
