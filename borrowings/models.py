from django.conf import settings
from django.db import models
from django.utils import timezone


class Borrowing(models.Model):
    borrow_date = models.DateField(default=timezone.localdate)
    expected_return_date = models.DateField()
    actual_return_date = models.DateField(null=True, blank=True)
    book = models.ForeignKey(
        "books.Book", on_delete=models.PROTECT, related_name="borrowings"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="borrowings",
    )

    class Meta:
        ordering = ("-borrow_date", "-id")
        indexes = [models.Index(fields=("user", "actual_return_date"))]

    @property
    def is_active(self):
        return self.actual_return_date is None

    def __str__(self):
        return f"{self.user} borrowed {self.book} on {self.borrow_date}"

