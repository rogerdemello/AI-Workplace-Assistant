"""Add Data Assist tables (attendance, payslips, holidays, career/learning).

Revision ID: d7a1c3e5f902
Revises: f9a8b7c6d5e4
Create Date: 2026-11-28

Idempotent: databases that were upgraded through ``f9a8b7c6d5e4`` (which runs
``create_all``) may already have these tables, so each one is created only when absent.
"""
from alembic import op
import sqlalchemy as sa

revision = "d7a1c3e5f902"
down_revision = "f9a8b7c6d5e4"
branch_labels = None
depends_on = None

_TABLES = (
    "attendance_records", "payslips", "company_holidays",
    "career_levels", "employee_skills", "learning_courses",
)


def _ix(table: str, *cols: str) -> None:
    for c in cols:
        op.create_index(f"ix_{table}_{c}", table, [c])


def upgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    uuid_pk = lambda: sa.Column("id", sa.UUID(), primary_key=True, nullable=False)  # noqa: E731
    user_fk = lambda: sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id"), nullable=False)  # noqa: E731

    if "attendance_records" not in existing:
        op.create_table(
            "attendance_records", uuid_pk(), user_fk(),
            sa.Column("work_date", sa.Date(), nullable=False),
            sa.Column("check_in", sa.DateTime(), nullable=True),
            sa.Column("check_out", sa.DateTime(), nullable=True),
            sa.Column("status", sa.String(16), nullable=False),
            sa.Column("hours", sa.Float(), nullable=True),
            sa.Column("source", sa.String(32), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("user_id", "work_date", name="uq_attendance_user_date"),
        )
        _ix("attendance_records", "user_id", "work_date", "status")

    if "payslips" not in existing:
        op.create_table(
            "payslips", uuid_pk(), user_fk(),
            sa.Column("pay_month", sa.Date(), nullable=False),
            sa.Column("gross", sa.Numeric(12, 2), nullable=False),
            sa.Column("deductions", sa.JSON(), nullable=False),
            sa.Column("total_deductions", sa.Numeric(12, 2), nullable=False),
            sa.Column("net", sa.Numeric(12, 2), nullable=False),
            sa.Column("currency", sa.String(3), nullable=False),
            sa.Column("status", sa.String(16), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("user_id", "pay_month", name="uq_payslip_user_month"),
        )
        _ix("payslips", "user_id", "pay_month", "status")

    if "company_holidays" not in existing:
        op.create_table(
            "company_holidays", uuid_pk(),
            sa.Column("holiday_date", sa.Date(), nullable=False),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("region", sa.String(32), nullable=False),
            sa.Column("is_optional", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("holiday_date", "region", "name", name="uq_holiday_date_region_name"),
        )
        _ix("company_holidays", "holiday_date", "region")

    if "career_levels" not in existing:
        op.create_table(
            "career_levels", uuid_pk(),
            sa.Column("track", sa.String(100), nullable=False),
            sa.Column("title", sa.String(150), nullable=False),
            sa.Column("rank", sa.Integer(), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("required_skills", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("track", "title", name="uq_career_track_title"),
        )
        _ix("career_levels", "track", "title")

    if "employee_skills" not in existing:
        op.create_table(
            "employee_skills", uuid_pk(), user_fk(),
            sa.Column("skill", sa.String(100), nullable=False),
            sa.Column("proficiency", sa.Integer(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("user_id", "skill", name="uq_employee_skill"),
        )
        _ix("employee_skills", "user_id")

    if "learning_courses" not in existing:
        op.create_table(
            "learning_courses", uuid_pk(),
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("skill", sa.String(100), nullable=False),
            sa.Column("level", sa.Integer(), nullable=False),
            sa.Column("provider", sa.String(100), nullable=True),
            sa.Column("url", sa.String(500), nullable=True),
            sa.Column("duration_hours", sa.Float(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("title", "skill", name="uq_course_title_skill"),
        )
        _ix("learning_courses", "skill")


def downgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for t in reversed(_TABLES):
        if t in existing:
            op.drop_table(t)
