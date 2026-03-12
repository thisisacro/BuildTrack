"""
BuildTrack - Civil Construction Activity Logger
Flask Backend (app.py)
"""

import os
from datetime import date
from functools import wraps

from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, g
)
import pymysql
import pymysql.cursors

# ──────────────────────────────────────────────
# App configuration
# ──────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "buildtrack-dev-secret-2024")

DB_CONFIG = {
    "host":     os.environ.get("DB_HOST",   "localhost"),
    "user":     os.environ.get("DB_USER",   "root"),
    "password": os.environ.get("DB_PASS",   "anup4015"),
    "database": os.environ.get("DB_NAME",   "buildtrack"),
    "cursorclass": pymysql.cursors.DictCursor,
    "autocommit": False,
}


# ──────────────────────────────────────────────
# Database helpers
# ──────────────────────────────────────────────
def get_db():
    if "db" not in g:
        g.db = pymysql.connect(**DB_CONFIG)
    return g.db


@app.teardown_appcontext
def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query_db(sql, args=(), one=False, commit=False):
    """Execute a query and return results."""
    db = get_db()
    with db.cursor() as cur:
        cur.execute(sql, args)
        if commit:
            db.commit()
            return cur.lastrowid
        rv = cur.fetchone() if one else cur.fetchall()
    return rv


def call_procedure(proc_name, args=()):
    """Call a stored procedure and return all result sets."""
    db = get_db()
    with db.cursor() as cur:
        cur.callproc(proc_name, args)
        results = cur.fetchall()
    return results


# ──────────────────────────────────────────────
# Auth decorators
# ──────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("login"))
            if session.get("role") not in roles:
                flash("You do not have permission to access that page.", "danger")
                return redirect(url_for("dashboard"))
            return f(*args, **kwargs)
        return decorated
    return decorator


