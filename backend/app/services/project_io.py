"""イベントの書き出し・取り込み（利用者 2026-11-22 16:03）。

1 つのイベントを 1 つの JSON に書き出し、新しいイベントとして取り込む。自分のアカウントの中で使い回す用。
- 既定で入るのはひな形: イベントの設定・レアリティ・ガチャの中身（確率・天井・まとめ買い・景品の割り当て）。
- 景品の画像は入れない。景品は file_id で、同じ配信者の景品ライブラリ（全体）を指すだけ。
- 参加者・回した記録は、選んだときだけ入れる（include_participants・include_records）。
  同じ名前の人は共通の名簿にいる人として扱う（新しく作らない）。
ファイルの中の id は書き出したときの id（文字列）で、取り込みでは参照の対応にだけ使う。
"""
import copy
import secrets
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.distribution import Distribution, DistributionBonusUse
from app.models.file import File
from app.models.gacha import DeferredPityGrant, GachaDraw, GachaDrawLog, GachaPityGrant, GachaPrize, GachaRoll, GachaSet, GachaSetStatus, GachaTargetTally
from app.models.listener import Listener
from app.models.prize_tag import PrizeTag
from app.models.project import Project, ProjectStatus
from app.models.target import Target
from app.services.names import name_key

FORMAT = "gacha3-project"
VERSION = 1

SET_FIELDS = ["name", "description", "draw_mode", "probability_mode", "pity_enabled", "pity_count", "pity_counts_free", "point_ceiling_enabled",
              "point_ceiling_count", "pt_per_roll", "bundle_count", "bundle_price", "show_rates", "bundles", "completion_pt",
              "free_roll_count", "status", "pickup_rate", "discord_new_only"]
PRIZE_FIELDS = ["name", "description", "weight", "is_lose", "lose_message", "point_value", "is_placeholder", "is_pickup", "comp_eligible", "sort_order"]


def _iso(d: Optional[datetime]) -> Optional[str]:
    return d.isoformat() if d is not None else None


def _dt(s: Optional[str]) -> Optional[datetime]:
    if s is None:
        return None
    try:
        return datetime.fromisoformat(s)
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail=f"日時の形が正しくありません: {s!r}")


def _bad(msg: str):
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=msg)


def _remap_rule_refs(rule: dict, tag_map: dict, prize_map: dict) -> None:
    """天井の決まりのレアリティ・景品の参照を新しい id に直す。ファイルに無い参照（消したレアリティ・景品、#703）は落とす
    （元のイベントでも引く時に使われない）。引く時の候補は prize_ids、無ければ tag_ids、どちらも無ければハズレ以外の全部なので、
    落とすと候補を決める方が空になる時は、元のイベントと同じく消した物を指したまま残す（どの景品にも当たらず何も渡さない）。"""
    pids, tids = [str(x) for x in rule.get("prize_ids") or []], [str(x) for x in rule.get("tag_ids") or []]
    new = {"prize_ids": [prize_map[x] for x in pids if x in prize_map], "tag_ids": [tag_map[x] for x in tids if x in tag_map]}
    key, old = ("prize_ids", pids) if pids else ("tag_ids", tids)
    if old and not new[key]:
        try:
            new[key] = [int(x) for x in old]
        except ValueError:
            _bad("天井の決まりが正しくありません")
    for k, v in new.items():
        if k in rule:
            rule[k] = v


