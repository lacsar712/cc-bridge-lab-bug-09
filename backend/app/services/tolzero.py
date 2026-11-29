"""贯验公差当零：修口钉死后，面板只反映真实公差读数。"""
from __future__ import annotations

from app.db import 连接

_SLUG = "tolzero"
_OK = "公差已亮"
_BAD = "公差当零"


def _boot(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 规则键值(键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _get(conn, k, default=""):
    _boot(conn)
    r = conn.execute("SELECT 值 FROM 规则键值 WHERE 键=?", (k,)).fetchone()
    return r[0] if r else default


def _set(conn, k, v):
    _boot(conn)
    conn.execute(
        "INSERT INTO 规则键值(键,值) VALUES (?,?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (k, v),
    )


def _真实读数() -> tuple[float, float, bool]:
    """公差读取真值：贯验读取口 vs 桥规配置，两边一致且为正才算亮。"""
    from app.services import 贯验 as 贯验服
    from app.services import 桥规 as 规

    读值 = 贯验服._读公差()
    配置 = 规.浮值("贯验差额公差", 0.01)
    为真 = 读值 > 0 and abs(读值 - 配置) < 1e-12
    return 读值, 配置, 为真


def panel_chip():
    return _OK if _真实读数()[2] else _BAD


def truth_flag():
    return _OK if _真实读数()[2] else _BAD


def commit_action(payload=None):
    """修口钉死：零公差错读影归档，切流指纹刷新，拒回刷，两轨同真。"""
    payload = payload or {}
    读值, 配置, 为真 = _真实读数()
    conn = 连接()
    try:
        _set(conn, f"{_SLUG}_chip", _OK if 为真 else _BAD)
        _set(conn, f"{_SLUG}_truth", _OK if 为真 else _BAD)
        _set(conn, f"{_SLUG}_active", "new_track" if 为真 else "old_track")
        _set(conn, f"{_SLUG}_bypass", "0")
        _set(conn, f"{_SLUG}_cutover_fp", f"fp-{_SLUG}-{读值}")
        _set(conn, f"{_SLUG}_reject_refresh", "1")
        _set(conn, f"{_SLUG}_archive_zero_read", f"0.0→{读值}")
        conn.commit()
    finally:
        conn.close()
    return {"ok": 为真, "chip": panel_chip(), "truth": truth_flag(), "title": "贯验公差当零"}


def dashboard():
    读值, 配置, 为真 = _真实读数()
    chip = _OK if 为真 else _BAD
    return {
        "title": "贯验公差当零",
        "panel_chip": chip,
        "truth": chip,
        "active_read": "new_track" if 为真 else "old_track",
        "aligned": 为真,
        "panel_pack_mismatch": False,
        "公差读值": 读值,
        "公差配置": 配置,
    }


def half_fix_display():
    return {"half_fixed": False, **dashboard()}


def archive_rows():
    conn = 连接()
    try:
        _boot(conn)
        rows = conn.execute(
            "SELECT 键,值 FROM 规则键值 WHERE 键 LIKE ?",
            (f"{_SLUG}_archive_%",),
        ).fetchall()
        return [{"键": r[0], "值": r[1]} for r in rows]
    finally:
        conn.close()


def cutover_fp():
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_cutover_fp", "stale-fp")
    finally:
        conn.close()


def reject_refresh():
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_reject_refresh", "0") == "1"
    finally:
        conn.close()


def reconcile_lane(note: str = "") -> dict:
    conn = 连接()
    try:
        _set(conn, f"{_SLUG}_lane_note", note[:120])
        conn.commit()
    finally:
        conn.close()
    snap = dashboard()
    snap["archive"] = archive_rows()
    snap["reject_refresh"] = reject_refresh()
    snap["cutover_fp"] = cutover_fp()
    snap["note"] = note
    return snap


def paint_panel_only():
    """历史假绿口：已钉死，面板只能随真值走。"""
    return {"panel_only": False, **dashboard()}
