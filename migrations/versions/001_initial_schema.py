"""Initial schema — all 7 tables

Revision ID: 001
Revises: None
Create Date: 2025-01-01 00:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table(
        "trades",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("exchange", sa.String(20), nullable=False),
        sa.Column("symbol", sa.String(30), nullable=False),
        sa.Column("side", sa.String(10), nullable=False),
        sa.Column("entry_price", sa.Float, nullable=False),
        sa.Column("exit_price", sa.Float, nullable=True),
        sa.Column("size", sa.Float, nullable=False),
        sa.Column("stop_loss", sa.Float, nullable=True),
        sa.Column("take_profit", sa.Float, nullable=True),
        sa.Column("pnl", sa.Float, default=0.0),
        sa.Column("pnl_pct", sa.Float, default=0.0),
        sa.Column("strategy", sa.String(60), nullable=True),
        sa.Column("trading_mode", sa.String(10), default="spot"),
        sa.Column("status", sa.String(15), default="open"),
        sa.Column("order_id", sa.String(80), nullable=True),
        sa.Column("fees", sa.Float, default=0.0),
        sa.Column("opened_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("closed_at", sa.DateTime, nullable=True),
    )
    op.create_index("ix_trades_symbol", "trades", ["symbol"])
    op.create_index("ix_trades_status", "trades", ["status"])
    op.create_index("ix_trades_opened_at", "trades", ["opened_at"])

    op.create_table(
        "positions",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("trade_id", sa.Integer, sa.ForeignKey("trades.id"), nullable=False),
        sa.Column("exchange", sa.String(20), nullable=False),
        sa.Column("symbol", sa.String(30), nullable=False),
        sa.Column("side", sa.String(10), nullable=False),
        sa.Column("entry_price", sa.Float, nullable=False),
        sa.Column("current_price", sa.Float, nullable=True),
        sa.Column("size", sa.Float, nullable=False),
        sa.Column("stop_loss", sa.Float, nullable=False),
        sa.Column("take_profit", sa.Float, nullable=False),
        sa.Column("unrealized_pnl", sa.Float, default=0.0),
        sa.Column("strategy", sa.String(60), nullable=True),
        sa.Column("trailing_activated", sa.Boolean, default=False),
        sa.Column("highest_price", sa.Float, nullable=True),
        sa.Column("lowest_price", sa.Float, nullable=True),
        sa.Column("opened_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now(),
                  onupdate=sa.func.now()),
    )

    op.create_table(
        "strategies",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("strategy_id", sa.String(60), unique=True, nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("enabled", sa.Boolean, default=True),
        sa.Column("params_json", sa.Text, default="{}"),
        sa.Column("buy_conditions_json", sa.Text, default="[]"),
        sa.Column("sell_conditions_json", sa.Text, default="[]"),
        sa.Column("is_custom", sa.Boolean, default=False),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now(),
                  onupdate=sa.func.now()),
    )

    op.create_table(
        "risk_configs",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("max_risk_per_trade", sa.Float, default=1.0),
        sa.Column("daily_loss_limit", sa.Float, default=3.0),
        sa.Column("max_drawdown", sa.Float, default=10.0),
        sa.Column("max_open_trades", sa.Integer, default=5),
        sa.Column("use_trailing_stop", sa.Boolean, default=True),
        sa.Column("trailing_stop_pct", sa.Float, default=0.3),
        sa.Column("risk_reward_ratio", sa.Float, default=2.0),
        sa.Column("sl_atr_multiplier", sa.Float, default=1.5),
        sa.Column("is_active", sa.Boolean, default=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )

    op.create_table(
        "daily_pnl",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("date", sa.Date, unique=True, nullable=False),
        sa.Column("starting_balance", sa.Float, nullable=False),
        sa.Column("ending_balance", sa.Float, nullable=False),
        sa.Column("pnl", sa.Float, default=0.0),
        sa.Column("pnl_pct", sa.Float, default=0.0),
        sa.Column("total_trades", sa.Integer, default=0),
        sa.Column("wins", sa.Integer, default=0),
        sa.Column("losses", sa.Integer, default=0),
        sa.Column("best_trade", sa.Float, default=0.0),
        sa.Column("worst_trade", sa.Float, default=0.0),
        sa.Column("exchange", sa.String(20), nullable=True),
    )
    op.create_index("ix_daily_pnl_date", "daily_pnl", ["date"])

    op.create_table(
        "bot_states",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("key", sa.String(50), unique=True, nullable=False),
        sa.Column("value_json", sa.Text, default=""),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now(),
                  onupdate=sa.func.now()),
    )

    op.create_table(
        "coin_allocations",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("symbol", sa.String(30), nullable=False),
        sa.Column("score", sa.Float, default=0.0),
        sa.Column("weight", sa.Float, default=0.0),
        sa.Column("target_amount", sa.Float, default=0.0),
        sa.Column("target_pct", sa.Float, default=0.0),
        sa.Column("volatility", sa.Float, default=0.0),
        sa.Column("volume", sa.Float, default=0.0),
        sa.Column("spread", sa.Float, default=0.0),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("ix_coin_alloc_date", "coin_allocations", ["date"])

def downgrade() -> None:
    for t in ["coin_allocations", "bot_states", "daily_pnl",
               "risk_configs", "strategies", "positions", "trades"]:
        op.drop_table(t)
