"""Eufy Clean -> Tuya Cloud HTTPS client and E15 (T2880) DP state model."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
import uuid
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode, urlparse

import aiohttp
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from ..const import (
    DP_BATTERY,
    DP_BIRD_VIEW_CAPTURE,
    DP_BLADE_USED_TIME,
    DP_CELLULAR_ENABLED,
    DP_CHILD_LOCK,
    DP_EDGE_DISTANCE,
    DP_EDGE_TRIM,
    DP_GPS_ANTI_THEFT,
    DP_MOW_HEIGHT,
    DP_NETWORK,
    DP_RAIN_AUTO_RETURN,
    DP_SAVE_MAP_PROGRESS,
    DP_SMART_NO_GO_ZONES,
    DP_SPARSE_LAWN_OPTIMIZATION,
    DP_STATION_USED_TIME,
    DP_VOLUME,
    DP_WIFI_SIGNAL,
    DP_WORK_ANGLE,
    DP_WORK_ANGLE_ENABLED,
    MODEL_E15,
    MOWER_ACTIONS,
    TUYA_PRODUCT_ID_E15,
)

_LOGGER = logging.getLogger(__name__)

_SIGNED_KEYS = frozenset(
    ["a", "v", "lat", "lon", "lang", "deviceId", "appVersion", "ttid", "isH5", "h5Token", "os", "clientId", "postData", "time", "requestId", "et", "n4h5", "sid", "sp"]
)
_PASSWORD_KEY = bytes(
    [36, 78, 109, 138, 86, 172, 135, 145, 36, 67, 45, 139, 108, 188, 162, 196]
)
_PASSWORD_IV = bytes(
    [119, 36, 86, 242, 167, 102, 76, 243, 57, 44, 53, 151, 233, 62, 87, 71]
)
_SIGNING_KEY = b"A_cepev5pfnhua4dkqkdpmnrdxx378mpjr_s8x78u7xwymasd9kqa7a73pjhxqsedaj"
_INITIAL_ENDPOINT = "https://a1.tuyaeu.com"
_VALID_TUYA_HOST_RE = re.compile(
    r"(^|\.)(tuyaeu|tuyaus|tuyacn|tuyain)\.com$", re.IGNORECASE
)
_MOWER_NETWORKS = frozenset({"None", "Wifi", "Cellular"})


class EufyCleanError(Exception):
    """Base error from the Eufy Clean / Tuya cloud API."""


class EufyCleanAuthError(EufyCleanError):
    """Authentication error on Eufy Clean or Tuya cloud."""


@dataclass
class E15DeviceInfo:
    """Discovered Eufy E15 (T2880) Tuya device metadata."""

    dev_id: str
    name: str
    model: str = MODEL_E15
    firmware_version: str | None = None
    online: bool = True


@dataclass
class E15State:
    """Decoded scalar state of a Eufy Lawn Mower E15 (T2880)."""

    dev_id: str
    name: str
    firmware_version: str | None = None
    available: bool = True
    battery: int | None = None
    volume: int | None = None
    wifi_signal: int | None = None
    cut_height: int | None = None
    map_save_progress: int | None = None
    station_used_time: int | None = None
    blade_used_time: int | None = None
    work_angle: int | None = None
    network: str | None = None
    edge_distance: int | None = None
    child_lock: bool | None = None
    rain_auto_return: bool | None = None
    edge_trim: bool | None = None
    work_angle_enabled: bool | None = None
    smart_no_go_zones: bool | None = None
    bird_view_capture: bool | None = None
    cellular_enabled: bool | None = None
    gps_anti_theft: bool | None = None
    sparse_lawn_optimization: bool | None = None

    def apply_dps(self, dps: dict[int, bool | int | float | str]) -> None:
        """Apply parsed Tuya DPs to this E15 state."""
        int_map: dict[int, str] = {
            DP_BATTERY: "battery",
            DP_VOLUME: "volume",
            DP_WIFI_SIGNAL: "wifi_signal",
            DP_MOW_HEIGHT: "cut_height",
            DP_SAVE_MAP_PROGRESS: "map_save_progress",
            DP_STATION_USED_TIME: "station_used_time",
            DP_BLADE_USED_TIME: "blade_used_time",
            DP_WORK_ANGLE: "work_angle",
            DP_EDGE_DISTANCE: "edge_distance",
        }
        bool_map: dict[int, str] = {
            DP_CHILD_LOCK: "child_lock",
            DP_RAIN_AUTO_RETURN: "rain_auto_return",
            DP_EDGE_TRIM: "edge_trim",
            DP_WORK_ANGLE_ENABLED: "work_angle_enabled",
            DP_SMART_NO_GO_ZONES: "smart_no_go_zones",
            DP_BIRD_VIEW_CAPTURE: "bird_view_capture",
            DP_CELLULAR_ENABLED: "cellular_enabled",
            DP_GPS_ANTI_THEFT: "gps_anti_theft",
            DP_SPARSE_LAWN_OPTIMIZATION: "sparse_lawn_optimization",
        }

        for dp_id, attr in int_map.items():
            raw_value = dps.get(dp_id)
            if raw_value is None or isinstance(raw_value, bool):
                continue
            with contextlib.suppress(TypeError, ValueError, OverflowError):
                reading = int(raw_value)
                reported = raw_value if isinstance(raw_value, float) else reading
                if dp_id in (DP_BATTERY, DP_SAVE_MAP_PROGRESS) and not 0 <= reported <= 100:
                    continue
                if dp_id in (DP_BLADE_USED_TIME, DP_STATION_USED_TIME) and reported < 0:
                    continue
                setattr(self, attr, reading)

        for dp_id, attr in bool_map.items():
            if dp_id in dps:
                val = dps[dp_id]
                if isinstance(val, bool):
                    setattr(self, attr, val)
                elif isinstance(val, (int, str)):
                    normalized = str(val).lower()
                    if normalized in ("0", "1", "false", "true"):
                        setattr(self, attr, normalized in ("1", "true"))

        if DP_NETWORK in dps:
            net = str(dps[DP_NETWORK])
            if net in _MOWER_NETWORKS:
                self.network = net


def parse_tuya_dps(payload: Any) -> dict[int, bool | int | float | str]:
    """Normalize a raw Tuya DP map into {positive_int_dp: scalar_value}."""
    if not isinstance(payload, dict):
        return {}
    out: dict[int, bool | int | float | str] = {}
    for key, val in payload.items():
        if not isinstance(key, str) or not key.isdigit():
            continue
        dp_id = int(key)
        if dp_id <= 0:
            continue
        if isinstance(val, (bool, int, float, str)):
            out[dp_id] = val
    return out


def compute_tuya_sign(query: dict[str, str], body_json: str) -> str:
    """Compute the Eufy Clean Tuya HMAC-SHA256 request signature."""
    digest = hashlib.md5(
        body_json.encode("utf-8"), usedforsecurity=False
    ).hexdigest()
    scrambled = digest[8:16] + digest[0:8] + digest[24:32] + digest[16:24]
    sign_fields = {**query, "postData": scrambled}
    canonical = "||".join(
        f"{k}={sign_fields[k]}"
        for k in sorted(sign_fields)
        if k in _SIGNED_KEYS
    )
    return hmac.new(
        _SIGNING_KEY, canonical.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def encrypt_clean_uid_password(
    uid: str, public_key_decimal: str, exponent_decimal: str
) -> str:
    """Derive and raw-RSA-encrypt the Tuya password for `eh-<user_id>`."""
    pad_len = ((len(uid) + 15) // 16) * 16
    padded = uid.rjust(pad_len, "0").encode("utf-8")
    encryptor = Cipher(
        algorithms.AES(_PASSWORD_KEY), modes.CBC(_PASSWORD_IV)
    ).encryptor()
    aes_hex = (encryptor.update(padded) + encryptor.finalize()).hex().upper()
    md5_hash = hashlib.md5(
        aes_hex.encode("utf-8"), usedforsecurity=False
    ).hexdigest()

    modulus = int(public_key_decimal)
    exponent = int(exponent_decimal)
    base = int.from_bytes(md5_hash.encode("utf-8"), "big")
    encrypted = pow(base, exponent, modulus)
    hex_size = ((modulus.bit_length() + 7) // 8) * 2
    return format(encrypted, f"0{hex_size}x")


class CleanTuyaClient:
    """Async client for the Eufy Clean -> Tuya Cloud API (E15 / T2880)."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        email: str,
        password: str,
    ) -> None:
        self._http = session
        self._email = email
        self._password = password
        self._device_id = f"8534c8ec0ed0{secrets.token_hex(16)}"
        self._endpoint = _INITIAL_ENDPOINT
        self._sid = ""
        self._clean_uid = ""
        self._eufy_token = ""
        self._eufy_uid = ""

    @property
    def logged_in(self) -> bool:
        return bool(self._sid and self._clean_uid)

    async def _post_json(
        self,
        url: str,
        *,
        headers: dict[str, str],
        data: str | bytes,
    ) -> Any:
        timeout = aiohttp.ClientTimeout(total=15)
        for attempt in range(2):
            async with self._http.post(
                url,
                headers=headers,
                data=data,
                timeout=timeout,
                allow_redirects=False,
            ) as resp:
                if resp.status == 429 and attempt == 0:
                    await asyncio.sleep(2)
                    continue
                if resp.status >= 400:
                    raise EufyCleanError(
                        f"Clean cloud request failed (HTTP {resp.status})"
                    )
                return await resp.json(content_type=None)
        raise EufyCleanError("Clean cloud request failed (HTTP 429)")

    async def _call_tuya(
        self,
        action: str,
        payload: dict[str, Any],
        *,
        version: str = "1.0",
        gid: str | int | None = None,
    ) -> Any:
        body = json.dumps(payload, separators=(",", ":"))
        query: dict[str, str] = {
            "appVersion": "2.4.0",
            "deviceId": self._device_id,
            "platform": "sdk_gphone64_arm64",
            "clientId": "yx5v9uc3ef9wg3v9atje",
            "lang": "en",
            "osSystem": "12",
            "os": "Android",
            "timeZoneId": "Europe/London",
            "ttid": "android",
            "et": "0.0.1",
            "sdkVersion": "3.0.8cAnker",
            "time": str(int(time.time())),
            "requestId": str(uuid.uuid4()),
            "a": action,
            "v": version,
        }
        if gid is not None:
            query["gid"] = str(gid)
        if self._sid:
            query["sid"] = self._sid
        query["sign"] = compute_tuya_sign(query, body)

        url = f"{self._endpoint}/api.json?{urlencode(query)}"
        result = await self._post_json(
            url,
            headers={
                "content-type": "application/x-www-form-urlencoded",
                "user-agent": "TY-UA=APP/Android/2.4.0/SDK/null",
            },
            data=urlencode({"postData": body}),
        )
        if not isinstance(result, dict) or "result" not in result:
            err_code = (
                result.get("errorCode")
                if isinstance(result, dict) and isinstance(result.get("errorCode"), str)
                else "unknown"
            )
            raise EufyCleanError(f"Clean Tuya request failed ({err_code})")
        return result["result"]

    async def login(self) -> None:
        """Sign into Eufy Clean and exchange for a regional Tuya session."""
        user = await self._post_json(
            "https://home-api.eufylife.com/v1/user/email/login",
            headers={
                "content-type": "application/json",
                "user-agent": "EufyHome-Android-2.4.0",
                "timezone": "Europe/London",
                "category": "Home",
                "token": "",
                "uid": "",
                "openudid": "sdk_gphone64_arm64",
                "clientType": "2",
                "language": "en",
                "country": "US",
            },
            data=json.dumps(
                {
                    "client_Secret": "GQCpr9dSp3uQpsOMgJ4xQ",
                    "client_id": "eufyhome-app",
                    "email": self._email,
                    "password": self._password,
                }
            ),
        )
        user_info = user.get("user_info") if isinstance(user, dict) else None
        if (
            not isinstance(user, dict)
            or not user.get("access_token")
            or not isinstance(user_info, dict)
            or not user_info.get("id")
        ):
            raise EufyCleanAuthError("Clean account login failed")

        uid = f"eh-{user_info['id']}"
        country_code = str(user_info.get("phone_code") or "31")
        self._eufy_token = str(user["access_token"])
        self._eufy_uid = str(user_info["id"])
        self._clean_uid = uid
        self._sid = ""
        self._endpoint = _INITIAL_ENDPOINT

        token = await self._call_tuya(
            "tuya.m.user.uid.token.create",
            {"uid": uid, "countryCode": country_code},
        )
        passwd = encrypt_clean_uid_password(
            uid, str(token["publicKey"]), str(token["exponent"])
        )
        auth = await self._call_tuya(
            "tuya.m.user.uid.password.login.reg",
            {
                "uid": uid,
                "createGroup": True,
                "ifencrypt": 1,
                "passwd": passwd,
                "countryCode": country_code,
                "options": '{"group": 1}',
                "token": token["token"],
            },
        )
        mobile_api = (
            auth.get("domain", {}).get("mobileApiUrl")
            if isinstance(auth, dict)
            else None
        )
        if not isinstance(mobile_api, str):
            raise EufyCleanAuthError("Clean Tuya login returned no regional endpoint")
        parsed = urlparse(mobile_api)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or not _VALID_TUYA_HOST_RE.search(parsed.hostname)
            or parsed.username
            or parsed.password
            or parsed.port
        ):
            raise EufyCleanAuthError("Invalid Clean Tuya regional endpoint")

        sid = auth.get("sid") if isinstance(auth, dict) else None
        if not isinstance(sid, str) or not sid:
            raise EufyCleanAuthError("Clean Tuya login returned no session")

        self._endpoint = f"https://{parsed.hostname}"
        self._sid = sid

    async def _ensure_logged_in(self) -> None:
        if not self.logged_in:
            await self.login()

    async def _call_authed(
        self,
        action: str,
        payload: dict[str, Any],
        *,
        version: str = "1.0",
        gid: str | int | None = None,
    ) -> Any:
        for attempt in range(2):
            await self._ensure_logged_in()
            try:
                return await self._call_tuya(
                    action, payload, version=version, gid=gid
                )
            except EufyCleanError as err:
                if attempt == 0 and "SESSION" in str(err).upper():
                    self._sid = ""
                    continue
                raise
        raise EufyCleanError(f"Clean Tuya call failed: {action}")

    async def _discover_from_eufy_home(self) -> list[E15DeviceInfo]:
        """Try Eufy Clean's own home-api device list using the login access_token."""
        if not self._eufy_token or not self._eufy_uid:
            return []
        headers = {
            "user-agent": "EufyHome-Android-2.4.0",
            "timezone": "Europe/London",
            "category": "Home",
            "token": self._eufy_token,
            "uid": self._eufy_uid,
            "openudid": "sdk_gphone64_arm64",
            "clientType": "2",
            "language": "en",
            "country": "US",
        }
        timeout = aiohttp.ClientTimeout(total=15)
        devices: list[E15DeviceInfo] = []
        for url in (
            "https://api.eufylife.com/v1/device/v2",
            "https://home-api.eufylife.com/v1/device/list/devices-and-groups",
        ):
            try:
                async with self._http.get(
                    url,
                    headers=headers,
                    timeout=timeout,
                    allow_redirects=False,
                ) as resp:
                    if resp.status >= 400:
                        continue
                    data = await resp.json(content_type=None)
            except Exception as err:
                _LOGGER.debug("eufy device list %s failed: %s", url, err)
                continue

            items = (
                data
                if isinstance(data, list)
                else data.get("items") or data.get("devices") or data.get("data")
                if isinstance(data, dict)
                else None
            )
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                product = item.get("product") if isinstance(item.get("product"), dict) else {}
                model = str(
                    product.get("product_code")
                    or item.get("product_code")
                    or item.get("device_model")
                    or ""
                )
                if model != MODEL_E15:
                    continue
                dev_id = str(item.get("id") or item.get("device_sn") or "")
                if not dev_id:
                    continue
                devices.append(
                    E15DeviceInfo(
                        dev_id=dev_id,
                        name=str(
                            item.get("alias_name")
                            or item.get("name")
                            or "Eufy Lawn Mower E15"
                        ),
                        model=MODEL_E15,
                        firmware_version=(
                            str(item["sw_version"]) if item.get("sw_version") else None
                        ),
                    )
                )
            if devices:
                return devices
        return devices

    async def discover_e15_devices(self) -> list[E15DeviceInfo]:
        """Discover Eufy Lawn Mower E15 (T2880 / bvxrcjxom787vnit) devices on the account."""
        await self._ensure_logged_in()
        eufy_devices = await self._discover_from_eufy_home()
        if eufy_devices:
            return eufy_devices

        raw_devices: list[dict[str, Any]] = []

        # Query all Tuya home/location groups (gid MUST be a URL query param) + shared devices
        group_ids: list[int] = []
        for ver in ("1.0", "2.1"):
            try:
                groups = await self._call_authed("tuya.m.location.list", {}, version=ver)
                if isinstance(groups, list):
                    for grp in groups:
                        if isinstance(grp, dict) and grp.get("groupId") is not None:
                            gid_int = int(grp["groupId"])
                            if gid_int not in group_ids:
                                group_ids.append(gid_int)
                    if group_ids:
                        break
            except EufyCleanError as err:
                _LOGGER.debug("tuya.m.location.list v%s failed: %s", ver, err)

        all_tuya_items: list[dict[str, Any]] = []
        for gid in group_ids:
            try:
                res = await self._call_authed(
                    "tuya.m.my.group.device.list", {}, version="1.0", gid=gid
                )
                if isinstance(res, list):
                    all_tuya_items.extend(x for x in res if isinstance(x, dict))
            except EufyCleanError as err:
                _LOGGER.debug("tuya.m.my.group.device.list gid=%s failed: %s", gid, err)

        try:
            shared = await self._call_authed(
                "tuya.m.my.shared.device.list", {}, version="1.0"
            )
            if isinstance(shared, list):
                all_tuya_items.extend(x for x in shared if isinstance(x, dict))
        except EufyCleanError as err:
            _LOGGER.debug("tuya.m.my.shared.device.list failed: %s", err)

        seen_ids: set[str] = set()
        for item in all_tuya_items:
            dev_id = str(item.get("devId") or "")
            if not dev_id or dev_id in seen_ids:
                continue
            product_id = str(item.get("productId") or "")
            if product_id == TUYA_PRODUCT_ID_E15 or dev_id.startswith(MODEL_E15):
                seen_ids.add(dev_id)
                raw_devices.append(item)

        if not raw_devices:
            _LOGGER.warning(
                "E15 discovery found 0 matching devices (groups=%d, tuya_devices=%d, products=%s)",
                len(group_ids),
                len(all_tuya_items),
                [str(x.get("productId") or "") for x in all_tuya_items],
            )

        return [
            E15DeviceInfo(
                dev_id=str(item["devId"]),
                name=str(item.get("name") or "Eufy Lawn Mower E15"),
                model=MODEL_E15,
                firmware_version=(
                    str(item["verSw"]) if item.get("verSw") else None
                ),
                online=bool(item.get("isOnline", True)),
            )
            for item in raw_devices
        ]

    async def fetch_dps(self, dev_id: str) -> dict[int, bool | int | float | str]:
        """Fetch live Tuya DPs for an E15 mower."""
        raw = await self._call_authed("tuya.m.device.dp.get", {"devId": dev_id})
        return parse_tuya_dps(raw)

    async def send_command(self, dev_id: str, action: str) -> None:
        """Send a mower command (start, pause, resume, dock)."""
        candidate = MOWER_ACTIONS.get(action)
        if candidate is None:
            raise EufyCleanError(f"Unknown mower action: {action}")
        dp_id, value = candidate
        result = await self._call_authed(
            "tuya.m.device.dp.publish",
            {
                "devId": dev_id,
                "gwId": dev_id,
                "uid": self._clean_uid,
                "dps": {str(dp_id): value},
            },
        )
        if result is False:
            raise EufyCleanError("Mower command was rejected")
