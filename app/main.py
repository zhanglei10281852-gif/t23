from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.database import init_db
from app.routers import residents, affairs, announcements
from app.routers import grids, departments, patrols, events, assessment, statistics


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="乡镇政务服务系统", version="1.0.0", lifespan=lifespan)

app.include_router(residents.router)
app.include_router(affairs.router)
app.include_router(announcements.router)
app.include_router(grids.router)
app.include_router(departments.router)
app.include_router(patrols.router)
app.include_router(events.router)
app.include_router(assessment.router)
app.include_router(statistics.router)


@app.get("/")
def root():
    return {"service": "乡镇政务服务系统", "version": "1.0.0", "module": "网格员巡查与事件上报系统"}
