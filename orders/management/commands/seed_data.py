from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from orders.models import Category, Product, PromoCode


class Command(BaseCommand):
    help = "Seed database with demo users, categories, products, and promo codes."

    @transaction.atomic
    def handle(self, *args, **options):
        user_model = get_user_model()

        user, user_created = user_model.objects.get_or_create(
            username="testuser",
            defaults={
                "email": "testuser@example.com",
            },
        )
        if user_created:
            user.set_password("testpass123")
            user.save(update_fields=["password"])

        food, _ = Category.objects.get_or_create(name="Food")
        tech, _ = Category.objects.get_or_create(name="Tech")
        books, _ = Category.objects.get_or_create(name="Books")

        apple, _ = Product.objects.get_or_create(
            name="Apple",
            defaults={
                "category": food,
                "price": Decimal("100.00"),
                "is_excluded_from_promotions": False,
            },
        )

        banana, _ = Product.objects.get_or_create(
            name="Banana",
            defaults={
                "category": food,
                "price": Decimal("50.00"),
                "is_excluded_from_promotions": False,
            },
        )

        iphone, _ = Product.objects.get_or_create(
            name="iPhone",
            defaults={
                "category": tech,
                "price": Decimal("1000.00"),
                "is_excluded_from_promotions": True,
            },
        )

        django_book, _ = Product.objects.get_or_create(
            name="Django Book",
            defaults={
                "category": books,
                "price": Decimal("70.00"),
                "is_excluded_from_promotions": False,
            },
        )

        now = timezone.now()

        food10, _ = PromoCode.objects.get_or_create(
            code="FOOD10",
            defaults={
                "discount_percent": 10,
                "expires_at": now + timedelta(days=7),
                "max_usages": 5,
                "category": food,
                "is_active": True,
            },
        )

        all15, _ = PromoCode.objects.get_or_create(
            code="ALL15",
            defaults={
                "discount_percent": 15,
                "expires_at": now + timedelta(days=14),
                "max_usages": 10,
                "category": None,
                "is_active": True,
            },
        )

        expired10, _ = PromoCode.objects.get_or_create(
            code="EXPIRED10",
            defaults={
                "discount_percent": 10,
                "expires_at": now - timedelta(days=1),
                "max_usages": 10,
                "category": None,
                "is_active": True,
            },
        )

        self.stdout.write(self.style.SUCCESS("Seed data created/updated successfully."))
        self.stdout.write("")
        self.stdout.write("Test user:")
        self.stdout.write(f"  id={user.id}, username=testuser, password=testpass123")
        self.stdout.write("")
        self.stdout.write("Products:")
        self.stdout.write(f"  Apple       -> id={apple.id}, category=Food,  price=100.00")
        self.stdout.write(f"  Banana      -> id={banana.id}, category=Food,  price=50.00")
        self.stdout.write(f"  iPhone      -> id={iphone.id}, category=Tech,  price=1000.00, excluded_from_promotions=True")
        self.stdout.write(f"  Django Book -> id={django_book.id}, category=Books, price=70.00")
        self.stdout.write("")
        self.stdout.write("Promo codes:")
        self.stdout.write(f"  FOOD10     -> 10% for category Food")
        self.stdout.write(f"  ALL15      -> 15% for all eligible products")
        self.stdout.write(f"  EXPIRED10  -> expired promo code for negative testing")