"""Bundled, verified Samsung package names and device models.

The package list was checked against the live stub API with an SM-G970F / SDK 29
profile. Entries are only here when Samsung currently serves an APK for them.
Labels are ours: Samsung's own product names are sometimes localised.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Sequence


@dataclass(frozen=True)
class AppPreset:
    package: str
    name: str
    category: str

    @property
    def label(self) -> str:
        return f"{self.name} — {self.package}"


APP_PRESETS: Sequence[AppPreset] = (
    AppPreset("com.sec.android.app.myfiles", "My Files", "Files & utilities"),
    AppPreset("com.sec.android.app.clockpackage", "Clock", "Files & utilities"),
    AppPreset("com.sec.android.app.popupcalculator", "Calculator", "Files & utilities"),
    AppPreset("com.sec.android.app.sbrowser", "Samsung Internet", "Internet & email"),
    AppPreset("com.samsung.android.email.provider", "Samsung Email", "Internet & email"),
    AppPreset("com.sec.android.gallery3d", "Samsung Gallery", "Media"),
    AppPreset("com.samsung.android.video", "Samsung Video Player", "Media"),
    AppPreset("com.sec.android.app.voicenote", "Voice Recorder", "Media"),
    AppPreset("com.sec.android.app.shealth", "Samsung Health", "Health & notes"),
    AppPreset("com.samsung.android.app.notes", "Samsung Notes", "Health & notes"),
    AppPreset("com.samsung.android.app.notes.addons", "Samsung Notes AddOns", "Health & notes"),
    AppPreset("com.samsung.android.themestore", "Galaxy Themes", "Personalisation"),
    AppPreset("com.samsung.android.goodlock", "Good Lock", "Personalisation"),
    AppPreset("com.samsung.android.app.cocktailbarservice", "Edge Screen", "Personalisation"),
    AppPreset("com.sec.android.app.launcher", "Samsung Home Screen", "Personalisation"),
    AppPreset("com.samsung.android.app.watchmanager", "Galaxy Wearable", "Device & wearables"),
    AppPreset("com.sec.android.easyMover", "Smart Switch", "Device & wearables"),
    AppPreset("com.samsung.android.lool", "Device Care", "Device & wearables"),
    AppPreset("com.samsung.android.app.reminder", "Reminder", "Tools"),
    AppPreset("com.samsung.android.game.gamehome", "Game Launcher", "Tools"),
    AppPreset("com.sec.android.app.samsungapps", "Galaxy Store", "Tools"),
    AppPreset("com.samsung.android.calendar", "Samsung Calendar", "Tools"),
)

# Verified against the API as well; kept separate from the config defaults so
# `gad models reset` and the app picker stay predictable.
DEVICE_PRESETS: Sequence[str] = (
    "SM-G970F",
    "SM-G973F",
    "SM-G975F",
    "SM-G950F",
    "SM-G955F",
    "SM-N950F",
    "SM-N970F",
    "SM-G991B",
    "SM-G996B",
    "SM-G998B",
    "SM-S918B",
    "SM-S928B",
    "SM-A515F",
    "SM-A525F",
    "SM-A536B",
    "SM-F926B",
    "SM-T860",
    "SM-T970",
    "SM-X700",
)


def search_apps(query: str) -> List[AppPreset]:
    """Search presets by name, package, or category."""
    needle = query.strip().lower()
    if not needle:
        return list(APP_PRESETS)
    return [
        preset
        for preset in APP_PRESETS
        if needle in preset.name.lower()
        or needle in preset.package.lower()
        or needle in preset.category.lower()
    ]


def find_app(query: str) -> List[AppPreset]:
    """Return exact package matches first, then name/category matches."""
    needle = query.strip().lower()
    exact = [preset for preset in APP_PRESETS if preset.package.lower() == needle]
    if exact:
        return exact
    return search_apps(needle)


def group_by_category(presets: Iterable[AppPreset]) -> List[tuple]:
    """Group presets by category while preserving the built-in order."""
    groups: dict = {}
    for preset in presets:
        groups.setdefault(preset.category, []).append(preset)
    return list(groups.items())
