"""Add event_organizers and audit logs

Revision ID: cc0681d252c8
Revises: 1fe204d21b5f
Create Date: 2025-12-18
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.sql import func


# revision identifiers, used by Alembic.
revision = 'cc0681d252c8'
down_revision = '1fe204d21b5f'
branch_labels = None
depends_on = None


def upgrade():
    # ─────────────────────────────────────────────
    # EVENTS: add created_at SAFELY
    # ─────────────────────────────────────────────
    with op.batch_alter_table('events', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('created_at', sa.DateTime(), nullable=True)
        )

    # Backfill existing rows
    op.execute(
        "UPDATE events SET created_at = NOW() WHERE created_at IS NULL"
    )

    # Enforce NOT NULL after backfill
    with op.batch_alter_table('events', schema=None) as batch_op:
        batch_op.alter_column(
            'created_at',
            existing_type=sa.DateTime(),
            nullable=False
        )

    # ─────────────────────────────────────────────
    # USERS: add created_at (same pattern)
    # ─────────────────────────────────────────────
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('created_at', sa.DateTime(), nullable=True)
        )

    op.execute(
        "UPDATE users SET created_at = NOW() WHERE created_at IS NULL"
    )

    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.alter_column(
            'created_at',
            existing_type=sa.DateTime(),
            nullable=False
        )

    # ─────────────────────────────────────────────
    # EVENT ↔ ORGANIZER M2M TABLE
    # ─────────────────────────────────────────────
    op.create_table(
        'event_organizers',
        sa.Column('event_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['event_id'], ['events.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('event_id', 'user_id')
    )

    # ─────────────────────────────────────────────
    # ACTIVITY LOGS
    # ─────────────────────────────────────────────
    op.create_table(
        'activity_logs',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('actor_id', sa.Integer(), nullable=True),
        sa.Column('actor_username', sa.String(length=120), nullable=True),
        sa.Column('actor_role', sa.String(length=50), nullable=True),
        sa.Column('action', sa.String(length=200), nullable=False),
        sa.Column('target_type', sa.String(length=120), nullable=True),
        sa.Column('target_id', sa.Integer(), nullable=True),
        sa.Column('ip_address', sa.String(length=80), nullable=True),
        sa.Column('meta', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=func.now(), nullable=False),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='SET NULL')
    )


def downgrade():
    op.drop_table('activity_logs')
    op.drop_table('event_organizers')

    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('created_at')

    with op.batch_alter_table('events', schema=None) as batch_op:
        batch_op.drop_column('created_at')
