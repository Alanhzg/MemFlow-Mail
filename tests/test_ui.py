"""测试 Streamlit 页面可执行。Tests that the Streamlit app can render."""

from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_streamlit_app_renders_inbox(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMFLOW_DB_PATH", str(tmp_path / "ui.sqlite3"))

    script = Path(__file__).parents[1] / "app" / "streamlit_app.py"
    app = AppTest.from_file(script).run(timeout=10)

    assert not app.exception
    assert app.header[0].value == "模拟收件箱"
    assert app.sidebar.radio[0].value == "模拟收件箱"


def test_open_message_button_navigates_to_detail(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMFLOW_DB_PATH", str(tmp_path / "navigation.sqlite3"))
    script = Path(__file__).parents[1] / "app" / "streamlit_app.py"
    app = AppTest.from_file(script).run(timeout=10)

    app.button[0].click().run(timeout=10)

    assert not app.exception
    assert app.header[0].value == "邮件详情"
    assert app.sidebar.radio[0].value == "邮件详情"


def test_app_package_is_importable_from_installed_environment():
    """防止 Streamlit 入口再次因项目未安装而找不到 app。"""

    from app.service import MailWorkflowService

    assert MailWorkflowService.__module__ == "app.service"
