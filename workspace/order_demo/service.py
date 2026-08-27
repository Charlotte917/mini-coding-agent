from order import calculate_total


def build_order_summary(unit_price, quantity, discount_rate=0):
    total = calculate_total(unit_price, quantity, discount_rate)
    return f"订单总额：{total:.2f} 元"
