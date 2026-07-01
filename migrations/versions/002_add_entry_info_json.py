"""Add entry_info_json to trades and positions

Revision ID: 002
Revises: 001
Create Date: 2025-07-01 00:00:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("trades", sa.Column("entry_info_json", sa.Text, nullable=True))
    op.add_column("positions", sa.Column("entry_info_json", sa.Text, nullable=True))


def downgrade() -> None:
    op.drop_column("positions", "entry_info_json")
    op.drop_column("trades", "entry_info_json")
