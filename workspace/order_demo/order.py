def calculate_total(unit_price, quantity, discount_rate=0):
    if unit_price < 0:
        raise ValueError("商品单价不能为负数")

    if quantity <= 0:
        raise ValueError("商品数量必须大于 0")

    if not 0 <= discount_rate <= 100:
        raise ValueError("折扣率必须在 0 到 100 之间")

    subtotal = unit_price * quantity
    discount_amount = unit_price * discount_rate / 100
    return round(subtotal - discount_amount, 2)
