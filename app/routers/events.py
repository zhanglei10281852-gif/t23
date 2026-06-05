import json
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException
from app.database import get_connection
from app.models import (
    EventCreate, EventDispatch, EventProcess, EventVerify, EventReassign
)

router = APIRouter(prefix="/api/events", tags=["事件管理"])


def get_process_deadline(urgency: str) -> str:
    now = datetime.now()
    if urgency == "一般":
        deadline = now + timedelta(days=7)
    elif urgency == "较急":
        deadline = now + timedelta(days=3)
    elif urgency == "紧急":
        deadline = now + timedelta(hours=24)
    elif urgency == "特急":
        deadline = now + timedelta(hours=4)
    else:
        deadline = now + timedelta(days=7)
    return deadline.strftime("%Y-%m-%d %H:%M:%S")


def auto_dispatch_event(event_id: int, event_type: str, urgency: str):
    conn = get_connection()
    cursor = conn.cursor()
    
    if urgency == "特急":
        cursor.execute("""
            INSERT INTO system_notifications (recipient_type, title, content)
            VALUES ('领导', '特急事件通知', ?)
        """, (f"有新的特急事件需要处理，事件ID: {event_id}",))
        conn.commit()
        return None
    
    cursor.execute(
        "SELECT department_id FROM dispatch_rules WHERE event_type = ?",
        (event_type,)
    )
    rule = cursor.fetchone()
    
    if not rule:
        cursor.execute(
            "SELECT id FROM departments WHERE dept_name = ?",
            ("镇综治办",)
        )
        dept = cursor.fetchone()
        if dept:
            dept_id = dept["id"]
        else:
            cursor.execute("SELECT id FROM departments LIMIT 1")
            dept = cursor.fetchone()
            dept_id = dept["id"] if dept else None
    else:
        dept_id = rule["department_id"]
    
    if dept_id:
        deadline = get_process_deadline(urgency)
        cursor.execute("""
            UPDATE events 
            SET department_id = ?, process_deadline = ?, status = '已派单', updated_at = datetime('now', 'localtime')
            WHERE id = ?
        """, (dept_id, deadline, event_id))
        conn.commit()
    
    return dept_id


@router.post("/")
def create_event(event: EventCreate):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        image_paths_json = json.dumps(event.image_paths) if event.image_paths else None
        
        cursor.execute("""
            INSERT INTO events (event_type, description, location, urgency, image_paths, 
                               involved_persons, reporter_id, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, '待派单')
        """, (
            event.event_type.value, event.description, event.location, event.urgency.value,
            image_paths_json, event.involved_persons, event.reporter_id
        ))
        event_id = cursor.lastrowid
        
        auto_dispatch_event(event_id, event.event_type.value, event.urgency.value)
        
        conn.commit()
        return {"id": event_id, "message": "事件上报成功"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"上报失败: {str(e)}")


@router.get("/")
def list_events(
    status: str = None, 
    event_type: str = None, 
    urgency: str = None,
    reporter_id: int = None,
    department_id: int = None
):
    conn = get_connection()
    cursor = conn.cursor()
    sql = """
        SELECT e.*, r.name as reporter_name, d.dept_name, g.grid_name
        FROM events e
        LEFT JOIN grid_workers gw ON e.reporter_id = gw.id
        LEFT JOIN residents r ON gw.resident_id = r.id
        LEFT JOIN departments d ON e.department_id = d.id
        LEFT JOIN grids g ON gw.grid_id = g.id
        WHERE 1=1
    """
    params = []
    if status:
        sql += " AND e.status = ?"
        params.append(status)
    if event_type:
        sql += " AND e.event_type = ?"
        params.append(event_type)
    if urgency:
        sql += " AND e.urgency = ?"
        params.append(urgency)
    if reporter_id:
        sql += " AND e.reporter_id = ?"
        params.append(reporter_id)
    if department_id:
        sql += " AND e.department_id = ?"
        params.append(department_id)
    sql += " ORDER BY e.created_at DESC"
    cursor.execute(sql, params)
    events = []
    for row in cursor.fetchall():
        event = dict(row)
        if event.get("image_paths"):
            event["image_paths"] = json.loads(event["image_paths"])
        if event.get("process_images"):
            event["process_images"] = json.loads(event["process_images"])
        events.append(event)
    return {"events": events}


