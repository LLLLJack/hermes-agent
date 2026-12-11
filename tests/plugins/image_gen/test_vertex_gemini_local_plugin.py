"""Behavior tests for the VPS-local Vertex image provider."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parents[3]


def _load_plugin():
    path = ROOT / "plugins/image_gen/vertex-gemini/__init__.py"
    spec = importlib.util.spec_from_file_location("vps_vertex_gemini_image", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_provider_declares_image_edit_capabilities(tmp_path: Path):
    module = _load_plugin()
    provider = module.VertexGeminiImageGenProvider()

    assert provider.capabilities() == {
        "modalities": ["text", "image"],
        "max_reference_images": 14,
        "aspect_ratios": list(module._NANO_BANANA_ASPECT_RATIOS),
        "image_sizes": ["1K", "2K", "4K"],
        "default_image_size": "2K",
    }

    source = tmp_path / "source.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\nlocal-test")
    with httpx.Client() as client:
        part = module._image_part(str(source), client)

    body = module._request_body("edit this", "portrait", {}, [part])
    assert part["inlineData"]["mimeType"] == "image/png"
    assert body["contents"]["parts"] == [{"text": "edit this"}, part]
    assert body["generationConfig"]["imageConfig"]["aspectRatio"] == "9:16"


def test_runtime_reuses_official_vertex_credentials(monkeypatch):
    module = _load_plugin()
    monkeypatch.setattr(
        module,
        "get_vertex_credentials",
        lambda: ("short-lived-token", "credential-project"),
    )
    monkeypatch.setattr(
        module,
        "_load_config",
        lambda: {"vertex": {"project_id": "configured-project", "region": "global"}},
    )
    monkeypatch.setattr(module, "_scoped_env", lambda _name: "")

    runtime = module._resolve_runtime()

    assert runtime == {
        "token": "short-lived-token",
        "project": "configured-project",
        "region": "global",
        "base_url": (
            "https://aiplatform.googleapis.com/v1/projects/configured-project/"
            "locations/global/publishers/google"
        ),
    }


def test_scoped_vertex_model_config_wins_over_top_level(monkeypatch):
    module = _load_plugin()
    monkeypatch.setattr(
        module,
        "_load_config",
        lambda: {
            "image_gen": {
                "model": "gpt-image-2",
                "vertex-gemini": {"model": "gemini-2.5-flash-image"},
            }
        },
    )
    monkeypatch.setattr(module, "_scoped_env", lambda _name: "")

    assert module._resolve_model()[0] == "gemini-2.5-flash-image"


def test_nano_banana_3_is_default_and_supports_full_output_controls(monkeypatch):
    module = _load_plugin()
    monkeypatch.setattr(module, "_load_config", lambda: {})
    monkeypatch.setattr(module, "_scoped_env", lambda _name: "")

    model, meta = module._resolve_model()
    assert model == "gemini-nano-banana-3"
    assert tuple(meta["image_sizes"]) == ("1K", "2K", "4K")
    assert "1:8" in meta["aspect_ratios"]
    assert "21:9" in meta["aspect_ratios"]

    body = module._request_body("panorama", "1:8", meta, [], image_size="4K")
    assert body["generationConfig"]["responseFormat"][0]["image"] == {
        "aspectRatio": "ASPECT_RATIO_ONE_BY_EIGHT",
        "imageSize": "IMAGE_SIZE_FOUR_K",
    }
    assert "imageConfig" not in body["generationConfig"]


def test_nano_banana_21_keeps_legacy_aspect_aliases_and_safe_defaults(monkeypatch):
    module = _load_plugin()
    meta = module._MODELS["gemini-nano-banana-2.1"]

    assert module._resolve_aspect_ratio("landscape", meta) == "16:9"
    assert module._resolve_aspect_ratio("portrait", meta) == "9:16"
    assert module._resolve_aspect_ratio("not-a-ratio", meta) == "16:9"
    assert module._resolve_image_size("2k", meta) == "2K"
    assert module._resolve_image_size("bogus", meta) == "2K"


def test_parse_image_skips_internal_thought_image():
    module = _load_plugin()
    payload = {
        "candidates": [{
            "content": {
                "parts": [
                    {
                        "thought": True,
                        "inlineData": {"mimeType": "image/png", "data": "dGhvdWdodA=="},
                    },
                    {
                        "inlineData": {"mimeType": "image/png", "data": "ZmluYWw="},
                    },
                ]
            }
        }]
    }
    data, extension = module._parse_image(payload)
    assert data == "ZmluYWw="
    assert extension == "png"

def test_default_vertex_model_is_independent_of_primary_codex_image_default(monkeypatch):
    module = _load_plugin()
    monkeypatch.setattr(module, "_scoped_env", lambda _name: "")
    monkeypatch.setattr(module, "_load_config", lambda: {"image_gen": {"provider": "openai-codex", "model": "gpt-image-2-high"}})
    model, meta = module._resolve_model()
    assert model == "gemini-nano-banana-3"
    assert module.VertexGeminiImageGenProvider().list_models()[0]["id"] == model
    assert module._resolve_image_size(None, meta) == "2K"
    assert module._resolve_model("gemini-nano-banana-2.1")[0] == "gemini-nano-banana-2.1"


def test_generation_reports_server_version_and_scopes_request_auth(monkeypatch, tmp_path):
    module = _load_plugin()
    seen = []
    def handler(request):
        seen.append((request.url.host, "authorization" in request.headers))
        if request.method == "GET":
            return httpx.Response(200, content=b"test image", headers={"content-type": "image/png"})
        return httpx.Response(200, json={"modelVersion": "gemini-nano-banana-3", "candidates": [{"content": {"parts": [
            {"inlineData": {"mimeType": "image/png", "data": "ZmluYWw="}},
        ]}}]})
    original_client = httpx.Client
    monkeypatch.setattr(module.httpx, "Client",
        lambda **kw: original_client(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(module, "_resolve_runtime", lambda: {
        "token": "unit-test", "region": "global", "project": "test", "base_url": "https://model.test/v1"})
    monkeypatch.setattr(module, "_load_config", lambda: {})
    monkeypatch.setattr(module, "_scoped_env", lambda _: "")
    monkeypatch.setattr(module, "save_b64_image", lambda *a, **kw: tmp_path / "image.png")
    result = module.VertexGeminiImageGenProvider().generate("make it a square", image_url="https://reference.test/sample.png")
    assert result["success"] and result["model"] == result["reported_model"] == "gemini-nano-banana-3"
    assert result["source_images"] == 1 and result["image_size"] == "2K"
    assert seen == [("reference.test", False), ("model.test", True)]
