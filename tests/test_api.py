"""Integration tests for Flask API."""
import pytest, json
from run import app, bot

@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c: yield c

class TestAPI:
    def test_index(self, client): assert client.get("/").status_code == 200
    def test_status(self, client):
        d = json.loads(client.get("/api/status").data)
        assert all(k in d for k in ("balance","running","strategies","risk"))
    def test_indicators(self, client):
        assert len(json.loads(client.get("/api/indicators").data)) >= 50
    def test_connect_bad(self, client):
        assert client.post("/api/connect",json={"exchange":"nope","api_key":"x","api_secret":"y"}).status_code == 400
    def test_start_disconnected(self, client):
        bot.state["connected"] = False
        assert client.post("/api/bot/start").status_code == 400
    def test_stop(self, client): assert json.loads(client.post("/api/bot/stop").data)["ok"]
    def test_save_strategies(self, client):
        assert json.loads(client.post("/api/strategies",json={"strategies":[{"id":"ema_cross","name":"EMA","enabled":True,"params":{}}]}).data)["ok"]
    def test_save_risk(self, client): assert client.post("/api/risk",json={"max_risk_per_trade":2}).status_code == 200
    def test_save_settings(self, client):
        client.post("/api/settings",json={"daily_target_pct":3})
        assert bot.state["daily_target_pct"] == 3
    def test_custom_strat(self, client):
        assert json.loads(client.post("/api/custom_strategy",json={"name":"T","buy_conditions":[],"sell_conditions":[]}).data)["ok"]
    def test_trades(self, client): assert isinstance(json.loads(client.get("/api/trades").data), list)
    def test_daily_pnl(self, client): assert isinstance(json.loads(client.get("/api/daily_pnl").data), list)
