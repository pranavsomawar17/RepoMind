"""Shared constants/helpers for the insights engine and the action planner."""
import re

WEIGHTS = {"security": 22, "maintainability": 20, "testing": 18, "architecture": 12, "documentation": 12, "devops": 16}
NAMES = {
    "security": "Security", "maintainability": "Maintainability", "testing": "Testing",
    "architecture": "Architecture", "documentation": "Documentation", "devops": "DevOps",
}
PRIO_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
EFFORT_RANK = {"S": 0, "M": 1, "L": 2}


def clean_dep(name: str) -> str:
    return re.sub(r"\[.*\]", "", name).lower()


def clamp(v: float, lo: int = 0, hi: int = 100) -> int:
    return int(max(lo, min(hi, round(v))))
