from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Category, Order, PromoCode, PromoCodeUsage, Product


class OrderCreateAPITests(APITestCase):
    def setUp(self):
        self.url = reverse("order-create")

        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username="testuser",
            password="testpass123",
        )

        self.food = Category.objects.create(name="Food")
        self.tech = Category.objects.create(name="Tech")
        self.books = Category.objects.create(name="Books")

        self.apple = Product.objects.create(
            name="Apple",
            category=self.food,
            price=Decimal("100.00"),
            is_excluded_from_promotions=False,
        )
        self.banana = Product.objects.create(
            name="Banana",
            category=self.food,
            price=Decimal("50.00"),
            is_excluded_from_promotions=False,
        )
        self.iphone = Product.objects.create(
            name="iPhone",
            category=self.tech,
            price=Decimal("1000.00"),
            is_excluded_from_promotions=True,
        )
        self.book = Product.objects.create(
            name="Django Book",
            category=self.books,
            price=Decimal("70.00"),
            is_excluded_from_promotions=False,
        )

        self.food10 = PromoCode.objects.create(
            code="FOOD10",
            discount_percent=10,
            expires_at=timezone.now() + timedelta(days=7),
            max_usages=5,
            category=self.food,
            is_active=True,
        )
        self.all15 = PromoCode.objects.create(
            code="ALL15",
            discount_percent=15,
            expires_at=timezone.now() + timedelta(days=7),
            max_usages=5,
            category=None,
            is_active=True,
        )
        self.expired10 = PromoCode.objects.create(
            code="EXPIRED10",
            discount_percent=10,
            expires_at=timezone.now() - timedelta(days=1),
            max_usages=5,
            category=None,
            is_active=True,
        )

    def test_create_order_without_promocode(self):
        payload = {
            "user_id": self.user.id,
            "goods": [
                {"good_id": self.apple.id, "quantity": 2},
            ],
        }

        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Order.objects.count(), 1)

        data = response.json()
        self.assertEqual(data["user_id"], self.user.id)
        self.assertEqual(data["price"], "200.00")
        self.assertEqual(data["discount"], "0.0000")
        self.assertEqual(data["total"], "200.00")
        self.assertEqual(len(data["goods"]), 1)
        self.assertEqual(data["goods"][0]["good_id"], self.apple.id)
        self.assertEqual(data["goods"][0]["price"], "200.00")
        self.assertEqual(data["goods"][0]["discount"], "0.0000")
        self.assertEqual(data["goods"][0]["total"], "200.00")

    def test_create_order_with_valid_promocode(self):
        payload = {
            "user_id": self.user.id,
            "goods": [
                {"good_id": self.apple.id, "quantity": 2},   # 200
                {"good_id": self.banana.id, "quantity": 1},  # 50
            ],
            "promo_code": "FOOD10",
        }

        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(PromoCodeUsage.objects.count(), 1)

        data = response.json()
        self.assertEqual(data["price"], "250.00")
        self.assertEqual(data["discount"], "0.1000")
        self.assertEqual(data["total"], "225.00")

    def test_create_order_with_nonexistent_promocode_returns_400(self):
        payload = {
            "user_id": self.user.id,
            "goods": [
                {"good_id": self.apple.id, "quantity": 1},
            ],
            "promo_code": "NO_SUCH_CODE",
        }

        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.objects.count(), 0)
        self.assertIn("error", response.json())

    def test_create_order_with_expired_promocode_returns_400(self):
        payload = {
            "user_id": self.user.id,
            "goods": [
                {"good_id": self.apple.id, "quantity": 1},
            ],
            "promo_code": "EXPIRED10",
        }

        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(PromoCodeUsage.objects.count(), 0)
        self.assertIn("error", response.json())

    def test_same_user_cannot_use_same_promocode_twice(self):
        payload = {
            "user_id": self.user.id,
            "goods": [
                {"good_id": self.apple.id, "quantity": 1},
            ],
            "promo_code": "FOOD10",
        }

        first_response = self.client.post(self.url, payload, format="json")
        second_response = self.client.post(self.url, payload, format="json")

        self.assertEqual(first_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(PromoCodeUsage.objects.count(), 1)

    def test_promocode_category_restriction_applies_only_to_matching_goods(self):
        payload = {
            "user_id": self.user.id,
            "goods": [
                {"good_id": self.apple.id, "quantity": 1},  # Food -> discountable
                {"good_id": self.book.id, "quantity": 1},   # Books -> not discountable
            ],
            "promo_code": "FOOD10",
        }

        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        data = response.json()
        self.assertEqual(data["price"], "170.00")
        self.assertEqual(data["discount"], "0.1000")
        self.assertEqual(data["total"], "160.00")

        goods_by_id = {item["good_id"]: item for item in data["goods"]}
        self.assertEqual(goods_by_id[self.apple.id]["discount"], "0.1000")
        self.assertEqual(goods_by_id[self.apple.id]["total"], "90.00")
        self.assertEqual(goods_by_id[self.book.id]["discount"], "0.0000")
        self.assertEqual(goods_by_id[self.book.id]["total"], "70.00")

    def test_promocode_not_applicable_to_excluded_product_returns_400_if_no_other_goods_match(self):
        payload = {
            "user_id": self.user.id,
            "goods": [
                {"good_id": self.iphone.id, "quantity": 1},
            ],
            "promo_code": "ALL15",
        }

        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(PromoCodeUsage.objects.count(), 0)
        self.assertIn("error", response.json())

    def test_duplicate_goods_in_request_returns_400(self):
        payload = {
            "user_id": self.user.id,
            "goods": [
                {"good_id": self.apple.id, "quantity": 1},
                {"good_id": self.apple.id, "quantity": 2},
            ],
        }

        response = self.client.post(self.url, payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.objects.count(), 0)

    def test_promocode_usage_limit_is_enforced(self):
        other_user_model = get_user_model()
        other_user = other_user_model.objects.create_user(
            username="another_user",
            password="testpass123",
        )

        limited_promo = PromoCode.objects.create(
            code="ONCE10",
            discount_percent=10,
            expires_at=timezone.now() + timedelta(days=7),
            max_usages=1,
            category=None,
            is_active=True,
        )

        first_payload = {
            "user_id": self.user.id,
            "goods": [
                {"good_id": self.apple.id, "quantity": 1},
            ],
            "promo_code": "ONCE10",
        }
        second_payload = {
            "user_id": other_user.id,
            "goods": [
                {"good_id": self.apple.id, "quantity": 1},
            ],
            "promo_code": "ONCE10",
        }

        first_response = self.client.post(self.url, first_payload, format="json")
        second_response = self.client.post(self.url, second_payload, format="json")

        self.assertEqual(first_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            PromoCodeUsage.objects.filter(promo_code=limited_promo).count(),
            1,
        )