@router.get("/{event_id}")
def get_event(event_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT e.*, r.name as reporter_name, d.dept_name, g.grid_name, g.village
        FROM events e
        LEFT JOIN grid_workers gw ON e.reporter_id = gw.id
        LEFT JOIN residents r ON gw.resident_id = r.id
        LEFT JOIN departments d ON e.department_id = d.id
        LEFT JOIN grids g ON gw.grid_id = g.id
        WHERE e.id = ?
    """, (event_id,))
    event = cursor.fetchone()
    if not event:
        raise HTTPException(status_code=404, detail="事件不存在")
    event_dict = dict(event)
    if event_dict.get("image_paths"):
        event_dict["image_paths"] = json.loads(event_dict["image_paths"])
    if event_dict.get("process_images"):
        event_dict["process_images"] = json.loads(event_dict["process_images"])
    return event_dict


@router.post("/{event_id}/dispatch")
def dispatch_event(event_id: int, dispatch: EventDispatch):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM events WHERE id = ?", (event_id,))
    event = cursor.fetchone()
    if not event:
        raise HTTPException(status_code=404, detail="事件不存在")
    
    deadline = dispatch.process_deadline or get_process_deadline(event["urgency"])
    
    cursor.execute("""
        UPDATE events 
        SET department_id = ?, process_deadline = ?, status = '已派单', updated_at = datetime('now', 'localtime')
        WHERE id = ?
    """, (dispatch.department_id, deadline, event_id))
    conn.commit()
    return {"message": "派单成功"}


@router.post("/{event_id}/reassign")
def reassign_event(event_id: int, reassign: EventReassign):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM events WHERE id = ?", (event_id,))
    event = cursor.fetchone()
    if not event:
        raise HTTPException(status_code=404, detail="事件不存在")
    
    old_dept_id = event["department_id"]
    
    cursor.execute("""
        INSERT INTO event_reassign_logs (event_id, old_dept_id, new_dept_id, reason, operator)
        VALUES (?, ?, ?, ?, ?)
    """, (event_id, old_dept_id, reassign.new_dept_id, reassign.reason, reassign.operator))
    
    cursor.execute("""
        UPDATE events 
        SET department_id = ?, status = '已派单', updated_at = datetime('now', 'localtime')
        WHERE id = ?
    """, (reassign.new_dept_id, event_id))
    conn.commit()
    return {"message": "改派成功"}


@router.post("/{event_id}/receive")
def receive_event(event_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM events WHERE id = ?", (event_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="事件不存在")
    
    cursor.execute("""
        UPDATE events SET status = '处理中', updated_at = datetime('now', 'localtime') WHERE id = ?
    """, (event_id,))
    conn.commit()
    return {"message": "事件已签收"}


@router.post("/{event_id}/process")
def process_event(event_id: int, process: EventProcess):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM events WHERE id = ?", (event_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="事件不存在")
    
    process_images_json = json.dumps(process.process_images) if process.process_images else None
    
    cursor.execute("""
        UPDATE events 
        SET handler_id = ?, process_result = ?, process_images = ?, status = '已处理', 
            updated_at = datetime('now', 'localtime')
        WHERE id = ?
    """, (process.handler_id, process.process_result, process_images_json, event_id))
    conn.commit()
    return {"message": "处理完成"}


@router.post("/{event_id}/verify")
def verify_event(event_id: int, verify: EventVerify):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM events WHERE id = ?", (event_id,))
    event = cursor.fetchone()
    if not event:
        raise HTTPException(status_code=404, detail="事件不存在")
    
    if verify.is_passed:
        cursor.execute("""
            UPDATE events 
            SET verify_result = ?, status = '已核实', updated_at = datetime('now', 'localtime')
            WHERE id = ?
        """, (verify.verify_result, event_id))
    else:
        reject_count = event["reject_count"] or 0
        new_reject_count = reject_count + 1
        
        if new_reject_count >= 3:
            cursor.execute("""
                UPDATE events 
                SET verify_result = ?, status = '处理中', reject_count = ?, 
                    is_senior_supervision = 1, updated_at = datetime('now', 'localtime')
                WHERE id = ?
            """, (verify.verify_result, new_reject_count, event_id))
            
            cursor.execute("""
                INSERT INTO system_notifications (recipient_type, title, content)
                VALUES ('领导', '上级督办通知', ?)
            """, (f"事件ID {event_id} 已被打回3次，需要上级督办",))
        else:
            cursor.execute("""
                UPDATE events 
                SET verify_result = ?, status = '处理中', reject_count = ?, 
                    updated_at = datetime('now', 'localtime')
                WHERE id = ?
            """, (verify.verify_result, new_reject_count, event_id))
    
    conn.commit()
    
    if verify.is_passed:
        return {"message": "核实通过，事件已完成"}
    else:
        if new_reject_count >= 3:
            return {"message": "核实不通过，已升级为上级督办"}
        else:
            return {"message": f"核实不通过，已打回处理（第{new_reject_count}次）"}


@router.get("/{event_id}/reassign-logs")
def get_reassign_logs(event_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT erl.*, d1.dept_name as old_dept_name, d2.dept_name as new_dept_name
        FROM event_reassign_logs erl
        LEFT JOIN departments d1 ON erl.old_dept_id = d1.id
        LEFT JOIN departments d2 ON erl.new_dept_id = d2.id
        WHERE erl.event_id = ?
        ORDER BY erl.created_at DESC
    """, (event_id,))
    logs = [dict(row) for row in cursor.fetchall()]
    return {"logs": logs}


