-- ============================================================
-- BuildTrack - Civil Construction Activity Logger
-- Database Setup Script
-- ============================================================

CREATE DATABASE IF NOT EXISTS buildtrack;
USE buildtrack;

-- Drop tables in reverse FK order for clean re-runs
DROP TABLE IF EXISTS Work_Logs;
DROP TABLE IF EXISTS Tasks;
DROP TABLE IF EXISTS Materials;
DROP TABLE IF EXISTS Projects;
DROP TABLE IF EXISTS Users;

-- ============================================================
-- TABLE: Users
-- ============================================================
CREATE TABLE Users (
    user_id       INT AUTO_INCREMENT PRIMARY KEY,
    username      VARCHAR(50)  NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name     VARCHAR(100) NOT NULL,
    role          ENUM('Manager','Supervisor','Worker') NOT NULL,
    hourly_wage   DECIMAL(8,2) NOT NULL DEFAULT 0.00
);

-- ============================================================
-- TABLE: Projects
-- ============================================================
CREATE TABLE Projects (
    project_id    INT AUTO_INCREMENT PRIMARY KEY,
    project_name  VARCHAR(150) NOT NULL,
    location      VARCHAR(200) NOT NULL,
    start_date    DATE         NOT NULL,
    status        ENUM('Planning','Active','On Hold','Completed') NOT NULL DEFAULT 'Planning',
    total_budget  DECIMAL(14,2) NOT NULL DEFAULT 0.00
);

-- ============================================================
-- TABLE: Materials
-- ============================================================
CREATE TABLE Materials (
    material_id       INT AUTO_INCREMENT PRIMARY KEY,
    material_name     VARCHAR(100)  NOT NULL,
    unit_cost         DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    quantity_in_stock DECIMAL(12,2) NOT NULL DEFAULT 0.00
);

-- ============================================================
-- TABLE: Tasks
-- ============================================================
CREATE TABLE Tasks (
    task_id               INT AUTO_INCREMENT PRIMARY KEY,
    project_id            INT          NOT NULL,
    task_category         VARCHAR(100) NOT NULL,
    task_description      TEXT         NOT NULL,
    assigned_supervisor_id INT         NOT NULL,
    status                ENUM('Pending','In Progress','Completed','Blocked') NOT NULL DEFAULT 'Pending',
    CONSTRAINT fk_task_project    FOREIGN KEY (project_id)             REFERENCES Projects(project_id) ON DELETE CASCADE,
    CONSTRAINT fk_task_supervisor FOREIGN KEY (assigned_supervisor_id) REFERENCES Users(user_id)
);

-- ============================================================
-- TABLE: Work_Logs
-- ============================================================
CREATE TABLE Work_Logs (
    log_id               INT AUTO_INCREMENT PRIMARY KEY,
    task_id              INT            NOT NULL,
    worker_id            INT            NOT NULL,
    material_used_id     INT            DEFAULT NULL,
    material_quantity_used DECIMAL(12,2) DEFAULT 0.00,
    hours_worked         DECIMAL(6,2)  NOT NULL,
    log_date             DATE           NOT NULL,
    CONSTRAINT fk_log_task     FOREIGN KEY (task_id)          REFERENCES Tasks(task_id)     ON DELETE CASCADE,
    CONSTRAINT fk_log_worker   FOREIGN KEY (worker_id)        REFERENCES Users(user_id),
    CONSTRAINT fk_log_material FOREIGN KEY (material_used_id) REFERENCES Materials(material_id)
);

-- ============================================================
-- TRIGGER: Deduct material stock after a Work_Log insert
-- ============================================================
DELIMITER $$

CREATE TRIGGER trg_deduct_material
AFTER INSERT ON Work_Logs
FOR EACH ROW
BEGIN
    IF NEW.material_used_id IS NOT NULL AND NEW.material_quantity_used > 0 THEN
        UPDATE Materials
        SET quantity_in_stock = quantity_in_stock - NEW.material_quantity_used
        WHERE material_id = NEW.material_used_id;
    END IF;
END$$

DELIMITER ;

-- ============================================================
-- STORED PROCEDURE: CalculateProjectCost(IN proj_id INT)
-- Returns total labor cost + total material cost for a project
-- ============================================================
DELIMITER $$

CREATE PROCEDURE CalculateProjectCost(IN proj_id INT)
BEGIN
    DECLARE total_labor    DECIMAL(16,2) DEFAULT 0.00;
    DECLARE total_material DECIMAL(16,2) DEFAULT 0.00;

    -- Labor cost: hours_worked * hourly_wage for every log under this project
    SELECT COALESCE(SUM(wl.hours_worked * u.hourly_wage), 0.00)
    INTO total_labor
    FROM Work_Logs wl
    JOIN Tasks     t  ON wl.task_id  = t.task_id
    JOIN Users     u  ON wl.worker_id = u.user_id
    WHERE t.project_id = proj_id;

    -- Material cost: material_quantity_used * unit_cost for every log under this project
    SELECT COALESCE(SUM(wl.material_quantity_used * m.unit_cost), 0.00)
    INTO total_material
    FROM Work_Logs wl
    JOIN Tasks     t  ON wl.task_id     = t.task_id
    JOIN Materials m  ON wl.material_used_id = m.material_id
    WHERE t.project_id = proj_id
      AND wl.material_used_id IS NOT NULL;

    SELECT
        total_labor                        AS labor_cost,
        total_material                     AS material_cost,
        (total_labor + total_material)     AS total_cost;
