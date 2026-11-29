"""clé Claude personnelle (chiffrée) par compte

Revision ID: f3a9c2d7b6e1
Revises: d2f6a8c4e1b7
Create Date: 2026-11-30 00:30:00

Ajout seul (deux colonnes vides par défaut) : aucune donnée existante n'est modifiée.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f3a9c2d7b6e1'
down_revision: Union[str, Sequence[str], None] = 'd2f6a8c4e1b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('anthropic_key_enc', sa.Text(), nullable=False, server_default=''))
        batch_op.add_column(sa.Column('anthropic_key_hint', sa.String(length=16), nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('anthropic_key_hint')
        batch_op.drop_column('anthropic_key_enc')
