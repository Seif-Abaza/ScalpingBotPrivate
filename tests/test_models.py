"""Tests for SQLAlchemy models."""
import json
from datetime import date
import pytest
from scalpx.models import Trade, Position, RiskConfig, Strategy, DailyPnl, CoinAllocation, BotState

class TestTrade:
    def test_create(self, db_session):
        t = Trade(exchange="b",symbol="X",side="buy",entry_price=1,size=1)
        db_session.add(t); db_session.commit(); assert t.id is not None
    def test_dict(self, db_session):
        t = Trade(exchange="b",symbol="BTC/USDT",side="buy",entry_price=50000,size=0.01)
        db_session.add(t); db_session.commit()
        assert t.to_dict()["symbol"] == "BTC/USDT"
    def test_rel(self, sample_trade, sample_position):
        assert sample_trade.position is not None
    def test_query(self, db_session):
        for s in ["open","closed","open"]:
            db_session.add(Trade(exchange="b",symbol="X",side="buy",entry_price=1,size=1,status=s))
        db_session.commit()
        assert db_session.query(Trade).filter_by(status="open").count() == 2

class TestPosition:
    def test_create(self, db_session, sample_trade):
        p = Position(trade_id=sample_trade.id,exchange="b",symbol="X",side="buy",
                     entry_price=1,size=1,stop_loss=0.9,take_profit=1.1)
        db_session.add(p); db_session.commit(); assert p.id is not None
    def test_dict(self, sample_position):
        assert "entry_price" in sample_position.to_dict()

class TestStrategy:
    def test_from_dict(self):
        s = Strategy.from_dict({"id":"ema","name":"EMA","enabled":True,"params":{"f":9}})
        assert s.strategy_id == "ema" and json.loads(s.params_json) == {"f":9}
    def test_custom(self): assert Strategy.from_dict({"id":"custom_1","name":"C"}).is_custom
    def test_roundtrip(self, db_session):
        s = Strategy.from_dict({"id":"t","name":"T","params":{"p":1}})
        db_session.add(s); db_session.commit()
        assert s.to_dict()["params"] == {"p":1}

class TestRiskConfig:
    def test_dict(self, db_session):
        rc = RiskConfig(); db_session.add(rc); db_session.commit()
        assert "max_risk_per_trade" in rc.to_dict()

class TestDailyPnl:
    def test_create(self, db_session):
        dp = DailyPnl(date=date.today(),starting_balance=10000,ending_balance=10200,pnl=200)
        db_session.add(dp); db_session.commit(); assert dp.pnl == 200
    def test_unique(self, db_session):
        db_session.add(DailyPnl(date=date(2025,1,1),starting_balance=10000,ending_balance=10100))
        db_session.add(DailyPnl(date=date(2025,1,1),starting_balance=10100,ending_balance=10200))
        with pytest.raises(Exception): db_session.commit()

class TestCoinAlloc:
    def test_dict(self, db_session):
        ca = CoinAllocation(date=date.today(),symbol="BTC/USDT",score=5.5,weight=0.35,target_amount=70)
        db_session.add(ca); db_session.commit()
        assert ca.to_dict()["weight"] == 0.35

class TestBotState:
    def test_update(self, db_session):
        bs = BotState(key="k",value_json="{}"); db_session.add(bs); db_session.commit()
        bs.value_json = '{"v":1}'; db_session.commit()
        assert "1" in db_session.query(BotState).filter_by(key="k").first().value_json