async def export_project(db: AsyncSession, project: Project, include_participants: bool, include_records: bool) -> dict:
    pid = project.id
    tags = (await db.scalars(select(PrizeTag).where(PrizeTag.project_id == pid).order_by(PrizeTag.id))).all()
    sets = (await db.scalars(select(GachaSet).where(GachaSet.project_id == pid).order_by(GachaSet.sort_order, GachaSet.id))).all()
    set_ids = [s.id for s in sets]
    prizes = (await db.scalars(select(GachaPrize).where(GachaPrize.gacha_set_id.in_(set_ids or [0])).order_by(GachaPrize.id))).all()
    by_set: dict = {}
    for p in prizes:
        by_set.setdefault(p.gacha_set_id, []).append(p)

    def rules(r):
        out = []
        for rule in copy.deepcopy(r or []):
            if "tag_ids" in rule:
                rule["tag_ids"] = [str(x) for x in rule["tag_ids"] or []]
            if "prize_ids" in rule:
                rule["prize_ids"] = [str(x) for x in rule["prize_ids"] or []]
            out.append(rule)
        return out

    doc: dict[str, Any] = {
        "format": FORMAT, "version": VERSION, "exported_at": _iso(datetime.now().astimezone()),
        "project": {"name": project.name, "description": project.description, "is_public": project.is_public, "allow_search": project.allow_search},
        # gacha_id: そのレアリティを持つガチャ（ガチャごと、2026-11-27）。空はガチャに分ける前の残り
        "tags": [{"id": str(t.id), "name": t.name, "color": t.color, "probability": float(t.probability) if t.probability is not None else None,
                  "sort_order": t.sort_order, "gacha_id": str(t.gacha_set_id) if t.gacha_set_id is not None else None} for t in tags],
        "gachas": [{
            "id": str(s.id), **{k: getattr(s, k) for k in SET_FIELDS}, "pity_rules": rules(s.pity_rules), "distributed_at": _iso(s.distributed_at),
            "prizes": [{"id": str(p.id), **{k: getattr(p, k) for k in PRIZE_FIELDS},
                        "file_id": p.file_id, "tag_id": str(p.tag_id) if p.tag_id is not None else None} for p in by_set.get(s.id, [])],
        } for s in sets],
    }
    if include_participants or include_records:
        targets = (await db.scalars(select(Target).where(Target.project_id == pid).order_by(Target.id))).all()
        names = {}
        lids = [t.listener_id for t in targets if t.listener_id]
        if lids:
            names = {l.id: l.name for l in (await db.scalars(select(Listener).where(Listener.id.in_(lids)))).all()}
        doc["participants"] = [{"id": str(t.id), "name": names.get(t.listener_id, t.name), "is_archived": t.is_archived,
                                "common_files": list(t.common_files or [])} for t in targets
                               if include_records or not t.is_archived]
    if include_records:
        ids = set_ids or [0]
        draws = (await db.scalars(select(GachaDraw).where(GachaDraw.gacha_set_id.in_(ids)).order_by(GachaDraw.id))).all()
        # 書き出しの形は前と同じ 1 連 1 行（新しい形の引きは広げる、2026-11-22）
        from app.services import roll_store
        # 取り消した回も中身ごと出す（#607）。直した古い 1 連 1 行（gacha_rolls の印つき）は中身が新しい形の行にあるので出さない
        rolls = [r for r in await roll_store.rolls_for(db, gacha_set_ids=ids, order="id", include_voided=True)
                 if r.draw_index is not None or not r.voided]
        grants = (await db.scalars(select(GachaPityGrant).where(GachaPityGrant.gacha_set_id.in_(ids)).order_by(GachaPityGrant.id))).all()
        deferred = (await db.scalars(select(DeferredPityGrant).where(DeferredPityGrant.gacha_set_id.in_(ids)).order_by(DeferredPityGrant.id))).all()
        bonus = (await db.scalars(select(DistributionBonusUse).where(DistributionBonusUse.gacha_set_id.in_(ids)).order_by(DistributionBonusUse.id))).all()
        dists = (await db.scalars(select(Distribution).where(Distribution.project_id == pid).order_by(Distribution.id))).all()
        starts = (await db.scalars(select(GachaTargetTally).where(GachaTargetTally.gacha_set_id.in_(ids)).order_by(GachaTargetTally.id))).all()
        own_prizes = {(p.gacha_set_id, str(p.id)) for p in prizes}
        # 配ポスの使用・天井の権利を作った引き（#579）。書き出しに無い引き（消した引き）はつながり無しで出す
        draw_ids = {d.id for d in draws}
        link = lambda x: str(x.draw_id) if x.draw_id in draw_ids else None
        # 交換・持ち越しを渡した引き（#573・#604）も同じく、書き出しに入っている引きの時だけ
        gave = lambda x: str(x.granted_draw_id) if x.granted_draw_id in draw_ids else None
        # 取り消した回は、戻す時に元に戻す物（最後の取り消しの記録の detail）も出す。権利は書き出しの id で指す（#701）
        last_void = {lg.draw_id: lg.detail or {} for lg in (await db.scalars(select(GachaDrawLog).where(
            GachaDrawLog.draw_id.in_([d.id for d in draws if d.voided_at is not None] or [0]), GachaDrawLog.action == "void")
            .order_by(GachaDrawLog.id))).all()}
        exported = {"reopened_choice_grants": {g.id for g in grants}, "reopened_deferred_grants": {g.id for g in deferred}}
        void_of = lambda v: None if v is None else {"haipos": bool(v.get("haipos")),
                                                    **{k: [str(x) for x in v.get(k) or [] if x in ids] for k, ids in exported.items()}}
        doc["records"] = {
            "draws": [{"id": str(d.id), "gacha_id": str(d.gacha_set_id), "participant_id": str(d.target_id), "kind": d.kind, "at": _iso(d.created_at),
                       "voided_at": _iso(d.voided_at), "void": void_of(last_void.get(d.id))} for d in draws],
            "rolls": [{"gacha_id": str(r.gacha_set_id), "participant_id": str(r.target_id), "prize_id": str(r.gacha_prize_id), "roll_number": r.roll_number,
                       "is_pity": r.is_pity, "is_free_draw": r.is_free_draw, "is_comp": r.is_comp, "is_swap": r.is_swap, "pt_spent": r.pt_spent,
                       "draw_id": str(r.draw_id) if r.draw_id is not None else None, "at": _iso(r.rolled_at)} for r in rolls],
            "pity_grants": [{"id": str(g.id), "gacha_id": str(g.gacha_set_id), "participant_id": str(g.target_id), "prize_id": str(g.gacha_prize_id), "status": g.status,
                             "granted_at": _iso(g.granted_at), "at": _iso(g.created_at), "draw_id": link(g), "granted_draw_id": gave(g)} for g in grants],
            "deferred_pity_grants": [{"id": str(g.id), "gacha_id": str(g.gacha_set_id), "participant_id": str(g.target_id), "prize_id": str(g.gacha_prize_id), "status": g.status,
                                      "attempts": g.attempts, "granted_at": _iso(g.granted_at), "at": _iso(g.created_at), "draw_id": link(g),
                                      "granted_draw_id": gave(g)} for g in deferred],
            "bonus_uses": [{"gacha_id": str(b.gacha_set_id), "participant_id": str(b.target_id), "at": _iso(b.created_at), "draw_id": link(b)} for b in bonus],
            "distributions": [{"participant_id": str(d.target_id), "gacha_id": str(d.gacha_set_id) if d.gacha_set_id is not None else None,
                               "file_ids": list(d.file_ids or []), "is_downloaded": d.is_downloaded, "downloaded_at": _iso(d.downloaded_at),
                               "at": _iso(d.created_at)} for d in dists],
            # 端末からの取り込みの開始値（#228）。消した景品の数は行き先が無いので出さない
            "target_tallies": [{"gacha_id": str(t.gacha_set_id), "participant_id": str(t.target_id), "paid_rolls": t.paid_rolls,
                                "pt_spent": t.pt_spent, "haipos_used": t.haipos_used, "at": _iso(t.created_at),
                                "prizes": {k: n for k, n in t.prizes.items() if (t.gacha_set_id, k) in own_prizes}} for t in starts],
        }
    return doc


