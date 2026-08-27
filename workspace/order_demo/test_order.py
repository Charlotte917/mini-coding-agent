from service import build_order_summary


def test_order_without_discount():
    assert build_order_summary(25, 2) == "订单总额：50.00 元"


def test_single_item_with_ten_percent_discount():
    assert build_order_summary(100, 1, 10) == "订单总额：90.00 元"


def test_multi_quantity_discount_applies_to_every_item():
    assert build_order_summary(40, 3, 10) == "订单总额：108.00 元"
