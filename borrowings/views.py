from django.db import transaction
from django.db.models import F
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from books.models import Book
from borrowings.models import Borrowing
from borrowings.serializers import BorrowingSerializer
from notifications.tasks import enqueue_new_borrowing
from payments.services import create_fine_payment, create_regular_payment


class BorrowingViewSet(viewsets.ModelViewSet):
    queryset = Borrowing.objects.all()
    serializer_class = BorrowingSerializer
    http_method_names = ("get", "post", "head", "options")

    def get_queryset(self):
        queryset = Borrowing.objects.select_related("book", "user")
        queryset = queryset.prefetch_related("payments")
        user = self.request.user

        if not user.is_staff:
            queryset = queryset.filter(user=user)
        else:
            user_id = self.request.query_params.get("user_id")
            if user_id:
                queryset = queryset.filter(user_id=user_id)

        is_active = self.request.query_params.get("is_active")
        if is_active is not None:
            normalized = is_active.lower()

            if normalized == "true":
                queryset = queryset.filter(actual_return_date__isnull=True)
            elif normalized == "false":
                queryset = queryset.filter(actual_return_date__isnull=False)
            else:
                raise ValidationError(
                    {"is_active": "Use 'true' or 'false' for this parameter."}
                )

        return queryset

    def perform_create(self, serializer):
        borrowing = serializer.save(user=self.request.user)
        create_regular_payment(borrowing)
        enqueue_new_borrowing(borrowing.pk)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "user_id",
                OpenApiTypes.INT,
                OpenApiParameter.QUERY,
                description=(
                    "Filter by user. Staff only; other users always see "
                    "their own records."
                ),
            ),
            OpenApiParameter(
                "is_active",
                OpenApiTypes.BOOL,
                OpenApiParameter.QUERY,
                description=(
                    "true for unreturned borrowings, false for returned "
                    "ones."
                ),
            ),
        ]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(
        request=None,
        responses={200: BorrowingSerializer},
        description=(
            "Set the actual return date and restore one book to inventory."
        ),
    )
    @action(detail=True, methods=("post",), url_path="return")
    def return_book(self, request, pk=None):
        with transaction.atomic():
            queryset = self.get_queryset()
            queryset = queryset.select_for_update()
            queryset = queryset.filter(pk=pk)
            borrowing = queryset.first()

            if borrowing is None:
                return Response(status=status.HTTP_404_NOT_FOUND)
            if borrowing.actual_return_date is not None:
                error = {"detail": "This borrowing has already been returned."}
                raise ValidationError(error)

            borrowing.actual_return_date = timezone.localdate()
            borrowing.save(update_fields=("actual_return_date",))
            books = Book.objects.filter(pk=borrowing.book_id)
            new_inventory = F("inventory") + 1
            books.update(inventory=new_inventory)

        fine = create_fine_payment(borrowing)
        if fine is not None:
            borrowing.refresh_from_db()

        serializer = self.get_serializer(borrowing)
        return Response(serializer.data, status=status.HTTP_200_OK)
