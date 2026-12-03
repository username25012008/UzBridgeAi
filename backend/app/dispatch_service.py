from datetime import datetime, timezone
from typing import Any
from uuid import uuid4
import requests
from sqlalchemy.orm import Session

from .config import settings
from .models import Complaint, ComplaintDispatch, Organization, User


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class DispatchAdapter:
    system_name: str = "NONE"

    def is_configured(self) -> bool:
        return False

    def send(self, complaint: Complaint, org: Organization | None) -> dict[str, Any]:
        raise NotImplementedError


class EdoIjroAdapter(DispatchAdapter):
    system_name = "EDO_IJRO_UZ"

    def is_configured(self) -> bool:
        return bool(settings.edo_ijro_api_url and settings.edo_ijro_api_token)

    def send(self, complaint: Complaint, org: Organization | None) -> dict[str, Any]:
        if not self.is_configured():
            return {
                "transmission_status": "READY_FOR_DISPATCH",
                "external_registration_number": "",
                "response_payload": "EDO.IJRO.UZ tashqi integratsiyasi sozlanmagan. PDF yuklab olib qo‘lda yuborish tayyor.",
                "error_details": "",
            }
        try:
            res = requests.post(
                settings.edo_ijro_api_url,
                headers={"Authorization": f"Bearer {settings.edo_ijro_api_token}"},
                json={
                    "complaint_number": complaint.complaint_number,
                    "title": complaint.title,
                    "organization_code": org.code if org else "",
                },
                timeout=10,
            )
            res.raise_for_status()
            body = res.json()
            return {
                "transmission_status": "DISPATCHED",
                "external_registration_number": body.get("registration_number", ""),
                "response_payload": str(body),
                "error_details": "",
            }
        except Exception as exc:
            return {
                "transmission_status": "DISPATCH_FAILED",
                "external_registration_number": "",
                "response_payload": "",
                "error_details": str(exc),
            }


class CabinetPm2Adapter(DispatchAdapter):
    system_name = "CABINET_PM2"

    def is_configured(self) -> bool:
        return bool(settings.cabinet_pm2_api_url and settings.cabinet_pm2_api_token)

    def send(self, complaint: Complaint, org: Organization | None) -> dict[str, Any]:
        if not self.is_configured():
            return {
                "transmission_status": "READY_FOR_DISPATCH",
                "external_registration_number": "",
                "response_payload": "cabinetpm2.gov.uz tashqi integratsiyasi sozlanmagan. Hujjat yuborishga tayyor.",
                "error_details": "",
            }
        try:
            res = requests.post(
                settings.cabinet_pm2_api_url,
                headers={"Authorization": f"Bearer {settings.cabinet_pm2_api_token}"},
                json={
                    "complaint_number": complaint.complaint_number,
                    "title": complaint.title,
                    "organization_code": org.code if org else "",
                },
                timeout=10,
            )
            res.raise_for_status()
            body = res.json()
            return {
                "transmission_status": "DISPATCHED",
                "external_registration_number": body.get("registration_number", ""),
                "response_payload": str(body),
                "error_details": "",
            }
        except Exception as exc:
            return {
                "transmission_status": "DISPATCH_FAILED",
                "external_registration_number": "",
                "response_payload": "",
                "error_details": str(exc),
            }


def get_adapter(system_name: str) -> DispatchAdapter:
    if system_name == "EDO_IJRO_UZ":
        return EdoIjroAdapter()
    if system_name == "CABINET_PM2":
        return CabinetPm2Adapter()
    return EdoIjroAdapter()


def execute_dispatch(
    db: Session,
    complaint: Complaint,
    org: Organization | None,
    destination_system: str = "EDO_IJRO_UZ",
    actor: User | None = None,
    mode: str = "prepare",
    manual_registration_number: str = "",
) -> ComplaintDispatch:
    now = utcnow()
    if mode == "manual_confirm":
        if not manual_registration_number.strip():
            raise ValueError("Qo‘lda yuborishni tasdiqlash uchun tashqi ro‘yxatga olish raqami majburiy")
        dispatch = ComplaintDispatch(
            id=str(uuid4()),
            complaint_id=complaint.id,
            organization_id=org.id if org else None,
            destination_system=destination_system,
            external_registration_number=manual_registration_number.strip(),
            transmission_status="DISPATCHED",
            dispatched_by=actor.id if actor else None,
            dispatched_at=now,
            response_payload="Vakolatli foydalanuvchi tomonidan qo‘lda yuborilganligi tasdiqlandi.",
            created_at=now,
        )
        complaint.dispatch_status = "DISPATCHED"
        complaint.status = "Tashkilotga yuborildi"
        db.add(dispatch)
        return dispatch

    adapter = get_adapter(destination_system)
    result = adapter.send(complaint, org)
    status = result["transmission_status"]
    dispatch = ComplaintDispatch(
        id=str(uuid4()),
        complaint_id=complaint.id,
        organization_id=org.id if org else None,
        destination_system=destination_system if adapter.is_configured() else "MANUAL_PDF_EXPORT",
        external_registration_number=result.get("external_registration_number", ""),
        transmission_status=status,
        dispatched_by=actor.id if actor else None,
        dispatched_at=now if status == "DISPATCHED" else None,
        response_payload=result.get("response_payload", ""),
        error_details=result.get("error_details", ""),
        created_at=now,
    )
    complaint.dispatch_status = status
    if status == "DISPATCHED":
        complaint.status = "Tashkilotga yuborildi"
    db.add(dispatch)
    return dispatch
