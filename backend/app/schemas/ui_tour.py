"""画面の上の案内（初回ガイド）の進み具合（#350）。users.ui_tour に丸ごと入れる。"""
import json
from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool

TourId = Literal["main", "gacha", "run", "members", "history"]
MAX_BYTES = 2048


def default_tour() -> dict:
    """記録が無い人（前からいる人）に返す値。案内の申し出は出さない。"""
    return {"offer": False, "done": {}, "cur": None}


def new_account_tour() -> dict:
    """新しく作ったアカウントに入れる値。最初に案内の申し出を出す。"""
    return {"offer": True, "done": {}, "cur": None}


class TourCur(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: TourId
    i: int = Field(ge=0, lt=50, strict=True)
    ctx: Optional[Dict[str, Any]] = None


class UiTour(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offer: bool = Field(strict=True)
    done: Dict[TourId, StrictBool] = Field(default_factory=dict)
    cur: Optional[TourCur] = None

    def stored(self) -> dict:
        return self.model_dump(exclude_none=False)


def size_ok(v: dict) -> bool:
    return len(json.dumps(v, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) <= MAX_BYTES
