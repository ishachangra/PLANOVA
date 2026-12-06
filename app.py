
from flask import Flask, render_template, request, redirect, url_for
import sqlite3
import calendar
from datetime import date, timedelta

app = Flask(__name__)

DATABASE = "planova.db"

CATEGORIES = ["Study", "Projects", "Personal", "College", "Other"]
THEMES = ["pink", "purple", "blue", "green"]


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


# DYNAMIC PROFILE INITIAL AND APPEARANCE SETTINGS
@app.context_processor
def inject_global_settings():
    conn = get_db()

    try:
        profile = conn.execute(
            "SELECT name FROM profile WHERE id = 1"
        ).fetchone()

        name = profile["name"].strip() if profile and profile["name"] else ""
        initial = name[0].upper() if name else "U"

        preferences = conn.execute(
            "SELECT theme, dark_mode FROM settings WHERE id = 1"
        ).fetchone()

        theme = preferences["theme"] if preferences else "pink"
        dark_mode = bool(preferences["dark_mode"]) if preferences else False

    except sqlite3.OperationalError:
        initial = "U"
        theme = "pink"
        dark_mode = False

    finally:
        conn.close()

    return {
        "profile_initial": initial,
        "selected_theme": theme,
        "dark_mode": dark_mode
    }


# CALCULATE TASK PROGRESS
def calculate_progress(tasks):
    total = len(tasks)
    completed = sum(task["completed"] for task in tasks)
    pending = total - completed

    if total > 0:
        progress_percentage = round((completed / total) * 100)
    else:
        progress_percentage = 0

    return total, completed, pending, progress_percentage


