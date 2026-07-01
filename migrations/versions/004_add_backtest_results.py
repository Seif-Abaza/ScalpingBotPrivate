"""Add backtest_results table

Revision ID: 004
Revises: 003
Create Date: 2025-07-01 00:00:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = inspector.get_table_names()

    if "backtest_results" not in existing_tables:
        op.create_table(
            "backtest_results",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("pairs_json", sa.Text, nullable=False),
            sa.Column("strategies_json", sa.Text, nullable=False),
            sa.Column("timeframe", sa.String(10), nullable=False),
            sa.Column("limit_candles", sa.Integer, nullable=True),
            sa.Column("total_trades", sa.Integer, nullable=True),
            sa.Column("win_rate", sa.Float, nullable=True),
            sa.Column("total_pnl", sa.Float, nullable=True),
            sa.Column("max_drawdown", sa.Float, nullable=True),
            sa.Column("sharpe_ratio", sa.Float, nullable=True),
            sa.Column("skipped_pairs_json", sa.Text, nullable=True),
            sa.Column("created_at", sa.DateTime, nullable=True),
        )

    existing_indexes = {idx["name"] for idx in inspector.get_indexes("backtest_results")} if "backtest_results" in inspector.get_table_names() else set()
    if "ix_backtest_results_created_at" not in existing_indexes:
        op.create_index(
            "ix_backtest_results_created_at",
            "backtest_results",
            ["created_at"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = inspector.get_table_names()

    if "backtest_results" in existing_tables:
        existing_indexes = {idx["name"] for idx in inspector.get_indexes("backtest_results")}
        if "ix_backtest_results_created_at" in existing_indexes:
            op.drop_index("ix_backtest_results_created_at", table_name="backtest_results")
        op.drop_table("backtest_results")
