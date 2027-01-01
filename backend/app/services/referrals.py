"""招待コードと招待の特典のチケット（2026-11-24 設計案 v13、利用者 16:30・16:38・16:41 の決定）。

- コードは 8 文字、表示は 4-4。文字は A〜Z と 2〜9 から O・0・I・1・L を除いた 31 種。入力は大小・ハイフン・空白を区別しない。
- 1 人 1 つの有効なコード。再発行すると古いコードは使えなくなる。使用人数は招待した人ごとに数える（再発行で枠は増えない）。
- 1 つの招待で使えるのは累計 INVITE_CODE_MAX_USES 人（20）まで。招待を受けるのは 1 アカウント 1 回だけ。
- 後から設定で入力できる期限は無し（q-invite-later=B）。削除したアカウントのメール・外部ログインはハッシュで残し、作り直した人には付けない。
- チケットは招待された人のメール確認の時に、招待された人と招待した人に 1 枚ずつ。招待した側の枚数の上限は無し（q-inviter-cap=B）。
- 1 枚で 500 円プランを INVITE_TICKET_DAYS（14）日。500 のサブスク中なら次の請求日を後ろへ（billing_hooks）。
"""
import hashlib
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, select, update
from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.billing import AuthIdentity, Entitlement, InviteTicket, Referral, ReferralBlock, ReferralCode
from app.models.user import User

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # 31 種（O・0・I・1・L を除く）
CODE_LEN = 8

# 照合の結果（画面の文言は frontend 側で持つ）
OK = "ok"
NOT_FOUND = "not_found"
SELF = "self"
ALREADY = "already"
REVOKED = "revoked"
FULL = "full"


def normalize(raw: str) -> str:
    return re.sub(r"[\s\-‐－ー]", "", (raw or "")).upper()


def display(code: str) -> str:
    return f"{code[:4]}-{code[4:]}"


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LEN))


