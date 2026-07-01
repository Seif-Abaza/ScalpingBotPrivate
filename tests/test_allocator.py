"""Tests for profit allocator."""
import pytest
from scalpx.allocator import ProfitAllocator

class TestAllocator:
    def test_sorted(self, mock_exchange):
        r = ProfitAllocator(mock_exchange).scan()
        assert len(r) > 0
        for i in range(len(r)-1): assert r[i]["score"] >= r[i+1]["score"]
    def test_top_n(self, mock_exchange): assert len(ProfitAllocator(mock_exchange).scan(top_n=2)) <= 2
    def test_error(self, mocker):
        m = mocker.MagicMock(); m.fetch_tickers.side_effect = Exception("fail")
        assert ProfitAllocator(m).scan() == []
    def test_weights(self, mock_exchange):
        r = ProfitAllocator(mock_exchange).allocate(2.0, 10000, [{"symbol":"A","score":5},{"symbol":"B","score":3}])
        assert abs(sum(x["weight"] for x in r) - 1.0) < 0.01
    def test_targets(self, mock_exchange):
        r = ProfitAllocator(mock_exchange).allocate(2.0, 10000, [{"symbol":"A","score":5},{"symbol":"B","score":5}])
        for x in r: assert abs(x["target_amount"] - 100) < 0.01
    def test_empty(self, mock_exchange): assert ProfitAllocator(mock_exchange).allocate(2.0, 10000, []) == []
