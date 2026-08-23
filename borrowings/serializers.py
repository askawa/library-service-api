from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework import serializers

from books.models import Book
from borrowings.models import Borrowing
from payments.serializers import PaymentSerializer


class BorrowingSerializer(serializers.ModelSerializer):
    is_active = serializers.BooleanField(read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)

    class Meta:
        model = Borrowing
        fields = (
            "id",
            "borrow_date",
            "expected_return_date",
            "actual_return_date",
            "book",
            "user",
            "is_active",
            "payments",
        )
        read_only_fields = ("id", "borrow_date", "actual_return_date", "user")

    def validate_expected_return_date(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError("Expected return date cannot be in the past.")
        return value

    def create(self, validated_data):
        book = validated_data["book"]
        with transaction.atomic():
            updated = Book.objects.filter(pk=book.pk, inventory__gt=0).update(
                inventory=F("inventory") - 1
            )
            if not updated:
                raise serializers.ValidationError(
                    {"book": "This book is currently out of stock."}
                )
            return Borrowing.objects.create(**validated_data)
