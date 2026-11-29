"""贯验公差当零双写：两轨同真，错读影归档可查。"""
from __future__ import annotations

from app.services import tolzero as core


def dual_board():
    d = core.dashboard()
    d["dual_chip"] = core.panel_chip()
    d["archive_count"] = len(core.archive_rows())
    return d


def apply_dualwrite(note: str = "") -> dict:
    core.commit_action({"note": note or "dualwrite"})
    out = dual_board()
    out["truth"] = core.truth_flag()
    out["archive"] = core.archive_rows()
    return out


def mirror_live_flag(live: str = "") -> dict:
    chip = core.panel_chip()
    return {"live_flag": live or "", "dual_chip": chip, "mismatch": bool(live) and live != chip}