# CREATE DATABASE AND UPDATE OLD DATABASE
def create_database():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            priority TEXT DEFAULT 'Medium',
            due_date TEXT,
            completed INTEGER DEFAULT 0
        )
    """)

    columns = [
        row["name"]
        for row in conn.execute("PRAGMA table_info(tasks)").fetchall()
    ]

    if "category" not in columns:
        conn.execute(
            "ALTER TABLE tasks ADD COLUMN category TEXT DEFAULT 'Other'"
        )

    conn.execute("""
        UPDATE tasks
        SET category = 'Other'
        WHERE category IS NULL OR category = ''
    """)

    # PROFILE TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS profile (
            id INTEGER PRIMARY KEY,
            name TEXT DEFAULT 'Your Name',
            email TEXT DEFAULT '',
            college TEXT DEFAULT '',
            course TEXT DEFAULT '',
            year TEXT DEFAULT '',
            bio TEXT DEFAULT ''
        )
    """)

    conn.execute("""
        INSERT OR IGNORE INTO profile (id)
        VALUES (1)
    """)

    # SETTINGS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            id INTEGER PRIMARY KEY,
            theme TEXT DEFAULT 'pink',
            dark_mode INTEGER DEFAULT 0
        )
    """)

    conn.execute("""
        INSERT OR IGNORE INTO settings (id, theme, dark_mode)
        VALUES (1, 'pink', 0)
    """)

    conn.commit()
    conn.close()
    
# INITIALIZE DATABASE WHEN THE APP STARTS
create_database()

# DASHBOARD
@app.route("/")
def home():
    conn = get_db()

    tasks = conn.execute(
        "SELECT * FROM tasks ORDER BY id DESC"
    ).fetchall()

    total, completed, pending, progress_percentage = calculate_progress(tasks)

    conn.close()

    return render_template(
        "index.html",
        tasks=tasks,
        total=total,
        completed=completed,
        pending=pending,
        progress_percentage=progress_percentage,
        page="dashboard",
        search_query="",
        selected_priority="",
        selected_category="",
        categories=CATEGORIES
    )


# ADD TASK
@app.route("/add", methods=["POST"])
def add_task():
    title = request.form.get("title", "").strip()
    category = request.form.get("category", "Other")

    if category not in CATEGORIES:
        category = "Other"

    if title:
        conn = get_db()

        conn.execute("""
            INSERT INTO tasks
            (title, description, priority, due_date, category)
            VALUES (?, ?, ?, ?, ?)
        """, (
            title,
            request.form.get("description", ""),
            request.form.get("priority", "Medium"),
            request.form.get("due_date", ""),
            category
        ))

        conn.commit()
        conn.close()

    return redirect(url_for("home"))


# COMPLETE OR UNDO TASK
@app.route("/complete/<int:task_id>")
def complete_task(task_id):
    conn = get_db()

    conn.execute("""
        UPDATE tasks
        SET completed = CASE
            WHEN completed = 0 THEN 1
            ELSE 0
        END
        WHERE id = ?
    """, (task_id,))

    conn.commit()
    conn.close()

    return redirect(request.referrer or url_for("home"))


# DELETE TASK
@app.route("/delete/<int:task_id>")
def delete_task(task_id):
    conn = get_db()

    conn.execute(
        "DELETE FROM tasks WHERE id = ?",
        (task_id,)
    )

    conn.commit()
    conn.close()

    return redirect(request.referrer or url_for("home"))


# MY TASKS WITH PRIORITY AND CATEGORY FILTER
@app.route("/my-tasks")
def my_tasks():
    priority = request.args.get("priority", "").strip()
    category = request.args.get("category", "").strip()

    conn = get_db()

    query = "SELECT * FROM tasks WHERE 1=1"
    params = []

    if priority in ["High", "Medium", "Low"]:
        query += " AND priority = ?"
        params.append(priority)

    if category in CATEGORIES:
        query += " AND category = ?"
        params.append(category)

    query += " ORDER BY id DESC"

    tasks = conn.execute(query, params).fetchall()

    all_tasks = conn.execute(
        "SELECT * FROM tasks"
    ).fetchall()

    total, completed, pending, progress_percentage = calculate_progress(all_tasks)

    conn.close()

    return render_template(
        "index.html",
        tasks=tasks,
        total=total,
        completed=completed,
        pending=pending,
        progress_percentage=progress_percentage,
        page="my-tasks",
        search_query="",
        selected_priority=priority,
        selected_category=category,
        categories=CATEGORIES
    )


# COMPLETED TASKS
@app.route("/completed")
def completed_tasks():
    conn = get_db()

    tasks = conn.execute("""
        SELECT * FROM tasks
        WHERE completed = 1
        ORDER BY id DESC
    """).fetchall()

    all_tasks = conn.execute(
        "SELECT * FROM tasks"
    ).fetchall()

    total, completed, pending, progress_percentage = calculate_progress(all_tasks)

    conn.close()

    return render_template(
        "index.html",
        tasks=tasks,
        total=total,
        completed=completed,
        pending=pending,
        progress_percentage=progress_percentage,
        page="completed",
        search_query="",
        selected_priority="",
        selected_category="",
        categories=CATEGORIES
    )


# SEARCH TASKS WITH PRIORITY AND CATEGORY FILTER
@app.route("/search")
def search_tasks():
    search_query = request.args.get("q", "").strip()
    priority = request.args.get("priority", "").strip()
    category = request.args.get("category", "").strip()

    conn = get_db()

    query = """
        SELECT * FROM tasks
        WHERE (title LIKE ? OR description LIKE ?)
    """

    params = [
        f"%{search_query}%",
        f"%{search_query}%"
    ]

    if priority in ["High", "Medium", "Low"]:
        query += " AND priority = ?"
        params.append(priority)

    if category in CATEGORIES:
        query += " AND category = ?"
        params.append(category)

    query += " ORDER BY id DESC"

    tasks = conn.execute(query, params).fetchall()

    all_tasks = conn.execute(
        "SELECT * FROM tasks"
    ).fetchall()

    total, completed, pending, progress_percentage = calculate_progress(all_tasks)

    conn.close()

    return render_template(
        "index.html",
        tasks=tasks,
        total=total,
        completed=completed,
        pending=pending,
        progress_percentage=progress_percentage,
        page="my-tasks",
        search_query=search_query,
        selected_priority=priority,
        selected_category=category,
        categories=CATEGORIES
    )


# EDIT TASK
@app.route("/edit/<int:task_id>", methods=["GET", "POST"])
def edit_task(task_id):
    conn = get_db()

    task = conn.execute(
        "SELECT * FROM tasks WHERE id = ?",
        (task_id,)
    ).fetchone()

    if task is None:
        conn.close()
        return redirect(url_for("home"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "")
        priority = request.form.get("priority", "Medium")
        due_date = request.form.get("due_date", "")
        category = request.form.get("category", "Other")

        if category not in CATEGORIES:
            category = "Other"

        if title:
            conn.execute("""
                UPDATE tasks
                SET title = ?, description = ?, priority = ?,
                    due_date = ?, category = ?
                WHERE id = ?
            """, (
                title, description, priority,
                due_date, category, task_id
            ))

            conn.commit()

        conn.close()
        return redirect(url_for("home"))

    conn.close()

    return render_template(
        "edit.html",
        task=task,
        categories=CATEGORIES
    )


# UPCOMING DEADLINES
@app.route("/upcoming")
def upcoming_tasks():
    conn = get_db()
    today = date.today().isoformat()

    tasks = conn.execute("""
        SELECT * FROM tasks
        WHERE completed = 0 AND due_date != ''
        ORDER BY due_date ASC
    """).fetchall()

    overdue = []
    due_today = []
    upcoming = []

    for task in tasks:
        if task["due_date"] < today:
            overdue.append(task)
        elif task["due_date"] == today:
            due_today.append(task)
        else:
            upcoming.append(task)

    all_tasks = conn.execute(
        "SELECT * FROM tasks"
    ).fetchall()

    total, completed, pending, progress_percentage = calculate_progress(all_tasks)

    conn.close()

    return render_template(
        "upcoming.html",
        overdue=overdue,
        due_today=due_today,
        upcoming=upcoming,
        total=total,
        completed=completed,
        pending=pending,
        progress_percentage=progress_percentage
    )


# CALENDAR VIEW
@app.route("/calendar")
def calendar_view():
    today = date.today()

    try:
        year = int(request.args.get("year", today.year))
        month = int(request.args.get("month", today.month))

        if not 1 <= month <= 12 or not 1900 <= year <= 9999:
            raise ValueError

    except ValueError:
        year = today.year
        month = today.month

    conn = get_db()

    tasks = conn.execute("""
        SELECT * FROM tasks
        WHERE due_date LIKE ?
        ORDER BY due_date ASC
    """, (f"{year}-{month:02d}-%",)).fetchall()

    all_tasks = conn.execute(
        "SELECT * FROM tasks"
    ).fetchall()

    conn.close()

    tasks_by_day = {}

    for task in tasks:
        day = int(task["due_date"].split("-")[2])
        tasks_by_day.setdefault(day, []).append(task)

    calendar_generator = calendar.Calendar(firstweekday=0)
    month_weeks = calendar_generator.monthdayscalendar(year, month)

    calendar_weeks = []

    for week in month_weeks:
        week_data = []

        for day in week:
            week_data.append({
                "day": day,
                "tasks": tasks_by_day.get(day, []) if day else []
            })

        calendar_weeks.append(week_data)

    first_day = date(year, month, 1)
    previous_month_date = first_day - timedelta(days=1)

    if month == 12:
        next_month_date = date(year + 1, 1, 1)
    else:
        next_month_date = date(year, month + 1, 1)

    total, completed, pending, progress_percentage = calculate_progress(all_tasks)

    return render_template(
        "calendar.html",
        calendar_weeks=calendar_weeks,
        month_name=calendar.month_name[month],
        month=month,
        year=year,
        previous_month=previous_month_date.month,
        previous_year=previous_month_date.year,
        next_month=next_month_date.month,
        next_year=next_month_date.year,
        today=today.isoformat(),
        total=total,
        completed=completed,
        pending=pending,
        progress_percentage=progress_percentage
    )


# WEEKLY PLANNER
@app.route("/weekly")
def weekly_planner():
    today = date.today()
    week_parameter = request.args.get("week", "")

    try:
        selected_date = date.fromisoformat(week_parameter)
    except ValueError:
        selected_date = today

    week_start = selected_date - timedelta(days=selected_date.weekday())
    week_end = week_start + timedelta(days=6)

    previous_week = (week_start - timedelta(days=7)).isoformat()
    next_week = (week_start + timedelta(days=7)).isoformat()

    conn = get_db()

    tasks = conn.execute("""
        SELECT * FROM tasks
        WHERE due_date >= ? AND due_date <= ?
        ORDER BY due_date ASC
    """, (week_start.isoformat(), week_end.isoformat())).fetchall()

    conn.close()

    tasks_by_date = {}

    for task in tasks:
        tasks_by_date.setdefault(task["due_date"], []).append(task)

    week_days = []

    for i in range(7):
        current_date = week_start + timedelta(days=i)

        week_days.append({
            "name": current_date.strftime("%A"),
            "date": current_date,
            "is_today": current_date == today,
            "tasks": tasks_by_date.get(current_date.isoformat(), [])
        })

    return render_template(
        "weekly.html",
        week_days=week_days,
        week_start=week_start,
        week_end=week_end,
        previous_week=previous_week,
        next_week=next_week
    )


# PRODUCTIVITY INSIGHTS
@app.route("/insights")
def productivity_insights():
    conn = get_db()

    all_tasks = conn.execute(
        "SELECT * FROM tasks"
    ).fetchall()

    total, completed, pending, progress_percentage = calculate_progress(all_tasks)

    category_data = conn.execute("""
        SELECT
            category,
            COUNT(*) AS total,
            SUM(CASE WHEN completed = 1 THEN 1 ELSE 0 END) AS completed
        FROM tasks
        GROUP BY category
    """).fetchall()

    category_lookup = {
        row["category"]: row
        for row in category_data
    }

    category_stats = []

    for category in CATEGORIES:
        row = category_lookup.get(category)

        category_total = row["total"] if row else 0
        category_completed = row["completed"] if row else 0

        category_percentage = (
            round((category_completed / category_total) * 100)
            if category_total > 0 else 0
        )

        category_stats.append({
            "name": category,
            "total": category_total,
            "completed": category_completed,
            "pending": category_total - category_completed,
            "percentage": category_percentage
        })

    conn.close()

    if total == 0:
        message = "Start adding tasks to begin your productivity journey! 🌱"
    elif progress_percentage == 100:
        message = "Amazing! You have completed all your tasks! 🎉"
    elif progress_percentage >= 75:
        message = "Fantastic work! You are almost there. Keep going! 🌟"
    elif progress_percentage >= 40:
        message = "You are making great progress. Keep it up! 💪"
    else:
        message = "Every small step counts. You can do this! 💗"

    return render_template(
        "insights.html",
        total=total,
        completed=completed,
        pending=pending,
        progress_percentage=progress_percentage,
        category_stats=category_stats,
        message=message
    )


# DAILY FOCUS MODE
@app.route("/focus")
def daily_focus():
    today = date.today()
    today_string = today.isoformat()

    conn = get_db()

    tasks = conn.execute("""
        SELECT * FROM tasks
        WHERE due_date = ?
        ORDER BY completed ASC, priority DESC
    """, (today_string,)).fetchall()

    total, completed, pending, progress_percentage = calculate_progress(tasks)

    conn.close()

    if total == 0:
        message = "You have no tasks scheduled for today. Enjoy your day! 🌸"
    elif pending == 0:
        message = "Wonderful! You have completed all your tasks today! 🎉"
    else:
        message = "Stay focused! One task at a time. You've got this! 💗"

    return render_template(
        "focus.html",
        tasks=tasks,
        today=today,
        total=total,
        completed=completed,
        pending=pending,
        progress_percentage=progress_percentage,
        message=message
    )


# SETTINGS PAGE
@app.route("/settings")
def settings():
    conn = get_db()

    preferences = conn.execute(
        "SELECT * FROM settings WHERE id = 1"
    ).fetchone()

    conn.close()

    return render_template(
        "settings.html",
        page="settings",
        preferences=preferences
    )


# SAVE APPEARANCE SETTINGS
@app.route("/settings/update", methods=["POST"])
def update_settings():
    theme = request.form.get("theme", "pink")

    if theme not in THEMES:
        theme = "pink"

    dark_mode = 1 if request.form.get("dark_mode") == "on" else 0

    conn = get_db()

    conn.execute("""
        UPDATE settings
        SET theme = ?, dark_mode = ?
        WHERE id = 1
    """, (theme, dark_mode))

    conn.commit()
    conn.close()

    return redirect(url_for("settings"))


# PROFILE PAGE
@app.route("/profile")
def profile():
    conn = get_db()

    user = conn.execute(
        "SELECT * FROM profile WHERE id = 1"
    ).fetchone()

    conn.close()

    return render_template(
        "profile.html",
        user=user,
        page="profile"
    )


# UPDATE PROFILE
@app.route("/profile/update", methods=["POST"])
def update_profile():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    college = request.form.get("college", "").strip()
    course = request.form.get("course", "").strip()
    year = request.form.get("year", "").strip()
    bio = request.form.get("bio", "").strip()

    if not name:
        name = "Your Name"

    conn = get_db()

    conn.execute("""
        UPDATE profile
        SET name = ?,
            email = ?,
            college = ?,
            course = ?,
            year = ?,
            bio = ?
        WHERE id = 1
    """, (name, email, college, course, year, bio))

    conn.commit()
    conn.close()

    return redirect(url_for("profile"))


# RUN APPLICATION
if __name__ == "__main__":
    create_database()
    app.run(debug=True)
