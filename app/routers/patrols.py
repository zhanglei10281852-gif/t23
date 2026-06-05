import json
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException
from app.database import get_connection
from app.models import PatrolTaskCreate, PatrolTaskUpdate, PatrolReportSubmit

router = APIRouter(prefix="/api/patrols", tags=["巡查任务管理"])


def get_deadline_by_frequency(frequency: str, base_date: str = None) -> str:
    if base_date:
        base = datetime.strptime(base_date, "%Y-%m-%d")
    else:
        base = datetime.now()
    
    if frequency == "每日":
        deadline = base
    elif frequency == "每周":
        deadline = base + timedelta(days=(6 - base.weekday()))
    elif frequency == "每月":
        if base.month == 12:
            deadline = datetime(base.year + 1, 1, 1) - timedelta(days=1)
        else:
            deadline = datetime(base.year, base.month + 1, 1) - timedelta(days=1)
    else:
        deadline = base
    
    return deadline.strftime("%Y-%m-%d")


def generate_task_instances(task_id: int, frequency: str, due_date: str = None):
    conn = get_connection()
    cursor = conn.cursor()
    
    instance_date = datetime.now().strftime("%Y-%m-%d")
    
    cursor.execute(
        "SELECT id FROM patrol_task_instances WHERE task_id = ? AND instance_date = ?",
        (task_id, instance_date)
    )
    if cursor.fetchone():
        return
    
    cursor.execute(
        "INSERT INTO patrol_task_instances (task_id, instance_date, status) VALUES (?, ?, ?)",
        (task_id, instance_date, "待完成")
    )
    conn.commit()


@router.post("/tasks/")
def create_patrol_task(task: PatrolTaskCreate):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        check_list_json = json.dumps(task.check_list)
        cursor.execute(
            "INSERT INTO patrol_tasks (task_title, check_list, due_date, frequency, grid_id) VALUES (?, ?, ?, ?, ?)",
            (task.task_title, check_list_json, task.due_date, task.frequency.value, task.grid_id)
        )
        task_id = cursor.lastrowid
        
        if task.frequency.value == "一次性":
            cursor.execute(
                "INSERT INTO patrol_task_instances (task_id, instance_date, status) VALUES (?, ?, ?)",
                (task_id, task.due_date or datetime.now().strftime("%Y-%m-%d"), "待完成")
            )
        else:
            generate_task_instances(task_id, task.frequency.value, task.due_date)
        
        conn.commit()
        return {"id": task_id, "message": "巡查任务创建成功"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"创建失败: {str(e)}")


@router.get("/tasks/")
def list_patrol_tasks(grid_id: int = None, worker_id: int = None):
    conn = get_connection()
    cursor = conn.cursor()
    sql = """
        SELECT pt.*, g.grid_name, g.village
        FROM patrol_tasks pt
        LEFT JOIN grids g ON pt.grid_id = g.id
    """
    params = []
    if grid_id:
        sql += " WHERE pt.grid_id = ?"
        params.append(grid_id)
    cursor.execute(sql, params)
    tasks = []
    for row in cursor.fetchall():
        task = dict(row)
        if task.get("check_list"):
            task["check_list"] = json.loads(task["check_list"])
        tasks.append(task)
    return {"tasks": tasks}


