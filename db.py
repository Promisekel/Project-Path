"""SQLite persistence for the clock-quarter progress tracker."""

from __future__ import annotations

import sqlite3
import csv
import json
import re
from io import BytesIO
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).with_name("progress_tracker.db")
CATEGORIES = ("Thesis", "Research/Pub", "Learning", "Apps", "CRC", "PRP")
QUARTERS = (
    ("Day", "Q1", "06:00–12:00"),
    ("Day", "Q2", "12:00–18:00"),
    ("Night", "Q1", "18:00–00:00"),
    ("Night", "Q2", "00:00–06:00"),
)


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize() -> None:
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schedule (
                date TEXT NOT NULL,
                cycle TEXT NOT NULL CHECK (cycle IN ('Day', 'Night')),
                quarter TEXT NOT NULL CHECK (quarter IN ('Q1', 'Q2')),
                category TEXT NOT NULL DEFAULT '',
                sub_project TEXT NOT NULL DEFAULT '',
                planned_task TEXT NOT NULL DEFAULT '',
                planned_hours REAL NOT NULL DEFAULT 0 CHECK (planned_hours BETWEEN 0 AND 6),
                actual_hours REAL NOT NULL DEFAULT 0 CHECK (actual_hours BETWEEN 0 AND 6),
                status TEXT NOT NULL DEFAULT 'Not started'
                    CHECK (status IN ('Not started', 'Completed', 'Partial', 'Missed')),
                notes TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (date, cycle, quarter)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS template_quarters (
                template_id INTEGER NOT NULL REFERENCES templates(id) ON DELETE CASCADE,
                cycle TEXT NOT NULL,
                quarter TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT '',
                sub_project TEXT NOT NULL DEFAULT '',
                planned_task TEXT NOT NULL DEFAULT '',
                planned_hours REAL NOT NULL DEFAULT 0 CHECK (planned_hours BETWEEN 0 AND 6),
                PRIMARY KEY (template_id, cycle, quarter)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                category TEXT NOT NULL DEFAULT 'Research/Pub',
                daily_goal_hours REAL NOT NULL DEFAULT 0 CHECK (daily_goal_hours BETWEEN 0 AND 24),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS project_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                stage TEXT NOT NULL,
                title TEXT NOT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'Not started'
                    CHECK (status IN ('Not started', 'In progress', 'Done')),
                notes TEXT NOT NULL DEFAULT ''
            )
        """)
        task_columns = {row[1] for row in conn.execute("PRAGMA table_info(project_tasks)").fetchall()}
        for column, definition in {
            "external_task_id": "TEXT",
            "deliverable": "TEXT NOT NULL DEFAULT ''",
            "owner": "TEXT NOT NULL DEFAULT ''",
            "priority": "TEXT NOT NULL DEFAULT ''",
            "planned_start": "TEXT",
            "planned_end": "TEXT",
            "actual_finish": "TEXT",
            "progress_status": "TEXT NOT NULL DEFAULT ''",
            "task_metadata": "TEXT NOT NULL DEFAULT '{}'",
        }.items():
            if column not in task_columns:
                conn.execute(f"ALTER TABLE project_tasks ADD COLUMN {column} {definition}")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS project_task_source_id ON project_tasks(project_id, external_task_id)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                task_id INTEGER REFERENCES project_tasks(id) ON DELETE SET NULL,
                log_date TEXT NOT NULL,
                hours REAL NOT NULL CHECK (hours > 0 AND hours <= 24),
                activity TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)


def get_day(day: date) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM schedule WHERE date = ?", (day.isoformat(),)).fetchall()
    existing = {(r["cycle"], r["quarter"]): dict(r) for r in rows}
    result = []
    for cycle, quarter, label in QUARTERS:
        result.append(existing.get((cycle, quarter), {
            "date": day.isoformat(), "cycle": cycle, "quarter": quarter,
            "category": "", "sub_project": "", "planned_task": "",
            "planned_hours": 0.0, "actual_hours": 0.0, "status": "Not started", "notes": "",
        }) | {"label": label})
    return result


def save_plan(day: date, entries: list[dict[str, Any]]) -> None:
    with connect() as conn:
        for item in entries:
            conn.execute("""
                INSERT INTO schedule (date, cycle, quarter, category, sub_project, planned_task, planned_hours)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(date, cycle, quarter) DO UPDATE SET
                    category=excluded.category, sub_project=excluded.sub_project,
                    planned_task=excluded.planned_task, planned_hours=excluded.planned_hours
            """, (day.isoformat(), item["cycle"], item["quarter"], item["category"],
                  item["sub_project"], item["planned_task"], item["planned_hours"]))


def save_checkin(day: date, entries: list[dict[str, Any]]) -> None:
    with connect() as conn:
        for item in entries:
            conn.execute("""
                INSERT INTO schedule (date, cycle, quarter, actual_hours, status, notes)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(date, cycle, quarter) DO UPDATE SET
                    actual_hours=excluded.actual_hours, status=excluded.status, notes=excluded.notes
            """, (day.isoformat(), item["cycle"], item["quarter"], item["actual_hours"], item["status"], item["notes"]))


def get_range(start: date, end: date) -> list[dict[str, Any]]:
    with connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM schedule WHERE date BETWEEN ? AND ? ORDER BY date, cycle, quarter",
            (start.isoformat(), end.isoformat())).fetchall()]


def save_template(name: str, day: date) -> None:
    entries = get_day(day)
    with connect() as conn:
        cursor = conn.execute("INSERT INTO templates (name) VALUES (?)", (name.strip(),))
        template_id = cursor.lastrowid
        conn.executemany("""
            INSERT INTO template_quarters (template_id, cycle, quarter, category, sub_project, planned_task, planned_hours)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, [(template_id, e["cycle"], e["quarter"], e["category"], e["sub_project"],
               e["planned_task"], e["planned_hours"]) for e in entries])


