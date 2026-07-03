"""Add investment_amount to risk_configs

Revision ID: 005
Revises: 004
Create Date: 2025-07-02 00:00:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "risk_configs" in inspector.get_table_names():
        columns = {col["name"] for col in inspector.get_columns("risk_configs")}
        if "investment_amount" not in columns:
            op.add_column(
                "risk_configs",
                sa.Column("investment_amount", sa.Float, server_default="100.0"),
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "risk_configs" in inspector.get_table_names():
        columns = {col["name"] for col in inspector.get_columns("risk_configs")}
        if "investment_amount" in columns:
            op.drop_column("risk_configs", "investment_amount")