END$$

DELIMITER ;

-- ============================================================
-- DUMMY DATA
-- Passwords are stored as plain text for this demo.
-- In production, use bcrypt hashes.
-- ============================================================

-- Users (1 Manager, 2 Supervisors, 3 Workers)
INSERT INTO Users (username, password_hash, full_name, role, hourly_wage) VALUES
('jharris',  'pass123', 'James Harris',    'Manager',    75.00),
('mlopez',   'pass123', 'Maria Lopez',     'Supervisor', 45.00),
('dpatel',   'pass123', 'Dev Patel',       'Supervisor', 45.00),
('kwilson',  'pass123', 'Karen Wilson',    'Worker',     22.50),
('bthomas',  'pass123', 'Brian Thomas',    'Worker',     22.50),
('anguyen',  'pass123', 'Amy Nguyen',      'Worker',     20.00);

-- Projects
INSERT INTO Projects (project_name, location, start_date, status, total_budget) VALUES
('Riverside Bridge Expansion',    'Riverside County, CA',    '2024-01-15', 'Active',    1200000.00),
('Northside Commercial Complex',  'Downtown Denver, CO',     '2024-03-01', 'Active',     850000.00),
('Highway 9 Resurfacing',         'Austin, TX',              '2024-05-10', 'Planning',   320000.00),
('Lakefront Drainage System',     'Chicago, IL',             '2023-11-01', 'Completed',  540000.00);

-- Materials
INSERT INTO Materials (material_name, unit_cost, quantity_in_stock) VALUES
('Portland Cement (bag 50kg)',   12.50,  5000.00),
('Reinforcing Steel Rebar (ton)', 850.00,  200.00),
('Ready-Mix Concrete (m³)',       95.00,  1500.00),
('Aggregate Gravel (ton)',        35.00,   800.00),
('Structural Timber (board-ft)',   4.75,  3000.00),
('Asphalt Mix (ton)',            110.00,   600.00),
('PVC Drainage Pipe (m)',         18.00,  1200.00),
('Waterproofing Membrane (m²)',   22.00,   400.00);

-- Tasks
INSERT INTO Tasks (project_id, task_category, task_description, assigned_supervisor_id, status) VALUES
(1, 'Foundation',       'Excavate and pour pile cap foundations for bridge piers',            2, 'Completed'),
(1, 'Structural Steel', 'Erect and weld main bridge girders and cross-beams',                 2, 'In Progress'),
(1, 'Concrete Work',    'Formwork, rebar placement, and pour for bridge deck slab',           2, 'Pending'),
(2, 'Site Preparation', 'Clear site, grade soil, install erosion control measures',           3, 'Completed'),
(2, 'Foundation',       'Drill caisson foundations and pour grade beams',                     3, 'In Progress'),
(2, 'Utilities',        'Install underground drainage, water, and electrical conduit',        3, 'Pending'),
(3, 'Surface Milling',  'Mill existing asphalt surface to 50mm depth along 12km stretch',    2, 'Pending'),
(3, 'Paving',           'Apply base course and wearing course asphalt layers',                2, 'Pending'),
(4, 'Excavation',       'Trench excavation for main drainage trunk line installation',        3, 'Completed'),
(4, 'Pipe Installation','Lay and join PVC drainage pipes, backfill and compact trenches',     3, 'Completed');

-- Work_Logs (realistic entries; trigger will have already fired on a live DB)
-- We insert with material quantities so the trigger would fire.
-- For dummy data load, we manually set stock levels after inserts via the trigger logic.
INSERT INTO Work_Logs (task_id, worker_id, material_used_id, material_quantity_used, hours_worked, log_date) VALUES
(1, 4, 1,  80.00,  8.0, '2024-02-10'),
(1, 5, 3,  12.00,  8.0, '2024-02-11'),
(1, 6, 2,   1.50,  7.5, '2024-02-12'),
(2, 4, 2,   3.00,  9.0, '2024-03-05'),
(2, 5, NULL, 0.00, 8.0, '2024-03-06'),
(2, 6, NULL, 0.00, 8.0, '2024-03-07'),
(4, 4, 4,  15.00,  8.0, '2024-03-20'),
(4, 5, 4,  10.00,  8.0, '2024-03-21'),
(5, 6, 1,  40.00,  9.0, '2024-04-10'),
(5, 4, 3,   8.00,  8.0, '2024-04-11'),
(9, 5, 7,  50.00,  8.0, '2023-11-15'),
(9, 6, 7,  60.00,  8.0, '2023-11-16'),
(10,4, 7,  80.00,  9.0, '2023-12-01'),
(10,5, 8,  30.00,  8.0, '2023-12-02'),
(10,6, NULL, 0.00, 7.5, '2023-12-03');
