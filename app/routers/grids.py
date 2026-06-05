import json
from fastapi import APIRouter, HTTPException
from app.database import get_connection
from app.models import GridCreate, GridUpdate, GridWorkerCreate, SubstituteCreate

router = APIRouter(prefix="/api/grids", tags=["网格管理"])


@router.post("/")
def create_grid(grid: GridCreate):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO grids (grid_code, grid_name, coverage_description, village, area_sqm, population) VALUES (?, ?, ?, ?, ?, ?)",
            (grid.grid_code, grid.grid_name, grid.coverage_description, grid.village, grid.area_sqm, grid.population)
        )
        conn.commit()
        grid_id = cursor.lastrowid
        return {"id": grid_id, "message": "网格创建成功"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"创建失败: {str(e)}")


@router.get("/")
def list_grids(village: str = None):
    conn = get_connection()
    cursor = conn.cursor()
    if village:
        cursor.execute("SELECT * FROM grids WHERE village = ?", (village,))
    else:
        cursor.execute("SELECT * FROM grids")
    grids = [dict(row) for row in cursor.fetchall()]
    return {"grids": grids}


@router.get("/{grid_id}")
def get_grid(grid_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM grids WHERE id = ?", (grid_id,))
    grid = cursor.fetchone()
    if not grid:
        raise HTTPException(status_code=404, detail="网格不存在")
    return dict(grid)


@router.put("/{grid_id}")
def update_grid(grid_id: int, grid: GridUpdate):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM grids WHERE id = ?", (grid_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="网格不存在")
    
    update_fields = []
    update_values = []
    if grid.grid_name:
        update_fields.append("grid_name = ?")
        update_values.append(grid.grid_name)
    if grid.coverage_description:
        update_fields.append("coverage_description = ?")
        update_values.append(grid.coverage_description)
    if grid.village:
        update_fields.append("village = ?")
        update_values.append(grid.village)
    if grid.area_sqm:
        update_fields.append("area_sqm = ?")
        update_values.append(grid.area_sqm)
    if grid.population:
        update_fields.append("population = ?")
        update_values.append(grid.population)
    
    if update_fields:
        update_fields.append("updated_at = datetime('now', 'localtime')")
        update_values.append(grid_id)
        cursor.execute(
            f"UPDATE grids SET {', '.join(update_fields)} WHERE id = ?",
            update_values
        )
        conn.commit()
    return {"message": "网格更新成功"}


@router.delete("/{grid_id}")
def delete_grid(grid_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM grids WHERE id = ?", (grid_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="网格不存在")
    cursor.execute("DELETE FROM grids WHERE id = ?", (grid_id,))
    conn.commit()
    return {"message": "网格删除成功"}


@router.post("/workers/")
def create_grid_worker(worker: GridWorkerCreate):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO grid_workers (resident_id, grid_id, phone) VALUES (?, ?, ?)",
            (worker.resident_id, worker.grid_id, worker.phone)
        )
        conn.commit()
        worker_id = cursor.lastrowid
        return {"id": worker_id, "message": "网格员创建成功"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"创建失败: {str(e)}")


@router.get("/workers/")
def list_grid_workers(grid_id: int = None):
    conn = get_connection()
    cursor = conn.cursor()
    sql = """
        SELECT gw.*, r.name as worker_name, g.grid_name, g.village
        FROM grid_workers gw
        LEFT JOIN residents r ON gw.resident_id = r.id
        LEFT JOIN grids g ON gw.grid_id = g.id
    """
    if grid_id:
        sql += " WHERE gw.grid_id = ?"
        cursor.execute(sql, (grid_id,))
    else:
        cursor.execute(sql)
    workers = [dict(row) for row in cursor.fetchall()]
    return {"workers": workers}


@router.get("/workers/{worker_id}")
def get_grid_worker(worker_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT gw.*, r.name as worker_name, g.grid_name, g.village
        FROM grid_workers gw
        LEFT JOIN residents r ON gw.resident_id = r.id
        LEFT JOIN grids g ON gw.grid_id = g.id
        WHERE gw.id = ?
    """, (worker_id,))
    worker = cursor.fetchone()
    if not worker:
        raise HTTPException(status_code=404, detail="网格员不存在")
    return dict(worker)


@router.delete("/workers/{worker_id}")
def delete_grid_worker(worker_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM grid_workers WHERE id = ?", (worker_id,))
    if not cursor.fetchone():
        raise HTTPException(status_code=404, detail="网格员不存在")
    cursor.execute("DELETE FROM grid_workers WHERE id = ?", (worker_id,))
    conn.commit()
    return {"message": "网格员删除成功"}


@router.post("/substitutes/")
def create_substitute(substitute: SubstituteCreate):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO grid_worker_substitutes (original_worker_id, substitute_worker_id, start_date, end_date, reason) VALUES (?, ?, ?, ?, ?)",
            (substitute.original_worker_id, substitute.substitute_worker_id, substitute.start_date, substitute.end_date, substitute.reason)
        )
        conn.commit()
        return {"id": cursor.lastrowid, "message": "代管记录创建成功"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=f"创建失败: {str(e)}")


@router.get("/substitutes/")
def list_substitutes(worker_id: int = None):
    conn = get_connection()
    cursor = conn.cursor()
    sql = """
        SELECT gws.*, r1.name as original_name, r2.name as substitute_name
        FROM grid_worker_substitutes gws
        LEFT JOIN grid_workers gw1 ON gws.original_worker_id = gw1.id
        LEFT JOIN residents r1 ON gw1.resident_id = r1.id
        LEFT JOIN grid_workers gw2 ON gws.substitute_worker_id = gw2.id
        LEFT JOIN residents r2 ON gw2.resident_id = r2.id
    """
    if worker_id:
        sql += " WHERE gws.original_worker_id = ? OR gws.substitute_worker_id = ?"
        cursor.execute(sql, (worker_id, worker_id))
    else:
        cursor.execute(sql)
    substitutes = [dict(row) for row in cursor.fetchall()]
    return {"substitutes": substitutes}
