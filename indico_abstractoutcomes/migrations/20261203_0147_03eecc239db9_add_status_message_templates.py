"""Add status message templates

Revision ID: 03eecc239db9
Revises: 382818895ed2
Create Date: 2026-12-03 01:47:15.942623
"""

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = '03eecc239db9'
down_revision = '382818895ed2'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('statuses', sa.Column('message_template', sa.Text(), server_default='', nullable=False),
                  schema='plugin_abstractoutcomes')


def downgrade():
    op.drop_column('statuses', 'message_template', schema='plugin_abstractoutcomes')