def list_templates() -> list[dict[str, Any]]:
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM templates ORDER BY name").fetchall()]


def apply_template(template_id: int, start: date, end: date, overwrite: bool) -> int:
    with connect() as conn:
        template = conn.execute("SELECT * FROM template_quarters WHERE template_id = ?", (template_id,)).fetchall()
        inserted = 0
        day = start
        while day <= end:
            for item in template:
                existing = conn.execute("SELECT 1 FROM schedule WHERE date=? AND cycle=? AND quarter=?",
                                        (day.isoformat(), item["cycle"], item["quarter"])).fetchone()
                if existing and not overwrite:
                    continue
                conn.execute("""
                    INSERT INTO schedule (date, cycle, quarter, category, sub_project, planned_task, planned_hours)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(date, cycle, quarter) DO UPDATE SET category=excluded.category,
                      sub_project=excluded.sub_project, planned_task=excluded.planned_task,
                      planned_hours=excluded.planned_hours
                """, (day.isoformat(), item["cycle"], item["quarter"], item["category"],
                      item["sub_project"], item["planned_task"], item["planned_hours"]))
                inserted += 1
            day += timedelta(days=1)
        return inserted


def list_projects() -> list[dict[str, Any]]:
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM projects ORDER BY name").fetchall()]


def create_project(name: str, category: str, daily_goal_hours: float) -> int:
    with connect() as conn:
        cur = conn.execute("INSERT INTO projects (name, category, daily_goal_hours) VALUES (?, ?, ?)",
                           (name.strip(), category, daily_goal_hours))
        return int(cur.lastrowid)


def update_project_goal(project_id: int, goal: float) -> None:
    with connect() as conn:
        conn.execute("UPDATE projects SET daily_goal_hours=? WHERE id=?", (goal, project_id))


def list_project_tasks(project_id: int) -> list[dict[str, Any]]:
    import json

    with connect() as conn:
        tasks = [dict(r) for r in conn.execute(
            "SELECT * FROM project_tasks WHERE project_id=? ORDER BY sort_order, id", (project_id,)).fetchall()]
    for task in tasks:
        task["status"] = task.get("progress_status") or task["status"]
        try:
            task["metadata"] = json.loads(task.get("task_metadata") or "{}")
        except (TypeError, json.JSONDecodeError):
            task["metadata"] = {}
        try:
            task["metadata"] = json.loads(task.get("task_metadata") or "{}")
        except (TypeError, json.JSONDecodeError):
            task["metadata"] = {}
    return tasks


