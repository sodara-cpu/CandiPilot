"""Dernier passage de l'extension (état connecté / déconnecté affiché à l'utilisateur)

Revision ID: a7c3e91f2b10
Revises: e49210bcd15d
Create Date: 2026-11-29 11:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'a7c3e91f2b10'
down_revision: Union[str, Sequence[str], None] = 'e49210bcd15d'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('users') as b:
        b.add_column(sa.Column('extension_seen_at', sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column('extension_version', sa.String(length=20), nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('users') as b:
        b.drop_column('extension_version')
        b.drop_column('extension_seen_at')
