"""特定商取引法に基づく表記の API（#378）。値は環境変数から。課金の無い設置・値の欠けた設置では 404。"""
import pytest
from httpx import AsyncClient

from app.config import settings

# 試験の値（実在の物を書かない。秘密の決まり: example- 始まり・example.com）
V = {
    "LEGAL_SELLER_NAME": "example-株式会社",
    "LEGAL_REPRESENTATIVE": "example 太郎",
    "LEGAL_ADDRESS": "example-住所 1-2-3",
    "LEGAL_PHONE": "0000-0000-0000",
    "LEGAL_EMAIL": "legal@example.com",
    "LEGAL_HOURS": "平日 10時〜17時",
}


@pytest.fixture
def legal_on(monkeypatch):
    for k, v in V.items():
        monkeypatch.setattr(settings, k, v)
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)
    monkeypatch.setattr(settings, "LEGAL_DISCLOSE_ON_REQUEST", False)


async def get(client: AsyncClient):
    return await client.get("/api/legal/tokushoho")


async def test_billing_off_is_404(client: AsyncClient, monkeypatch):
    for k, v in V.items():
        monkeypatch.setattr(settings, k, v)
    monkeypatch.setattr(settings, "BILLING_ENABLED", False)
    r = await get(client)
    assert r.status_code == 404


async def test_missing_required_value_is_404(client: AsyncClient, legal_on, monkeypatch):
    for key in ("LEGAL_SELLER_NAME", "LEGAL_REPRESENTATIVE", "LEGAL_EMAIL", "LEGAL_ADDRESS", "LEGAL_PHONE"):
        monkeypatch.setattr(settings, key, "")
        assert (await get(client)).status_code == 404


async def test_disclose_on_request_allows_empty_address_and_phone(client: AsyncClient, legal_on, monkeypatch):
    monkeypatch.setattr(settings, "LEGAL_DISCLOSE_ON_REQUEST", True)
    monkeypatch.setattr(settings, "LEGAL_ADDRESS", "")
    monkeypatch.setattr(settings, "LEGAL_PHONE", "")
    r = await get(client)
    assert r.status_code == 200
    b = r.json()
    assert b["address_disclose_on_request"] is True
    assert b["seller_name"] == V["LEGAL_SELLER_NAME"]
    assert b["email"] == V["LEGAL_EMAIL"]


async def test_disclose_on_request_still_requires_others(client: AsyncClient, legal_on, monkeypatch):
    monkeypatch.setattr(settings, "LEGAL_DISCLOSE_ON_REQUEST", True)
    monkeypatch.setattr(settings, "LEGAL_ADDRESS", "")
    monkeypatch.setattr(settings, "LEGAL_PHONE", "")
    monkeypatch.setattr(settings, "LEGAL_SELLER_NAME", "")
    assert (await get(client)).status_code == 404


async def test_ok_returns_values_and_prices(client: AsyncClient, legal_on):
    r = await get(client)
    assert r.status_code == 200
    b = r.json()
    assert b["seller_name"] == V["LEGAL_SELLER_NAME"]
    assert b["representative"] == V["LEGAL_REPRESENTATIVE"]
    assert b["address"] == V["LEGAL_ADDRESS"]
    assert b["phone"] == V["LEGAL_PHONE"]
    assert b["email"] == V["LEGAL_EMAIL"]
    assert b["hours"] == V["LEGAL_HOURS"]
    assert b["address_disclose_on_request"] is False
    # 販売価格は今のプラン定義（300 円・500 円・税込み・月払い）と同じ
    assert b["prices"] == [
        {"tier": 300, "price": 300, "price_label": "月額 300 円（税込み）"},
        {"tier": 500, "price": 500, "price_label": "月額 500 円（税込み）"},
    ]
    # 固定の文（今のプラン変更の扱いと合わせる: 上げるはすぐ・下げるは期間の終わり）
    assert b["payment_method"] == "クレジットカード（Stripe）"
    assert b["payment_timing"] == "お申し込み時と、以後毎月の更新日"
    assert b["delivery_timing"] == "お支払いの完了後すぐに使えます"
    assert "いつでも" in b["cancellation"]
    assert "期間の終わりまで" in b["cancellation"]
    assert "次の請求は発生しません" in b["cancellation"]
    assert b["refund"] == "デジタルの役務のため、日割りでの返金は行いません。法令で返金が求められる場合を除きます。"
    assert "ブラウザ" in b["environment"]
    assert "すぐに切り替わります" in b["plan_change"]
    assert "期間の終わり" in b["plan_change"]