def add_project_task(project_id: int, stage: str, title: str, notes: str = "", *,
                     deliverable: str = "", owner: str = "", priority: str = "Medium",
                     planned_start: date | None = None, planned_end: date | None = None,
                     after_task_id: int | None = None, metadata: dict[str, str] | None = None) -> int:
    import json

    with connect() as conn:
        if after_task_id is not None:
            anchor = conn.execute("SELECT sort_order FROM project_tasks WHERE id=? AND project_id=?",
                                  (after_task_id, project_id)).fetchone()
        else:
            anchor = None
        if anchor:
            order = int(anchor[0]) + 1
            conn.execute("UPDATE project_tasks SET sort_order=sort_order+1 WHERE project_id=? AND sort_order>=?",
                         (project_id, order))
        else:
            order = int(conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM project_tasks WHERE project_id=?",
                                     (project_id,)).fetchone()[0])
        cursor = conn.execute("""
            INSERT INTO project_tasks
                (project_id, stage, title, sort_order, notes, progress_status, deliverable, owner,
                 priority, planned_start, planned_end, task_metadata)
            VALUES (?, ?, ?, ?, ?, 'Not started', ?, ?, ?, ?, ?, ?)
        """, (project_id, stage.strip(), title.strip(), order, notes.strip(), deliverable.strip(), owner.strip(),
              priority, planned_start.isoformat() if planned_start else None,
              planned_end.isoformat() if planned_end else None,
              json.dumps(metadata or {}, ensure_ascii=False)))
        return int(cursor.lastrowid)


def update_project_task(task_id: int, status: str, notes: str, actual_finish: date | None = None) -> None:
    with connect() as conn:
        stored_status = status if status in ("Not started", "In progress", "Done") else "In progress"
        conn.execute("UPDATE project_tasks SET status=?, progress_status=?, notes=?, actual_finish=? WHERE id=?",
                     (stored_status, status, notes, actual_finish.isoformat() if actual_finish else None, task_id))


def add_activity(project_id: int, task_id: int | None, log_date: date, hours: float, activity: str) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO activity_logs (project_id, task_id, log_date, hours, activity) VALUES (?, ?, ?, ?, ?)",
                     (project_id, task_id, log_date.isoformat(), hours, activity.strip()))


def get_project_activity(project_id: int, start: date, end: date) -> list[dict[str, Any]]:
    with connect() as conn:
        return [dict(r) for r in conn.execute("""
            SELECT a.*, t.title AS task_title, t.stage AS task_stage
            FROM activity_logs a LEFT JOIN project_tasks t ON t.id=a.task_id
            WHERE a.project_id=? AND a.log_date BETWEEN ? AND ?
            ORDER BY a.log_date DESC, a.id DESC
        """, (project_id, start.isoformat(), end.isoformat())).fetchall()]


def get_project_day_hours(project_id: int, day: date) -> float:
    with connect() as conn:
        row = conn.execute("SELECT COALESCE(SUM(hours), 0) FROM activity_logs WHERE project_id=? AND log_date=?",
                           (project_id, day.isoformat())).fetchone()
        return float(row[0])


def _header_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())


def _schedule_records(file_bytes: bytes, file_name: str) -> tuple[list[dict[str, Any]], str]:
    """Read task rows from common spreadsheet layouts by matching column headings."""
    suffix = Path(file_name).suffix.casefold()
    if suffix == ".csv":
        text = file_bytes.decode("utf-8-sig", errors="replace")
        rows = list(csv.reader(text.splitlines()))
        sheets = [(Path(file_name).stem, rows)]
    elif suffix in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        workbook = load_workbook(BytesIO(file_bytes), data_only=True, read_only=True)
        sheets = [(sheet.title, list(sheet.iter_rows(values_only=True))) for sheet in workbook.worksheets]
        workbook.close()
    elif suffix == ".xls":
        try:
            import pandas as pd
        except ImportError as exc:
            raise ValueError("Legacy .xls files need the xlrd package. Save the file as .xlsx or .csv.") from exc
        sheets_map = pd.read_excel(BytesIO(file_bytes), sheet_name=None, header=None, engine="xlrd")
        sheets = [(name, frame.where(frame.notna(), None).values.tolist()) for name, frame in sheets_map.items()]
    else:
        raise ValueError("Upload an Excel workbook (.xlsx, .xlsm, .xls) or a CSV file.")

    aliases = {
        "title": {"task", "tasks", "taskname", "title", "activity", "action", "description", "deliverable", "milestone", "workitem"},
        "stage": {"phase", "stage", "section", "category", "workstream", "group", "wbs"},
        "id": {"id", "taskid", "number", "no", "item", "itemid", "wbsid"},
        "deliverable": {"deliverable", "output", "result", "details"},
        "owner": {"owner", "assignee", "assignedto", "responsible", "resource"},
        "priority": {"priority", "importance"},
        "status": {"status", "progress", "state"},
        "start": {"start", "startdate", "plannedstart", "begindate"},
        "end": {"end", "enddate", "duedate", "deadline", "plannedend", "finish"},
        "notes": {"notes", "comments", "remarks"},
    }
    best: tuple[int, list[dict[str, Any]], str] = (0, [], "")
    for sheet_name, rows in sheets:
        for header_index, header in enumerate(rows[:60]):
            columns: dict[str, int] = {}
            for index, value in enumerate(header or []):
                key = _header_key(value)
                for field, names in aliases.items():
                    if key in names and field not in columns:
                        columns[field] = index
            if "title" not in columns:
                continue
            score = 2 + len(columns)
            records = []
            for row in rows[header_index + 1:]:
                if not row or columns["title"] >= len(row):
                    continue
                title = row[columns["title"]]
                if title is None or not str(title).strip():
                    continue
                # Repeated header rows and footer summaries are not tasks.
                if _header_key(title) in aliases["title"]:
                    continue
                get = lambda field: row[columns[field]] if field in columns and columns[field] < len(row) else None
                records.append({"title": str(title).strip(), "stage": get("stage"), "id": get("id"),
                                "deliverable": get("deliverable"), "owner": get("owner"),
                                "priority": get("priority"), "status": get("status"),
                                "start": get("start"), "end": get("end"), "notes": get("notes"),
                                "metadata": {str(header[i]).strip(): str(row[i]).strip()
                                             for i in range(min(len(header or []), len(row)))
                                             if header[i] is not None and str(header[i]).strip()
                                             and i not in columns.values() and row[i] is not None
                                             and str(row[i]).strip()}})
            if len(records) > len(best[1]):
                best = (score, records, sheet_name)
    if not best[1]:
        raise ValueError("No task rows were found. Make sure the schedule has a column headed Task, Title, Activity, Description, Deliverable, or a similar task label.")
    return best[1], best[2]


