# BuildTrack — Civil Construction Activity Logger

A role-based internal business tool for logging and managing civil construction activities.

## Tech Stack
- **Backend:** Python 3.10+ / Flask 3.x
- **Database:** MySQL 8.x
- **Frontend:** HTML5, Bootstrap 5, Jinja2
- **DB Driver:** PyMySQL

---

## File Structure

```
buildtrack/
├── app.py                  # Flask application (all routes + DB logic)
├── requirements.txt        # Python dependencies
├── setup.sql               # Full DB schema, trigger, stored procedure, dummy data
├── README.md
└── templates/
    ├── base.html           # Skeleton layout, navbar, flash messages
    ├── login.html          # Login page (standalone, no base extension)
    ├── worker.html         # Worker dashboard (submit work logs)
    ├── supervisor.html     # Supervisor dashboard (tasks + logs view)
    ├── manager.html        # Manager dashboard (all projects + inventory)
    ├── project_cost.html   # Cost analysis page (calls stored procedure)
    ├── add_project.html    # Create new project form
    └── add_task.html       # Create new task form
```

---

## Setup Instructions

### 1. Prerequisites
- Python 3.10 or higher
- MySQL 8.x running locally
- pip

### 2. Create and activate a virtual environment
```bash
python -m venv venv
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Set up the MySQL database
Log into MySQL and run the setup script:
```bash
mysql -u root -p < setup.sql
```
Or manually:
```sql
mysql -u root -p
source /path/to/buildtrack/setup.sql;
```

This will:
- Create the `buildtrack` database
- Create all 5 tables with FK constraints
- Create the `trg_deduct_material` AFTER INSERT trigger
- Create the `CalculateProjectCost(proj_id)` stored procedure
- Insert realistic dummy data for all tables

### 5. Configure database credentials
Edit `app.py` and update `DB_CONFIG` near the top of the file:
```python
DB_CONFIG = {
    "host":     "localhost",
    "user":     "your_mysql_user",   # e.g. "root"
    "password": "your_password",
    "database": "buildtrack",
    ...
}
```
Or set environment variables:
```bash
export DB_HOST=localhost
export DB_USER=root
export DB_PASS=yourpassword
export DB_NAME=buildtrack
```

### 6. Run the application
```bash
python app.py
```
Open your browser at: **http://localhost:5000**

---

## Demo Credentials

| Role       | Username  | Password |
|------------|-----------|----------|
| Manager    | jharris   | pass123  |
| Supervisor | mlopez    | pass123  |
| Supervisor | dpatel    | pass123  |
| Worker     | kwilson   | pass123  |
| Worker     | bthomas   | pass123  |
| Worker     | anguyen   | pass123  |

---

## Features by Role

### Worker (`/worker`)
- Submit new work log entries via a form
- Dropdowns populated from DB (Tasks, Materials)
- Dynamic stock availability display with JS
- Client-side validation prevents over-allocation
- AFTER INSERT trigger auto-deducts material stock
- View last 20 personal submissions

### Supervisor (`/supervisor`)
- View all tasks assigned to their user_id
- Update task status inline (Pending / In Progress / Completed / Blocked)
- View recent work logs submitted for their tasks with cost breakdown
- Stats: total tasks, active, completed, total hours logged

### Manager (`/manager`)
- Full project portfolio table with task/log counts
- **"View Cost" button** → calls `CalculateProjectCost(proj_id)` stored procedure
- Cost analysis page: labor cost, material cost, total spent, budget utilisation bar
- Detailed breakdown table of every work log contributing to project cost
- Material inventory with stock levels and visual bar indicators
- Platform-wide stats (projects, tasks, logs, hours, workers)
- Create new projects and assign new tasks

---

## Database Design Notes

### Tables
- **Users** — all platform users with role and hourly_wage
- **Projects** — construction projects with budget
- **Materials** — inventory with unit_cost and quantity_in_stock
- **Tasks** — linked to projects and assigned to a supervisor
- **Work_Logs** — records of work done (links task, worker, optional material)

### Trigger: `trg_deduct_material`
Fires AFTER INSERT on Work_Logs. If a material was used, subtracts `material_quantity_used` from `Materials.quantity_in_stock`.

### Stored Procedure: `CalculateProjectCost(IN proj_id INT)`
Joins Work_Logs → Tasks → Users (for labor) and Work_Logs → Materials (for material cost).
Returns: `labor_cost`, `material_cost`, `total_cost`.
Called from Flask via `cursor.callproc('CalculateProjectCost', (project_id,))`.
