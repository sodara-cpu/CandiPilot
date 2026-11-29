"""compte : adresse vérifiée, langue de l'interface

Revision ID: b7e5d1f0a9c3
Revises: c41d2a7b9e55
Create Date: 2026-11-29 22:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7e5d1f0a9c3'
down_revision: Union[str, Sequence[str], None] = 'c41d2a7b9e55'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('email_verified_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('lang', sa.String(length=5), nullable=False, server_default='fr'))
    # Comptes existants : considérés comme vérifiés (créés avant l'existence de la vérification).
    op.execute("UPDATE users SET email_verified_at = created_at WHERE email_verified_at IS NULL")


def downgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('lang')
        batch_op.drop_column('email_verified_at')
