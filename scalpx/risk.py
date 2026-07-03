"""Risk management: position sizing, SL/TP, drawdown limits."""

import logging

log = logging.getLogger("scalpx.risk")


class RiskManager:
    def __init__(self, cfg: dict):
        self.investment_amount = cfg.get("investment_amount", 100.0)
        self.risk_per_trade = cfg.get("max_risk_per_trade", 1) / 100
        self.daily_loss_limit = cfg.get("daily_loss_limit", 3) / 100
        self.max_drawdown = cfg.get("max_drawdown", 10) / 100
        self.max_open = cfg.get("max_open_trades", 5)
        self.trailing = cfg.get("use_trailing_stop", True)
        self.trailing_pct = cfg.get("trailing_stop_pct", 0.3) / 100
        self.rr_ratio = cfg.get("risk_reward_ratio", 2.0)
        self.sl_atr_mult = cfg.get("sl_atr_multiplier", 1.5)

    def can_open(self, state: dict) -> bool:
        bal = state.get("balance", 0)
        if bal <= 0:
            return False
        if self.investment_amount <= 0:
            return False
        if state.get("daily_pnl", 0) < -(bal * self.daily_loss_limit):
            return False
        peak = state.get("peak_balance", bal)
        if peak > 0 and (peak - bal) / peak >= self.max_drawdown:
            return False
        if len(state.get("open_positions", [])) >= self.max_open:
            return False
        return True

    def position_size(self, balance, entry, stop_loss):
        if entry <= 0 or stop_loss <= 0:
            return 0
        dist = abs(entry - stop_loss)
        return (self.investment_amount * self.risk_per_trade) / dist if dist > 0 else 0

    def calc_stop_loss(self, price, atr, side):
        d = atr * self.sl_atr_mult
        return price - d if side == "buy" else price + d

    def calc_take_profit(self, entry, stop_loss, side):
        d = abs(entry - stop_loss) * self.rr_ratio
        return entry + d if side == "buy" else entry - d

    def update_trailing_stop(self, position, current_price):
        if not self.trailing:
            return position["stop_loss"]
        old = position["stop_loss"]
        if position["side"] == "buy":
            return max(current_price * (1 - self.trailing_pct), old)
        return min(current_price * (1 + self.trailing_pct), old)
