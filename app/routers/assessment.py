from datetime import datetime
from fastapi import APIRouter, HTTPException
from app.database import get_connection
from app.models import AssessmentRuleUpdate, PublicFeedbackCreate, FeedbackVerify

router = APIRouter(prefix="/api/assessment", tags=["考核评分"])


def get_assessment_grade(score: float) -> str:
    if score >= 95:
        return "优秀"
    elif score >= 80:
        return "良好"
    elif score >= 60:
        return "合格"
    else:
        return "待改进"


@router.get("/rules/")
def list_assessment_rules():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM assessment_rules")
    rules = [dict(row) for row in cursor.fetchall()]
    return {"rules": rules}


@router.put("/rules/{rule_id}")
def update_assessment_rule(rule_id: int, rule: AssessmentRuleUpdate):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM assessment_rules WHERE id = ?", (rule_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="规则不存在")
    
    cursor.execute("""
        UPDATE assessment_rules 
        SET rule_name = ?, base_score = ?, late_patrol_deduct = ?, event_accepted_add = ?,
            event_rejected_deduct = ?, praise_add = ?, complaint_deduct = ?, hazard_disposed_add = ?
        WHERE id = ?
    """, (
        rule.rule_name, rule.base_score, rule.late_patrol_deduct, rule.event_accepted_add,
        rule.event_rejected_deduct, rule.praise_add, rule.complaint_deduct, rule.hazard_disposed_add, rule_id
    ))
    conn.commit()
    return {"message": "考核规则更新成功"}


@router.post("/calculate-monthly/{year}/{month}")
def calculate_monthly_assessment(year: int, month: int):
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM assessment_rules ORDER BY id LIMIT 1")
    rule = cursor.fetchone()
    if not rule:
        raise HTTPException(status_code=404, detail="考核规则不存在")
    
    base_score = rule["base_score"]
    late_deduct = rule["late_patrol_deduct"]
    event_add = rule["event_accepted_add"]
    event_deduct = rule["event_rejected_deduct"]
    praise_add = rule["praise_add"]
    complaint_deduct = rule["complaint_deduct"]
    hazard_add = rule["hazard_disposed_add"]
    
    cursor.execute("SELECT id FROM grid_workers")
    workers = cursor.fetchall()
    
    date_start = f"{year}-{month:02d}-01"
    if month == 12:
        date_end = f"{year + 1}-01-01"
    else:
        date_end = f"{year}-{month + 1:02d}-01"
    
    results = []
    for worker in workers:
        worker_id = worker["id"]
        
        cursor.execute("""
            SELECT COUNT(*) as count FROM patrol_task_instances pti
            LEFT JOIN patrol_tasks pt ON pti.task_id = pt.id
            LEFT JOIN grid_workers gw ON pt.grid_id = gw.grid_id
            WHERE gw.id = ? AND pti.status = '逾期'
            AND pti.instance_date >= ? AND pti.instance_date < ?
        """, (worker_id, date_start, date_end))
        late_count = cursor.fetchone()["count"]
        
        cursor.execute("""
            SELECT COUNT(*) as count FROM events e
            WHERE e.reporter_id = ? AND e.status = '已核实'
            AND e.created_at >= ? AND e.created_at < ?
        """, (worker_id, date_start, date_end))
        accepted_count = cursor.fetchone()["count"]
        
        cursor.execute("""
            SELECT COUNT(*) as count FROM events e
            WHERE e.reporter_id = ? AND e.reject_count > 0
            AND e.created_at >= ? AND e.created_at < ?
        """, (worker_id, date_start, date_end))
        rejected_count = cursor.fetchone()["count"]
        
        cursor.execute("""
            SELECT COUNT(*) as count FROM public_feedback pf
            LEFT JOIN grid_workers gw ON pf.grid_id = gw.grid_id
            WHERE gw.id = ? AND pf.feedback_type = '表扬' AND pf.is_verified = 1
            AND pf.created_at >= ? AND pf.created_at < ?
        """, (worker_id, date_start, date_end))
        praise_count = cursor.fetchone()["count"]
        
        cursor.execute("""
            SELECT COUNT(*) as count FROM public_feedback pf
            LEFT JOIN grid_workers gw ON pf.grid_id = gw.grid_id
            WHERE gw.id = ? AND pf.feedback_type = '投诉' AND pf.is_verified = 1
            AND pf.created_at >= ? AND pf.created_at < ?
        """, (worker_id, date_start, date_end))
        complaint_count = cursor.fetchone()["count"]
        
        cursor.execute("""
            SELECT COUNT(*) as count FROM patrol_task_instances pti
            LEFT JOIN patrol_tasks pt ON pti.task_id = pt.id
            LEFT JOIN grid_workers gw ON pt.grid_id = gw.grid_id
            WHERE gw.id = ? AND pti.problem_count > 0 AND pti.status = '已完成'
            AND pti.instance_date >= ? AND pti.instance_date < ?
        """, (worker_id, date_start, date_end))
        hazard_count = cursor.fetchone()["count"]
        
        total_score = (base_score 
                      - late_count * late_deduct 
                      + accepted_count * event_add 
                      - rejected_count * event_deduct 
                      + praise_count * praise_add 
                      - complaint_count * complaint_deduct 
                      + hazard_count * hazard_add)
        
        grade = get_assessment_grade(total_score)
        
        cursor.execute("""
            INSERT INTO monthly_assessments 
            (worker_id, year, month, total_score, grade, late_patrol_count, event_accepted_count,
             event_rejected_count, praise_count, complaint_count, hazard_disposed_count)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(worker_id, year, month) DO UPDATE SET
                total_score = excluded.total_score,
                grade = excluded.grade,
                late_patrol_count = excluded.late_patrol_count,
                event_accepted_count = excluded.event_accepted_count,
                event_rejected_count = excluded.event_rejected_count,
                praise_count = excluded.praise_count,
                complaint_count = excluded.complaint_count,
                hazard_disposed_count = excluded.hazard_disposed_count
        """, (
            worker_id, year, month, total_score, grade,
            late_count, accepted_count, rejected_count, praise_count, complaint_count, hazard_count
        ))
        
        results.append({
            "worker_id": worker_id,
            "total_score": total_score,
            "grade": grade
        })
    
    conn.commit()
    return {"results": results, "message": f"{year}年{month}月考核计算完成"}


