"""Endpoints paiement SasPay (admin + utilisateur + webhook)."""

from fastapi import APIRouter, Depends, Query, Request, status

from app.core.permissions import require_roles
from app.core.schemas import AUTH_RESPONSES, Message, Page
from app.core.security import CurrentUser, get_current_user
from app.modules.payments import service
from app.modules.payments.schemas import (
    MySubscriptionOut, PaymentOut, PaymentSettingsIn, PaymentSettingsOut, PaymentStatusOut,
    SubscribeIn, SubscribeOut, TestResult,
)

router = APIRouter(tags=["Payments (SasPay)"])
admin = Depends(require_roles("super_admin", "admin"))


def _webhook_url(request: Request) -> str:
    base = str(request.base_url).rstrip("/")
    if base.startswith("http://") and "localhost" not in base and "127.0.0.1" not in base:
        base = "https://" + base[len("http://"):]
    return f"{base}/api/v1/payments/webhooks/saspay"


@router.get("/admin/payment-settings", response_model=PaymentSettingsOut, responses=AUTH_RESPONSES,
            summary="[Admin] Config SasPay (secrets masques)")
async def get_payment_settings(request: Request, user: CurrentUser = admin):
    return await service.get_settings_masked(_webhook_url(request))


@router.put("/admin/payment-settings", response_model=PaymentSettingsOut, responses=AUTH_RESPONSES,
            summary="[Admin] Enregistrer la config SasPay (secrets chiffres en base)")
async def put_payment_settings(payload: PaymentSettingsIn, request: Request, user: CurrentUser = admin):
    await service.save_settings(payload, user.id)
    return await service.get_settings_masked(_webhook_url(request))


@router.delete("/admin/payment-settings", response_model=Message, responses=AUTH_RESPONSES,
               summary="[Admin] Effacer la config SasPay")
async def delete_payment_settings(user: CurrentUser = admin):
    await service.reset_settings()
    return Message(message_fr="Configuration supprimée.", message_en="Configuration deleted.")


@router.post("/admin/payment-settings/test", response_model=TestResult, responses=AUTH_RESPONSES,
             summary="[Admin] Tester la connexion SasPay")
async def test_payment_settings(user: CurrentUser = admin):
    return await service.test_connection()


@router.get("/admin/payments", response_model=Page[PaymentOut], responses=AUTH_RESPONSES,
            summary="[Admin] Paiements recents")
async def list_payments(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                        statut: str | None = None, user: CurrentUser = admin):
    items, total = await service.list_payments(page, page_size, statut)
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.post("/subscriptions/subscribe", response_model=SubscribeOut, responses=AUTH_RESPONSES,
             summary="Demarrer le paiement d'une formule (page SasPay)")
async def subscribe(payload: SubscribeIn, user: CurrentUser = Depends(get_current_user)):
    return await service.subscribe(user.id, payload.plan_id)


@router.get("/subscriptions/payments/{payment_id}", response_model=PaymentStatusOut, responses=AUTH_RESPONSES,
            summary="Statut (verifie aupres de SasPay) d'un paiement")
async def payment_status(payment_id: str, user: CurrentUser = Depends(get_current_user)):
    return await service.get_payment_status(user.id, payment_id)


@router.get("/subscriptions/me", response_model=MySubscriptionOut, responses=AUTH_RESPONSES,
            summary="Mon abonnement actif")
async def my_subscription(user: CurrentUser = Depends(get_current_user)):
    return await service.my_subscription(user.id)


@router.post("/payments/webhooks/saspay", status_code=status.HTTP_200_OK,
             summary="Webhook SasPay (signature HMAC verifiee)")
async def saspay_webhook(request: Request):
    return await service.handle_webhook(
        await request.body(),
        request.headers.get("X-Webhook-Timestamp"),
        request.headers.get("X-Webhook-Signature"),
    )
