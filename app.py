from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import db

TZ = ZoneInfo("Africa/Accra")
st.set_page_config(page_title="Project Path", page_icon="◷", layout="wide")
db.initialize()

st.markdown("""
<style>
  .block-container {max-width: 1180px; padding-top: 2rem;}
  [data-testid="stMetric"] {background: rgba(127, 127, 127, .12); padding: 16px; border-radius: 12px; border: 1px solid rgba(127, 127, 127, .22);}
  [data-testid="stMetricLabel"], [data-testid="stMetricValue"] {color: var(--text-color) !important;}
  .quarter-active {border-left: 4px solid #f08b61; padding: 12px 14px; background: rgba(240, 139, 97, .13); border-radius: 8px; color: var(--text-color);}
</style>
""", unsafe_allow_html=True)

st.title("Project Path")
st.caption("Organize projects by focus category, follow your task path, and keep progress saved.")
all_projects = db.list_projects()
projects_by_category = {}
for category in db.CATEGORIES:
    projects_by_category[category] = []
for project in all_projects:
    tasks_for_project = db.list_project_tasks(project["id"])
    if tasks_for_project and project["category"] in projects_by_category:
        project["tasks"] = tasks_for_project
        project["done_count"] = sum(task["status"] == "Done" for task in tasks_for_project)
        projects_by_category[project["category"]].append(project)
for category in db.CATEGORIES:
    projects_by_category[category].sort(key=lambda project: project["name"].casefold())

if "selected_category" not in st.session_state:
    st.session_state["selected_category"] = "Research/Pub"
if "selected_project_id" not in st.session_state:
    research_projects = projects_by_category["Research/Pub"]
    st.session_state["selected_project_id"] = research_projects[0]["id"] if research_projects else None
if "show_project_uploader" not in st.session_state:
    st.session_state["show_project_uploader"] = False

for category in db.CATEGORIES:
    with st.sidebar.expander(category, expanded=category == st.session_state["selected_category"]):
        category_projects = projects_by_category[category]
        if not category_projects:
            st.caption("No saved projects yet")
        for project in category_projects:
            task_count = len(project["tasks"])
            completion = round(100 * project["done_count"] / task_count) if task_count else 0
            card_key = f"project_card_{project['id']}"
            button_key = f"sidebar_project_{project['id']}"
            with st.container(key=card_key):
                st.html(f"""<style>
                  .st-key-{card_key} {{ position: relative; }}
                  .st-key-{card_key} button {{
                    background: linear-gradient(to right, #259b55 {completion}%, #cf4050 {completion}%);
                    border-color: rgba(255,255,255,.18);
                    min-height: 76px;
                    padding-right: 62px;
                  }}
                  .st-key-{card_key} button:hover {{
                    background: linear-gradient(to right, #259b55 {completion}%, #cf4050 {completion}%);
                    border-color: rgba(255,255,255,.38);
                  }}
                  .st-key-{card_key} .project-completion {{
                    position: absolute; right: 14px; top: 50%; transform: translateY(-50%);
                    font-weight: 800; font-size: 15px; color: #fff; pointer-events: none;
                  }}
                </style>""")
                if st.button(project["name"], key=button_key,
                             type="secondary", width="stretch"):
                    st.session_state["selected_category"] = category
                    st.session_state["selected_project_id"] = project["id"]
                    st.session_state["show_project_uploader"] = False
                    st.rerun()
                st.html(f'<span class="project-completion">{completion}%</span>')
        if st.button("＋ Upload a project", key=f"sidebar_upload_{category}", width="stretch"):
            st.session_state["selected_category"] = category
            st.session_state["selected_project_id"] = None
            st.session_state["show_project_uploader"] = True
            st.rerun()

selected_category = st.session_state["selected_category"]
page = "Projects & activity"
selected_date = datetime.now(TZ).date()


def current_quarter(now: datetime) -> tuple[str, str]:
    hour = now.hour
    if 6 <= hour < 12:
        return "Day", "Q1"
    if 12 <= hour < 18:
        return "Day", "Q2"
    if 18 <= hour < 24:
        return "Night", "Q1"
    return "Night", "Q2"


