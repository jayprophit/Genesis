from genesis_model import eval as eval_module


def test_tool_format_eval_uses_training_chat_and_tool_context(monkeypatch):
    observed = {}

    def fake_generate_text(model, tokenizer, prompt, **kwargs):
        observed.update(prompt=prompt, **kwargs)
        return '<|tool_call|>{"name":"calculator","arguments":{"expression":"12 * 9"}}<|/tool_call|>'

    monkeypatch.setattr(eval_module, "generate_text", fake_generate_text)
    case = eval_module.TOOL_CASES[0]

    report = eval_module.tool_format_accuracy(
        object(), object(), [case], max_cases=1
    )

    assert observed["prompt"] == case["prompt"]
    assert observed["system"] == "You are Genesis."
    assert observed["tools"] == case["tools"]
    assert report["format_valid"] == 1
    assert report["correct_tool"] == 1
