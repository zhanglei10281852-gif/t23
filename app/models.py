from pydantic import BaseModel, Field
from typing import Optional, List
from enum import Enum


class Gender(str, Enum):
    male = "男"
    female = "女"


class AffairCategory(str, Enum):
    huji = "户籍"
    shebao = "社保"
    yibao = "医保"
    dibao = "低保"
    jianfang = "建房"
    jisheng = "计生"
    other = "其他"


class AffairStatus(str, Enum):
    pending = "待受理"
    processing = "办理中"
    completed = "已办结"
    rejected = "已退回"


class AnnouncementCategory(str, Enum):
    notice = "通知"
    announcement = "公告"
    policy = "政策"
    publicity = "公示"


class ResidentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    id_card: str = Field(..., min_length=18, max_length=18)
    gender: Gender
    birth_date: str
    phone: Optional[str] = None
    address: str
    village: str
    household_head: Optional[str] = None


class ResidentUpdate(BaseModel):
    phone: Optional[str] = None
    address: Optional[str] = None
    village: Optional[str] = None
    household_head: Optional[str] = None


class AffairCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    category: AffairCategory
    applicant_id: int
    description: Optional[str] = None


class AffairProcess(BaseModel):
    status: AffairStatus
    handler: str
    result: Optional[str] = None


class AnnouncementCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    content: str
    category: AnnouncementCategory
    publisher: str
    is_pinned: bool = False


class GridCreate(BaseModel):
    grid_code: str = Field(..., min_length=1, max_length=50)
    grid_name: str = Field(..., min_length=1, max_length=100)
    coverage_description: Optional[str] = None
    village: str
    area_sqm: Optional[float] = 0
    population: Optional[int] = 0


class GridUpdate(BaseModel):
    grid_name: Optional[str] = None
    coverage_description: Optional[str] = None
    village: Optional[str] = None
    area_sqm: Optional[float] = None
    population: Optional[int] = None


class GridWorkerCreate(BaseModel):
    resident_id: int
    grid_id: int
    phone: str


class SubstituteCreate(BaseModel):
    original_worker_id: int
    substitute_worker_id: int
    start_date: str
    end_date: str
    reason: Optional[str] = None


class DepartmentCreate(BaseModel):
    dept_name: str = Field(..., min_length=1, max_length=100)
    manager: str
    phone: str
    event_types: Optional[List[str]] = None


class DepartmentUpdate(BaseModel):
    manager: Optional[str] = None
    phone: Optional[str] = None
    event_types: Optional[List[str]] = None


class DispatchRuleCreate(BaseModel):
    event_type: str
    department_id: int


class TaskFrequency(str, Enum):
    daily = "每日"
    weekly = "每周"
    monthly = "每月"
    once = "一次性"


class PatrolTaskCreate(BaseModel):
    task_title: str = Field(..., min_length=1, max_length=200)
    check_list: List[str]
    due_date: Optional[str] = None
    frequency: TaskFrequency
    grid_id: int


class PatrolTaskUpdate(BaseModel):
    task_title: Optional[str] = None
    check_list: Optional[List[str]] = None
    due_date: Optional[str] = None
    frequency: Optional[TaskFrequency] = None


class CheckItemResult(BaseModel):
    item: str
    result: str


class PatrolReportSubmit(BaseModel):
    patrol_time: str
    patrol_route: str
    check_results: List[CheckItemResult]
    problem_count: int
    is_normal: bool
    remarks: Optional[str] = None


class EventType(str, Enum):
    environment = "环境卫生"
    safety = "安全隐患"
    illegal_building = "违建"
    neighbor_dispute = "邻里纠纷"
    facility_damage = "设施损坏"
    noise = "噪音扰民"
    road_occupation = "占道经营"
    fire = "消防问题"
    other = "其他"


class EventUrgency(str, Enum):
    normal = "一般"
    urgent = "较急"
    very_urgent = "紧急"
    extreme = "特急"


class EventCreate(BaseModel):
    event_type: EventType
    description: str
    location: str
    urgency: EventUrgency
    image_paths: Optional[List[str]] = None
    involved_persons: Optional[str] = None
    reporter_id: int


class EventDispatch(BaseModel):
    department_id: int
    process_deadline: Optional[str] = None


class EventProcess(BaseModel):
    handler_id: int
    process_result: str
    process_images: Optional[List[str]] = None


class EventVerify(BaseModel):
    verify_result: str
    is_passed: bool


class EventReassign(BaseModel):
    new_dept_id: int
    reason: str
    operator: str


class TaskInstanceStatus(str, Enum):
    pending = "待完成"
    completed = "已完成"
    overdue = "逾期"


class EventStatus(str, Enum):
    pending_dispatch = "待派单"
    dispatched = "已派单"
    processing = "处理中"
    processed = "已处理"
    verified = "已核实"
    timeout = "超时"


class AssessmentRuleUpdate(BaseModel):
    rule_name: str
    base_score: Optional[float] = 100
    late_patrol_deduct: Optional[float] = 5
    event_accepted_add: Optional[float] = 3
    event_rejected_deduct: Optional[float] = 2
    praise_add: Optional[float] = 5
    complaint_deduct: Optional[float] = 8
    hazard_disposed_add: Optional[float] = 2


class PublicFeedbackCreate(BaseModel):
    grid_id: int
    feedback_type: str
    content: str
    contact: Optional[str] = None


class FeedbackVerify(BaseModel):
    is_verified: bool
    verified_by: str


class AssessmentGrade(str, Enum):
    excellent = "优秀"
    good = "良好"
    pass_grade = "合格"
    need_improvement = "待改进"
