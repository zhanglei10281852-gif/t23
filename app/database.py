import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "township.db")

_conn = None


def get_connection():
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA foreign_keys=ON")
    return _conn


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.executescript("""
        CREATE TABLE IF NOT EXISTS residents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            id_card TEXT NOT NULL UNIQUE,
            gender TEXT NOT NULL CHECK(gender IN ('男', '女')),
            birth_date TEXT NOT NULL,
            phone TEXT,
            address TEXT NOT NULL,
            village TEXT NOT NULL,
            household_head TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS affairs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL CHECK(category IN ('户籍', '社保', '医保', '低保', '建房', '计生', '其他')),
            applicant_id INTEGER NOT NULL,
            description TEXT,
            status TEXT NOT NULL DEFAULT '待受理' CHECK(status IN ('待受理', '办理中', '已办结', '已退回')),
            handler TEXT,
            result TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (applicant_id) REFERENCES residents(id)
        );

        CREATE TABLE IF NOT EXISTS announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            category TEXT NOT NULL CHECK(category IN ('通知', '公告', '政策', '公示')),
            publisher TEXT NOT NULL,
            is_pinned INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS grids (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            grid_code TEXT NOT NULL UNIQUE,
            grid_name TEXT NOT NULL,
            coverage_description TEXT,
            village TEXT NOT NULL,
            area_sqm REAL DEFAULT 0,
            population INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS grid_workers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            resident_id INTEGER NOT NULL UNIQUE,
            grid_id INTEGER NOT NULL UNIQUE,
            phone TEXT NOT NULL,
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (resident_id) REFERENCES residents(id),
            FOREIGN KEY (grid_id) REFERENCES grids(id)
        );

        CREATE TABLE IF NOT EXISTS grid_worker_substitutes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            original_worker_id INTEGER NOT NULL,
            substitute_worker_id INTEGER NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            reason TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (original_worker_id) REFERENCES grid_workers(id),
            FOREIGN KEY (substitute_worker_id) REFERENCES grid_workers(id)
        );

        CREATE TABLE IF NOT EXISTS departments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            dept_name TEXT NOT NULL UNIQUE,
            manager TEXT NOT NULL,
            phone TEXT NOT NULL,
            event_types TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS dispatch_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL UNIQUE,
            department_id INTEGER NOT NULL,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (department_id) REFERENCES departments(id)
        );

        CREATE TABLE IF NOT EXISTS patrol_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_title TEXT NOT NULL,
            check_list TEXT NOT NULL,
            due_date TEXT,
            frequency TEXT NOT NULL CHECK(frequency IN ('每日', '每周', '每月', '一次性')),
            grid_id INTEGER NOT NULL,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (grid_id) REFERENCES grids(id)
        );

        CREATE TABLE IF NOT EXISTS patrol_task_instances (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER NOT NULL,
            instance_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT '待完成' CHECK(status IN ('待完成', '已完成', '逾期')),
            patrol_time TEXT,
            patrol_route TEXT,
            check_results TEXT,
            problem_count INTEGER DEFAULT 0,
            is_normal INTEGER DEFAULT 1,
            remarks TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (task_id) REFERENCES patrol_tasks(id)
        );

        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL CHECK(event_type IN ('环境卫生', '安全隐患', '违建', '邻里纠纷', '设施损坏', '噪音扰民', '占道经营', '消防问题', '其他')),
            description TEXT NOT NULL,
            location TEXT NOT NULL,
            urgency TEXT NOT NULL CHECK(urgency IN ('一般', '较急', '紧急', '特急')),
            image_paths TEXT,
            involved_persons TEXT,
            reporter_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT '待派单' CHECK(status IN ('待派单', '已派单', '处理中', '已处理', '已核实', '超时')),
            department_id INTEGER,
            handler_id INTEGER,
            process_deadline TEXT,
            process_result TEXT,
            process_images TEXT,
            verify_result TEXT,
            reject_count INTEGER DEFAULT 0,
            is_senior_supervision INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (reporter_id) REFERENCES grid_workers(id),
            FOREIGN KEY (department_id) REFERENCES departments(id)
        );

        CREATE TABLE IF NOT EXISTS event_reassign_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL,
            old_dept_id INTEGER,
            new_dept_id INTEGER NOT NULL,
            reason TEXT,
            operator TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (event_id) REFERENCES events(id)
        );

        CREATE TABLE IF NOT EXISTS assessment_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rule_name TEXT NOT NULL UNIQUE,
            base_score REAL DEFAULT 100,
            late_patrol_deduct REAL DEFAULT 5,
            event_accepted_add REAL DEFAULT 3,
            event_rejected_deduct REAL DEFAULT 2,
            praise_add REAL DEFAULT 5,
            complaint_deduct REAL DEFAULT 8,
            hazard_disposed_add REAL DEFAULT 2,
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS monthly_assessments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            worker_id INTEGER NOT NULL,
            year INTEGER NOT NULL,
            month INTEGER NOT NULL,
            total_score REAL DEFAULT 0,
            grade TEXT CHECK(grade IN ('优秀', '良好', '合格', '待改进')),
            late_patrol_count INTEGER DEFAULT 0,
            event_accepted_count INTEGER DEFAULT 0,
            event_rejected_count INTEGER DEFAULT 0,
            praise_count INTEGER DEFAULT 0,
            complaint_count INTEGER DEFAULT 0,
            hazard_disposed_count INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            UNIQUE(worker_id, year, month),
            FOREIGN KEY (worker_id) REFERENCES grid_workers(id)
        );

        CREATE TABLE IF NOT EXISTS public_feedbacks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            grid_id INTEGER NOT NULL,
            feedback_type TEXT NOT NULL CHECK(feedback_type IN ('表扬', '投诉')),
            content TEXT NOT NULL,
            contact TEXT,
            is_verified INTEGER DEFAULT 0,
            verified_by TEXT,
            verified_at TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (grid_id) REFERENCES grids(id)
        );

        CREATE TABLE IF NOT EXISTS system_notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recipient_type TEXT NOT NULL,
            recipient_id INTEGER,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        );
    """)

    cursor.execute("SELECT COUNT(*) FROM assessment_rules")
    if cursor.fetchone()[0] == 0:
        cursor.execute("""
            INSERT INTO assessment_rules (rule_name, base_score, late_patrol_deduct, event_accepted_add, 
                                          event_rejected_deduct, praise_add, complaint_deduct, hazard_disposed_add)
            VALUES ('默认规则', 100, 5, 3, 2, 5, 8, 2)
        """)

    conn.commit()
