from pathlib import Path
from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest


def test_ui(client: TestClient) -> None:
    calls = []

    def request(method: str, url: str, **kwargs: Any) -> Any:
        kwargs.pop("timeout")
        calls.append(url.split("/", 3)[3])
        return client.request(method, "/" + url.split("/", 3)[3], **kwargs)

    with patch("httpx.request", request):
        ui = AppTest.from_file(
            str(Path(__file__).resolve().parents[1] / "ui.py"), default_timeout=30
        )
        ui.run()
        ui.radio[0].set_value("Регистрация").run()
        ui.text_input[0].input("test_streamlit")
        ui.text_input[1].input("test_password")
        ui.button[0].click().run()
        assert not ui.exception and not ui.error
        assert calls == ["auth/signup"]
        ui.sidebar.radio[0].set_value("Моя анкета").run()
        assert len(ui.number_input) == 17
        ui.sidebar.radio[0].set_value("Прогноз").run()
        ui.button[0].click().run()
        assert "43.7%" in ui.success[0].value
        ui.sidebar.radio[0].set_value("История").run()
        assert len(ui.dataframe) == 1 and not ui.exception
        ui.checkbox[0].check().run()
        ui.button[0].click().run()
        assert not ui.dataframe
        ui.sidebar.radio[0].set_value("О сервисе").run()
        assert not ui.exception and not ui.error
        ui.sidebar.button[-1].click().run()
        assert len(ui.text_input) == 2
        ui.text_input[0].input("test_streamlit")
        ui.text_input[1].input("test_password")
        ui.button[0].click().run()
        assert not ui.exception and not ui.error and ui.sidebar.radio
