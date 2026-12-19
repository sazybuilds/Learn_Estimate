import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from app.main import app
from app.services.llm import (
    EvaluationOutput,
    GeminiProvider,
    LLMConfigurationError,
    LLMResponseError,
    QuestionOutput,
)


class RecordedModels:
    def __init__(self, responses):
        self.responses = iter(responses)

    def generate_content(self, **_kwargs):
        return SimpleNamespace(text=next(self.responses))


def _provider(*responses):
    provider = GeminiProvider.__new__(GeminiProvider)
    provider.client = SimpleNamespace(models=RecordedModels(responses))
    return provider


def test_gemini_provider_validates_recorded_json_responses():
    provider = _provider(
        '[{"chunk_index":0,"name":"Cellular respiration"}]',
        '{"text":"Explain ATP production.","difficulty":0.65}',
        '{"score":0.8,"strengths":["ATP"],"gaps":["oxygen"],"confidence":0.9}',
    )

    assert provider.extract_concepts(["passage"])[0]["name"] == "Cellular respiration"
    assert provider.generate_question("ATP", "passage", 0.6) == {
        "text": "Explain ATP production.",
        "difficulty": 0.65,
    }
    assert provider.evaluate("question", "answer", "passage") == {
        "score": 0.8,
        "strengths": ["ATP"],
        "gaps": ["oxygen"],
        "confidence": 0.9,
    }


def test_gemini_provider_uses_general_knowledge_without_a_reference(monkeypatch):
    provider = _provider()
    prompts = []

    def record_prompt(prompt, _schema):
        prompts.append(prompt)
        return EvaluationOutput(
            score=0.8,
            strengths=["explains the process"],
            gaps=[],
            confidence=0.7,
        )

    monkeypatch.setattr(provider, "_json", record_prompt)

    provider.evaluate(
        "How does photosynthesis store energy?",
        "It stores energy in glucose.",
        "Photosynthesis",
        reference_provided=False,
    )

    assert "general knowledge" in prompts[0]
    assert "<topic>Photosynthesis</topic>" in prompts[0]
    assert "ONLY against the supplied lesson passage" not in prompts[0]


@pytest.mark.parametrize(
    ("response", "schema"),
    [
        ("not json", TypeAdapter(QuestionOutput)),
        ('{"text":"Question","difficulty":1.5}', TypeAdapter(QuestionOutput)),
        (
            '{"score":-0.1,"strengths":[],"gaps":[],"confidence":0.5}',
            TypeAdapter(EvaluationOutput),
        ),
    ],
)
def test_gemini_provider_rejects_malformed_or_out_of_range_output(response, schema):
    provider = _provider(response)

    with pytest.raises(LLMResponseError):
        provider._json(response, schema)


def test_gemini_provider_requires_one_concept_per_chunk():
    provider = _provider(json.dumps([{"chunk_index": 0, "name": "First"}]))

    with pytest.raises(LLMResponseError, match="one concept for each passage"):
        provider.extract_concepts(["first passage", "second passage"])


def test_gemini_provider_requires_api_key(monkeypatch):
    monkeypatch.setattr("app.services.llm.config.GEMINI_API_KEY", "")

    with pytest.raises(LLMConfigurationError, match="GEMINI_API_KEY is required"):
        GeminiProvider()


def test_invalid_gemini_response_is_a_gateway_error(monkeypatch):
    client = TestClient(app)
    provider = _provider("[]")
    monkeypatch.setattr("app.services.exam.get_provider", lambda: provider)

    response = client.post(
        "/api/sources",
        json={"title": "Test", "text": "A sufficiently long lecture passage for validation."},
    )

    assert response.status_code == 502
    assert "could not complete" in response.json()["detail"]


def test_missing_gemini_key_is_a_service_unavailable_error(monkeypatch):
    client = TestClient(app)
    monkeypatch.setattr("app.services.llm.config.GEMINI_API_KEY", "")
    monkeypatch.setattr("app.services.exam.get_provider", GeminiProvider)

    response = client.post(
        "/api/sources",
        json={"title": "Test", "text": "A sufficiently long lecture passage for validation."},
    )

    assert response.status_code == 503
    assert "GEMINI_API_KEY is required" in response.json()["detail"]