# ──────────────────────────────────────────────
# Routes: Auth
# ──────────────────────────────────────────────
@app.route("/", methods=["GET"])
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        if not username or not password:
            flash("Username and password are required.", "danger")
            return render_template("login.html")

        user = query_db(
            "SELECT * FROM Users WHERE username = %s",
            (username,),
            one=True
        )

        # Plain-text password comparison (as specified for this mini-project)
        if user and user["password_hash"] == password:
            session.clear()
            session["user_id"]  = user["user_id"]
            session["username"] = user["username"]
            session["full_name"] = user["full_name"]
            session["role"]     = user["role"]
            flash(f"Welcome back, {user['full_name']}!", "success")
            return redirect(url_for("dashboard"))
        else:
            flash("Invalid username or password.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    role = session.get("role")
    if role == "Manager":
        return redirect(url_for("manager"))
    elif role == "Supervisor":
        return redirect(url_for("supervisor"))
    elif role == "Worker":
        return redirect(url_for("worker"))
    else:
        flash("Unknown role. Contact administrator.", "danger")
        return redirect(url_for("logout"))


# ──────────────────────────────────────────────
# Routes: Worker Dashboard
# ──────────────────────────────────────────────
@app.route("/worker", methods=["GET", "POST"])
@role_required("Worker")
def worker():
    # Fetch dropdown data
    tasks = query_db(
        """
        SELECT t.task_id, t.task_description, t.task_category,
               p.project_name
        FROM Tasks t
        JOIN Projects p ON t.project_id = p.project_id
        WHERE t.status != 'Completed'
        ORDER BY p.project_name, t.task_category
        """
    )
    materials = query_db(
        """
        SELECT material_id, material_name, unit_cost, quantity_in_stock
        FROM Materials
        WHERE quantity_in_stock > 0
        ORDER BY material_name
        """
    )

    # Fetch this worker's recent logs (last 20)
    recent_logs = query_db(
        """
        SELECT wl.log_id, wl.log_date, wl.hours_worked,
               wl.material_quantity_used,
               t.task_category, t.task_description,
               p.project_name,
               m.material_name
        FROM Work_Logs wl
        JOIN Tasks    t ON wl.task_id         = t.task_id
        JOIN Projects p ON t.project_id       = p.project_id
        LEFT JOIN Materials m ON wl.material_used_id = m.material_id
        WHERE wl.worker_id = %s
        ORDER BY wl.log_date DESC, wl.log_id DESC
        LIMIT 20
        """,
        (session["user_id"],)
    )

    if request.method == "POST":
        task_id              = request.form.get("task_id")
        material_used_id     = request.form.get("material_used_id") or None
        material_qty         = request.form.get("material_quantity_used") or 0
        hours_worked         = request.form.get("hours_worked")
        log_date             = request.form.get("log_date") or str(date.today())

        # Basic validation
        errors = []
        if not task_id:
            errors.append("Please select a task.")
        if not hours_worked or float(hours_worked) <= 0:
            errors.append("Hours worked must be greater than zero.")
        if material_used_id and (not material_qty or float(material_qty) <= 0):
            errors.append("If a material is selected, quantity must be greater than zero.")

        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            try:
                query_db(
                    """
                    INSERT INTO Work_Logs
                        (task_id, worker_id, material_used_id, material_quantity_used,
                         hours_worked, log_date)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        int(task_id),
                        session["user_id"],
                        int(material_used_id) if material_used_id else None,
                        float(material_qty),
                        float(hours_worked),
                        log_date
                    ),
                    commit=True
                )
                flash("Work log submitted successfully.", "success")
                return redirect(url_for("worker"))
            except pymysql.Error as e:
                flash(f"Database error: {e}", "danger")

    return render_template(
        "worker.html",
        tasks=tasks,
        materials=materials,
        recent_logs=recent_logs,
        today=str(date.today())
    )


# ──────────────────────────────────────────────
# Routes: Supervisor Dashboard
# ──────────────────────────────────────────────
@app.route("/supervisor")
@role_required("Supervisor")
def supervisor():
    sup_id = session["user_id"]

    # All tasks assigned to this supervisor with project info
    tasks = query_db(
        """
        SELECT t.task_id, t.task_category, t.task_description,
               t.status, p.project_name, p.location,
               (
                   SELECT COUNT(*) FROM Work_Logs wl WHERE wl.task_id = t.task_id
               ) AS log_count
        FROM Tasks t
        JOIN Projects p ON t.project_id = p.project_id
        WHERE t.assigned_supervisor_id = %s
        ORDER BY
            FIELD(t.status,'In Progress','Pending','Blocked','Completed'),
            p.project_name
        """,
        (sup_id,)
    )

    # Recent work logs for those tasks (last 30)
    recent_logs = query_db(
        """
        SELECT wl.log_id, wl.log_date, wl.hours_worked,
               wl.material_quantity_used,
               u.full_name AS worker_name,
               t.task_category, t.task_description,
               p.project_name,
               m.material_name,
               m.unit_cost,
               (wl.hours_worked * uw.hourly_wage) AS labor_cost,
               (wl.material_quantity_used * COALESCE(m.unit_cost, 0)) AS material_cost
        FROM Work_Logs wl
        JOIN Tasks    t  ON wl.task_id          = t.task_id
        JOIN Projects p  ON t.project_id        = p.project_id
        JOIN Users    u  ON wl.worker_id         = u.user_id
        JOIN Users    uw ON wl.worker_id         = uw.user_id
        LEFT JOIN Materials m ON wl.material_used_id = m.material_id
        WHERE t.assigned_supervisor_id = %s
        ORDER BY wl.log_date DESC, wl.log_id DESC
        LIMIT 30
        """,
        (sup_id,)
    )

    # Summary stats for this supervisor's tasks
    stats = query_db(
        """
        SELECT
            COUNT(DISTINCT t.task_id)                          AS total_tasks,
            SUM(CASE WHEN t.status = 'In Progress' THEN 1 ELSE 0 END) AS active_tasks,
            SUM(CASE WHEN t.status = 'Completed'   THEN 1 ELSE 0 END) AS done_tasks,
            COALESCE(SUM(wl.hours_worked), 0)                  AS total_hours,
            COUNT(wl.log_id)                                   AS total_logs
        FROM Tasks t
        LEFT JOIN Work_Logs wl ON wl.task_id = t.task_id
        WHERE t.assigned_supervisor_id = %s
        """,
        (sup_id,),
        one=True
    )

    return render_template(
        "supervisor.html",
        tasks=tasks,
        recent_logs=recent_logs,
        stats=stats
    )


# ──────────────────────────────────────────────
# Routes: Supervisor - Update Task Status
# ──────────────────────────────────────────────
@app.route("/supervisor/task/<int:task_id>/status", methods=["POST"])
@role_required("Supervisor")
def update_task_status(task_id):
    new_status = request.form.get("status")
    valid_statuses = ("Pending", "In Progress", "Completed", "Blocked")
    if new_status not in valid_statuses:
        flash("Invalid status value.", "danger")
        return redirect(url_for("supervisor"))

    # Ensure task belongs to this supervisor
    task = query_db(
        "SELECT task_id FROM Tasks WHERE task_id = %s AND assigned_supervisor_id = %s",
        (task_id, session["user_id"]),
        one=True
    )
    if not task:
        flash("Task not found or permission denied.", "danger")
        return redirect(url_for("supervisor"))

    query_db(
        "UPDATE Tasks SET status = %s WHERE task_id = %s",
        (new_status, task_id),
        commit=True
    )
    flash("Task status updated.", "success")
    return redirect(url_for("supervisor"))


# ──────────────────────────────────────────────
# Routes: Manager Dashboard
# ──────────────────────────────────────────────
@app.route("/manager")
@role_required("Manager")
def manager():
    # All projects with task counts and log counts
    projects = query_db(
        """
        SELECT p.*,
            (SELECT COUNT(*) FROM Tasks t WHERE t.project_id = p.project_id) AS task_count,
            (SELECT COUNT(*) FROM Tasks t
             JOIN Work_Logs wl ON wl.task_id = t.task_id
             WHERE t.project_id = p.project_id)                              AS log_count
        FROM Projects p
        ORDER BY FIELD(p.status,'Active','Planning','On Hold','Completed'), p.start_date DESC
        """
    )

    # All users for reference
    all_users = query_db(
        "SELECT user_id, full_name, role, hourly_wage FROM Users ORDER BY role, full_name"
    )

    # Material stock overview
    materials = query_db(
        """
        SELECT material_id, material_name, unit_cost, quantity_in_stock,
               (unit_cost * quantity_in_stock) AS stock_value
        FROM Materials
        ORDER BY material_name
        """
    )

    # Overall platform stats
    platform_stats = query_db(
        """
        SELECT
            (SELECT COUNT(*) FROM Projects)                                   AS total_projects,
            (SELECT COUNT(*) FROM Projects WHERE status = 'Active')           AS active_projects,
            (SELECT COUNT(*) FROM Tasks)                                       AS total_tasks,
            (SELECT COUNT(*) FROM Work_Logs)                                   AS total_logs,
            (SELECT COALESCE(SUM(hours_worked),0) FROM Work_Logs)              AS total_hours,
            (SELECT COUNT(*) FROM Users WHERE role = 'Worker')                 AS worker_count
        """,
        one=True
    )

    return render_template(
        "manager.html",
        projects=projects,
        all_users=all_users,
        materials=materials,
        platform_stats=platform_stats
    )


@app.route("/manager/project/<int:project_id>/cost")
@role_required("Manager")
def project_cost(project_id):
    """Call the stored procedure and return cost breakdown for a project."""
    project = query_db(
        "SELECT * FROM Projects WHERE project_id = %s",
        (project_id,),
        one=True
    )
    if not project:
        flash("Project not found.", "danger")
        return redirect(url_for("manager"))

    cost_data = call_procedure("CalculateProjectCost", (project_id,))
    cost = cost_data[0] if cost_data else {"labor_cost": 0, "material_cost": 0, "total_cost": 0}

    # Detailed log breakdown for this project
    logs_breakdown = query_db(
        """
        SELECT wl.log_date, wl.hours_worked,
               wl.material_quantity_used,
               u.full_name AS worker_name, u.hourly_wage,
               (wl.hours_worked * u.hourly_wage)                          AS labor_cost,
               m.material_name, m.unit_cost,
               (wl.material_quantity_used * COALESCE(m.unit_cost, 0))     AS mat_cost,
               t.task_category, t.task_description
        FROM Work_Logs wl
        JOIN Tasks    t ON wl.task_id          = t.task_id
        JOIN Users    u ON wl.worker_id         = u.user_id
        LEFT JOIN Materials m ON wl.material_used_id = m.material_id
        WHERE t.project_id = %s
        ORDER BY wl.log_date DESC
        """,
        (project_id,)
    )

    return render_template(
        "project_cost.html",
        project=project,
        cost=cost,
        logs_breakdown=logs_breakdown
    )


@app.route("/manager/project/add", methods=["GET", "POST"])
@role_required("Manager")
def add_project():
    if request.method == "POST":
        name       = request.form.get("project_name", "").strip()
        location   = request.form.get("location", "").strip()
        start_date = request.form.get("start_date")
        status     = request.form.get("status", "Planning")
        budget     = request.form.get("total_budget", 0)

        if not name or not location or not start_date:
            flash("Project name, location, and start date are required.", "danger")
            return redirect(url_for("add_project"))

        query_db(
            """
            INSERT INTO Projects (project_name, location, start_date, status, total_budget)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (name, location, start_date, status, float(budget)),
            commit=True
        )
        flash(f"Project '{name}' created successfully.", "success")
        return redirect(url_for("manager"))

    return render_template("add_project.html", today=str(date.today()))


@app.route("/manager/task/add", methods=["GET", "POST"])
@role_required("Manager")
def add_task():
    projects     = query_db("SELECT project_id, project_name FROM Projects ORDER BY project_name")
    supervisors  = query_db(
        "SELECT user_id, full_name FROM Users WHERE role = 'Supervisor' ORDER BY full_name"
    )

    if request.method == "POST":
        project_id   = request.form.get("project_id")
        category     = request.form.get("task_category", "").strip()
        description  = request.form.get("task_description", "").strip()
        supervisor_id = request.form.get("assigned_supervisor_id")
        status       = request.form.get("status", "Pending")

        if not all([project_id, category, description, supervisor_id]):
            flash("All fields are required.", "danger")
        else:
            query_db(
                """
                INSERT INTO Tasks
                    (project_id, task_category, task_description,
                     assigned_supervisor_id, status)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (int(project_id), category, description, int(supervisor_id), status),
                commit=True
            )
            flash("Task created successfully.", "success")
            return redirect(url_for("manager"))

    return render_template("add_task.html", projects=projects, supervisors=supervisors)


# ──────────────────────────────────────────────
# Run
# ──────────────────────────────────────────────
if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