def _hash(kind: str, value: str) -> str:
    return hashlib.sha256(f"gacha3-ref:{kind}:{value.strip().lower()}".encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


async def my_code(db: AsyncSession, user: User) -> ReferralCode:
    row = (await db.execute(select(ReferralCode).where(
        ReferralCode.user_id == user.id, ReferralCode.revoked_at.is_(None)).order_by(ReferralCode.id.desc()))).scalars().first()
    if row:
        return row
    return await _create(db, user)


async def _create(db: AsyncSession, user: User) -> ReferralCode:
    for _ in range(10):
        code = new_code()
        if not (await db.execute(select(ReferralCode.id).where(ReferralCode.code == code))).first():
            row = ReferralCode(user_id=user.id, code=code)
            db.add(row)
            await db.commit()
            await db.refresh(row)
            return row
    raise RuntimeError("招待コードを作れませんでした")


async def regenerate(db: AsyncSession, user: User) -> ReferralCode:
    for row in (await db.execute(select(ReferralCode).where(
            ReferralCode.user_id == user.id, ReferralCode.revoked_at.is_(None)))).scalars():
        row.revoked_at = _now()
    await db.commit()
    return await _create(db, user)


async def used_count(db: AsyncSession, inviter_id: int) -> int:
    return int(await db.scalar(select(func.count(Referral.id)).where(Referral.inviter_id == inviter_id)) or 0)


async def received(db: AsyncSession, user: User) -> Optional[Referral]:
    return (await db.execute(select(Referral).where(Referral.invitee_id == user.id))).scalars().first()


async def is_blocked(db: AsyncSession, user: User) -> bool:
    hashes = [_hash("email", user.email)]
    for ident in (await db.execute(select(AuthIdentity).where(AuthIdentity.user_id == user.id))).scalars():
        hashes.append(_hash(ident.provider, ident.subject))
        if ident.email:
            hashes.append(_hash("email", ident.email))
    return bool((await db.execute(select(ReferralBlock.id).where(ReferralBlock.hash.in_(hashes)))).first())


async def record_deletion(db: AsyncSession, user: User) -> None:
    """アカウントを消す前に呼ぶ（commit は呼んだ側）。"""
    db.add(ReferralBlock(hash=_hash("email", user.email), kind="email"))
    for ident in (await db.execute(select(AuthIdentity).where(AuthIdentity.user_id == user.id))).scalars():
        db.add(ReferralBlock(hash=_hash(ident.provider, ident.subject), kind=ident.provider))
        if ident.email:
            db.add(ReferralBlock(hash=_hash("email", ident.email), kind="email"))


async def register(db: AsyncSession, invitee: User, raw_code: str) -> dict:
    """招待コードを登録する。{status, granted}。登録と人数の数えは 1 トランザクション。"""
    code = normalize(raw_code)
    if await received(db, invitee):
        return {"status": ALREADY, "granted": []}
    row = (await db.execute(select(ReferralCode).where(ReferralCode.code == code).with_for_update())).scalars().first() \
        if len(code) == CODE_LEN else None
    if row is None:
        return {"status": NOT_FOUND, "granted": []}
    if row.user_id == invitee.id:
        return {"status": SELF, "granted": []}
    if row.revoked_at is not None:
        return {"status": REVOKED, "granted": []}
    if await used_count(db, row.user_id) >= settings.INVITE_CODE_MAX_USES:
        return {"status": FULL, "granted": []}
    db.add(Referral(inviter_id=row.user_id, invitee_id=invitee.id, code_id=row.id, status="pending"))
    await db.commit()
    granted = await grant_on_verify(db, invitee) if invitee.email_verified_at is not None else []
    return {"status": OK, "granted": granted}


async def _claim_pending(db: AsyncSession, ref: Referral, **values) -> bool:
    """status が pending のときだけ values に変える。変えられたら True（commit は呼んだ側）。"""
    res = await db.execute(
        update(Referral)
        .where(Referral.id == ref.id, Referral.status == "pending")
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if res.rowcount != 1:
        return False
    for key, value in values.items():
        set_committed_value(ref, key, value)
    return True


async def grant_on_verify(db: AsyncSession, invitee: User) -> list:
    """メール確認の時（確認済みで登録した時も）に 1 枚ずつ付ける。付けた招待された人のチケットの id を返す。"""
    ref = await received(db, invitee)
    if ref is None or ref.status != "pending":
        return []
    if await is_blocked(db, invitee):
        await _claim_pending(db, ref, status="blocked")
        await db.commit()
        return []
    # 「pending から granted へ」は DB の上で条件付きで1回だけ変える。
    # 確認が同時に2回走っても、変えられた1回だけがチケットを付ける（#428）。
    now = _now()
    if not await _claim_pending(db, ref, status="granted", granted_at=now):
        await db.rollback()
        return []
    mine = InviteTicket(user_id=invitee.id, referral_id=ref.id)
    db.add(mine)
    db.add(InviteTicket(user_id=ref.inviter_id, referral_id=ref.id))
    await db.commit()
    await db.refresh(mine)
    return [mine.id]


async def tickets(db: AsyncSession, user: User) -> list[InviteTicket]:
    return list((await db.execute(select(InviteTicket).where(
        InviteTicket.user_id == user.id).order_by(InviteTicket.id))).scalars())


async def _claim_ticket(
    db: AsyncSession, user_id: int, now: datetime, ticket_id: Optional[int] = None
) -> Optional[int]:
    """未使用のチケットを DB の条件付き UPDATE で 1 枚だけ確保する。確保できたら id、無ければ None。"""
    if ticket_id is not None:
        res = await db.execute(
            update(InviteTicket)
            .where(InviteTicket.id == ticket_id, InviteTicket.user_id == user_id, InviteTicket.used_at.is_(None))
            .values(used_at=now)
            .execution_options(synchronize_session=False)
        )
        return ticket_id if res.rowcount == 1 else None
    while True:
        cand = await db.scalar(
            select(InviteTicket.id)
            .where(InviteTicket.user_id == user_id, InviteTicket.used_at.is_(None))
            .order_by(InviteTicket.id)
            .limit(1)
        )
        if cand is None:
            return None
        res = await db.execute(
            update(InviteTicket)
            .where(InviteTicket.id == cand, InviteTicket.user_id == user_id, InviteTicket.used_at.is_(None))
            .values(used_at=now)
            .execution_options(synchronize_session=False)
        )
        if res.rowcount == 1:
            return cand
        await db.rollback()


async def use_ticket(db: AsyncSession, user: User, ticket_id: Optional[int] = None) -> dict:
    """1 枚使う。500 のサブスク中なら次の請求日を後ろへ、それ以外は 500 の権利を 14 日（前の分の後ろへ積む）。"""
    from app.services import billing_hooks
    from app.services.entitlements import active_entitlements
    user_id = user.id
    days = settings.INVITE_TICKET_DAYS
    now = _now()
    claimed_id = await _claim_ticket(db, user_id, now, ticket_id)
    if claimed_id is None:
        return {"used": False}
    ents = await active_entitlements(db, user_id, now)
    if any(e.tier == 500 and e.source == "subscription" for e in ents):
        # 先にチケットの確保を確定してから Stripe を呼ぶ（外部 HTTP の間 DB ロックを持たず、同時送信の二重適用を防ぐ）
        await db.commit()
        # 500 のサブスク中は次の請求日を後ろへ。延ばせなかった時は使わずに残す（権利の行で重ねると 2 週間が無駄になる）
        if not await billing_hooks.extend_subscription(
            db, user, days, idempotency_key=f"invite-ticket-extend:{claimed_id}", commit=False
        ):
            await db.execute(
                update(InviteTicket)
                .where(InviteTicket.id == claimed_id, InviteTicket.user_id == user_id, InviteTicket.used_at == now)
                .values(used_at=None)
                .execution_options(synchronize_session=False)
            )
            await db.commit()
            return {"used": False, "reason": "extend_failed"}
        await db.commit()
        return {"used": True, "mode": "extend_subscription"}
    tails = [_aware(e.ends_at) for e in (await db.execute(select(Entitlement).where(
        Entitlement.user_id == user_id, Entitlement.source == "ticket"))).scalars() if e.ends_at is not None]
    start = max([now] + [x for x in tails if x > now])
    db.add(Entitlement(user_id=user_id, tier=500, source="ticket", starts_at=start,
                       ends_at=start + timedelta(days=days), ref_id=f"ticket:{claimed_id}"))
    await db.commit()
    return {"used": True, "mode": "entitlement", "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(days=days)).isoformat()}


# --- 照合の失敗の回数（1 アカウント・1 IP あたり 1 時間 INVITE_CODE_FAIL_LIMIT_PER_HOUR 回） ---
_fail_memory: dict[str, list[float]] = {}


async def _fail_keys(user_id: int, ip: str) -> list[str]:
    return [f"ratelimit:invite_code:u{user_id}", f"ratelimit:invite_code:ip:{ip}"]


async def fail_limited(user_id: int, ip: str) -> bool:
    from app.middleware.rate_limit import _get_redis
    limit, window, now = settings.INVITE_CODE_FAIL_LIMIT_PER_HOUR, 3600, time.time()
    redis = await _get_redis()
    for key in await _fail_keys(user_id, ip):
        if redis:
            try:
                await redis.zremrangebyscore(key, 0, now - window)
                if await redis.zcard(key) >= limit:
                    return True
                continue
            except Exception:
                pass
        _fail_memory[key] = [x for x in _fail_memory.get(key, []) if x > now - window]
        if len(_fail_memory[key]) >= limit:
            return True
    return False


async def record_fail(user_id: int, ip: str) -> None:
    from app.middleware.rate_limit import _get_redis
    now = time.time()
    redis = await _get_redis()
    for key in await _fail_keys(user_id, ip):
        if redis:
            try:
                await redis.zadd(key, {f"{now:.6f}-{secrets.token_hex(4)}": now})
                await redis.expire(key, 3600)
                continue
            except Exception:
                pass
        _fail_memory.setdefault(key, []).append(now)
