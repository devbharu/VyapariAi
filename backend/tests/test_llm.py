from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet

from vyapari.api import create_app
from vyapari.config import Settings
from vyapari.container import build_container
from vyapari.db.seed import seed
from vyapari.llm.base import LlmError
from vyapari.llm.litellm_client import LiteLlmClient, LlmConfig, mask_secret, resolve_model
from vyapari.llm.manager import LlmConfigStore, LlmManager, StoredLlmConfig
from vyapari.llm.omniroute import OmniRouteClient

from .fakes import j, settings as base_settings


def _fake_resp(text: str):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


def test_resolve_model_handles_free_and_custom_providers():
    assert resolve_model("groq", "llama-3.3-70b-versatile") == "groq/llama-3.3-70b-versatile"
    assert resolve_model("groq", "groq/llama-3.3-70b-versatile") == "groq/llama-3.3-70b-versatile"
    assert resolve_model("groq", "openai/gpt-oss-120b") == "groq/openai/gpt-oss-120b"
    assert resolve_model("groq", "gpt-oss-120b") == "groq/openai/gpt-oss-120b"
    assert resolve_model("auto", "groq/gpt-oss-120b") == "groq/openai/gpt-oss-120b"
    assert resolve_model("groq", "qwen/qwen3-32b") == "groq/qwen/qwen3-32b"
    assert resolve_model("gemini", "gemini-2.5-flash") == "gemini/gemini-2.5-flash"
    assert resolve_model("openrouter", "meta-llama/llama-3.3-70b-instruct:free") == "openrouter/meta-llama/llama-3.3-70b-instruct:free"
    assert resolve_model("openrouter", "openrouter/google/gemma-3-27b-it:free") == "openrouter/google/gemma-3-27b-it:free"
    assert resolve_model("ollama", "llama3.2") == "ollama/llama3.2"
    assert resolve_model("openai_compatible", "auto") == "openai/auto"
    assert resolve_model("auto", "deepseek/deepseek-chat") == "deepseek/deepseek-chat"


def test_litellm_client_passes_credentials_and_uses_fallbacks():
    seen = []

    def fake_completion(**kwargs):
        seen.append(kwargs)
        if kwargs["model"].startswith("groq/"):
            raise RuntimeError("rate limit")
        return _fake_resp("Namaste")

    client = LiteLlmClient(
        LlmConfig(
            provider="groq",
            model="llama-3.3-70b-versatile",
            api_key="secret-key-1234",
            fallback_models=("openrouter/meta-llama/llama-3.3-70b-instruct:free",),
            timeout_s=15,
        ),
        completion_fn=fake_completion,
    )
    reply = client.complete([{"role": "user", "content": "hi"}], temperature=0.1, max_tokens=200)
    assert reply == "Namaste"
    assert [c["model"] for c in seen] == [
        "groq/llama-3.3-70b-versatile",
        "openrouter/meta-llama/llama-3.3-70b-instruct:free",
    ]
    assert seen[0]["api_key"] == "secret-key-1234" and seen[0]["timeout"] == 15


def test_litellm_client_wraps_errors_when_all_models_fail():
    def broken(**_kwargs):
        raise ValueError("bad api key")

    client = LiteLlmClient(LlmConfig(provider="gemini", model="gemini-2.5-flash", api_key="bad"), completion_fn=broken)
    with pytest.raises(LlmError) as exc:
        client.complete([{"role": "user", "content": "hi"}])
    assert "gemini/gemini-2.5-flash" in str(exc.value)


def test_llm_config_store_encrypts_api_key_at_rest(tmp_path):
    db_path = tmp_path / "connections.db"
    store = LlmConfigStore(db_path, Fernet(Fernet.generate_key()))
    secret = "gsk_super_secret_token_9876"
    store.save(StoredLlmConfig("groq", "llama-3.3-70b-versatile", secret, "", ()))
    raw = db_path.read_bytes()
    assert secret.encode() not in raw
    loaded = store.get()
    assert loaded is not None and loaded.api_key == secret
    assert mask_secret(secret) == "gsk_********9876"
    keys = store.list_keys()
    assert len(keys) == 1 and keys[0]["api_key_masked"] == "gsk_********9876" and keys[0]["encrypted"] is True
    history = store.list_history()
    assert len(history) == 1 and history[0]["event"] == "added" and history[0]["api_key_masked"] == "gsk_********9876"


def test_manager_defaults_to_omniroute_and_hot_swaps_from_ui(tmp_path):
    s = base_settings(tmp_path)
    store = LlmConfigStore(s.connections_db_path, Fernet(Fernet.generate_key()))
    calls = []

    def fake_completion(**kwargs):
        calls.append(kwargs)
        return _fake_resp(j(kind="chat", statements=[], message="Plugged in!"))

    mgr = LlmManager(s, store, completion_fn=fake_completion)
    assert isinstance(mgr.client(), OmniRouteClient)
    assert mgr.public_config()["source"] == "omniroute"

    # Plug in Groq via UI config without restarting the server
    saved = mgr.save_config({
        "provider": "groq",
        "model": "llama-3.3-70b-versatile",
        "api_key": "gsk_1234567890",
    })
    assert saved["source"] == "ui"
    assert saved["effective_model"] == "groq/llama-3.3-70b-versatile"
    assert saved["has_api_key"] is True and saved["api_key_preview"] == "gsk_********7890"
    assert "gsk_1234567890" not in str(saved)

    # Known provider works with ONLY provider + api_key (auto-sets model)
    added_state = mgr.add_key({"provider": "gemini", "api_key": "AIzaKey12345678"})
    assert added_state["active"]["effective_model"] == "gemini/gemini-2.5-flash"
    assert added_state["active"]["api_key_preview"] == "AIza********5678"
    assert len(added_state["keys"]) == 2

    # Switching provider without a key does NOT carry over previous provider's key
    switched = mgr.save_config({"provider": "ollama", "model": "llama3.2", "api_key": "", "base_url": "http://localhost:11434"})
    assert switched["has_api_key"] is False

    # Build real container + agent using DynamicLlmClient and run a turn
    c = build_container(s, llm_manager=mgr)
    seed(c.database)
    app_client = create_app(c).test_client()
    turn = app_client.post("/api/agent/turn", json={"text": "hello", "mode": "assistant", "reply_language": "en-IN"})
    assert turn.status_code == 200
    assert turn.get_json()["text"] == "Plugged in!"
    assert calls[-1]["model"] == "ollama/llama3.2" and calls[-1]["api_base"] == "http://localhost:11434"

    # Resetting reverts back to .env / OmniRoute
    reverted = mgr.clear_config()
    assert reverted["source"] == "omniroute"


