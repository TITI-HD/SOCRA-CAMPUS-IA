import hashlib
import secrets
import xml.etree.ElementTree as ET
from urllib.parse import urlencode, quote

import httpx

from ..config import settings


class BigBlueButtonError(RuntimeError):
    pass


def _checksum(method: str, query_string: str, secret: str) -> str:
    return hashlib.sha1(f"{method}{query_string}{secret}".encode("utf-8")).hexdigest()


class BigBlueButtonClient:
    def __init__(self, base_url: str | None = None, shared_secret: str | None = None):
        self.base_url = (base_url or settings.bbb_base_url).rstrip("/")
        self.shared_secret = shared_secret if shared_secret is not None else settings.bbb_shared_secret

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.shared_secret)

    def _api_url(self, method: str, params: list[tuple[str, str]]) -> str:
        if not self.configured:
            raise BigBlueButtonError("BigBlueButton n'est pas configuré. Renseignez BBB_BASE_URL et BBB_SHARED_SECRET.")
        query = urlencode(params, quote_via=quote)
        checksum = _checksum(method, query, self.shared_secret)
        return f"{self.base_url}/bigbluebutton/api/{method}?{query}&checksum={checksum}"

    def _request_xml(self, method: str, params: list[tuple[str, str]]) -> ET.Element:
        url = self._api_url(method, params)
        try:
            response = httpx.get(url, timeout=25.0, follow_redirects=True)
            response.raise_for_status()
            root = ET.fromstring(response.text)
        except (httpx.HTTPError, ET.ParseError) as exc:
            raise BigBlueButtonError(f"Échec de communication avec BigBlueButton : {exc}") from exc
        code = root.findtext("returncode", default="")
        if code != "SUCCESS":
            detail = root.findtext("message", default="Réponse BBB sans détail")
            raise BigBlueButtonError(f"BigBlueButton a refusé l'opération : {detail}")
        return root

    def create_meeting(self, title: str, meeting_id: str, duration: int) -> dict:
        attendee_pw = secrets.token_urlsafe(12)
        moderator_pw = secrets.token_urlsafe(12)
        self._request_xml("create", [
            ("name", title[:64]),
            ("meetingID", meeting_id),
            ("attendeePW", attendee_pw),
            ("moderatorPW", moderator_pw),
            ("duration", str(duration)),
            ("record", "false"),
        ])
        return {"meeting_id": meeting_id, "attendee_password": attendee_pw, "moderator_password": moderator_pw}

    def join_url(self, meeting_id: str, full_name: str, role: str, password: str) -> str:
        params = [
            ("fullName", full_name),
            ("meetingID", meeting_id),
            ("password", password),
            ("role", role),
        ]
        return self._api_url("join", params)
