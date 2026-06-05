import json
from fastapi import APIRouter, HTTPException
from app.database import get_connection
from app.models import DepartmentCreate, DepartmentUpdate, DispatchRuleCreate

router = APIRouter(prefix="/api/departments", tags=["部门管理"])


@router.post("/")
def create_department(dept: DepartmentCreate):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        event_types_json = json.dumps(dept.event_types) if dept.event_types else None
        cursor.execute(
            "INSERT INTO departments (dept_name, manager, phone, event_types) VALUES (?, ?, ?, ?)",
            (dept.dept_name, dept.manager, dept.phone, event_types_json)
        )
        conn.commit()
        return {"id": cursor.lastrowid, "message": "部门创建成功"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"创建失败: {str(e)}")


@router.get("/")
def list_departments():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM departments")
    departments = []
    for row in cursor.fetchall():
        dept = dict(row)
        if dept.get("event_types"):
            dept["event_types"] = json.loads(dept["event_types"])
        departments.append(dept)
    return {"departments": departments}


@router.get("/{dept_id}")
def get_department(dept_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM departments WHERE id = ?", (dept_id,))
    dept = cursor.fetchone()
    if not dept:
        raise HTTPException(status_code=404, detail="部门不存在")
    dept_dict = dict(dept)
    if dept_dict.get("event_types"):
        dept_dict["event_types"] = json.loads(dept_dict["event_types"])
    return dept_dict


@router.put("/{dept_id}")
def update_department(dept_id: int, dept: DepartmentUpdate):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM departments WHERE id = ?", (dept_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="部门不存在")
    
    update_fields = []
    update_values = []
    if dept.manager:
        update_fields.append("manager = ?")
        update_values.append(dept.manager)
    if dept.phone:
        update_fields.append("phone = ?")
        update_values.append(dept.phone)
    if dept.event_types:
        update_fields.append("event_types = ?")
        update_values.append(json.dumps(dept.event_types))
    
    if update_fields:
        update_fields.append("updated_at = datetime('now', 'localtime')")
        update_values.append(dept_id)
        cursor.execute(
            f"UPDATE departments SET {', '.join(update_fields)} WHERE id = ?",
            update_values
        )
        conn.commit()
    return {"message": "部门更新成功"}


@router.delete("/{dept_id}")
def delete_department(dept_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM departments WHERE id = ?", (dept_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="部门不存在")
    cursor.execute("DELETE FROM departments WHERE id = ?", (dept_id,))
    conn.commit()
    return {"message": "部门删除成功"}


@router.post("/rules/")
def create_dispatch_rule(rule: DispatchRuleCreate):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO dispatch_rules (event_type, department_id) VALUES (?, ?)",
            (rule.event_type, rule.department_id)
        )
        conn.commit()
        return {"id": cursor.lastrowid, "message": "派单规则创建成功"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"创建失败: {str(e)}")


@router.get("/rules/")
def list_dispatch_rules():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT dr.*, d.dept_name
        FROM dispatch_rules dr
        LEFT JOIN departments d ON dr.department_id = d.id
    """)
    rules = [dict(row) for row in cursor.fetchall()]
    return {"rules": rules}


@router.put("/rules/{rule_id}")
def update_dispatch_rule(rule_id: int, rule: DispatchRuleCreate):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM dispatch_rules WHERE id = ?", (rule_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="规则不存在")
    cursor.execute(
        "UPDATE dispatch_rules SET event_type = ?, department_id = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
        (rule.event_type, rule.department_id, rule_id)
    )
    conn.commit()
    return {"message": "派单规则更新成功"}


@router.delete("/rules/{rule_id}")
def delete_dispatch_rule(rule_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM dispatch_rules WHERE id = ?", (rule_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="规则不存在")
    cursor.execute("DELETE FROM dispatch_rules WHERE id = ?", (rule_id,))
    conn.commit()
    return {"message": "派单规则删除成功"}