@router.get("/tasks/{task_id}")
def get_patrol_task(task_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT pt.*, g.grid_name, g.village
        FROM patrol_tasks pt
        LEFT JOIN grids g ON pt.grid_id = g.id
        WHERE pt.id = ?
    """, (task_id,))
    task = cursor.fetchone()
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    task_dict = dict(task)
    if task_dict.get("check_list"):
        task_dict["check_list"] = json.loads(task_dict["check_list"])
    return task_dict


@router.put("/tasks/{task_id}")
def update_patrol_task(task_id: int, task: PatrolTaskUpdate):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM patrol_tasks WHERE id = ?", (task_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="任务不存在")
    
    update_fields = []
    update_values = []
    if task.task_title:
        update_fields.append("task_title = ?")
        update_values.append(task.task_title)
    if task.check_list:
        update_fields.append("check_list = ?")
        update_values.append(json.dumps(task.check_list))
    if task.due_date:
        update_fields.append("due_date = ?")
        update_values.append(task.due_date)
    if task.frequency:
        update_fields.append("frequency = ?")
        update_values.append(task.frequency.value)
    
    if update_fields:
        update_fields.append("updated_at = datetime('now', 'localtime')")
        update_values.append(task_id)
        cursor.execute(
            f"UPDATE patrol_tasks SET {', '.join(update_fields)} WHERE id = ?",
            update_values
        )
        conn.commit()
    return {"message": "任务更新成功"}


@router.delete("/tasks/{task_id}")
def delete_patrol_task(task_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM patrol_tasks WHERE id = ?", (task_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="任务不存在")
    cursor.execute("DELETE FROM patrol_task_instances WHERE task_id = ?", (task_id,))
    cursor.execute("DELETE FROM patrol_tasks WHERE id = ?", (task_id,))
    conn.commit()
    return {"message": "任务删除成功"}


@router.get("/instances/")
def list_task_instances(task_id: int = None, status: str = None, grid_id: int = None):
    conn = get_connection()
    cursor = conn.cursor()
    sql = """
        SELECT pti.*, pt.task_title, pt.frequency, pt.grid_id, g.grid_name
        FROM patrol_task_instances pti
        LEFT JOIN patrol_tasks pt ON pti.task_id = pt.id
        LEFT JOIN grids g ON pt.grid_id = g.id
        WHERE 1=1
    """
    params = []
    if task_id:
        sql += " AND pti.task_id = ?"
        params.append(task_id)
    if status:
        sql += " AND pti.status = ?"
        params.append(status)
    if grid_id:
        sql += " AND pt.grid_id = ?"
        params.append(grid_id)
    sql += " ORDER BY pti.instance_date DESC"
    cursor.execute(sql, params)
    instances = []
    for row in cursor.fetchall():
        inst = dict(row)
        if inst.get("check_results"):
            inst["check_results"] = json.loads(inst["check_results"])
        instances.append(inst)
    return {"instances": instances}


@router.get("/instances/{instance_id}")
def get_task_instance(instance_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT pti.*, pt.task_title, pt.check_list as task_check_list, pt.frequency, g.grid_name
        FROM patrol_task_instances pti
        LEFT JOIN patrol_tasks pt ON pti.task_id = pt.id
        LEFT JOIN grids g ON pt.grid_id = g.id
        WHERE pti.id = ?
    """, (instance_id,))
    instance = cursor.fetchone()
    if not instance:
        raise HTTPException(status_code=404, detail="任务实例不存在")
    inst_dict = dict(instance)
    if inst_dict.get("task_check_list"):
        inst_dict["task_check_list"] = json.loads(inst_dict["task_check_list"])
    if inst_dict.get("check_results"):
        inst_dict["check_results"] = json.loads(inst_dict["check_results"])
    return inst_dict


@router.post("/instances/{instance_id}/report")
def submit_patrol_report(instance_id: int, report: PatrolReportSubmit):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM patrol_task_instances WHERE id = ?", (instance_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="任务实例不存在")
    
    check_results_json = json.dumps([cr.dict() for cr in report.check_results])
    
    cursor.execute("""
        UPDATE patrol_task_instances 
        SET status = '已完成', patrol_time = ?, patrol_route = ?, check_results = ?, 
            problem_count = ?, is_normal = ?, remarks = ?, updated_at = datetime('now', 'localtime')
        WHERE id = ?
    """, (
        report.patrol_time, report.patrol_route, check_results_json,
        report.problem_count, 1 if report.is_normal else 0, report.remarks, instance_id
    ))
    conn.commit()
    return {"message": "巡查上报成功"}


@router.post("/generate-daily")
def generate_daily_tasks():
    conn = get_connection()
    cursor = conn.cursor()
    
    today = datetime.now().strftime("%Y-%m-%d")
    weekday = datetime.now().weekday()
    day_of_month = datetime.now().day
    
    cursor.execute("SELECT id, frequency FROM patrol_tasks WHERE frequency != '一次性'")
    tasks = cursor.fetchall()
    
    generated_count = 0
    for task in tasks:
        task_id = task["id"]
        frequency = task["frequency"]
        
        should_generate = False
        if frequency == "每日":
            should_generate = True
        elif frequency == "每周" and weekday == 0:
            should_generate = True
        elif frequency == "每月" and day_of_month == 1:
            should_generate = True
        
        if should_generate:
            cursor.execute(
                "SELECT id FROM patrol_task_instances WHERE task_id = ? AND instance_date = ?",
                (task_id, today)
            )
            if not cursor.fetchone():
                cursor.execute(
                    "INSERT INTO patrol_task_instances (task_id, instance_date, status) VALUES (?, ?, ?)",
                    (task_id, today, "待完成")
                )
                generated_count += 1
    
    cursor.execute("""
        UPDATE patrol_task_instances 
        SET status = '逾期' 
        WHERE status = '待完成' AND instance_date < ?
    """, (today,))
    
    conn.commit()
    return {"generated_count": generated_count, "message": f"生成了{generated_count}个任务实例"}
