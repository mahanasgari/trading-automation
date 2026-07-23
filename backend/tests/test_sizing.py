from __future__ import annotations

import pytest

from app.core.exceptions import OrderSizingError
from app.domain.models import InstrumentSpec
from app.services.sizing import calculate_contract_quantity


def test_calculate_contract_quantity_rounds_down_to_tick() -> None:
    instrument = InstrumentSpec(
        symbol="DOGEUSDT",
        min_order_cost=5.0,
        min_order_volume=1.0,
        price_tick=0.00001,
        volume_multiple=1.0,
        volume_tick=1.0,
    )
    quantity = calculate_contract_quantity(100.0, 0.18231, instrument)
    assert quantity == 548.0


def test_calculate_contract_quantity_rejects_too_small_order() -> None:
    instrument = InstrumentSpec(
        symbol="DOGEUSDT",
        min_order_cost=5.0,
        min_order_volume=1.0,
        price_tick=0.00001,
        volume_multiple=1.0,
        volume_tick=1.0,
    )
    with pytest.raises(OrderSizingError):
        calculate_contract_quantity(0.5, 0.18231, instrument)

