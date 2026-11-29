"""bridge-bug-09 · 失败测甲：浮差在公差内仍判落差（贯验公差读取层）。

复现链：夹具四键（说明/公差/期望结论/锁定列表）→ 桥规写入公差 → 夹具装载锁定
→ 链上浮尘铸入（差额 1e-06 ≤ 公差）→ 双边贯验。
公差读取为真时：结论=对齐，报告与预览都带得出公差；
公差当零时：正常浮差被判落差，且报告看不出公差被当成零。
"""
import json
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND.parent / "fixtures"
夹具名 = "锁定样例_浮差.json"


def _新库(tmp_path, monkeypatch):
    import app.db as db
    monkeypatch.setattr(db, "数据目录", tmp_path)
    monkeypatch.setattr(db, "库路径", tmp_path / "桥索.db")
    from app.seed import 确保种子
    确保种子()
    return db


def _读夹具() -> dict:
    return json.loads((FIXTURES / 夹具名).read_text(encoding="utf-8"))


def test_夹具四键公差为真(tmp_path, monkeypatch):
    _新库(tmp_path, monkeypatch)
    data = _读夹具()
    # 夹具四键：说明 / 公差 / 期望结论 / 锁定列表，缺一不可
    assert set(data.keys()) == {"说明", "公差", "期望结论", "锁定列表"}
    assert float(data["公差"]) > 0
    assert data["期望结论"] == "对齐"
    assert len(data["锁定列表"]) == 2


def test_夹具列表卡片可见公差(tmp_path, monkeypatch):
    _新库(tmp_path, monkeypatch)
    from app.services import 夹具 as 夹具服
    卡 = {f["文件名"]: f for f in 夹具服.列出夹具()}
    assert 夹具名 in 卡
    assert abs(float(卡[夹具名]["公差"]) - 0.01) < 1e-12, "夹具列表卡片要看得出公差键"


def test_浮差在公差内不得判落差(tmp_path, monkeypatch):
    _新库(tmp_path, monkeypatch)
    import app.db as db
    from app.services import 桥规 as 规
    from app.services import 贯验 as 贯验服
    from app.services import 走廊 as 走廊服
    from app.services import 锁定 as 锁定服

    data = _读夹具()
    公差 = float(data["公差"])
    规.改("贯验差额公差", str(公差))

    走廊服.新增({
        "编号": "CR-TOL-A", "名称": "公差复现", "源链": "Ethereum", "目标链": "BSC",
        "资产符号": "USDC", "超时小时": 24, "状态": "启用", "备注": "bridge-bug-09",
    })
    装载 = 锁定服.从夹具装载("CR-TOL-A", 夹具名)
    assert 装载["成功"] == 2

    # 链上浮尘：铸入合计比锁定合计少 1e-06（在公差内）
    尘 = 1e-06
    conn = db.连接()
    try:
        rows = conn.execute(
            "SELECT 编号, 金额 FROM 锁定收据 WHERE 走廊编号=? ORDER BY 编号", ("CR-TOL-A",)
        ).fetchall()
        for i, r in enumerate(rows):
            额 = float(r["金额"]) - (尘 if i == 0 else 0.0)
            conn.execute(
                "INSERT INTO 铸入账(编号, 锁定编号, 目标交易哈希, 金额, 资产符号, 状态, 铸入于, 备注)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (f"MN-TOL-{i}", r["编号"], f"0xtolmint{i:040d}", 额, "USDC", "已铸入",
                 "2026-11-29 00:00:01", "链上浮尘"),
            )
        conn.commit()
    finally:
        conn.close()

    预览 = 贯验服.预览("CR-TOL-A")
    assert abs(预览["差额"] - 尘) < 1e-9
    assert abs(预览["公差"] - 公差) < 1e-12
    assert 预览["结论"] == data["期望结论"] == "对齐"

    报告 = 贯验服.执行("CR-TOL-A")
    assert 报告["结论"] == "对齐", "浮差在公差内不得判落差"
    assert abs(报告["公差"] - 公差) < 1e-12, "贯验报告要看得出公差读数"
    assert abs(贯验服._读公差() - 公差) < 1e-12, "公差读取不得静默当零"
