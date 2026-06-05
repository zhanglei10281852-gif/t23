from datetime import datetime, timedelta
from fastapi import APIRouter
from app.database import get_connection

router = APIRouter(prefix="/api/statistics", tags=["统计分析"])


@router.get("/event-heatmap")
def get_event_heatmap():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT g.id, g.grid_code, g.grid_name, g.village, COUNT(e.id) as event_count
        FROM grids g
        LEFT JOIN grid_workers gw ON g.id = gw.grid_id
        LEFT JOIN events e ON gw.id = e.reporter_id
        GROUP BY g.id
        ORDER BY event_count DESC
    """)
    data = [dict(row) for row in cursor.fetchall()]
    return {"heatmap_data": data}


@router.get("/event-type-ratio")
def get_event_type_ratio():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT event_type, COUNT(*) as count
        FROM events
        GROUP BY event_type
        ORDER BY count DESC
    """)
    data = [dict(row) for row in cursor.fetchall()]
    total = sum(item["count"] for item in data)
    for item in data:
        item["ratio"] = round(item["count"] / total * 100, 2) if total > 0 else 0
    return {"type_ratio": data}


@router.get("/avg-process-time")
def get_avg_process_time():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT d.id, d.dept_name, 
               COUNT(e.id) as event_count,
               AVG(JULIANDAY(e.updated_at) - JULIANDAY(e.created_at)) * 24 as avg_hours
        FROM departments d
        LEFT JOIN events e ON d.id = e.department_id
        WHERE e.status IN ('已处理', '已核实')
        GROUP BY d.id
        ORDER BY avg_hours ASC
    """)
    data = []
    for row in cursor.fetchall():
        item = dict(row)
        item["avg_hours"] = round(item["avg_hours"] or 0, 2)
        data.append(item)
    return {"avg_process_time": data}


@router.get("/timeout-rate")
def get_timeout_rate():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT d.id, d.dept_name,
               COUNT(e.id) as total_events,
               SUM(CASE WHEN e.status = '超时' THEN 1 ELSE 0 END) as timeout_count
        FROM departments d
        LEFT JOIN events e ON d.id = e.department_id
        WHERE e.department_id IS NOT NULL
        GROUP BY d.id
    """)
    data = []
    for row in cursor.fetchall():
        item = dict(row)
        total = item["total_events"] or 0
        timeout = item["timeout_count"] or 0
        item["timeout_rate"] = round(timeout / total * 100, 2) if total > 0 else 0
        data.append(item)
    return {"timeout_rate": data}


@router.get("/worker-ranking")
def get_worker_ranking(year: int = None, month: int = None):
    conn = get_connection()
    cursor = conn.cursor()
    
    if year and month:
        cursor.execute("""
            SELECT ma.worker_id, r.name as worker_name, g.grid_name, ma.total_score, ma.grade
            FROM monthly_assessments ma
            LEFT JOIN grid_workers gw ON ma.worker_id = gw.id
            LEFT JOIN residents r ON gw.resident_id = r.id
            LEFT JOIN grids g ON gw.grid_id = g.id
            WHERE ma.year = ? AND ma.month = ?
            ORDER BY ma.total_score DESC
        """, (year, month))
    else:
        cursor.execute("""
            SELECT gw.id as worker_id, r.name as worker_name, g.grid_name,
                   COUNT(e.id) as event_count
            FROM grid_workers gw
            LEFT JOIN residents r ON gw.resident_id = r.id
            LEFT JOIN grids g ON gw.grid_id = g.id
            LEFT JOIN events e ON gw.id = e.reporter_id
            GROUP BY gw.id
            ORDER BY event_count DESC
        """)
    
    data = [dict(row) for row in cursor.fetchall()]
    for i, item in enumerate(data):
        item["rank"] = i + 1
    return {"worker_ranking": data}


@router.get("/monthly-event-trend")
def get_monthly_event_trend(months: int = 6):
    conn = get_connection()
    cursor = conn.cursor()
    
    trend_data = []
    today = datetime.now()
    
    for i in range(months - 1, -1, -1):
        target_date = today - timedelta(days=i * 30)
        year = target_date.year
        month = target_date.month
        
        start_date = f"{year}-{month:02d}-01"
        if month == 12:
            end_date = f"{year + 1}-01-01"
        else:
            end_date = f"{year}-{month + 1:02d}-01"
        
        cursor.execute("""
            SELECT COUNT(*) as count
            FROM events
            WHERE created_at >= ? AND created_at < ?
        """, (start_date, end_date))
        
        count = cursor.fetchone()["count"]
        trend_data.append({
            "year": year,
            "month": month,
            "month_label": f"{year}年{month}月",
            "event_count": count
        })
    
    return {"monthly_trend": trend_data}


