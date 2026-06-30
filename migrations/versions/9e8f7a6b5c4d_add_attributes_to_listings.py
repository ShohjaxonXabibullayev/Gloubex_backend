"""add_attributes_to_listings

Revision ID: 9e8f7a6b5c4d
Revises: 5cba936b9812
Create Date: 2026-06-30 20:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '9e8f7a6b5c4d'
down_revision: Union[str, None] = '5cba936b9812'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = [c['name'] for c in inspector.get_columns('listings')]
    if 'attributes' not in columns:
        op.add_column('listings', sa.Column('attributes', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('listings', 'attributes')
