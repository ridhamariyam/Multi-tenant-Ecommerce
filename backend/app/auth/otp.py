"""Phone OTP sent and checked by the server, so every SMS can be metered first.

Providers (OTP_PROVIDER):
- "msg91": MSG91's OTP API (MSG91_AUTH_KEY, MSG91_OTP_TEMPLATE_ID). MSG91
  generates, sends and checks the code.
- "mock": development and tests only (production refuses to start with it):
  nothing is sent and the code is OTP_MOCK_CODE.
Unset: "msg91" when MSG91_AUTH_KEY and MSG91_OTP_TEMPLATE_ID are set, else no OTP.
"""

from __future__ import annotations

from typing import Protocol

import httpx

from app.core.config import get_settings
from app.core.error_codes import AuthErrorCode
from app.core.exceptions import ServiceUnavailableError

MSG91_OTP_URL = "https://control.msg91.com/api/v5/otp"
UNAVAILABLE = "Could not send the code right now. Try again shortly, or sign in another way."


class OtpProvider(Protocol):
    name: str

    async def send(self, phone: str) -> None: ...

    async def verify(self, phone: str, code: str) -> bool: ...


class MockOtp:
    name = "mock"

    async def send(self, phone: str) -> None:
        return None

    async def verify(self, phone: str, code: str) -> bool:
        return code == get_settings().otp_mock_code


class Msg91Otp:
    name = "msg91"

    def __init__(self, auth_key: str, template_id: str, timeout: float) -> None:
        self.auth_key, self.template_id, self.timeout = auth_key, template_id, timeout

    @staticmethod
    def _mobile(phone: str) -> str:
        return phone.lstrip("+")  # E.164 without the plus, as MSG91 expects

    async def _request(self, method: str, url: str, params: dict) -> dict:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.request(method, url, params=params, headers={"authkey": self.auth_key})
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ServiceUnavailableError(UNAVAILABLE, error_code=AuthErrorCode.OTP_PROVIDER_UNAVAILABLE) from exc
        if response.status_code >= 500 or not isinstance(payload, dict):
            raise ServiceUnavailableError(UNAVAILABLE, error_code=AuthErrorCode.OTP_PROVIDER_UNAVAILABLE)
        return payload

    async def send(self, phone: str) -> None:
        payload = await self._request("POST", MSG91_OTP_URL, {"template_id": self.template_id, "mobile": self._mobile(phone)})
        if str(payload.get("type", "")).lower() != "success":
            raise ServiceUnavailableError(UNAVAILABLE, error_code=AuthErrorCode.OTP_PROVIDER_UNAVAILABLE)

    async def verify(self, phone: str, code: str) -> bool:
        payload = await self._request("GET", f"{MSG91_OTP_URL}/verify", {"otp": code, "mobile": self._mobile(phone)})
        return str(payload.get("type", "")).lower() == "success"


def get_otp_provider() -> OtpProvider | None:
    settings = get_settings()
    choice = settings.otp_provider
    if choice is None and settings.msg91_auth_key and settings.msg91_otp_template_id:
        choice = "msg91"
    if choice == "mock" and not settings.is_production:
        return MockOtp()
    if choice == "msg91" and settings.msg91_auth_key and settings.msg91_otp_template_id:
        return Msg91Otp(settings.msg91_auth_key, settings.msg91_otp_template_id, settings.msg91_timeout_seconds)
    return None
