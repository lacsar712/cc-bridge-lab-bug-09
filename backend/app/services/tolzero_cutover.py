"""贯验公差当零切流：指纹随真值刷新，回刷必拒。"""
from __future__ import annotations

from app.services import tolzero as core


def board():
    d = core.dashboard()
    d["cutover_fp"] = core.cutover_fp()
    d["reject_refresh"] = core.reject_refresh()
    return d


def append_cutover(ref_id: int, note: str = "") -> dict:
    core.commit_action({"note": note or f"cutover-{ref_id}"})
    d = board()
    d["ref_id"] = ref_id
    return d


def stale_refresh_guard() -> dict:
    return {
        "reject_refresh": core.reject_refresh(),
        "stale": not core.reject_refresh(),
        "chip": core.panel_chip(),
    }