@router.post("/check-timeouts")
def check_event_timeouts():
    conn = get_connection()
    cursor = conn.cursor()
    
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    cursor.execute("""
        SELECT id, urgency, process_deadline, department_id
        FROM events 
        WHERE status IN ('已派单', '处理中') 
        AND process_deadline IS NOT NULL
        AND process_deadline < ?
    """, (now,))
    
    timeout_events = cursor.fetchall()
    timeout_count = 0
    severe_count = 0
    
    for event in timeout_events:
        event_id = event["id"]
        deadline_str = event["process_deadline"]
        urgency = event["urgency"]
        
        try:
            deadline = datetime.strptime(deadline_str, "%Y-%m-%d %H:%M:%S")
        except:
            deadline = datetime.strptime(deadline_str, "%Y-%m-%d")
        
        hours_passed = (datetime.now() - deadline).total_seconds() / 3600
        
        if urgency == "一般":
            timeout_hours = 7 * 24
        elif urgency == "较急":
            timeout_hours = 3 * 24
        elif urgency == "紧急":
            timeout_hours = 24
        else:
            timeout_hours = 4
        
        if hours_passed >= timeout_hours * 2:
            severe_count += 1
            cursor.execute("""
                INSERT INTO system_notifications (recipient_type, title, content)
                VALUES ('分管领导', '严重超时通知', ?)
            """, (f"事件ID {event_id} 已严重超时，请关注",))
        
        cursor.execute("""
            UPDATE events SET status = '超时' WHERE id = ?
        """, (event_id,))
        
        cursor.execute("""
            INSERT INTO system_notifications (recipient_type, recipient_id, title, content)
            VALUES ('部门', ?, '事件超时通知', ?)
        """, (event["department_id"], f"您部门有事件超时，事件ID: {event_id}"))
        
        timeout_count += 1
    
    conn.commit()
    return {
        "timeout_count": timeout_count,
        "severe_timeout_count": severe_count,
        "message": f"检查完成，共发现{timeout_count}个超时事件，其中{severe_count}个严重超时"
    }