def week_bounds(day: date) -> tuple[date, date]:
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=6)


def make_donut(title: str, value: float) -> go.Figure:
    done = max(0, min(float(value), 12))
    fig = go.Figure(go.Pie(
        values=[done, 12 - done], labels=["Actual hours", "Remaining capacity"], hole=.72,
        marker_colors=["#4568dc", "#e9edf5"], sort=False, textinfo="none",
        hovertemplate="%{label}: %{value:.1f} h<extra></extra>"))
    fig.update_layout(title=title, height=270, margin=dict(t=45, b=5, l=5, r=5),
                      showlegend=True, legend=dict(orientation="h", y=-.05),
                      annotations=[dict(text=f"{done:g}<br><span style='font-size:12px'>of 12 h</span>",
                                        x=.5, y=.5, font_size=22, showarrow=False)])
    return fig


if page == "Daily plan":
    st.header("Daily plan")
    st.write(f"Set up the four blocks for **{selected_date.strftime('%A, %d %B %Y')}**.")
    entries = db.get_day(selected_date)
    with st.form("daily_plan_form"):
        planned = []
        for i, item in enumerate(entries):
            st.markdown(f"#### {item['cycle']} {item['quarter']} · {item['label']}")
            c1, c2, c3 = st.columns([1.1, 1.2, 2.4])
            category_options = [""] + list(db.CATEGORIES)
            category = c1.selectbox("Focus area", category_options,
                                    index=category_options.index(item["category"]) if item["category"] in category_options else 0,
                                    key=f"plan_cat_{i}")
            hours = c2.number_input("Planned hours", min_value=0.0, max_value=6.0, step=.5,
                                    value=float(item["planned_hours"]), key=f"plan_hours_{i}")
            task = c3.text_input("Deliverable / task", value=item["planned_task"], key=f"plan_task_{i}")
            sub = st.text_input("Project tag (optional)", value=item["sub_project"], key=f"plan_sub_{i}")
            planned.append({**item, "category": category, "planned_hours": hours,
                            "planned_task": task, "sub_project": sub})
        if st.form_submit_button("Save all four quarters", type="primary", width="stretch"):
            db.save_plan(selected_date, planned)
            st.success("Daily plan saved. Your check-in values were preserved.")

elif page == "Check-in":
    st.header("Daily check-in")
    st.write(f"Record what you completed on **{selected_date.strftime('%A, %d %B %Y')}**.")
    entries = db.get_day(selected_date)
    with st.form("checkin_form"):
        updated = []
        for i, item in enumerate(entries):
            st.markdown(f"#### {item['cycle']} {item['quarter']} · {item['label']}")
            st.caption(f"Plan: {item['category'] or 'No focus area'} · {item['planned_hours']:g} h · {item['planned_task'] or 'No deliverable'}")
            c1, c2, c3 = st.columns([1, 1.2, 2.2])
            actual = c1.number_input("Actual hours", min_value=0.0, max_value=6.0, step=.5,
                                     value=float(item["actual_hours"]), key=f"actual_{i}")
            statuses = ["Not started", "Completed", "Partial", "Missed"]
            status = c2.selectbox("Status", statuses,
                                  index=statuses.index(item["status"]) if item["status"] in statuses else 0,
                                  key=f"status_{i}")
            notes = c3.text_input("Blockers / notes", value=item["notes"], key=f"notes_{i}")
            updated.append({**item, "actual_hours": actual, "status": status, "notes": notes})
        if st.form_submit_button("Save check-in", type="primary", width="stretch"):
            db.save_checkin(selected_date, updated)
            st.success("Check-in saved. Your planned hours remain unchanged.")

