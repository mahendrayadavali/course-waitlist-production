"""Initial relational schema."""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("offerings",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("prerequisites", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("capacity > 0", name="ck_offering_capacity_positive"))
    op.create_table("learners",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("completed_courses", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("registrations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("offering_id", sa.String(64), sa.ForeignKey("offerings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("learner_id", sa.String(128), sa.ForeignKey("learners.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("offering_id", "learner_id", name="uq_registration_offering_learner"),
        sa.CheckConstraint("status IN ('ENROLLED', 'WAITLISTED')", name="ck_registration_status"))
    op.create_index("ix_registration_queue", "registrations",
                    ["offering_id", "status", "created_at", "id"])

def downgrade():
    op.drop_index("ix_registration_queue", table_name="registrations")
    op.drop_table("registrations")
    op.drop_table("learners")
    op.drop_table("offerings")
