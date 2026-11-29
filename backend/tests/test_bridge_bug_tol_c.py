"""bridge-bug-09 · 争用失败测：双贯验互盖零公差读（并发 + 双轨 + 装载阻断）。

两路并发贯验，各查各的公差读数，禁止互盖成零；
切流账册拒回刷、只读归档收零公差错读影、双写两轨一致；
贯验落差阻断新装载且阻断文案可读，对齐走廊不得误拦。
"""
import threading
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def _新库(tmp_path, monkeypatch):
    import app.db as db
    monkeypatch.setattr(db, "数据目录", tmp_path)
    monkeypatch.setattr(db, "库路径", tmp_path / "桥索.db")
    from app.seed import 确保种子
    确保种子()
    return db


def _加走廊(走廊服, 编号, 源链):
    走廊服.新增({
        "编号": 编号, "名称": f"争用{编号}", "源链": 源链, "目标链": f"{源链}-T",
        "资产符号": "USDC", "超时小时": 24, "状态": "启用", "备注": "bridge-bug-09",
    })


def _铺垫(db, 走廊编号, 锁定额, 铸入额, 标签):
    """直写链上账：铸入合计与锁定合计之差即链上浮尘/缺口。"""
    conn = db.连接()
    try:
        conn.execute(
            "INSERT INTO 锁定收据(编号, 走廊编号, 批次号, 源交易哈希, 金额, 资产符号, 锁定高度, 状态, 装载于, 备注)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (f"LK-{标签}", 走廊编号, f"BAT-{标签}", f"0xlock{标签}{'a' * 32}",
             锁定额, "USDC", 300001, "已铸", "2026-11-29 00:00:00", "争用铺垫"),
        )
        conn.execute(
            "INSERT INTO 铸入账(编号, 锁定编号, 目标交易哈希, 金额, 资产符号, 状态, 铸入于, 备注)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (f"MN-{标签}", f"LK-{标签}", f"0xmint{标签}{'b' * 32}",
             铸入额, "USDC", "已铸入", "2026-11-29 00:01:00", "争用铺垫"),
        )
        conn.commit()
    finally:
        conn.close()


def test_双路并发贯验公差不互盖(tmp_path, monkeypatch):
    _新库(tmp_path, monkeypatch)
    import app.db as db
    from app.services import 桥规 as 规
    from app.services import 贯验 as 贯验服
    from app.services import 走廊 as 走廊服

    规.改("贯验差额公差", "0.02")
    走廊们 = []
    for i in (1, 2):
        编号 = f"CR-TOL-C{i}"
        _加走廊(走廊服, 编号, f"Chain{i}")
        _铺垫(db, 编号, 10.0, 10.0 - 1e-06, f"C{i}")  # 浮尘 1e-06 ≤ 公差
        走廊们.append(编号)

    错误 = []
    报告们 = []

    def 跑(编号):
        try:
            for _ in range(6):
                报告们.append(贯验服.执行(编号))
        except Exception as exc:  # noqa: BLE001
            错误.append(exc)

    线程们 = [threading.Thread(target=跑, args=(c,)) for c in 走廊们]
    for t in 线程们:
        t.start()
    for t in 线程们:
        t.join()

    assert not 错误, f"并发贯验不应出错：{错误}"
    assert len(报告们) == 12
    for r in 报告们:
        assert abs(r["公差"] - 0.02) < 1e-12, "双贯验不得互盖成零公差读"
        assert r["结论"] == "对齐", "浮尘在公差内不得判落差"


def test_落差阻断新装载_对齐不误拦(tmp_path, monkeypatch):
    _新库(tmp_path, monkeypatch)
    import app.db as db
    from app.services import 桥规 as 规
    from app.services import 贯验 as 贯验服
    from app.services import 走廊 as 走廊服
    from app.services import 锁定 as 锁定服

    规.改("贯验差额公差", "0.01")

    # 对齐走廊：浮尘 1e-06，不得误拦
    _加走廊(走廊服, "CR-TOL-OK", "ChainOK")
    _铺垫(db, "CR-TOL-OK", 10.0, 10.0 - 1e-06, "OK1")
    对齐报告 = 贯验服.执行("CR-TOL-OK")
    assert 对齐报告["结论"] == "对齐"
    锁 = 锁定服.手工装载({
        "走廊编号": "CR-TOL-OK", "源交易哈希": "0xallowchainok1111111111111111111111",
        "金额": 5.0, "锁定高度": 300101,
    })
    assert 锁["编号"], "对齐走廊不得被误拦"

    # 落差走廊：真缺口 5.0 > 公差，必须阻断且文案可读
    _加走廊(走廊服, "CR-TOL-BAD", "ChainBAD")
    _铺垫(db, "CR-TOL-BAD", 10.0, 5.0, "BAD1")
    落差报告 = 贯验服.执行("CR-TOL-BAD")
    assert 落差报告["结论"] == "落差"

    for 装载 in (
        lambda: 锁定服.手工装载({
            "走廊编号": "CR-TOL-BAD", "源交易哈希": "0xblockchainbad1111111111111111111111",
            "金额": 1.0, "锁定高度": 300102,
        }),
        lambda: 锁定服.从夹具装载("CR-TOL-BAD", "锁定样例_正常.json"),
    ):
        try:
            装载()
        except ValueError as exc:
            文案 = str(exc)
            assert "阻断" in 文案, "阻断文案要看得出是贯验落差拦截"
            assert "公差" in 文案, "阻断文案要带公差读数"
            assert 落差报告["编号"] in 文案, "阻断文案要带上落差报告编号"
        else:
            raise AssertionError("落差走廊新装载必须被阻断")


def test_切流双写面板诚实不互盖(tmp_path, monkeypatch):
    _新库(tmp_path, monkeypatch)
    from app.services import tolzero
    from app.services import tolzero_cutover as cut
    from app.services import tolzero_dualwrite as dual

    tolzero.commit_action()
    d = tolzero.dashboard()
    assert d["truth"] == "公差已亮", "修口钉死后真值必须亮起"
    assert d["panel_chip"] == d["truth"], "面板灯不得盖过真值（禁假绿）"
    assert d["aligned"] is True
    assert d["panel_pack_mismatch"] is False

    # 复测甲：切流账册拒回刷，指纹不得再是 stale
    g = cut.stale_refresh_guard()
    assert g["reject_refresh"] is True, "切流必须拒回刷"
    assert g["stale"] is False
    assert cut.board()["cutover_fp"] != "stale-fp"

    # 复测乙：只读归档收零公差错读影，双写两轨一致
    b = dual.dual_board()
    assert b["archive_count"] >= 1, "零公差错读影必须错读归档"
    影 = [r for r in tolzero.archive_rows() if "zero_read" in r["键"]]
    assert 影, "归档里要看得见零公差错读影"
    m = dual.mirror_live_flag("公差已亮")
    assert m["mismatch"] is False, "双写两轨不得互盖"
