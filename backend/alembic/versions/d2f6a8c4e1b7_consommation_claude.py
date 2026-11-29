"""consommation de Claude : jetons et coût par appel

Revision ID: d2f6a8c4e1b7
Revises: b7e5d1f0a9c3
Create Date: 2026-11-30 00:00:00

Ajout seul (nouvelle table) : aucune donnée existante n'est modifiée.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd2f6a8c4e1b7'
down_revision: Union[str, Sequence[str], None] = 'b7e5d1f0a9c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'llm_usage',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=True),
        sa.Column('application_id', sa.Integer(), sa.ForeignKey('applications.id', ondelete='CASCADE'), nullable=True),
        sa.Column('offer_id', sa.Integer(), sa.ForeignKey('offers.id', ondelete='CASCADE'), nullable=True),
        sa.Column('purpose', sa.String(length=20), nullable=False),
        sa.Column('model', sa.String(length=60), nullable=False, server_default=''),
        sa.Column('input_tokens', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('output_tokens', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('cache_read_tokens', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('cache_write_tokens', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('cost_usd', sa.Float(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    for col in ('user_id', 'application_id', 'offer_id', 'created_at'):
        op.create_index(f'ix_llm_usage_{col}', 'llm_usage', [col])


def downgrade() -> None:
    op.drop_table('llm_usage')