async def import_project(db: AsyncSession, user_id: int, doc: dict, include_participants: bool, include_records: bool) -> dict:
    """書き出したファイルを新しいイベントとして取り込む。全部確かめてから書く（全部か無し）。"""
    from app.schemas.gacha import _validate_pity_rules
    from app.services.gacha_engine import _validate_bundles
    from app.services.listeners import get_or_add_listener, join_project

    if not isinstance(doc, dict) or doc.get("format") != FORMAT or doc.get("version") != VERSION:
        _bad("ガチャボックスのイベントのファイルではありません")
    proj = doc.get("project") or {}
    name = str(proj.get("name") or "").strip()
    if not name or len(name) > 255:
        _bad("イベントの名前がありません")
    tags, gachas = doc.get("tags") or [], doc.get("gachas") or []
    if len(gachas) > settings.IMPORT_MAX_GACHAS:
        _bad("ガチャ数が上限を超えています")
    prizes = [p for g in gachas for p in (g.get("prizes") or [])]
    if len(prizes) > settings.IMPORT_MAX_PRIZES:
        _bad("賞品数が上限を超えています")
    with_people = include_participants or include_records
    participants = (doc.get("participants") or []) if with_people else []
    if with_people and len(participants) > settings.IMPORT_MAX_LISTENERS:
        _bad("メンバー数が上限を超えています")
    records = (doc.get("records") or {}) if include_records else {}
    if include_records and not doc.get("records"):
        _bad("このファイルには回した記録が入っていません")
    if with_people and "participants" not in doc:
        _bad("このファイルには参加者が入っていません")
    if not include_records:
        participants = [t for t in participants if not t.get("is_archived")]

    tag_ids = {str(t.get("id")) for t in tags}
    prize_set = {str(p.get("id")): str(g.get("id")) for g in gachas for p in (g.get("prizes") or [])}
    gacha_ids = {str(g.get("id")) for g in gachas}
    part_ids = {str(t.get("id")) for t in participants}
    # 景品はこの配信者の景品ライブラリの物だけ（別のアカウントのファイルは取り込めない）
    file_ids = {p.get("file_id") for p in prizes if p.get("file_id") is not None}
    file_ids |= {f for t in participants for f in (t.get("common_files") or [])}
    file_ids |= {f for d in records.get("distributions", []) for f in (d.get("file_ids") or [])}
    if file_ids:
        mine = set((await db.scalars(select(File.id).where(File.owner_id == user_id, File.id.in_(file_ids)))).all())
        if file_ids - mine:
            _bad(f"景品ライブラリに無い景品ファイルを指しています（{len(file_ids - mine)} 件）。消した景品か、別のアカウントのファイルです")
    for g in gachas:
        for p in g.get("prizes") or []:
            if p.get("tag_id") is not None and str(p["tag_id"]) not in tag_ids:
                _bad("存在しないレアリティを指す景品があります")
        _validate_bundles(g.get("pt_per_roll"), g.get("bundles"))
        for rule in g.get("pity_rules") or []:
            # ファイルに無いレアリティ・景品（消した物）は取り込みで落とす（#703）。ほかのガチャの景品を指すのは断る
            if any(prize_set.get(str(x), str(g.get("id"))) != str(g.get("id")) for x in rule.get("prize_ids") or []):
                _bad("天井の決まりがほかのガチャの景品を指しています")
    def ref(r, *, prize=True):
        if str(r.get("gacha_id")) not in gacha_ids or str(r.get("participant_id")) not in part_ids:
            _bad("記録が存在しないガチャ・参加者を指しています")
        if prize and prize_set.get(str(r.get("prize_id"))) != str(r.get("gacha_id")):
            _bad("記録が存在しない景品を指しています")
    draw_ids = {str(d.get("id")) for d in records.get("draws", [])}
    for d in records.get("draws", []):
        ref(d, prize=False)
    for r in records.get("rolls", []):
        ref(r)
        if r.get("draw_id") is not None and str(r["draw_id"]) not in draw_ids:
            _bad("記録が存在しない引きを指しています")
    for r in records.get("pity_grants", []) + records.get("deferred_pity_grants", []):
        ref(r)
    for r in records.get("bonus_uses", []):
        ref(r, prize=False)
    # draw_id（#579）・granted_draw_id（#702）の無い前のファイルは今まで通り
    for r in records.get("pity_grants", []) + records.get("deferred_pity_grants", []) + records.get("bonus_uses", []):
        if any(r.get(k) is not None and str(r[k]) not in draw_ids for k in ("draw_id", "granted_draw_id")):
            _bad("記録が存在しない引きを指しています")
    # 取り消した回の印（#701）。印の無い前のファイルは今まで通り
    for k, rows in (("reopened_choice_grants", "pity_grants"), ("reopened_deferred_grants", "deferred_pity_grants")):
        known = {str(g["id"]) for g in records.get(rows, []) if g.get("id") is not None}
        for d in records.get("draws", []):
            v = d.get("void")
            if v is not None and (not isinstance(v, dict) or not isinstance(v.get(k) or [], list) or set(map(str, v.get(k) or [])) - known):
                _bad("取り消した回の記録が存在しない天井の権利を指しています")
    for r in records.get("target_tallies", []):
        ref(r, prize=False)
        counts = r.get("prizes") or {}
        if not isinstance(counts, dict) or any(prize_set.get(str(k)) != str(r.get("gacha_id")) for k in counts):
            _bad("記録が存在しない景品を指しています")
        if any(not isinstance(n, int) or n < 0 for n in (r.get("paid_rolls", 0), r.get("pt_spent", 0), *counts.values())):
            _bad("累計の数が正しくありません")
    for d in records.get("distributions", []):
        if str(d.get("participant_id")) not in part_ids or (d.get("gacha_id") is not None and str(d["gacha_id"]) not in gacha_ids):
            _bad("配布の記録が存在しないガチャ・参加者を指しています")

    project = Project(name=name, description=proj.get("description"), is_public=bool(proj.get("is_public", False)),
                      allow_search=bool(proj.get("allow_search", False)), created_by=user_id, status=ProjectStatus.ACTIVE.value)
    db.add(project)
    await db.flush()

    # レアリティはガチャごと（2026-11-27）。gacha_id の無い古いファイルは、全部のレアリティを各ガチャへ写す
    # （分ける前はどのガチャも同じ一覧を見ていたので、その見え方を保つ）
    from app.services.prize_tag import clone_tags_into_set
    legacy_doc = not any("gacha_id" in t for t in tags)
    tag_by_id = {str(t["id"]): t for t in tags}
    seed = lambda t: dict(key=str(t["id"]), name=t["name"], color=t.get("color"), probability=t.get("probability"), sort_order=t.get("sort_order") or 0)
    for t in tags:
        if (legacy_doc and not gachas) or (not legacy_doc and t.get("gacha_id") is None):
            db.add(PrizeTag(project_id=project.id, name=t["name"], color=t.get("color"), probability=t.get("probability"), sort_order=t.get("sort_order") or 0))
    await db.flush()

    set_map, prize_map = {}, {}
    for g in gachas:
        fields = {k: g.get(k) for k in SET_FIELDS if k in g}
        fields["bundles"] = _validate_bundles(g.get("pt_per_roll"), g.get("bundles"))
        if fields.get("free_roll_count") is None:
            fields["free_roll_count"] = 0
        if fields.get("show_rates") is None:
            fields["show_rates"] = False
        if fields.get("discord_new_only") is None:
            fields["discord_new_only"] = False
        if fields.get("pity_counts_free") is None:
            fields["pity_counts_free"] = False
        # ひな形だけ（記録なし）なら、終えたガチャも回せる形にする
        if not include_records and fields.get("status") == GachaSetStatus.DISTRIBUTED.value:
            fields["status"] = GachaSetStatus.ACTIVE.value
        s = GachaSet(project_id=project.id, **fields)
        if include_records:
            s.distributed_at = _dt(g.get("distributed_at"))
        db.add(s)
        await db.flush()
        set_map[str(g["id"])] = s.id
        own = tags if legacy_doc else [t for t in tags if str(t.get("gacha_id")) == str(g["id"])]
        used = {str(p["tag_id"]) for p in g.get("prizes") or [] if p.get("tag_id") is not None}
        used |= {str(x) for r in g.get("pity_rules") or [] for x in (r.get("tag_ids") or [])}
        own_ids = {str(t["id"]) for t in own}
        tag_map = await clone_tags_into_set(db, project.id, s.id, [seed(t) for t in own] + [seed(tag_by_id[x]) for x in sorted(used - own_ids) if x in tag_by_id])
        for p in g.get("prizes") or []:
            np = GachaPrize(gacha_set_id=s.id, file_id=p.get("file_id"), tag_id=tag_map.get(str(p["tag_id"])) if p.get("tag_id") is not None else None,
                            **{k: p.get(k) for k in PRIZE_FIELDS if p.get(k) is not None})
            db.add(np)
            await db.flush()
            prize_map[str(p["id"])] = np.id
        if g.get("pity_rules"):
            rules = []
            for rule in copy.deepcopy(g["pity_rules"]):
                _remap_rule_refs(rule, tag_map, prize_map)
                ui = rule.get("ui")
                if isinstance(ui, dict) and ui.get("tag_id") is not None and str(ui["tag_id"]) in tag_map:
                    ui["tag_id"] = tag_map[str(ui["tag_id"])]
                if isinstance(ui, dict) and ui.get("prize_id") is not None and str(ui["prize_id"]) in prize_map:
                    ui["prize_id"] = prize_map[str(ui["prize_id"])]
                rules.append(rule)
            try:
                _validate_pity_rules(rules)
            except ValueError as e:
                _bad(f"天井の決まりが正しくありません: {e}")
            s.pity_rules = rules

    # 参加者: 同じ名前の人は共通の名簿の人。アーカイブ済みの参加（記録を入れるときだけ来る）は名簿を作らずアーカイブで再現
    part_map = {}
    for t in participants:
        if t.get("is_archived"):
            nt = Target(project_id=project.id, name=t["name"], dl_token=Target.generate_dl_token(), is_archived=True,
                        archived_name=t["name"], common_files=list(t.get("common_files") or []))
            lis = await db.scalar(select(Listener).where(Listener.owner_id == user_id, Listener.name_key == name_key(t["name"])).order_by(Listener.is_archived, Listener.id))
            nt.listener_id = lis.id if lis is not None else None
            db.add(nt)
            await db.flush()
        else:
            lis = await get_or_add_listener(db, user_id, t["name"])
            nt = await join_project(db, project.id, lis)
            if t.get("common_files"):
                nt.common_files = sorted(set(nt.common_files or []) | set(t["common_files"]))
        part_map[str(t["id"])] = nt.id

    if include_records:
        dmap = {}
        for d in records.get("draws", []):
            # 取り消した回は取り消した回のまま入れる（#607）。voided_at の無い前のファイルは今まで通り
            nd = GachaDraw(gacha_set_id=set_map[str(d["gacha_id"])], target_id=part_map[str(d["participant_id"])], kind=d.get("kind"),
                           created_at=_dt(d["at"]) if d.get("at") else datetime.now(timezone.utc), voided_at=_dt(d.get("voided_at")))
            db.add(nd)
            await db.flush()
            dmap[str(d["id"])] = nd.id
        # 引きのある行は 1 回の引き 1 行の新しい形で、引きの無い古い行はそのまま 1 連 1 行で入れる（2026-11-22）
        from app.services import roll_store
        by_draw: dict = {}
        for r in records.get("rolls", []):
            nd_id = dmap.get(str(r["draw_id"])) if r.get("draw_id") is not None else None
            row = dict(gacha_prize_id=prize_map[str(r["prize_id"])], roll_number=r["roll_number"], is_pity=bool(r.get("is_pity")),
                       is_free_draw=bool(r.get("is_free_draw")), is_comp=bool(r.get("is_comp")), pt_spent=r.get("pt_spent") or 0)
            if nd_id is None:
                # 引きの無い古い行は置き換えの印を持たない（gacha_rolls に列が無い）
                db.add(GachaRoll(gacha_set_id=set_map[str(r["gacha_id"])], target_id=part_map[str(r["participant_id"])],
                                 draw_id=None, rolled_at=_dt(r.get("at")), **row))
            else:
                by_draw.setdefault(nd_id, []).append(dict(row, is_swap=bool(r.get("is_swap"))))
        if by_draw:
            ndraws = {d.id: d for d in (await db.scalars(select(GachaDraw).where(GachaDraw.id.in_(list(by_draw))))).all()}
            for nd_id, rows in by_draw.items():
                d = ndraws[nd_id]
                rows.sort(key=lambda x: x["roll_number"])
                await roll_store.write_draw(db, gacha_set_id=d.gacha_set_id, target_id=d.target_id, rolls=rows, draw=d)
        drew = lambda r, k="draw_id": dmap[str(r[k])] if r.get(k) is not None else None
        new_grant: dict = {}
        for g in records.get("pity_grants", []):
            x = GachaPityGrant(gacha_set_id=set_map[str(g["gacha_id"])], target_id=part_map[str(g["participant_id"])], gacha_prize_id=prize_map[str(g["prize_id"])],
                               status=g.get("status") or "pending", granted_at=_dt(g.get("granted_at")), created_at=_dt(g.get("at")), draw_id=drew(g),
                               granted_draw_id=drew(g, "granted_draw_id"))
            db.add(x)
            new_grant[("c", str(g.get("id")))] = x
        # 持ち越しはガチャ×参加×景品、配ポスの使用はガチャ×参加で 1 行。まとめたメンバーの参加が同じ参加に
        # まとまると重なるので、ファイルの順で先の行だけを入れる（#578）
        seen: dict = {}
        for g in records.get("deferred_pity_grants", []):
            key = (set_map[str(g["gacha_id"])], part_map[str(g["participant_id"])], prize_map[str(g["prize_id"])])
            if key in seen:
                new_grant[("d", str(g.get("id")))] = seen[key]  # 取り消しの印は先の行を指す
                continue
            x = DeferredPityGrant(gacha_set_id=key[0], target_id=key[1], gacha_prize_id=key[2],
                                  status=g.get("status") or "pending", attempts=g.get("attempts") or 0, granted_at=_dt(g.get("granted_at")), draw_id=drew(g),
                                  granted_draw_id=drew(g, "granted_draw_id"))
            if g.get("at"):
                x.created_at = _dt(g["at"])
            db.add(x)
            seen[key] = new_grant[("d", str(g.get("id")))] = x
        await db.flush()
        # 取り消した回の印から、戻す時に読む取り消しの記録を新しい id で作る（#701）
        for d in records.get("draws", []):
            v = d.get("void")
            if v is not None:
                ids = lambda k, c: list(dict.fromkeys(new_grant[(c, str(i))].id for i in v.get(k) or []))
                lg = GachaDrawLog(project_id=project.id, draw_id=dmap[str(d["id"])], target_id=part_map[str(d["participant_id"])], action="void",
                                  detail={"haipos": bool(v.get("haipos")), "reopened_choice_grants": ids("reopened_choice_grants", "c"),
                                          "reopened_deferred_grants": ids("reopened_deferred_grants", "d")})
                if d.get("voided_at"):
                    lg.created_at = _dt(d["voided_at"])
                db.add(lg)
        seen = set()
        for b in records.get("bonus_uses", []):
            key = (set_map[str(b["gacha_id"])], part_map[str(b["participant_id"])])
            if key in seen:
                continue
            seen.add(key)
            x = DistributionBonusUse(gacha_set_id=key[0], target_id=key[1], draw_id=drew(b))
            if b.get("at"):
                x.created_at = _dt(b["at"])
            db.add(x)
        # 開始値（#228）。無い前の書き出しは今まで通り。同じ参加にまとまる人は足し合わせる
        starts: dict = {}
        for t in records.get("target_tallies", []):
            key = (set_map[str(t["gacha_id"])], part_map[str(t["participant_id"])])
            row = starts.get(key)
            if row is None:
                row = starts[key] = GachaTargetTally(gacha_set_id=key[0], target_id=key[1], paid_rolls=0, pt_spent=0, haipos_used=False, prizes={})
                if t.get("at"):
                    row.created_at = _dt(t["at"])
            row.paid_rolls += t.get("paid_rolls", 0)
            row.pt_spent += t.get("pt_spent", 0)
            row.haipos_used = row.haipos_used or bool(t.get("haipos_used"))
            row.prizes = dict(Counter(row.prizes) + Counter({str(prize_map[str(k)]): n for k, n in (t.get("prizes") or {}).items()}))
        db.add_all(starts.values())
        # 配布の記録は参加×イベントで 1 行。同じ参加にまとまる人は 1 行にまとめる（#605）。
        # ファイルは足し合わせ（重なりは 1 つ）、受け取り済みはどちらかが受け取り済みなら受け取り済み（日時はファイルの順で先の行）
        dists: dict = {}
        for d in records.get("distributions", []):
            tid = part_map[str(d["participant_id"])]
            row = dists.get(tid)
            if row is None:
                dists[tid] = Distribution(project_id=project.id, target_id=tid,
                                          gacha_set_id=set_map.get(str(d["gacha_id"])) if d.get("gacha_id") is not None else None,
                                          download_token=secrets.token_urlsafe(32), file_ids=list(d.get("file_ids") or []),
                                          is_downloaded=bool(d.get("is_downloaded")), downloaded_at=_dt(d.get("downloaded_at")))
                continue
            row.file_ids = row.file_ids + [f for f in dict.fromkeys(d.get("file_ids") or []) if f not in row.file_ids]
            if d.get("is_downloaded") and not row.is_downloaded:
                row.is_downloaded = True
                row.downloaded_at = _dt(d.get("downloaded_at"))
        db.add_all(dists.values())

    await db.commit()
    return {"project_id": project.id, "gachas": len(set_map), "prizes": len(prize_map), "tags": len(tags),
            "participants": len(part_map), "rolls": len(records.get("rolls", [])) if include_records else 0}
