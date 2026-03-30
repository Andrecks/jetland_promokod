from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Order, OrderItem, Product, PromoCode, PromoCodeUsage


TWOPLACES = Decimal("0.01")
FOURPLACES = Decimal("0.0001")


class OrderCreationError(Exception):
    """Base exception for order creation errors."""


class ValidationError(OrderCreationError):
    """Raised when business validation fails."""


@dataclass(frozen=True)
class RequestedGood:
    good_id: int
    quantity: int


def quantize_money(value: Decimal) -> Decimal:
    return value.quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def quantize_discount(value: Decimal) -> Decimal:
    return value.quantize(FOURPLACES, rounding=ROUND_HALF_UP)


def get_user_or_raise(user_id: int):
    user_model = get_user_model()
    try:
        return user_model.objects.get(pk=user_id)
    except user_model.DoesNotExist as exc:
        raise ValidationError("User does not exist.") from exc


def get_products_or_raise(goods: Iterable[RequestedGood]) -> dict[int, Product]:
    good_ids = [item.good_id for item in goods]
    products = Product.objects.select_related("category").in_bulk(good_ids)

    missing_ids = sorted(set(good_ids) - set(products.keys()))
    if missing_ids:
        raise ValidationError(f"Products not found: {missing_ids}")

    return products


def get_promocode_or_raise(code: str) -> PromoCode:
    try:
        return PromoCode.objects.select_related("category").get(code=code, is_active=True)
    except PromoCode.DoesNotExist as exc:
        raise ValidationError("Promo code does not exist or is inactive.") from exc


def validate_promocode_for_user(
    promo_code: PromoCode,
    user_id: int,
) -> None:
    now = timezone.now()

    if promo_code.expires_at <= now:
        raise ValidationError("Promo code has expired.")

    usage_count = PromoCodeUsage.objects.filter(promo_code=promo_code).count()
    if usage_count >= promo_code.max_usages:
        raise ValidationError("Promo code usage limit has been reached.")

    already_used = PromoCodeUsage.objects.filter(
        promo_code=promo_code,
        user_id=user_id,
    ).exists()
    if already_used:
        raise ValidationError("User has already used this promo code.")


def is_product_discountable(product: Product, promo_code: PromoCode | None) -> bool:
    if promo_code is None:
        return False

    if product.is_excluded_from_promotions:
        return False

    if promo_code.category_id is not None and product.category_id != promo_code.category_id:
        return False

    return True


@transaction.atomic
def create_order(
    *,
    user_id: int,
    goods: list[RequestedGood],
    promo_code_value: str | None = None,
) -> Order:
    if not goods:
        raise ValidationError("Goods list must not be empty.")

    user = get_user_or_raise(user_id)
    products_by_id = get_products_or_raise(goods)

    promo_code = None
    discount_rate = Decimal("0.0000")

    if promo_code_value:
        promo_code = PromoCode.objects.select_for_update().select_related("category").filter(
            code=promo_code_value,
            is_active=True,
        ).first()
        if promo_code is None:
            raise ValidationError("Promo code does not exist or is inactive.")

        validate_promocode_for_user(promo_code=promo_code, user_id=user_id)
        discount_rate = quantize_discount(
            Decimal(promo_code.discount_percent) / Decimal("100")
        )

    order_items_data: list[dict] = []
    order_price = Decimal("0.00")
    order_total = Decimal("0.00")
    has_discounted_items = False

    for requested_good in goods:
        product = products_by_id[requested_good.good_id]
        quantity = requested_good.quantity

        unit_price = product.price
        line_price = quantize_money(unit_price * quantity)

        line_discount = Decimal("0.0000")
        line_total = line_price

        if promo_code and is_product_discountable(product, promo_code):
            line_discount = discount_rate
            line_total = quantize_money(
                line_price * (Decimal("1.00") - line_discount)
            )
            has_discounted_items = True

        order_price += line_price
        order_total += line_total

        order_items_data.append(
            {
                "product": product,
                "quantity": quantity,
                "unit_price": unit_price,
                "line_price": line_price,
                "line_discount": line_discount,
                "line_total": line_total,
            }
        )

    order_price = quantize_money(order_price)
    order_total = quantize_money(order_total)

    if promo_code and not has_discounted_items:
        raise ValidationError(
            "Promo code is not applicable to selected goods."
        )

    order_discount = discount_rate if has_discounted_items else Decimal("0.0000")

    order = Order.objects.create(
        user=user,
        promo_code=promo_code,
        price=order_price,
        discount=order_discount,
        total=order_total,
    )

    OrderItem.objects.bulk_create(
        [
            OrderItem(
                order=order,
                product=item["product"],
                quantity=item["quantity"],
                unit_price=item["unit_price"],
                line_price=item["line_price"],
                line_discount=item["line_discount"],
                line_total=item["line_total"],
            )
            for item in order_items_data
        ]
    )

    if promo_code and has_discounted_items:
        try:
            PromoCodeUsage.objects.create(
                promo_code=promo_code,
                user=user,
                order=order,
            )
        except IntegrityError as exc:
            raise ValidationError(
                "User has already used this promo code."
            ) from exc

    return order