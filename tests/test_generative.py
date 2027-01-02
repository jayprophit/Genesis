import pytest

from genesis_model.generative import (
    CapabilityUnavailableError,
    GenerationRequest,
    GenerationResult,
    GenerativeSkills,
    LocalTextGenerationBackend,
)


class RecordingTextBackend:
    def __init__(self):
        self.messages = None
        self.tools = None

    def generate(self, messages, tools):
        self.messages = messages
        self.tools = tools
        return "Generated text"


def test_local_text_skill_calls_backend_without_tools():
    backend = RecordingTextBackend()
    skills = GenerativeSkills()
    skills.register("text", LocalTextGenerationBackend(backend))

    result = skills.generate(GenerationRequest("text", "Write a short welcome."))

    assert result == GenerationResult("text", "Generated text", "text/plain; charset=utf-8")
    assert backend.messages[-1]["content"] == "Write a short welcome."
    assert backend.tools == []
    assert skills.available_modalities == ("text",)


@pytest.mark.parametrize("modality", ["image", "sound", "music", "video", "3d", "other"])
def test_unconfigured_modalities_fail_explicitly(modality):
    with pytest.raises(CapabilityUnavailableError, match=f"No local {modality}"):
        GenerativeSkills().generate(GenerationRequest(modality, "create something"))


def test_media_backend_must_return_matching_modality():
    class ImageBackend:
        def generate(self, request):
            return GenerationResult("image", b"image-data", "image/png")

    skills = GenerativeSkills()
    skills.register("image", ImageBackend())
    assert skills.generate(GenerationRequest("image", "a blue circle")).content == b"image-data"

    class WrongModalityBackend:
        def generate(self, request):
            return GenerationResult("text", "not an image", "text/plain")

    other_skills = GenerativeSkills()
    other_skills.register("image", WrongModalityBackend())
    with pytest.raises(TypeError, match="mismatched"):
        other_skills.generate(GenerationRequest("image", "a blue circle"))


def test_requests_validate_modality_prompt_and_json_options():
    with pytest.raises(ValueError, match="unsupported modality"):
        GenerationRequest("unknown", "prompt")
    with pytest.raises(ValueError, match="prompt"):
        GenerationRequest("text", "  ")
    with pytest.raises(ValueError, match="finite JSON"):
        GenerationRequest("text", "prompt", {"not_json": object()})


def test_duplicate_or_invalid_backend_registration_is_rejected():
    skills = GenerativeSkills()
    skills.register("text", LocalTextGenerationBackend(RecordingTextBackend()))
    with pytest.raises(ValueError, match="already registered"):
        skills.register("text", LocalTextGenerationBackend(RecordingTextBackend()))
    with pytest.raises(TypeError, match="generate"):
        skills.register("sound", object())
