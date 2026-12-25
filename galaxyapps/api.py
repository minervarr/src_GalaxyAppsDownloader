"""Samsung Galaxy Store stub API client."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, Mapping, Optional
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from . import __version__
from .validation import (
    normalize_device_model,
    validate_device_model,
    validate_package_name,
    validate_sdk_version,
)

API_ENDPOINT = "https://vas.samsungapps.com/stub/stubDownload.as"
USER_AGENT = f"GalaxyAppsDownloader/{__version__}"

SUCCESS_CODES = frozenset({"1", "1000"})

# SDK levels scanned by --all-versions. Samsung currently serves builds up to
# 37 (Android 17 preview); levels above that return "mandatory parameter is
# missing" rather than an APK.
AUTO_SDK_MIN = 19
AUTO_SDK_MAX = 37

# Defaults inherited from the original Android app / Python script.
DEFAULT_API_SETTINGS: Dict[str, str] = {
    "mcc": "425",
    "mnc": "01",
    "csc": "ILO",
    "sdk_ver": "",  # filled per request
    "pd": "0",
    "system_id": "1608665720954",
    "caller_id": "com.sec.android.app.samsungapps",
    "abi_type": "64",
    "extuk": "0191d6627f38685f",
}

# Friendly explanations for the codes Samsung returns.
RESULT_MESSAGES = {
    "0": "Samsung has no download for this package on the selected device/SDK. "
    "Try a different device model or SDK level.",
    "-1": "Samsung rejected the request (invalid parameters).",
    "-2": "The package was not found.",
    "-3": "The package is not available for this device.",
    "-4": "The package is not available for this SDK version.",
    "-5": "The requested version is not available.",
}


@dataclass(frozen=True)
class ApiSettings:
    """Advanced API parameters, normally taken from the config file."""

    mcc: str = "425"
    mnc: str = "01"
    csc: str = "ILO"
    pd: str = "0"
    system_id: str = "1608665720954"
    caller_id: str = "com.sec.android.app.samsungapps"
    abi_type: str = "64"
    extuk: str = "0191d6627f38685f"

    @classmethod
    def from_mapping(cls, values: Optional[Mapping[str, object]]) -> ApiSettings:
        if not values:
            return cls()

        def pick(key: str) -> str:
            raw = values.get(key)
            if raw is None or str(raw).strip() == "":
                return str(getattr(cls(), key))
            return str(raw).strip()

        return cls(
            mcc=pick("mcc"),
            mnc=pick("mnc"),
            csc=pick("csc"),
            pd=pick("pd"),
            system_id=pick("system_id"),
            caller_id=pick("caller_id"),
            abi_type=pick("abi_type"),
            extuk=pick("extuk"),
        )


@dataclass(frozen=True)
class ApkInfo:
    """Metadata returned by the Samsung stub API."""

    package_name: str
    version_code: str
    version_name: str
    download_uri: str
    product_name: str = ""
    content_size: int = 0
    result_code: str = ""
    result_message: str = ""
    extra: Mapping[str, str] = field(default_factory=dict, repr=False, compare=False)

    @property
    def filename(self) -> str:
        return f"{self.package_name}-{self.version_code}.apk"

    @property
    def display_name(self) -> str:
        return self.product_name or self.package_name

    @property
    def version_display(self) -> str:
        return f"{self.version_name} ({self.version_code})"


class ApiError(RuntimeError):
    """Raised when the Samsung API cannot provide an APK."""

    def __init__(self, message: str, *, result_code: Optional[str] = None) -> None:
        super().__init__(message)
        self.result_code = result_code


class ApiNetworkError(ApiError):
    """Raised when the Samsung servers cannot be reached at all."""


def build_url(
    package_name: str,
    device_model: str,
    sdk_version: object,
    settings: Optional[ApiSettings] = None,
) -> str:
    """Build the stub-download URL for a package."""
    package = validate_package_name(package_name)
    model = validate_device_model(device_model)
    sdk = validate_sdk_version(sdk_version)
    cfg = settings or ApiSettings()

    query = {
        "appId": package,
        "deviceId": model,
        "mcc": cfg.mcc,
        "mnc": cfg.mnc,
        "csc": cfg.csc,
        "sdkVer": str(sdk),
        "pd": cfg.pd,
        "systemId": cfg.system_id,
        "callerId": cfg.caller_id,
        "abiType": cfg.abi_type,
        "extuk": cfg.extuk,
    }
    return f"{API_ENDPOINT}?{urlencode(query)}"


def _find_text(root: ET.Element, tag: str) -> Optional[str]:
    element = root.find(tag)
    if element is None:
        # Some responses wrap fields in an extra element.
        element = next(root.iter(tag), None)
    if element is None or element.text is None:
        return None
    return element.text.strip()


def parse_response(xml_text: str, package_name: str) -> ApkInfo:
    """Parse a Samsung stub API XML response.

    Raises :class:`ApiError` for malformed responses and for non-success result
    codes, with a friendly message where the code is known.
    """
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ApiError(f"Samsung returned an unreadable response: {exc}") from exc

    result_code = _find_text(root, "resultCode") or ""
    result_message = _find_text(root, "resultMsg") or ""
    download_uri = _find_text(root, "downloadURI") or ""
    version_code = _find_text(root, "versionCode") or ""
    version_name = _find_text(root, "versionName") or ""
    product_name = _find_text(root, "productName") or ""
    content_size_raw = _find_text(root, "contentSize") or "0"

    if result_code not in SUCCESS_CODES:
        detail = RESULT_MESSAGES.get(result_code)
        if detail is None:
            detail = result_message or "Samsung rejected the request."
        if result_message and result_message not in detail:
            detail = f"{detail} (Samsung said: {result_message})"
        raise ApiError(detail, result_code=result_code)

    if not download_uri:
        raise ApiError("Samsung did not return a download URL for this package.")
    if not version_code:
        raise ApiError("Samsung did not return a version code for this package.")

    try:
        content_size = int(content_size_raw)
    except ValueError:
        content_size = 0

    extra = {}
    for tag in ("productId", "serverType", "contentSize"):
        value = _find_text(root, tag)
        if value:
            extra[tag] = value

    return ApkInfo(
        package_name=package_name,
        version_code=version_code,
        version_name=version_name or "Unknown",
        download_uri=download_uri,
        product_name=product_name,
        content_size=content_size,
        result_code=result_code,
        result_message=result_message,
        extra=extra,
    )


def fetch_apk_info(
    package_name: str,
    device_model: str,
    sdk_version: object,
    settings: Optional[ApiSettings] = None,
    timeout: float = 20.0,
) -> ApkInfo:
    """Query Samsung and return APK metadata."""
    url = build_url(package_name, device_model, sdk_version, settings)
    request = Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except OSError as exc:
        raise ApiNetworkError(_network_message(exc)) from exc

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", errors="replace")
    return parse_response(text, validate_package_name(package_name))


def scan_apk_variants(
    package_name: str,
    device_model: str,
    settings: Optional[ApiSettings] = None,
    timeout: float = 20.0,
    sdk_min: int = AUTO_SDK_MIN,
    sdk_max: int = AUTO_SDK_MAX,
) -> list:
    """Return ``(sdk, ApkInfo)`` pairs for every distinct version Samsung serves.

    Samsung exposes one build per device/SDK combination. Walking the SDK range
    reveals the older builds that are still downloadable. Results are
    de-duplicated by version code, keeping the lowest SDK that offered it.
    """
    package = validate_package_name(package_name)
    model = validate_device_model(device_model)
    variants = []
    seen = set()
    for sdk in range(sdk_min, sdk_max + 1):
        try:
            info = fetch_apk_info(package, model, sdk, settings, timeout=timeout)
        except ApiNetworkError:
            raise
        except ApiError:
            # No build for this level (resultCode 0), or a malformed success
            # response at levels Samsung does not support yet.
            continue
        if info.version_code in seen:
            continue
        seen.add(info.version_code)
        variants.append((sdk, info))
    return variants


def _network_message(exc: OSError) -> str:
    reason = getattr(exc, "reason", exc)
    text = str(reason) or exc.__class__.__name__
    if "timed out" in text.lower():
        return "Samsung did not respond in time. Check your connection and try again."
    if "name or service not known" in text.lower() or "nodename" in text.lower():
        return "Could not reach Samsung servers. Check your internet connection."
    return f"Could not reach Samsung servers: {text}"


def api_settings_from_config(config: Mapping[str, object]) -> ApiSettings:
    """Build :class:`ApiSettings` from a config mapping."""
    values = config.get("api")
    if isinstance(values, Mapping):
        return ApiSettings.from_mapping(values)
    return ApiSettings()


def normalize_model(value: str) -> str:
    """Convenience re-export used by the CLI."""
    return normalize_device_model(value)
