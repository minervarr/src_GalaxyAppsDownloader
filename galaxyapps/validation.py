"""Input validation shared by the CLI and the API layer."""

from __future__ import annotations

import re

MIN_SDK_VERSION = 19
MAX_SDK_VERSION = 99

# Kept identical to the Android app: SM- followed by 4-6 alphanumerics and an
# optional trailing letter (SM-G970F, SM-A515F, SM-S928B, ...).
DEVICE_MODEL_RE = re.compile(r"^SM-[A-Z0-9]{4,6}[A-Z]?$")
# Package IDs are case-sensitive in Android (Samsung ships
# com.sec.android.easyMover), so validate the shape but preserve the case.
PACKAGE_NAME_RE = re.compile(
    r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+[0-9A-Za-z_]$"
)

_JAVA_KEYWORDS = frozenset(
    ["abstract", "assert", "boolean", "break", "byte", "case", "catch", "char", "class", "const", "continue", "default", "do", "double", "else", "enum", "extends", "final", "finally", "float", "for", "goto", "if", "implements", "import", "instanceof", "int", "interface", "long", "native", "new", "package", "private", "protected", "public", "return", "short", "static", "strictfp", "super", "switch", "synchronized", "this", "throw", "throws", "transient", "try", "void", "volatile", "while"]
)


class ValidationError(ValueError):
    """Raised when a user-supplied value is not valid."""


def normalize_device_model(value: str) -> str:
    """Upper-case and trim a device model."""
    return value.strip().upper()


def validate_device_model(value: str) -> str:
    """Return a normalised Samsung model or raise :class:`ValidationError`."""
    model = normalize_device_model(value)
    if not DEVICE_MODEL_RE.match(model):
        raise ValidationError(
            f"Invalid device model {value!r}. Use the Samsung format, e.g. SM-G970F."
        )
    return model


def validate_sdk_version(value: object) -> int:
    """Validate an Android SDK level and return it as an int."""
    try:
        sdk = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValidationError(
            f"Invalid SDK version {value!r}. Enter a whole number, e.g. 34."
        ) from None
    if not MIN_SDK_VERSION <= sdk <= MAX_SDK_VERSION:
        raise ValidationError(
            f"SDK version must be between {MIN_SDK_VERSION} and {MAX_SDK_VERSION}."
        )
    return sdk


def validate_package_name(value: str) -> str:
    """Validate a package ID and return it unchanged (case matters)."""
    package = value.strip()
    if not PACKAGE_NAME_RE.match(package):
        raise ValidationError(
            f"Invalid package name {value!r}. Use standard Android notation, "
            "e.g. com.sec.android.app.myfiles."
        )
    for component in package.split("."):
        if not component:
            raise ValidationError(f"Invalid package name {value!r}: empty component.")
        if not component[0].isalpha():
            raise ValidationError(
                f"Invalid package name {value!r}: each part must start with a letter."
            )
        if component in _JAVA_KEYWORDS:
            raise ValidationError(
                f"Invalid package name {value!r}: {component!r} is a reserved keyword."
            )
    return package
