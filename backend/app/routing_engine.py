import json
from typing import Any
from uuid import uuid4
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (
    Complaint,
    ComplaintAssignment,
    ComplaintCategory,
    Organization,
    RoutingDecision,
    RoutingRule,
)


def evaluate_routing(
    db: Session,
    category_id: str | None,
    subcategory_id: str | None,
    region_id: str | None,
    district_id: str | None,
    secondary_category_codes: list[str] | None = None,
) -> dict[str, Any]:
    """
    Evaluate active routing rules in strict 6-tier priority:
      1. Exact subcategory + region + district
      2. Category + region + district
      3. Subcategory + region
      4. Category + region
      5. Central organization fallback (no region/district restriction)
      6. NEEDS_ORGANIZATION_REVIEW
    Never selects an inactive organization.
    """
    rules = db.scalars(
        select(RoutingRule).where(RoutingRule.is_active == True).order_by(RoutingRule.priority_order)
    ).all()
    active_orgs = {
        o.id: o
        for o in db.scalars(select(Organization).where(Organization.is_active == True)).all()
    }

    def match_tier(r: RoutingRule) -> int | None:
        if r.primary_organization_id not in active_orgs:
            return None
        if subcategory_id and r.subcategory_id == subcategory_id and region_id and r.region_id == region_id and district_id and r.district_id == district_id:
            return 1
        if category_id and r.category_id == category_id and not r.subcategory_id and region_id and r.region_id == region_id and district_id and r.district_id == district_id:
            return 2
        if subcategory_id and r.subcategory_id == subcategory_id and region_id and r.region_id == region_id and not r.district_id:
            return 3
        if category_id and r.category_id == category_id and not r.subcategory_id and region_id and r.region_id == region_id and not r.district_id:
            return 4
        # Central fallback rules
        if subcategory_id and r.subcategory_id == subcategory_id and not r.region_id and not r.district_id:
            return 5
        if category_id and r.category_id == category_id and not r.subcategory_id and not r.region_id and not r.district_id:
            return 5
        if not r.category_id and not r.subcategory_id and region_id and r.region_id == region_id and not r.district_id:
            return 5
        return None

    best: tuple[int, int, RoutingRule] | None = None
    for r in rules:
        tier = match_tier(r)
        if tier is not None:
            candidate = (tier, r.priority_order, r)
            if best is None or candidate[:2] < best[:2]:
                best = candidate

    secondary_ids: list[str] = []
    if best:
        tier, _, rule = best
        primary_org = active_orgs[rule.primary_organization_id]
        try:
            for sid in json.loads(rule.secondary_organization_ids or "[]"):
                if sid in active_orgs and sid != primary_org.id and sid not in secondary_ids:
                    secondary_ids.append(sid)
        except Exception:
            pass

        # Support multi-issue complaints: resolve secondary organizations for additional detected categories
        if secondary_category_codes:
            for sec_code in secondary_category_codes:
                sec_cat = db.scalar(select(ComplaintCategory).where(ComplaintCategory.code == sec_code))
                if not sec_cat:
                    continue
                for r in rules:
                    if r.primary_organization_id in active_orgs and r.category_id == sec_cat.id:
                        if r.primary_organization_id != primary_org.id and r.primary_organization_id not in secondary_ids:
                            secondary_ids.append(r.primary_organization_id)
                            break

        tier_labels = {
            1: "1-daraja: Aniq subkategoriya + viloyat + tuman qoidasi",
            2: "2-daraja: Kategoriya + viloyat + tuman qoidasi",
            3: "3-daraja: Subkategoriya + viloyat qoidasi",
            4: "4-daraja: Kategoriya + viloyat qoidasi",
            5: "5-daraja: Markaziy / zaxira tashkilot qoidasi",
        }
        return {
            "routing_status": "ROUTED",
            "assignment_status": "AI_RECOMMENDED",
            "rule_id": rule.id,
            "rule_name": rule.name,
            "tier": tier,
            "primary_organization_id": primary_org.id,
            "primary_organization_name": primary_org.official_name,
            "responsible_department": primary_org.responsible_department,
            "secondary_organization_ids": secondary_ids,
            "confidence": round(max(0.7, 1.0 - (tier - 1) * 0.06), 2),
            "explanation": f"{tier_labels.get(tier, '')} — '{rule.name}' qoidasi asosida '{primary_org.short_name}' tanlandi.",
        }

    return {
        "routing_status": "NEEDS_ORGANIZATION_REVIEW",
        "assignment_status": "UNASSIGNED",
        "rule_id": None,
        "rule_name": None,
        "tier": 6,
        "primary_organization_id": None,
        "primary_organization_name": None,
        "responsible_department": "",
        "secondary_organization_ids": [],
        "confidence": 0.0,
        "explanation": (
            "Tasdiqlangan faol yo‘naltirish qoidasi topilmadi (NEEDS_ORGANIZATION_REVIEW). "
            "Hududiy menejer mas’ul tashkilotni qo‘lda tanlashi kerak."
        ),
    }


def apply_routing_to_complaint(
    db: Session,
    complaint: Complaint,
    routing_result: dict[str, Any],
    actor_id: str | None = None,
    method: str = "RULE_ENGINE",
) -> RoutingDecision:
    complaint.primary_organization_id = routing_result.get("primary_organization_id")
    complaint.secondary_organization_ids = json.dumps(routing_result.get("secondary_organization_ids", []))
    complaint.responsible_department = routing_result.get("responsible_department", "")
    complaint.routing_status = routing_result["routing_status"]
    complaint.assignment_status = routing_result["assignment_status"]

    decision = RoutingDecision(
        id=str(uuid4()),
        complaint_id=complaint.id,
        rule_id=routing_result.get("rule_id"),
        primary_organization_id=routing_result.get("primary_organization_id"),
        secondary_organization_ids=complaint.secondary_organization_ids,
        assignment_method=method,
        routing_status=routing_result["routing_status"],
        confidence=float(routing_result.get("confidence", 0.0)),
        explanation=routing_result.get("explanation", ""),
        decided_by=actor_id,
    )
    db.add(decision)

    if routing_result.get("primary_organization_id"):
        db.add(
            ComplaintAssignment(
                id=str(uuid4()),
                complaint_id=complaint.id,
                organization_id=routing_result["primary_organization_id"],
                role_type="PRIMARY",
                assigned_by=actor_id,
                method=method,
            )
        )
    for sec_id in routing_result.get("secondary_organization_ids", []):
        db.add(
            ComplaintAssignment(
                id=str(uuid4()),
                complaint_id=complaint.id,
                organization_id=sec_id,
                role_type="SECONDARY",
                assigned_by=actor_id,
                method=method,
            )
        )
    return decision