elif page == "Dashboard":
    now = datetime.now(TZ)
    active = current_quarter(now)
    st.header("Today at a glance")
    st.markdown(f"<div class='quarter-active'><b>Active block · {active[0]} {active[1]}</b> &nbsp; Local time in Accra: {now:%H:%M}</div>",
                unsafe_allow_html=True)
    rows = db.get_day(selected_date)
    planned_total = sum(r["planned_hours"] for r in rows)
    actual_total = sum(r["actual_hours"] for r in rows)
    a, b, c = st.columns(3)
    a.metric("Planned", f"{planned_total:g} h")
    b.metric("Actual", f"{actual_total:g} h")
    c.metric("Execution", f"{actual_total / planned_total * 100:.0f}%" if planned_total else "—")
    left, right = st.columns(2)
    for column, cycle in [(left, "Day"), (right, "Night")]:
        hrs = sum(r["actual_hours"] for r in rows if r["cycle"] == cycle)
        column.plotly_chart(make_donut(f"{cycle} cycle · actual vs 12 h capacity", hrs), width="stretch")
    st.subheader("Quarter status")
    st.dataframe(pd.DataFrame([{"Quarter": f"{r['cycle']} {r['quarter']}", "Time": r["label"],
                               "Focus": r["category"] or "—", "Project": r["sub_project"] or "—",
                               "Deliverable": r["planned_task"] or "—", "Plan": r["planned_hours"],
                               "Actual": r["actual_hours"], "Status": r["status"]} for r in rows]),
                 hide_index=True, width="stretch")

elif page == "Weekly review":
    st.header("Weekly review")
    start, end = week_bounds(selected_date)
    st.caption(f"Monday–Sunday · {start:%d %b} to {end:%d %b %Y}")
    records = db.get_range(start, end)
    frame = pd.DataFrame(records)
    if frame.empty:
        st.info("No entries for this week yet. Plan a day and log actual hours to see the review.")
    else:
        areas = list(db.CATEGORIES)
        grouped = frame.groupby("category")[["planned_hours", "actual_hours"]].sum().reindex(areas, fill_value=0).reset_index()
        chart = go.Figure()
        chart.add_bar(name="Planned", x=grouped["category"], y=grouped["planned_hours"], marker_color="#9aa8c7")
        chart.add_bar(name="Actual", x=grouped["category"], y=grouped["actual_hours"], marker_color="#4568dc")
        chart.update_layout(barmode="group", xaxis_title="Focus area", yaxis_title="Hours", height=360,
                            margin=dict(t=20, b=20), legend=dict(orientation="h", y=1.12))
        st.plotly_chart(chart, width="stretch")
        daily = frame.groupby("date")[["planned_hours", "actual_hours"]].sum()
        all_days = pd.date_range(start, end, freq="D").strftime("%Y-%m-%d")
        daily = daily.reindex(all_days, fill_value=0)
        daily["execution_pct"] = daily.apply(lambda r: r.actual_hours / r.planned_hours * 100 if r.planned_hours else 0, axis=1)
        daily_view = daily.reset_index(names="Date")
        daily_view["Day"] = pd.to_datetime(daily_view["Date"]).dt.strftime("%a %d")
        st.subheader("Daily execution")
        st.bar_chart(daily_view.set_index("Day")[["planned_hours", "actual_hours"]], color=["#9aa8c7", "#4568dc"])
        st.dataframe(daily_view[["Day", "planned_hours", "actual_hours", "execution_pct"]].rename(
            columns={"planned_hours": "Planned hours", "actual_hours": "Actual hours", "execution_pct": "Execution %"}),
            hide_index=True, width="stretch")

elif page == "Templates":
    st.header("Weekly templates")
    st.write("Save the selected date’s four planned quarters as a reusable routine.")
    with st.form("save_template"):
        name = st.text_input("Template name", placeholder="Standard Research Week")
        if st.form_submit_button("Save selected day as template", type="primary"):
            if not name.strip():
                st.error("Enter a name for the template.")
            else:
                try:
                    db.save_template(name, selected_date)
                    st.success(f"Saved **{name.strip()}**.")
                except Exception as exc:
                    if "UNIQUE constraint failed" in str(exc):
                        st.error("A template with that name already exists.")
                    else:
                        raise
    templates = db.list_templates()
    st.subheader("Apply a template")
    if not templates:
        st.info("Save a template above to make it available here.")
    else:
        options = {t["name"]: t["id"] for t in templates}
        chosen_name = st.selectbox("Template", list(options))
        default_start, default_end = week_bounds(selected_date)
        with st.form("apply_template"):
            c1, c2 = st.columns(2)
            start = c1.date_input("Start date", value=default_start, key="template_start")
            end = c2.date_input("End date", value=default_end, key="template_end")
            overwrite = st.checkbox("Overwrite existing plans in this range", value=False)
            if st.form_submit_button("Apply template to date range", type="primary"):
                if end < start:
                    st.error("End date must be on or after start date.")
                else:
                    count = db.apply_template(options[chosen_name], start, end, overwrite)
                    st.success(f"Applied **{chosen_name}** to {count} quarter(s). Existing plans were {'overwritten where selected' if overwrite else 'preserved'}.")

