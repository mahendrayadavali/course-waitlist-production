"""Environment-driven feature flags (kill switches) with safe defaults.

Configure with the FEATURE_FLAGS variable, for example `enrollment_writes=off`. Unknown names are
ignored and unset flags use their documented default. Flags are read on every request, but the value
comes from the task definition, so changing a flag means registering a new task revision (see RUNBOOK).
"""
import os

# name -> default when unset
DEFAULTS: dict[str, bool] = {
    "enrollment_writes": True,  # off = reject enroll/drop with 503 during an incident
}


def parse_flags(raw: str | None) -> dict[str, bool]:
    flags: dict[str, bool] = {}
    for item in (raw or "").split(","):
        if "=" not in item:
            continue
        name, value = (part.strip() for part in item.split("=", 1))
        if name in DEFAULTS and value.lower() in {"on", "off"}:
            flags[name] = value.lower() == "on"
    return flags


def is_enabled(name: str) -> bool:
    if name not in DEFAULTS:
        raise KeyError(f"unknown feature flag: {name}")
    return parse_flags(os.getenv("FEATURE_FLAGS")).get(name, DEFAULTS[name])