@router.get("/monthly/")
def list_monthly_assessments(year: int = None, month: int = None, worker_id: int = None):
    conn = get_connection()
    cursor = conn.cursor()
    sql = """
        SELECT ma.*, r.name as worker_name, g.grid_name
        FROM monthly_assessments ma
        LEFT JOIN grid_workers gw ON ma.worker_id = gw.id
        LEFT JOIN residents r ON gw.resident_id = r.id
        LEFT JOIN grids g ON gw.grid_id = g.id
        WHERE 1=1
    """
    params = []
    if year:
        sql += " AND ma.year = ?"
        params.append(year)
    if month:
        sql += " AND ma.month = ?"
        params.append(month)
    if worker_id:
        sql += " AND ma.worker_id = ?"
        params.append(worker_id)
    sql += " ORDER BY ma.total_score DESC"
    cursor.execute(sql, params)
    assessments = [dict(row) for row in cursor.fetchall()]
    return {"assessments": assessments}


@router.post("/feedback/")
def create_public_feedback(feedback: PublicFeedbackCreate):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO public_feedbacks (grid_id, feedback_type, content, contact)
            VALUES (?, ?, ?, ?)
        """, (feedback.grid_id, feedback.feedback_type, feedback.content, feedback.contact))
        conn.commit()
        return {"id": cursor.lastrowid, "message": "反馈提交成功"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"提交失败: {str(e)}")


@router.get("/feedback/")
def list_public_feedback(feedback_type: str = None, is_verified: bool = None, grid_id: int = None):
    conn = get_connection()
    cursor = conn.cursor()
    sql = """
        SELECT pf.*, g.grid_name
        FROM public_feedbacks pf
        LEFT JOIN grids g ON pf.grid_id = g.id
        WHERE 1=1
    """
    params = []
    if feedback_type:
        sql += " AND pf.feedback_type = ?"
        params.append(feedback_type)
    if is_verified is not None:
        sql += " AND pf.is_verified = ?"
        params.append(1 if is_verified else 0)
    if grid_id:
        sql += " AND pf.grid_id = ?"
        params.append(grid_id)
    sql += " ORDER BY pf.created_at DESC"
    cursor.execute(sql, params)
    feedbacks = [dict(row) for row in cursor.fetchall()]
    return {"feedbacks": feedbacks}


@router.post("/feedback/{feedback_id}/verify")
def verify_feedback(feedback_id: int, verify: FeedbackVerify):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM public_feedbacks WHERE id = ?", (feedback_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="反馈不存在")
    
    cursor.execute("""
        UPDATE public_feedbacks 
        SET is_verified = ?, verified_by = ?, verified_at = datetime('now', 'localtime')
        WHERE id = ?
    """, (1 if verify.is_verified else 0, verify.verified_by, feedback_id))
    conn.commit()
    return {"message": "核实完成"}


@router.get("/notifications/")
def list_notifications(recipient_type: str = None, is_read: bool = None):
    conn = get_connection()
    cursor = conn.cursor()
    sql = "SELECT * FROM system_notifications WHERE 1=1"
    params = []
    if recipient_type:
        sql += " AND recipient_type = ?"
        params.append(recipient_type)
    if is_read is not None:
        sql += " AND is_read = ?"
        params.append(1 if is_read else 0)
    sql += " ORDER BY created_at DESC"
    cursor.execute(sql, params)
    notifications = [dict(row) for row in cursor.fetchall()]
    return {"notifications": notifications}


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE system_notifications SET is_read = 1 WHERE id = ?", (notification_id,))
    conn.commit()
    return {"message": "标记已读成功"}
