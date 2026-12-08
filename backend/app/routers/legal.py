"""特定商取引法に基づく表記の API（#378）。ログイン不要の公開の口。

値は環境変数（LEGAL_*）で渡す。課金の無い設置・必須の値が欠けた設置では 404 にして、
画面も表記もリンクも出さない（BILLING_ENABLED の設置だけで売りがあるため）。
販売価格は今のプラン定義（300 円・500 円、月払い）に合わせる。
固定の文は billing.py の扱い（上げるはすぐ・下げるは期間の終わり）と Plan.vue の文と同じ。
"""
from fastapi import APIRouter, HTTPException, status

from app.config import settings

router = APIRouter()

# 今のプラン定義（frontend/src/domain/plan.ts の PLANS と同じ。tests/plan.test.ts が照らし合わせる）
PRICES = [
    {"tier": 300, "price": 300, "price_label": "月額 300 円（税込み）"},
    {"tier": 500, "price": 500, "price_label": "月額 500 円（税込み）"},
]


def tokushoho() -> dict | None:
    """表記の内容。出せない設置では None（404）。"""
    if not settings.BILLING_ENABLED:
        return None
    disclose = bool(settings.LEGAL_DISCLOSE_ON_REQUEST)
    required = [settings.LEGAL_SELLER_NAME, settings.LEGAL_REPRESENTATIVE, settings.LEGAL_EMAIL]
    if not disclose:
        required += [settings.LEGAL_ADDRESS, settings.LEGAL_PHONE]
    if not all(required):
        return None
    return {
        "seller_name": settings.LEGAL_SELLER_NAME,
        "representative": settings.LEGAL_REPRESENTATIVE,
        "address": settings.LEGAL_ADDRESS,
        "phone": settings.LEGAL_PHONE,
        "address_disclose_on_request": disclose,
        "email": settings.LEGAL_EMAIL,
        "hours": settings.LEGAL_HOURS,
        "prices": PRICES,
        "payment_method": "クレジットカード（Stripe）",
        "payment_timing": "お申し込み時と、以後毎月の更新日",
        "delivery_timing": "お支払いの完了後すぐに使えます",
        "cancellation": "設定のプランのページからいつでも解約できます。解約した後も期間の終わりまで使え、次の請求は発生しません",
        "refund": "デジタルの役務のため、日割りでの返金は行いません。法令で返金が求められる場合を除きます。",
        "plan_change": "上げる変更はすぐに切り替わります。下げる変更は期間の終わりに切り替わります",
        "environment": "主なブラウザの最新版",
    }


@router.get("/legal/tokushoho")
async def legal_tokushoho():
    b = tokushoho()
    if b is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    return b
