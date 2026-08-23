import stripe
from django.conf import settings
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from notifications.tasks import enqueue_payment_success
from payments.models import Payment
from payments.serializers import PaymentSerializer


class PaymentSuccessView(APIView):
    permission_classes = (permissions.AllowAny,)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "session_id",
                OpenApiTypes.STR,
                OpenApiParameter.QUERY,
                required=True,
                description="Stripe Checkout Session ID.",
            )
        ],
        responses={200: PaymentSerializer},
    )
    def get(self, request):
        session_id = request.query_params.get("session_id")
        if not session_id:
            return Response(
                {"session_id": "This query parameter is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not settings.STRIPE_SECRET_KEY:
            return Response(
                {"detail": "Stripe is not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        payment = get_object_or_404(Payment, session_id=session_id)
        stripe.api_key = settings.STRIPE_SECRET_KEY
        try:
            session = stripe.checkout.Session.retrieve(session_id)
        except stripe.StripeError:
            return Response(
                {"detail": "Could not verify the Stripe session."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if session.payment_status != "paid":
            return Response(
                {"detail": "Payment has not been completed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if payment.status != Payment.Status.PAID:
            payment.status = Payment.Status.PAID
            payment.save(update_fields=("status",))
            enqueue_payment_success(payment.pk)
        return Response(PaymentSerializer(payment).data)


class PaymentCancelView(APIView):
    permission_classes = (permissions.AllowAny,)

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return Response({"detail": "Payment was cancelled."})
