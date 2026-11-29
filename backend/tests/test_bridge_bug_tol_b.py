"""bridge-bug-09 · 失败测乙：桥规把零公差影误标配置绿（桥规键粉饰层）。

桥规页与贯验共用一把公差键：读数必须来自桥规真值，
零公差错读影不得被粉饰成配置绿。
"""
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def _新库(tmp_path, monkeypatch):
    import app.db as db
    monkeypatch.setattr(db, "数据目录", tmp_path)
    monkeypatch.setattr(db, "库路径", tmp_path / "桥索.db")
    from app.seed import 确保种子
    确保种子()
    return db


def test_桥规公差读数不粉饰(tmp_path, monkeypatch):
    _新库(tmp_path, monkeypatch)
    from app.services import 桥规 as 规

    assert not hasattr(规, "零公差粉饰"), "零公差粉饰必须拆除，不得留假绿口"

    规.改("贯验差额公差", "0.25")
    状态 = 规.公差读数()
    assert abs(状态["公差读值"] - 0.25) < 1e-12, "公差读值必须等于桥规配置真值"
    assert 状态["公差配置"] == "0.25"
    assert 状态["配置灯"] == "绿", "读数与配置一致且为正才配绿"


def test_零公差影不得标配置绿(tmp_path, monkeypatch):
    _新库(tmp_path, monkeypatch)
    from app.services import 桥规 as 规

    规.改("贯验差额公差", "0")
    状态 = 规.公差读数()
    assert 状态["公差读值"] == 0.0
    assert 状态["配置灯"] == "红", "零公差错读影不得误标配置绿"


def test_缺键公差影不得标配置绿(tmp_path, monkeypatch):
    _新库(tmp_path, monkeypatch)
    import app.db as db
    from app.services import 桥规 as 规

    conn = db.连接()
    try:
        conn.execute("DELETE FROM 桥规 WHERE 键='贯验差额公差'")
        conn.commit()
    finally:
        conn.close()
    状态 = 规.公差读数()
    assert 状态["配置灯"] == "红", "公差键缺失也是错读影，不得标绿"
