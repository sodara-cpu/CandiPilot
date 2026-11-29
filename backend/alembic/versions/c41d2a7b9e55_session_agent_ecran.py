"""Mode « écran » (conversation Claude d'une candidature) et suivi Google Sheet de l'utilisateur

Revision ID: c41d2a7b9e55
Revises: a7c3e91f2b10
Create Date: 2026-11-29 16:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'c41d2a7b9e55'
down_revision: Union[str, Sequence[str], None] = 'a7c3e91f2b10'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('applications') as b:
        b.add_column(sa.Column('agent_session', sa.JSON(), nullable=True))
    with op.batch_alter_table('users') as b:
        b.add_column(sa.Column('tracker_url', sa.String(length=500), nullable=False, server_default=''))
        b.add_column(sa.Column('tracker_secret', sa.String(length=64), nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('users') as b:
        b.drop_column('tracker_secret')
        b.drop_column('tracker_url')
    with op.batch_alter_table('applications') as b:
        b.drop_column('agent_session')
