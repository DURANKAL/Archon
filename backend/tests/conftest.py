import importlib, os, sys, threading, time
import dotenv
import pytest, uvicorn

from tests import fake_provider

PORT = 9101


@pytest.fixture(scope="session", autouse=True)
def fake_server():
    server = uvicorn.Server(uvicorn.Config(fake_provider.app, port=PORT, log_level="error"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    while not server.started:
        time.sleep(0.05)
    yield
    server.should_exit = True


@pytest.fixture
def archon(tmp_path, monkeypatch):
    """Fresh copy of the app for each test. Call it with env overrides; returns the llm module."""
    def make(**env):
        # app/config.py calls load_dotenv(), which would refill every variable deleted below from your real
        # backend/.env (keys, model names, limits) and make results depend on your machine. Turn it off for tests.
        monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: False)
        for k in list(os.environ):
            if k.endswith("_API_KEY") or k.startswith(("ROLE_", "GROQ_", "NVIDIA_", "OPENROUTER_", "CEREBRAS_", "GEMINI_")):
                monkeypatch.delenv(k, raising=False)
        base = f"http://127.0.0.1:{PORT}/v1"
        defaults = dict(USAGE_FILE=str(tmp_path / "usage.json"), FIRST_TOKEN_TIMEOUT_SECONDS="1",
                        DATABASE_PATH=str(tmp_path / "router-test.db"),
                        GROQ_BASE_URL=base, NVIDIA_BASE_URL=base, OPENROUTER_BASE_URL=base,
                        OPENROUTER_MODEL="meta/model:free")
        for k, v in {**defaults, **env}.items():
            monkeypatch.setenv(k, v)
        for m in [m for m in sys.modules if m == "app" or m.startswith("app.")]:
            del sys.modules[m]
        from app import gemini
        async def fake_gemini(messages, report):
            report.tokens_in, report.tokens_out = 11, 5
            yield "answer-from-gemini"
        monkeypatch.setattr(gemini, "stream", fake_gemini)
        llm = importlib.import_module("app.llm")
        return llm
    return make