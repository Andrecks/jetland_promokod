from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Order, Product
from .services import RequestedGood


class CreateOrderGoodSerializer(serializers.Serializer):
    good_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1)

    def validate_good_id(self, value: int) -> int:
        if not Product.objects.filter(pk=value).exists():
            raise serializers.ValidationError("Product does not exist.")
        return value


class CreateOrderRequestSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(min_value=1)
    goods = CreateOrderGoodSerializer(many=True)
    promo_code = serializers.CharField(required=False, allow_blank=False, max_length=64)

    def validate_user_id(self, value: int) -> int:
        user_model = get_user_model()
        if not user_model.objects.filter(pk=value).exists():
            raise serializers.ValidationError("User does not exist.")
        return value

    def validate_goods(self, value: list[dict]) -> list[dict]:
        if not value:
            raise serializers.ValidationError("Goods list must not be empty.")

        good_ids = [item["good_id"] for item in value]
        seen = set()
        duplicates = set()

        for good_id in good_ids:
            if good_id in seen:
                duplicates.add(good_id)
            seen.add(good_id)

        if duplicates:
            raise serializers.ValidationError(
                f"Duplicate goods are not allowed: {sorted(duplicates)}"
            )

        return value

    def to_requested_goods(self) -> list[RequestedGood]:
        if not hasattr(self, "validated_data"):
            raise RuntimeError("Call is_valid() before converting data.")

        return [
            RequestedGood(
                good_id=item["good_id"],
                quantity=item["quantity"],
            )
            for item in self.validated_data["goods"]
        ]


class OrderGoodResponseSerializer(serializers.Serializer):
    good_id = serializers.IntegerField(source="product_id")
    quantity = serializers.IntegerField()
    price = serializers.DecimalField(source="line_price", max_digits=12, decimal_places=2)
    discount = serializers.DecimalField(source="line_discount", max_digits=5, decimal_places=4)
    total = serializers.DecimalField(source="line_total", max_digits=12, decimal_places=2)


class OrderResponseSerializer(serializers.ModelSerializer):
    order_id = serializers.IntegerField(source="id")
    goods = OrderGoodResponseSerializer(source="items", many=True)

    class Meta:
        model = Order
        fields = [
            "user_id",
            "order_id",
            "goods",
            "price",
            "discount",
            "total",
        ]