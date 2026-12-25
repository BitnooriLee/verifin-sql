from types import SimpleNamespace


class FakeClient:
    """Pretends to be anthropic.Anthropic(): returns prepared responses in order."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        self.messages = self          # so client.messages.create(...) works

    def create(self, **kwargs):
        # copy the list: ask() keeps appending to the same list after this call
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        if len(self.responses) > 1:
            return self.responses.pop(0)
        return self.responses[0]


def tool_call(name, tokens=(100, 20), **inputs):
    block = SimpleNamespace(type="tool_use", id="toolu_1", name=name, input=inputs)
    usage = SimpleNamespace(input_tokens=tokens[0], output_tokens=tokens[1])
    return SimpleNamespace(stop_reason="tool_use", content=[block], usage=usage)