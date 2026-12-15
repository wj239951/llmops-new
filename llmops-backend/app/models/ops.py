# -*- coding: utf-8 -*-
"""工业设备运维领域表与 Agent 运行时状态表（设备台账 / 备件 / 工单 / 检查点 / 轨迹）。"""
from datetime import datetime
from sqlalchemy import DateTime, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column
from app.core.database import Base


class Equipment(Base):
    """工业设备台账表（ops_equipment）。"""

    __tablename__ = "ops_equipment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    workshop: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="running", nullable=False)
    running_hours: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    maintenance_interval_hours: Mapped[int] = mapped_column(Integer, default=400, nullable=False)
    last_maintenance_hours: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    specs: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SparePart(Base):
    """备件与耗材库存表（ops_spare_parts）。"""

    __tablename__ = "ops_spare_parts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    part_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    equipment_code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    stock_qty: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    min_stock_qty: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), default="件", nullable=False)
    location: Mapped[str] = mapped_column(String(128), default="主备件库", nullable=False)


class WorkOrder(Base):
    """设备检修工单表（ops_work_orders）。"""

    __tablename__ = "ops_work_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    order_no: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    equipment_code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    fault_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False)
    requested_by: Mapped[str] = mapped_column(String(64), default="agent", nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AgentCheckpoint(Base):
    """Agent 运行检查点（支持 HITL 高危操作暂停与断点恢复）。"""

    __tablename__ = "agent_checkpoints"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="running", nullable=False)
    state_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AgentTraceSpan(Base):
    """Agent 执行轨迹 Span 表（记录每步 LLM 决策、工具调用、护栏与审批事件）。"""

    __tablename__ = "agent_traces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    run_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    conversation_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    step_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    span_type: Mapped[str] = mapped_column(String(32), nullable=False)  # llm | tool | approval | guardrail
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    input_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    output_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="ok", nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


_DEFAULT_EQUIPMENTS = [
    {
        "code": "ZX-1200",
        "name": "注塑机 ZX-1200",
        "workshop": "注塑车间一号车间",
        "status": "fault",
        "running_hours": 1480,
        "maintenance_interval_hours": 400,
        "last_maintenance_hours": 1100,
        "specs": {
            "clamping_force_kn": 1200,
            "screw_diameter_mm": 36,
            "max_shot_weight_g": 260,
            "motor_power_kw": 11,
            "oil_temp_range_c": "30-55",
            "barrel_zone1_max_c": 265,
            "min_cooling_water_lpm": 8,
            "active_alarm": "E-021",
        },
    },
    {
        "code": "ZX-2600",
        "name": "注塑机 ZX-2600",
        "workshop": "注塑车间二号车间",
        "status": "running",
        "running_hours": 2150,
        "maintenance_interval_hours": 400,
        "last_maintenance_hours": 2000,
        "specs": {"clamping_force_kn": 2600, "lubricant": "HT-220", "hydraulic_oil": "46号抗磨液压油"},
    },
    {
        "code": "ZX-3200",
        "name": "注塑机 ZX-3200",
        "workshop": "注塑车间二号车间",
        "status": "running",
        "running_hours": 920,
        "maintenance_interval_hours": 400,
        "last_maintenance_hours": 800,
        "specs": {"clamping_force_kn": 3200, "lubricant": "HT-220", "hydraulic_oil": "68号抗磨液压油"},
    },
    {
        "code": "GA-55",
        "name": "螺杆空压机 GA-55",
        "workshop": "空压站",
        "status": "maintenance",
        "running_hours": 3980,
        "maintenance_interval_hours": 500,
        "last_maintenance_hours": 3500,
        "specs": {"lubricant": "GA专用46号", "belt": "SPB-2360"},
    },
    {
        "code": "GA-160",
        "name": "螺杆空压机 GA-160",
        "workshop": "空压站",
        "status": "running",
        "running_hours": 1620,
        "maintenance_interval_hours": 500,
        "last_maintenance_hours": 1200,
        "specs": {"lubricant": "GA专用46号", "cleaner": "碱性清洗剂"},
    },
]

_DEFAULT_SPARE_PARTS = [
    {"part_code": "RL-2077", "name": "链条润滑脂 RL-2077", "equipment_code": "ZX-1200", "stock_qty": 6, "min_stock_qty": 3, "unit": "桶", "location": "A区-02-01"},
    {"part_code": "ZX12-HTR-01", "name": "料筒加热圈（ZX-1200专用）", "equipment_code": "ZX-1200", "stock_qty": 1, "min_stock_qty": 3, "unit": "套", "location": "A区-02-04"},
    {"part_code": "ZX12-TC-01", "name": "K型热电偶传感器", "equipment_code": "ZX-1200", "stock_qty": 4, "min_stock_qty": 2, "unit": "支", "location": "A区-02-05"},
    {"part_code": "HT-220", "name": "高温链条润滑脂 HT-220", "equipment_code": "ZX-2600", "stock_qty": 5, "min_stock_qty": 2, "unit": "桶", "location": "A区-03-01"},
    {"part_code": "HYD-46", "name": "46号抗磨液压油", "equipment_code": "ZX-1200", "stock_qty": 12, "min_stock_qty": 4, "unit": "桶", "location": "油品库-01"},
    {"part_code": "HYD-68", "name": "68号抗磨液压油", "equipment_code": "ZX-3200", "stock_qty": 8, "min_stock_qty": 4, "unit": "桶", "location": "油品库-02"},
    {"part_code": "SPB-2360", "name": "空压机传动皮带 SPB-2360", "equipment_code": "GA-55", "stock_qty": 2, "min_stock_qty": 2, "unit": "根", "location": "B区-01-03"},
    {"part_code": "GA-OIL-46", "name": "GA专用46号螺杆空压机油", "equipment_code": "GA-160", "stock_qty": 7, "min_stock_qty": 3, "unit": "桶", "location": "油品库-03"},
]


def seed_default_ops_data(db: Session) -> None:
    """幂等写入工业设备与备件初始数据，用于离线演示与工具查询。"""
    existing_codes = {row[0] for row in db.query(Equipment.code).all()}
    added = False
    for item in _DEFAULT_EQUIPMENTS:
        if item["code"] not in existing_codes:
            db.add(Equipment(**item))
            added = True

    existing_parts = {row[0] for row in db.query(SparePart.part_code).all()}
    for item in _DEFAULT_SPARE_PARTS:
        if item["part_code"] not in existing_parts:
            db.add(SparePart(**item))
            added = True

    if added:
        db.commit()