def import_excel_schedule(file_bytes: bytes, default_goal: float = 3.0,
                         category: str = "Research/Pub", file_name: str = "schedule.xlsx") -> tuple[int, int, str]:
    """Import task rows from common Excel/CSV layouts; preserve existing progress."""
    records, sheet_name = _schedule_records(file_bytes, file_name)
    project_name = Path(file_name).stem.strip() or sheet_name or "Imported research project"
    with connect() as conn:
        existing = conn.execute("SELECT id FROM projects WHERE name=?", (project_name,)).fetchone()
        if existing:
            project_id = existing["id"]
        else:
            cur = conn.execute("INSERT INTO projects (name, category, daily_goal_hours) VALUES (?, ?, ?)",
                               (project_name, category, default_goal))
            project_id = cur.lastrowid
        imported = 0
        skipped = 0
        for index, record in enumerate(records, start=1):
            task_id = record["id"] if record["id"] is not None else index
            title = record["title"]
            planned_start, planned_end = record["start"], record["end"]
            actual_finish = None
            if isinstance(planned_start, datetime): planned_start = planned_start.date()
            if isinstance(planned_end, datetime): planned_end = planned_end.date()
            normalized_status = str(record["status"] or "Not started").strip().casefold()
            status_map = {"complete": "Done", "completed": "Done", "done": "Done", "finished": "Done",
                          "in progress": "In progress", "ongoing": "In progress", "blocked": "Blocked"}
            normalized_status = status_map.get(normalized_status, "Not started")
            if normalized_status not in ("Not started", "In progress", "Blocked", "Done"):
                normalized_status = "Not started"
            cursor = conn.execute("""
                INSERT OR IGNORE INTO project_tasks
                    (project_id, stage, title, sort_order, status, notes, external_task_id,
                     deliverable, owner, priority, planned_start, planned_end, actual_finish, progress_status, task_metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (project_id, str(record["stage"] or "Tasks"), str(title), index,
                  normalized_status if normalized_status in ("Not started", "In progress", "Done") else "Not started",
                  str(record["notes"] or ""), str(task_id), str(record["deliverable"] or ""), str(record["owner"] or ""), str(record["priority"] or ""),
                  planned_start.isoformat() if isinstance(planned_start, date) else None,
                  planned_end.isoformat() if isinstance(planned_end, date) else None,
                  actual_finish.isoformat() if isinstance(actual_finish, date) else None,
                  normalized_status if normalized_status != "Blocked" else "Blocked",
                  json.dumps(record["metadata"], ensure_ascii=False)))
            imported += cursor.rowcount
            skipped += 1 - cursor.rowcount
    return project_id, imported, project_name