def test_env_settings_activate_litellm_without_ui_override(tmp_path):
    base = base_settings(tmp_path)
    s = Settings(**{**base.__dict__, "llm_provider": "gemini", "llm_model": "gemini-2.5-flash", "llm_api_key": "AIzaTestKey99"})
    store = LlmConfigStore(s.connections_db_path, Fernet(Fernet.generate_key()))
    mgr = LlmManager(s, store, completion_fn=lambda **kw: _fake_resp("OK"))
    pub = mgr.public_config()
    assert pub["source"] == "env" and pub["effective_model"] == "gemini/gemini-2.5-flash" and pub["has_api_key"] is True
    res = mgr.test_connection()
    assert res == {"ok": True, "model": "gemini/gemini-2.5-flash", "reply": "OK"}


def test_llm_http_routes_save_test_and_reset(tmp_path):
    s = base_settings(tmp_path)
    store = LlmConfigStore(s.connections_db_path, Fernet(Fernet.generate_key()))

    def fake_completion(**kwargs):
        if kwargs.get("api_key") == "bad":
            raise RuntimeError("Unauthorized")
        return _fake_resp("OK")

    mgr = LlmManager(s, store, completion_fn=fake_completion)
    c = build_container(s, llm_manager=mgr)
    seed(c.database)
    client = create_app(c).test_client()

    providers = client.get("/api/llm/providers").get_json()
    ids = {p["id"] for p in providers}
    assert {"groq", "gemini", "openrouter", "ollama", "mistral", "openai", "anthropic"} <= ids

    assert client.put("/api/llm/config", json={"provider": "auto", "model": ""}).status_code == 400

    saved = client.put("/api/llm/config", json={
        "provider": "openrouter",
        "model": "meta-llama/llama-3.3-70b-instruct:free",
        "api_key": "sk-or-test-123456",
    })
    assert saved.status_code == 200
    body = saved.get_json()
    assert body["effective_model"] == "openrouter/meta-llama/llama-3.3-70b-instruct:free"
    assert "sk-or-test-123456" not in saved.get_data(as_text=True)

    ok_test = client.post("/api/llm/test", json={"provider": "groq", "model": "llama-3.3-70b-versatile", "api_key": "good"})
    assert ok_test.status_code == 200 and ok_test.get_json()["ok"] is True

    bad_test = client.post("/api/llm/test", json={"provider": "groq", "model": "llama-3.3-70b-versatile", "api_key": "bad"})
    assert bad_test.status_code == 502 and bad_test.get_json()["error"]["code"] == "llm_failed"

    cleared = client.delete("/api/llm/config")
    assert cleared.status_code == 200 and cleared.get_json()["source"] == "omniroute"


def test_llm_keys_lifecycle_encryption_and_history(tmp_path):
    s = base_settings(tmp_path)
    store = LlmConfigStore(s.connections_db_path, Fernet(Fernet.generate_key()))
    mgr = LlmManager(s, store, completion_fn=lambda **_kw: _fake_resp("OK"))
    c = build_container(s, llm_manager=mgr)
    seed(c.database)
    client = create_app(c).test_client()

    # Known provider requires only provider + api_key (auto-sets model)
    assert client.post("/api/llm/keys", json={"provider": "groq", "api_key": ""}).status_code == 400

    res1 = client.post("/api/llm/keys", json={"provider": "groq", "api_key": "gsk_live_secret_9999"})
    assert res1.status_code == 200
    body1 = res1.get_json()
    assert body1["active"]["effective_model"] == "groq/llama-3.3-70b-versatile"
    assert body1["keys"][0]["api_key_masked"] == "gsk_********9999"
    groq_id = body1["keys"][0]["id"]

    res2 = client.post("/api/llm/keys", json={"provider": "gemini", "api_key": "AIzaSecretKey1234"})
    assert res2.status_code == 200
    body2 = res2.get_json()
    assert body2["active"]["effective_model"] == "gemini/gemini-2.5-flash"
    assert len(body2["keys"]) == 2
    gemini_id = next(k["id"] for k in body2["keys"] if k["provider"] == "gemini")

    # Test & re-activate first key
    assert client.post(f"/api/llm/keys/{groq_id}/test").status_code == 200
    act = client.post(f"/api/llm/keys/{groq_id}/activate").get_json()
    assert act["active"]["active_key_id"] == groq_id

    # Delete second key and verify history records added, tested, activated, deleted (never raw keys)
    deleted = client.delete(f"/api/llm/keys/{gemini_id}").get_json()
    assert len(deleted["keys"]) == 1
    events = [h["event"] for h in deleted["history"]]
    assert {"added", "tested", "activated", "deleted"} <= set(events)

    raw_db = s.connections_db_path.read_bytes()
    assert b"gsk_live_secret_9999" not in raw_db and b"AIzaSecretKey1234" not in raw_db

