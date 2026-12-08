"""REST client for Companion pairing and typed control endpoints."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

from aiohttp import ClientError, ClientResponse, ClientSession, WSMsgType

from .const import (
    API_PATH_PAIR_CHALLENGE,
    API_PATH_PAIR_CLAIM,
    API_PATH_RECOVER_BEARER,
    API_PATH_AUDIO_MUTE,
    API_PATH_AUDIO_UNMUTE,
    API_PATH_CALL_ANSWER,
    API_PATH_CALL_HANGUP,
    API_PATH_AUTH_STATUS,
    API_PATH_CLIP_RING,
    API_PATH_ENTRYPOINT_UNLOCK,
    API_PATH_SYSTEM_REBOOT,
    API_PATH_SYSTEM_SERVICE_RESTART,
    API_PATH_SNAPSHOT_LATEST,
    API_PATH_SNAPSHOT_RING,
    API_PATH_UPDATE_INSTALL,
    API_PATH_VOICEMAIL_DISABLE,
    API_PATH_VOICEMAIL_ENABLE,
    API_PATH_WIFI_POWER_SAVE_DISABLE,
    API_PATH_WIFI_POWER_SAVE_ENABLE,
    API_PATH_WEBRTC_WS,
)

_LOGGER = logging.getLogger(__name__)


class CompanionApiError(Exception):
    """Raised when a Companion REST request fails."""

    def __init__(self, message: str, code: str = "cannot_connect") -> None:
        super().__init__(message)
        self.code = code


class CompanionConnectionError(CompanionApiError):
    """Raised when the Companion could not be reached or the connection broke."""


class CompanionAuthError(CompanionApiError):
    """Raised when a Companion request is unauthorized."""


@dataclass
class _WebRTCSession:
    websocket: Any
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    closing: bool = False
    # Set for a trickling session only. Companion can then send candidates at any
    # moment, so one task reads the socket and hands responses to the request
    # waiting in pending. Any other session reads its one response in the request.
    on_candidate: Callable[[dict[str, Any]], None] | None = None
    on_source_failed: Callable[[str], None] | None = None
    reader: asyncio.Task[None] | None = None
    pending: asyncio.Future[Any] | None = None


class CompanionApiClient:
    """REST operations that are not available through the WebSocket protocol."""

    def __init__(
        self,
        session: ClientSession,
        base_url: str,
        access_token: str = "",
    ) -> None:
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._access_token = access_token.strip()
        self._webrtc_sessions: dict[str, _WebRTCSession] = {}

    @property
    def access_token(self) -> str:
        """Return the active bearer token."""
        return self._access_token

    @property
    def session(self) -> ClientSession:
        """Return the shared Home Assistant HTTP session."""
        return self._session

    @property
    def base_url(self) -> str:
        """Return the current Companion base URL."""
        return self._base_url

    def update_base_url(self, base_url: str) -> None:
        """Use a newly discovered Companion endpoint."""
        self._base_url = base_url.rstrip("/")

    async def async_get_pairing_status(self) -> dict[str, Any]:
        """Return the Companion's public, non-secret pairing state."""
        return await self._async_request("GET", API_PATH_AUTH_STATUS, auth=False)

    async def async_pair_challenge(self) -> dict[str, Any]:
        return await self._async_request("POST", API_PATH_PAIR_CHALLENGE, auth=False)

    async def async_pair_claim(self, *, challenge_id: str, claim_code: str) -> dict[str, Any]:
        payload = await self._async_request(
            "POST",
            API_PATH_PAIR_CLAIM,
            auth=False,
            json_body={
                "challenge_id": challenge_id,
                "claim_code": claim_code,
            },
        )
        access_token = str(payload.get("access_token", "")).strip()
        if not access_token:
            raise CompanionApiError("pair claim response did not contain an access token")
        self._access_token = access_token
        return payload

    async def async_recover_bearer(self, repair_code: str) -> dict[str, Any]:
        """Exchange an owner-issued repair code for a replacement bearer token."""
        payload = await self._async_request(
            "POST", API_PATH_RECOVER_BEARER, auth=False, json_body={"repair_code": repair_code}
        )
        access_token = str(payload.get("access_token", "")).strip()
        if not access_token:
            raise CompanionApiError("bearer recovery response did not contain an access token")
        self._access_token = access_token
        return payload

    async def async_unlock_entrypoint(self, entrypoint_id: str) -> dict[str, Any]:
        return await self._async_request(
            "POST", API_PATH_ENTRYPOINT_UNLOCK.format(entrypoint_id=quote(entrypoint_id, safe="")), auth=True
        )

    async def async_call_answer(self) -> dict[str, Any]:
        """Answer the call currently ringing on Companion."""
        return await self._async_request("POST", API_PATH_CALL_ANSWER, auth=True)

    async def async_call_hangup(self) -> dict[str, Any]:
        """End the active call. Safe to call when no call is up."""
        return await self._async_request("POST", API_PATH_CALL_HANGUP, auth=True)

    async def async_set_muted(self, muted: bool) -> dict[str, Any]:
        return await self._async_request("POST", API_PATH_AUDIO_MUTE if muted else API_PATH_AUDIO_UNMUTE, auth=True)

    async def async_set_voicemail_enabled(self, enabled: bool) -> dict[str, Any]:
        return await self._async_request(
            "POST", API_PATH_VOICEMAIL_ENABLE if enabled else API_PATH_VOICEMAIL_DISABLE, auth=True
        )

    async def async_set_wifi_power_save(self, enabled: bool) -> dict[str, Any]:
        return await self._async_request(
            "POST", API_PATH_WIFI_POWER_SAVE_ENABLE if enabled else API_PATH_WIFI_POWER_SAVE_DISABLE, auth=True
        )

    async def async_install_update(self) -> dict[str, Any]:
        return await self._async_request("POST", API_PATH_UPDATE_INSTALL, auth=True)

    async def async_reboot(self) -> dict[str, Any]:
        return await self._async_request("POST", API_PATH_SYSTEM_REBOOT, auth=True)

    async def async_restart_service(self, service: str) -> dict[str, Any]:
        return await self._async_request(
            "POST", API_PATH_SYSTEM_SERVICE_RESTART.format(service=quote(service, safe="")), auth=True
        )

    async def async_webrtc_offer(
        self,
        *,
        entrypoint_id: str,
        offer_sdp: str,
        session_id: str,
        origin: str,
        ice_servers: list[dict[str, Any]] | None = None,
        on_candidate: Callable[[dict[str, Any]], None] | None = None,
        on_source_failed: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """Open a session-scoped WebRTC signaling socket and submit its offer.

        on_candidate asks Companion to trickle: the answer comes at once, before the
        stream starts, and each local candidate is passed to on_candidate, possibly
        before the answer. on_source_failed gets the reason if the stream then does
        not start.
        """
        if not self._access_token:
            raise CompanionAuthError("an access token is required")
        if session_id in self._webrtc_sessions:
            raise CompanionApiError("WebRTC session already exists")
        try:
            websocket = await self._session.ws_connect(
                f"{self._base_url}{API_PATH_WEBRTC_WS}",
                headers={"Authorization": f"Bearer {self._access_token}"},
            )
            session = _WebRTCSession(websocket, on_candidate=on_candidate, on_source_failed=on_source_failed)
            self._webrtc_sessions[session_id] = session
            payload: dict[str, Any] = {
                "session_id": session_id,
                "entrypoint_id": entrypoint_id,
                "origin": origin,
                "offer_sdp": offer_sdp,
                "ice_servers": ice_servers or [],
            }
            if on_candidate is not None:
                payload["trickle"] = True
                session.reader = asyncio.create_task(self._async_webrtc_read(session, session_id))
            response = await self._async_webrtc_message(session, "offer", session_id, payload)
            return response
        except (ClientError, TimeoutError) as err:
            await self._async_webrtc_discard(session_id)
            raise CompanionConnectionError("unable to contact Companion") from err
        except Exception:
            await self._async_webrtc_discard(session_id)
            raise

    async def async_webrtc_candidate(
        self, *, session_id: str, candidate: dict[str, Any]
    ) -> dict[str, Any]:
        """Forward a Home Assistant WebRTC ICE candidate over its session socket."""
        session = self._webrtc_sessions.get(session_id)
        if session is None:
            _LOGGER.warning(
                "Dropped ICE candidate for unknown/discarded WebRTC session %s",
                session_id,
            )
            return {"session_id": session_id, "ignored": True}
        return await self._async_webrtc_message(
            session, "candidate", session_id, {"session_id": session_id, "candidate": candidate}
        )

    async def async_webrtc_close(self, *, session_id: str, leave: bool = False) -> dict[str, Any]:
        """Close a Companion WebRTC session and its signaling socket.

        leave closes it without ending the call: the card steps aside because the
        call was answered on another device.
        """
        session = self._webrtc_sessions.get(session_id)
        if session is None:
            return {"session_id": session_id}
        payload: dict[str, Any] = {"session_id": session_id, "reason": "ha_session_closed"}
        if leave:
            payload.update(reason="answered_elsewhere", leave=True)
        try:
            return await self._async_webrtc_message(session, "close", session_id, payload)
        except (ClientError, TimeoutError) as err:
            raise CompanionApiError("unable to close Companion WebRTC session") from err
        finally:
            await self._async_webrtc_discard(session_id)

    async def _async_webrtc_message(
        self, session: _WebRTCSession, message_type: str, session_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        async with session.lock:
            if session.closing and message_type != "close":
                _LOGGER.warning(
                    "Dropped %s for WebRTC session %s: session is already closing",
                    message_type,
                    session_id,
                )
                return {"session_id": session_id, "ignored": True}
            if message_type == "close":
                session.closing = True
            request = {"type": message_type, "id": session_id, "payload": payload}
            if session.reader is None:
                await session.websocket.send_json(request)
                message = await session.websocket.receive()
            else:
                message = await self._async_webrtc_exchange(session, request)
        if message.type is not WSMsgType.TEXT:
            raise CompanionApiError("Companion closed the WebRTC signaling socket")
        try:
            response = message.json()
        except ValueError as err:
            raise CompanionApiError("Companion returned an invalid WebRTC response") from err
        if not isinstance(response, dict) or response.get("id") != session_id:
            raise CompanionApiError("Companion returned an invalid WebRTC response")
        if response.get("type") == "error":
            if not isinstance(response.get("payload"), dict):
                raise CompanionApiError("Companion returned an invalid WebRTC response")
            error = response["payload"]
            raise CompanionApiError(str(error.get("message", "WebRTC signaling failed")), str(error.get("code", "webrtc_failed")))
        if response.get("type") == "answer":
            if not isinstance(response.get("payload"), dict):
                raise CompanionApiError("Companion returned an invalid WebRTC response")
            return response["payload"]
        if response.get("type") == "ack":
            return {"session_id": session_id}
        raise CompanionApiError("Companion returned an invalid WebRTC response")

    @staticmethod
    async def _async_webrtc_exchange(session: _WebRTCSession, request: dict[str, Any]) -> Any:
        """Send a request of a trickling session and wait for its reader to get the response."""
        if session.reader is None or session.reader.done():
            raise CompanionApiError("Companion closed the WebRTC signaling socket")
        session.pending = asyncio.get_running_loop().create_future()
        try:
            await session.websocket.send_json(request)
            return await session.pending
        finally:
            session.pending = None

    async def _async_webrtc_read(self, session: _WebRTCSession, session_id: str) -> None:
        """Read a trickling session's socket until it closes or the session is discarded."""
        try:
            while True:
                message = await session.websocket.receive()
                if message.type is not WSMsgType.TEXT:
                    return
                if self._webrtc_deliver_candidate(session, session_id, message):
                    continue
                if self._webrtc_deliver_source_failure(session, session_id, message):
                    continue
                if session.pending is not None and not session.pending.done():
                    session.pending.set_result(message)
                else:
                    _LOGGER.debug("Ignored an unexpected message on WebRTC session %s", session_id)
        except (ClientError, TimeoutError, RuntimeError) as err:
            _LOGGER.debug("WebRTC signaling socket of session %s failed: %s", session_id, err)
        finally:
            if session.pending is not None and not session.pending.done():
                session.pending.set_exception(CompanionApiError("Companion closed the WebRTC signaling socket"))

    @staticmethod
    def _webrtc_deliver_candidate(session: _WebRTCSession, session_id: str, message: Any) -> bool:
        """Pass on a local candidate; False when the message is not one."""
        try:
            data = message.json()
        except ValueError:
            return False
        if not isinstance(data, dict) or data.get("type") != "candidate":
            return False
        payload = data.get("payload")
        candidate = payload.get("candidate") if isinstance(payload, dict) else None
        if data.get("id") != session_id or not isinstance(candidate, dict) or session.on_candidate is None:
            _LOGGER.debug("Ignored an invalid ICE candidate on WebRTC session %s", session_id)
            return True
        try:
            session.on_candidate(candidate)
        except Exception:  # noqa: BLE001 - one listener must not end the signaling of the session
            _LOGGER.exception("WebRTC candidate listener of session %s failed", session_id)
        return True

    @staticmethod
    def _webrtc_deliver_source_failure(session: _WebRTCSession, session_id: str, message: Any) -> bool:
        """Pass on that the stream did not start; False when the message does not say so."""
        try:
            data = message.json()
        except ValueError:
            return False
        if not isinstance(data, dict) or data.get("type") != "source_failed":
            return False
        if data.get("id") != session_id or session.on_source_failed is None:
            _LOGGER.debug("Ignored a source failure on WebRTC session %s", session_id)
            return True
        payload = data.get("payload")
        reason = payload.get("message") if isinstance(payload, dict) else None
        try:
            session.on_source_failed(str(reason or "The intercom stream did not start"))
        except Exception:  # noqa: BLE001 - one listener must not end the signaling of the session
            _LOGGER.exception("WebRTC source failure listener of session %s failed", session_id)
        return True

    async def _async_webrtc_discard(self, session_id: str) -> None:
        session = self._webrtc_sessions.pop(session_id, None)
        if session is not None:
            if session.reader is not None:
                session.reader.cancel()
                await asyncio.gather(session.reader, return_exceptions=True)
            await session.websocket.close()

    async def async_entrypoint_snapshot_latest(self, entrypoint_id: str) -> bytes | None:
        """Return the last passive snapshot without requesting a new capture."""
        return await self._async_snapshot(API_PATH_SNAPSHOT_LATEST, entrypoint_id)

    async def async_entrypoint_snapshot_ring(self, entrypoint_id: str) -> bytes | None:
        """Return the picture taken at the last doorbell ring, if any."""
        return await self._async_snapshot(API_PATH_SNAPSHOT_RING, entrypoint_id)

    async def async_entrypoint_clip_ring(self, entrypoint_id: str) -> bytes | None:
        """Return the video recorded at the last doorbell ring, if any."""
        return await self._async_snapshot(API_PATH_CLIP_RING, entrypoint_id, accept="video/mp4")

    async def _async_snapshot(self, path: str, entrypoint_id: str, *, accept: str = "image/jpeg") -> bytes | None:
        if not self._access_token:
            raise CompanionAuthError("an access token is required")
        try:
            async with self._session.get(
                f"{self._base_url}{path.format(entrypoint_id=quote(entrypoint_id, safe=''))}",
                headers={"Accept": accept, "Authorization": f"Bearer {self._access_token}"},
            ) as response:
                if response.status == 404:
                    return None
                if response.status >= 400:
                    self._raise_for_status(response, await self._async_json(response))
                image = await response.read()
                return image or None
        except (ClientError, TimeoutError) as err:
            raise CompanionConnectionError("unable to contact Companion") from err

    async def _async_request(
        self,
        method: str,
        path: str,
        *,
        auth: bool,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        response = await self._async_open_request(method, path, auth=auth, json_body=json_body)
        async with response:
            payload = await self._async_json(response)
            self._raise_for_status(response, payload)
            if not isinstance(payload, dict):
                raise CompanionApiError("Companion returned a non-object response")
            return payload

    async def _async_open_request(
        self,
        method: str,
        path: str,
        *,
        auth: bool,
        json_body: dict[str, Any] | None = None,
    ) -> ClientResponse:
        if auth and not self._access_token:
            raise CompanionAuthError("an access token is required")
        headers = {"Accept": "application/json"}
        if auth:
            headers["Authorization"] = f"Bearer {self._access_token}"
        try:
            return await self._session.request(
                method,
                f"{self._base_url}{path}",
                headers=headers,
                json=json_body,
            )
        except (ClientError, TimeoutError) as err:
            raise CompanionConnectionError("unable to contact Companion") from err

    @staticmethod
    async def _async_json(response: ClientResponse) -> Any:
        try:
            return await response.json(content_type=None)
        except (ClientError, TimeoutError) as err:
            raise CompanionConnectionError("unable to read the Companion response") from err
        except ValueError:
            return {}

    @staticmethod
    def _raise_for_status(response: ClientResponse, payload: Any) -> None:
        if response.status < 400:
            return
        message = f"Companion request failed ({response.status})"
        code = "cannot_connect"
        if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
            message = str(payload["error"].get("message", message))
            code = str(payload["error"].get("code", code))
        if response.status in (401, 403):
            raise CompanionAuthError(message, code)
        raise CompanionApiError(message, code)