else:
    st.header(selected_category)
    st.caption("Projects in this category stay saved here. Upload a task schedule once, then track it with one click.")
    with st.container(border=True):
        st.subheader("Add a project from a task schedule")
        st.caption("Upload Excel or CSV files with a task column. Column names and worksheet layouts are detected automatically.")
        uploaded_schedule = st.file_uploader("Upload an Excel or CSV task schedule", type=["xlsx", "xlsm", "xls", "csv"], key=f"schedule_upload_{selected_category}")
        if uploaded_schedule is not None and st.button("Save project and tasks", type="primary", key=f"import_schedule_{selected_category}"):
            try:
                imported_id, imported_count, imported_name = db.import_excel_schedule(
                    uploaded_schedule.getvalue(), category=selected_category,
                    file_name=uploaded_schedule.name)
                task_count = len(db.list_project_tasks(imported_id))
                if task_count == 0:
                    st.error("No task rows were found in this file. Add a column with a heading such as Task, Title, Activity, or Description, then try again.")
                else:
                    st.session_state["selected_project_id"] = imported_id
                    st.session_state["show_project_uploader"] = False
                    st.success(f"Project saved under **{selected_category}** with {task_count} tasks.")
                    st.rerun()
            except Exception as exc:
                st.error(f"Could not save this workbook: {exc}")

    projects = projects_by_category[selected_category]
    project_ids = {project["id"] for project in projects}
    selected_project_id = st.session_state.get("selected_project_id")
    if selected_project_id not in project_ids and not st.session_state["show_project_uploader"]:
        selected_project_id = projects[0]["id"] if projects else None
        st.session_state["selected_project_id"] = selected_project_id

    if st.session_state["show_project_uploader"]:
        st.info(f"Choose an Excel schedule above. Saving it will create a project under **{selected_category}** and add it to this category in the sidebar.")
    elif not projects:
        st.info(f"No projects in **{selected_category}** yet. Choose **＋ Upload a project** under this category in the sidebar to add one.")
    else:
        selected_project = next(project for project in projects if project["id"] == selected_project_id)
        tasks = selected_project["tasks"]
        active_task = next((task for task in tasks if task["status"] != "Done"), None)
        active_task_id = active_task["id"] if active_task else None
        active_phase = active_task["stage"] if active_task else None
        current_hours = db.get_project_day_hours(selected_project["id"], selected_date)
        goal = selected_project["daily_goal_hours"]
        st.subheader(selected_project["name"])
        metric_columns = st.columns(3)
        metric_columns[0].metric("Tasks complete", f"{selected_project['done_count']} / {len(tasks)}")
        metric_columns[1].metric("Today’s project time", f"{current_hours:g} h")
        metric_columns[2].metric("Daily goal", f"{goal:g} h")
        if active_task:
            st.info(f"Next task: **{active_task['title']}**. Complete it to unlock the next task.")
        else:
            st.success("All tasks in this project are complete.")

        phases = {}
        for task in tasks:
            phases.setdefault(task["stage"], []).append(task)
        for phase_name, phase_tasks in phases.items():
            completed = sum(task["status"] == "Done" for task in phase_tasks)
            phase_label = f"{phase_name} · {completed}/{len(phase_tasks)} done"
            with st.expander(phase_label, expanded=phase_name == active_phase):
                phase_last_task_id = phase_tasks[-1]["id"]
                for task in phase_tasks:
                    planned_end = date.fromisoformat(task["planned_end"]) if task.get("planned_end") else None
                    overdue = bool(planned_end and planned_end < selected_date and task["status"] != "Done")
                    is_done = task["status"] == "Done"
                    can_work = is_done or task["id"] == active_task_id
                    card_key = f"task_card_{task['id']}"
                    card_color = "rgba(46, 160, 67, .18)" if is_done else "rgba(127, 127, 127, .08)"
                    card_border = "#3a9b55" if is_done else "rgba(127, 127, 127, .35)"
                    st.html(f"<style>.st-key-{card_key} {{ background: {card_color}; border-color: {card_border}; border-radius: 12px; }}</style>")
                    with st.container(key=card_key, border=True):
                        st.markdown(f"### {'✅ ' if is_done else ('🔴 OVERDUE · ' if overdue else '')}{task['title']}")
                        detail_parts = [task.get("deliverable", ""),
                                        f"Due {planned_end:%d %b %Y}" if planned_end else "",
                                        f"Priority: {task['priority']}" if task.get("priority") else ""]
                        if any(detail_parts):
                            st.caption(" · ".join(part for part in detail_parts if part))
                        if task.get("owner"):
                            st.caption(f"Owner: {task['owner']}")
                        if task.get("metadata"):
                            custom_details = [f"{label}: {value}" for label, value in task["metadata"].items()]
                            st.caption(" · ".join(custom_details))
                        if is_done:
                            st.success("Completed and saved")
                            if st.button("Reopen this task", key=f"reopen_task_{task['id']}"):
                                db.update_project_task(task["id"], "In progress", task["notes"])
                                st.rerun()
                        elif can_work:
                            if st.button("Complete task ✓", key=f"complete_task_{task['id']}", type="primary"):
                                db.update_project_task(task["id"], "Done", task["notes"], selected_date)
                                st.rerun()
                            with st.expander("Add a note or mark blocked"):
                                with st.form(f"task_details_{task['id']}"):
                                    task_status = st.selectbox("Status", ["Not started", "In progress", "Blocked"],
                                                               index=["Not started", "In progress", "Blocked"].index(task["status"]))
                                    task_notes = st.text_area("Notes", value=task["notes"])
                                    if st.form_submit_button("Save task update"):
                                        db.update_project_task(task["id"], task_status, task_notes)
                                        st.rerun()
                        else:
                            st.caption("Complete the previous task to unlock this one.")
                with st.expander(f"＋ Add a task to {phase_name}"):
                    with st.form(f"add_task_to_phase_{selected_project['id']}_{phase_name}", clear_on_submit=True):
                        new_title = st.text_input("Task name", key=f"new_title_{selected_project['id']}_{phase_name}")
                        new_deliverable = st.text_input("Deliverable (optional)", key=f"new_deliverable_{selected_project['id']}_{phase_name}")
                        task_owner = st.text_input("Owner (optional)", key=f"new_owner_{selected_project['id']}_{phase_name}")
                        task_priority = st.selectbox("Priority", ["Low", "Medium", "High"], index=1,
                                                     key=f"new_priority_{selected_project['id']}_{phase_name}")
                        custom_fields_text = st.text_area(
                            "Extra task details (optional)",
                            placeholder="One detail per line, for example: Journal: PLOS Global Public Health",
                            key=f"new_metadata_{selected_project['id']}_{phase_name}")
                        if st.form_submit_button("Save task"):
                            if not new_title.strip():
                                st.error("Enter a task name.")
                            else:
                                custom_fields = {}
                                for line in custom_fields_text.splitlines():
                                    if ":" in line:
                                        label, value = line.split(":", 1)
                                        if label.strip() and value.strip():
                                            custom_fields[label.strip()] = value.strip()
                                db.add_project_task(
                                    selected_project["id"], phase_name, new_title,
                                    deliverable=new_deliverable, owner=task_owner,
                                    priority=task_priority, after_task_id=phase_last_task_id,
                                    metadata=custom_fields)
                                st.rerun()
