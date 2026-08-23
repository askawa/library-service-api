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
    try:
        session = stripe.checkout.Session.create(
            mode="payment",
            success_url=(
                f"{settings.SITE_URL}/api/payments/success/"
                "?session_id={CHECKOUT_SESSION_ID}"
            ),
            cancel_url=f"{settings.SITE_URL}/api/payments/cancel/",
            line_items=[
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {
                            "name": f"Library {payment.get_type_display().lower()}"
                        },
                        "unit_amount": int(payment.money_to_pay * Decimal("100")),
                    },
                    "quantity": 1,
                }
            ],
            metadata={"payment_id": str(payment.pk)},
        )
    except stripe.StripeError:
        logger.exception("Stripe Checkout Session creation failed for payment %s", payment.pk)
        return payment

    payment.session_id = session.id
    payment.session_url = session.url
    payment.save(update_fields=("session_id", "session_url"))
    return payment


def create_regular_payment(borrowing):
    days = max((borrowing.expected_return_date - borrowing.borrow_date).days, 1)
    amount = borrowing.book.daily_fee * days
    payment, created = Payment.objects.get_or_create(
        borrowing=borrowing,
        type=Payment.Type.PAYMENT,
        defaults={"money_to_pay": amount},
    )
    return _create_checkout_session(payment) if created else payment


def create_fine_payment(borrowing):
    if (
        borrowing.actual_return_date is None
        or borrowing.actual_return_date <= borrowing.expected_return_date
    ):
        return None

    overdue_days = (borrowing.actual_return_date - borrowing.expected_return_date).days
    amount = borrowing.book.daily_fee * overdue_days * settings.FINE_MULTIPLIER
    payment, created = Payment.objects.get_or_create(
        borrowing=borrowing,
        type=Payment.Type.FINE,
        defaults={"money_to_pay": amount},
    )
    return _create_checkout_session(payment) if created else payment

