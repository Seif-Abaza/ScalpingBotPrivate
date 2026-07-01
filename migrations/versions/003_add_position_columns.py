"""Add highest_price, lowest_price, opened_at to positions

Revision ID: 003
Revises: 002
Create Date: 2025-07-01 00:00:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {c["name"] for c in inspector.get_columns("positions")}
    if "highest_price" not in existing:
        op.add_column("positions", sa.Column("highest_price", sa.Float, nullable=True))
    if "lowest_price" not in existing:
        op.add_column("positions", sa.Column("lowest_price", sa.Float, nullable=True))
    if "opened_at" not in existing:
        op.add_column("positions", sa.Column("opened_at", sa.DateTime, nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = {c["name"] for c in inspector.get_columns("positions")}
    if "opened_at" in existing:
        op.drop_column("positions", "opened_at")
    if "lowest_price" in existing:
        op.drop_column("positions", "lowest_price")
    if "highest_price" in existing:
        op.drop_column("positions", "highest_price")