@router.get("/patrol-coverage")
def get_patrol_coverage(year: int = None, month: int = None):
    conn = get_connection()
    cursor = conn.cursor()
    
    if not year:
        year = datetime.now().year
    if not month:
        month = datetime.now().month
    
    start_date = f"{year}-{month:02d}-01"
    if month == 12:
        end_date = f"{year + 1}-01-01"
    else:
        end_date = f"{year}-{month + 1:02d}-01"
    
    cursor.execute("SELECT id FROM grids")
    all_grids = cursor.fetchall()
    
    coverage_data = []
    for grid in all_grids:
        grid_id = grid["id"]
        
        cursor.execute("""
            SELECT COUNT(*) as total
            FROM patrol_tasks
            WHERE grid_id = ?
        """, (grid_id,))
        total_tasks = cursor.fetchone()["total"]
        
        cursor.execute("""
            SELECT COUNT(*) as completed
            FROM patrol_task_instances pti
            LEFT JOIN patrol_tasks pt ON pti.task_id = pt.id
            WHERE pt.grid_id = ? AND pti.status = '已完成'
              AND pti.instance_date >= ? AND pti.instance_date < ?
        """, (grid_id, start_date, end_date))
        completed = cursor.fetchone()["completed"]
        
        cursor.execute("SELECT grid_code, grid_name, village FROM grids WHERE id = ?", (grid_id,))
        grid_info = cursor.fetchone()
        
        coverage_data.append({
            "grid_id": grid_id,
            "grid_code": grid_info["grid_code"],
            "grid_name": grid_info["grid_name"],
            "village": grid_info["village"],
            "total_tasks": total_tasks,
            "completed_tasks": completed,
            "coverage_rate": round(completed / total_tasks * 100, 2) if total_tasks > 0 else 0
        })
    
    return {"patrol_coverage": coverage_data}


@router.get("/village-event-density")
def get_village_event_density():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT g.village,
               COUNT(e.id) as event_count,
               SUM(g.population) as total_population,
               SUM(g.area_sqm) as total_area
        FROM grids g
        LEFT JOIN grid_workers gw ON g.id = gw.grid_id
        LEFT JOIN events e ON gw.id = e.reporter_id
        GROUP BY g.village
        ORDER BY event_count DESC
    """)
    data = []
    for row in cursor.fetchall():
        item = dict(row)
        pop = item["total_population"] or 1
        area = item["total_area"] or 1
        item["density_by_population"] = round(item["event_count"] / pop * 1000, 4)
        item["density_by_area"] = round(item["event_count"] / area * 1000000, 4)
        data.append(item)
    return {"village_density": data}


@router.get("/dashboard-summary")
def get_dashboard_summary():
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) as count FROM events")
    total_events = cursor.fetchone()["count"]
    
    cursor.execute("SELECT COUNT(*) as count FROM events WHERE status = '待派单'")
    pending_dispatch = cursor.fetchone()["count"]
    
    cursor.execute("SELECT COUNT(*) as count FROM events WHERE status = '处理中'")
    processing = cursor.fetchone()["count"]
    
    cursor.execute("SELECT COUNT(*) as count FROM events WHERE status = '已核实'")
    completed = cursor.fetchone()["count"]
    
    cursor.execute("SELECT COUNT(*) as count FROM patrol_task_instances WHERE status = '待完成'")
    pending_patrol = cursor.fetchone()["count"]
    
    cursor.execute("SELECT COUNT(*) as count FROM grid_workers")
    total_workers = cursor.fetchone()["count"]
    
    cursor.execute("SELECT COUNT(*) as count FROM grids")
    total_grids = cursor.fetchone()["count"]
    
    return {
        "summary": {
            "total_events": total_events,
            "pending_dispatch": pending_dispatch,
            "processing": processing,
            "completed": completed,
            "pending_patrol": pending_patrol,
            "total_workers": total_workers,
            "total_grids": total_grids
        }
    }
