"""A small async client for the integration API.

It sends the token, decodes JSON and turns every failure into `ApiError`,
carrying the API's error code, message and request ID. The token never
appears in an error message.
"""

import os
from dataclasses import dataclass, field
from typing import Any

import httpx2

API_PREFIX = "/api/v1"
ENV_API_URL = "TIMESHEETS_API_URL"
ENV_API_TOKEN = "TIMESHEETS_API_TOKEN"
DEFAULT_API_URL = "http://localhost:8000"
TIMEOUT_SECONDS = 10.0

MESSAGE_MISSING_TOKEN = (
    f"Set {ENV_API_TOKEN} to your API token (user menu, API token page)."
)
MESSAGE_UNREACHABLE = "Cannot reach the API at {url}: {reason}."
MESSAGE_NOT_JSON = "The API answered {status} without a JSON body."


class ConfigurationError(Exception):
    """A required setting is missing."""


@dataclass
class ApiError(Exception):
    """A failed API call, as the API's error body describes it."""

    status: int
    code: str
    message: str
    fields: dict[str, Any] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)
    request_id: str | None = None

    def __str__(self) -> str:
        return f"{self.status} {self.code}: {self.message}"


@dataclass(frozen=True)
class Settings:
    api_url: str
    api_token: str

    @classmethod
    def from_environment(cls) -> "Settings":
        token = os.environ.get(ENV_API_TOKEN, "").strip()
        if not token:
            raise ConfigurationError(MESSAGE_MISSING_TOKEN)
        url = os.environ.get(ENV_API_URL, "").strip() or DEFAULT_API_URL
        return cls(api_url=url.rstrip("/"), api_token=token)


class ApiClient:
    """Calls `/api/v1/` as one user."""

    def __init__(
        self, settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        self._api_url = settings.api_url
        self._http = httpx2.AsyncClient(
            base_url=settings.api_url + API_PREFIX,
            headers={
                "Authorization": f"Token {settings.api_token}",
                "Accept": "application/json",
            },
            timeout=TIMEOUT_SECONDS,
            transport=transport,
        )

    async def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return await self._send("GET", path, params=_drop_none(params or {}))

    async def post(self, path: str, body: dict[str, Any] | None = None) -> Any:
        return await self._send("POST", path, json=body or {})

    async def put(self, path: str, body: dict[str, Any]) -> Any:
        return await self._send("PUT", path, json=body)

    async def close(self) -> None:
        await self._http.aclose()

    async def _send(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = await self._http.request(method, path, **kwargs)
        except httpx2.RequestError as error:
            raise ApiError(
                status=0,
                code="unreachable",
                message=MESSAGE_UNREACHABLE.format(
                    url=self._api_url, reason=type(error).__name__
                ),
            ) from error
        try:
            body = response.json()
        except ValueError:
            body = None
        if response.is_success and body is not None:
            return body
        raise _build_error(response, body)


def _build_error(response: httpx2.Response, body: Any) -> ApiError:
    request_id = response.headers.get("X-Request-ID")
    error = body.get("error") if isinstance(body, dict) else None
    if not isinstance(error, dict):
        return ApiError(
            status=response.status_code,
            code="unexpected_response",
            message=MESSAGE_NOT_JSON.format(status=response.status_code),
            request_id=request_id,
        )
    return ApiError(
        status=response.status_code,
        code=error.get("code", "error"),
        message=error.get("message", ""),
        fields=error.get("fields") or {},
        details=error.get("details") or {},
        request_id=error.get("request_id") or request_id,
    )


def _drop_none(params: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in params.items() if value is not None}
