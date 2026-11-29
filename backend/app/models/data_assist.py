"""Data Assist tables: attendance, payslips, company holidays and career/learning data.

Everything here is imported by HR (bulk import endpoints) or seeded for demos; the
chat advisors and the self-service endpoints only ever read it. Nothing is invented
when a table is empty.
"""

import uuid

from sqlalchemy import (
    JSON,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UUID,
    UniqueConstraint,
    Boolean,
)

from ..core.time import utcnow_naive
from ..database import Base

ATTENDANCE_STATUSES = ("present", "wfh", "absent", "holiday", "leave", "half_day")
PAYSLIP_STATUSES = ("draft", "published")


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"
    __table_args__ = (UniqueConstraint("user_id", "work_date", name="uq_attendance_user_date"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    work_date = Column(Date, nullable=False, index=True)
    check_in = Column(DateTime, nullable=True)
    check_out = Column(DateTime, nullable=True)
    status = Column(String(16), nullable=False, default="present", index=True)
    hours = Column(Float, nullable=True)
    source = Column(String(32), nullable=True)
    created_at = Column(DateTime, default=utcnow_naive)
    updated_at = Column(DateTime, default=utcnow_naive, onupdate=utcnow_naive)


class Payslip(Base):
    __tablename__ = "payslips"
    __table_args__ = (UniqueConstraint("user_id", "pay_month", name="uq_payslip_user_month"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    pay_month = Column(Date, nullable=False, index=True)  # first day of the pay month
    gross = Column(Numeric(12, 2), nullable=False)
    deductions = Column(JSON, nullable=False, default=dict)  # {"Income tax": 1200.0, ...}
    total_deductions = Column(Numeric(12, 2), nullable=False, default=0)
    net = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(3), nullable=False, default="INR")
    status = Column(String(16), nullable=False, default="published", index=True)
    created_at = Column(DateTime, default=utcnow_naive)
    updated_at = Column(DateTime, default=utcnow_naive, onupdate=utcnow_naive)


class CompanyHoliday(Base):
    __tablename__ = "company_holidays"
    __table_args__ = (UniqueConstraint("holiday_date", "region", "name", name="uq_holiday_date_region_name"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    holiday_date = Column(Date, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    region = Column(String(32), nullable=False, default="ALL", index=True)
    is_optional = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=utcnow_naive)


class CareerLevel(Base):
    """One rung of a career track, with the skills (and minimum proficiency 1-5) it needs."""

    __tablename__ = "career_levels"
    __table_args__ = (UniqueConstraint("track", "title", name="uq_career_track_title"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    track = Column(String(100), nullable=False, index=True)
    title = Column(String(150), nullable=False, index=True)
    rank = Column(Integer, nullable=False, default=1)
    description = Column(Text, nullable=True)
    required_skills = Column(JSON, nullable=False, default=list)  # [{"skill": "System design", "level": 4}]
    created_at = Column(DateTime, default=utcnow_naive)


class EmployeeSkill(Base):
    __tablename__ = "employee_skills"
    __table_args__ = (UniqueConstraint("user_id", "skill", name="uq_employee_skill"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    skill = Column(String(100), nullable=False)
    proficiency = Column(Integer, nullable=False, default=1)  # 1 (beginner) .. 5 (expert)
    updated_at = Column(DateTime, default=utcnow_naive, onupdate=utcnow_naive)


class LearningCourse(Base):
    __tablename__ = "learning_courses"
    __table_args__ = (UniqueConstraint("title", "skill", name="uq_course_title_skill"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(200), nullable=False)
    skill = Column(String(100), nullable=False, index=True)
    level = Column(Integer, nullable=False, default=1)  # proficiency the course takes you to
    provider = Column(String(100), nullable=True)
    url = Column(String(500), nullable=True)
    duration_hours = Column(Float, nullable=True)
    created_at = Column(DateTime, default=utcnow_naive)
