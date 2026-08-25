import logging
from decimal import Decimal

import stripe
from django.conf import settings

from payments.models import Payment


logger = logging.getLogger(__name__)


def _create_checkout_session(payment):
    if not settings.STRIPE_SECRET_KEY:
        return payment

    stripe.api_key = settings.STRIPE_SECRET_KEY
    success_url = f"{settings.SITE_URL}/api/payments/success/"
    success_url += "?session_id={CHECKOUT_SESSION_ID}"
    cancel_url = f"{settings.SITE_URL}/api/payments/cancel/"

    product_data = {
        "name": f"Library {payment.get_type_display().lower()}"
    }
    unit_amount = int(payment.money_to_pay * Decimal("100"))
    price_data = {
        "currency": "usd",
        "product_data": product_data,
        "unit_amount": unit_amount,
    }
    line_item = {
        "price_data": price_data,
        "quantity": 1,
    }

    try:
        session = stripe.checkout.Session.create(
            mode="payment",
            success_url=success_url,
            cancel_url=cancel_url,
            line_items=[line_item],
            metadata={"payment_id": str(payment.pk)},
        )
    except stripe.StripeError:
        logger.exception(
            "Stripe Checkout Session creation failed for payment %s",
            payment.pk,
        )
        return payment

    payment.session_id = session.id
    payment.session_url = session.url
    payment.save(update_fields=("session_id", "session_url"))
    return payment


def create_regular_payment(borrowing):
    borrowing_period = borrowing.expected_return_date - borrowing.borrow_date
    days = borrowing_period.days
    if days < 1:
        days = 1

    amount = borrowing.book.daily_fee * days
    payment, created = Payment.objects.get_or_create(
        borrowing=borrowing,
        type=Payment.Type.PAYMENT,
        defaults={"money_to_pay": amount},
    )

    if created:
        return _create_checkout_session(payment)
    return payment


def create_fine_payment(borrowing):
    if borrowing.actual_return_date is None:
        return None

    if borrowing.actual_return_date <= borrowing.expected_return_date:
        return None

    overdue_period = (
        borrowing.actual_return_date - borrowing.expected_return_date
    )
    overdue_days = overdue_period.days
    daily_fine = borrowing.book.daily_fee * settings.FINE_MULTIPLIER
    amount = daily_fine * overdue_days

    payment, created = Payment.objects.get_or_create(
        borrowing=borrowing,
        type=Payment.Type.FINE,
        defaults={"money_to_pay": amount},
    )

    if created:
        return _create_checkout_session(payment)
    return payment
