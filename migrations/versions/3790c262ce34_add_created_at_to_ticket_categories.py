from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '3790c262ce34'
down_revision = 'cc0681d252c8'
branch_labels = None
depends_on = None


def upgrade():
    # ✅ SAFE: only add the missing column
    op.add_column(
        'ticket_categories',
        sa.Column('created_at', sa.DateTime(), nullable=True)
    )


def downgrade():
    op.drop_column('ticket_categories', 'created_at')
