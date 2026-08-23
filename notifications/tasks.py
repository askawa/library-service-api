from django_q.tasks import async_task
from django.utils import timezone

from borrowings.models import Borrowing
from notifications.services import send_telegram_message
from payments.models import Payment


def enqueue_new_borrowing(borrowing_id):
    return async_task("notifications.tasks.notify_new_borrowing", borrowing_id)


def enqueue_payment_success(payment_id):
    return async_task("notifications.tasks.notify_payment_success", payment_id)


def notify_new_borrowing(borrowing_id):
    borrowings = Borrowing.objects.select_related("book", "user")
    borrowing = borrowings.get(pk=borrowing_id)
    return send_telegram_message(
        "New borrowing: "
        f"{borrowing.user.email} borrowed '{borrowing.book.title}' until "
        f"{borrowing.expected_return_date}."
    )


def notify_payment_success(payment_id):
    payments = Payment.objects.select_related(
        "borrowing__book",
        "borrowing__user",
    )
    payment = payments.get(pk=payment_id)
    return send_telegram_message(
        "Successful payment: "
        f"{payment.borrowing.user.email} paid ${payment.money_to_pay} "
        f"for '{payment.borrowing.book.title}'."
    )


def notify_overdue_borrowings():
    overdue = Borrowing.objects.filter(
        actual_return_date__isnull=True,
        expected_return_date__lt=timezone.localdate(),
    )
    overdue = overdue.select_related("book", "user")
    count = 0
    for borrowing in overdue:
        send_telegram_message(
            "Overdue borrowing: "
            f"{borrowing.user.email} should have returned "
            f"'{borrowing.book.title}' on {borrowing.expected_return_date}."
        )
        count += 1
    return count
