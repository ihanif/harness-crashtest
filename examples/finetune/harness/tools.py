"""Tool registry: plain functions become model-callable tools, each with a side-effect tier.

Tiers (BP-P1): read < write < external < irreversible. The permission gate decides per tier.
`key` names the argument that permission rules match against, e.g. "command" for a shell tool.
`path` names the argument that is a filesystem path; the gate confines it to the policy roots.
"""
import inspect
import typing
from dataclasses import dataclass
from typing import Callable

TIERS = ("read", "write", "external", "irreversible")
_JSON = {str: "string", int: "integer", float: "number", bool: "boolean", list: "array", dict: "object"}


@dataclass
class Tool:
    name: str
    fn: Callable
    description: str
    schema: dict
    tier: str
    key: str | None
    path: str | None = None


class Registry:
    def __init__(self):
        self.tools: dict[str, Tool] = {}

    def tool(self, tier="read", key=None, name=None, path=None):
        """Decorator. The docstring is the description; type hints become the JSON schema."""
        def wrap(fn):
            hints = typing.get_type_hints(fn)
            params = inspect.signature(fn).parameters
            props = {p: {"type": _JSON.get(typing.get_origin(hints.get(p)) or hints.get(p), "string")} for p in params}
            required = [p for p, v in params.items() if v.default is inspect.Parameter.empty]
            schema = {"type": "object", "properties": props, "required": required}
            self.add(name or fn.__name__, fn, inspect.getdoc(fn) or fn.__name__, schema, tier, key or next(iter(params), None), path)
            return fn
        return wrap

    def add(self, name, fn, description, schema, tier, key=None, path=None):
        assert tier in TIERS, f"unknown tier {tier!r}"
        self.tools[name] = Tool(name, fn, description, schema, tier, key, path)

    def schemas(self) -> list[dict]:
        # Insertion order, so the tools prefix stays byte-identical across requests (BP-C5).
        return [{"name": t.name, "description": t.description, "input_schema": t.schema} for t in self.tools.values()]


if __name__ == "__main__":
    r = Registry()

    @r.tool(tier="irreversible", key="sku")
    def buy(sku: str, qty: int, notes: list[str] = []):
        """Buy stock from the supplier."""

    s = r.schemas()[0]
    assert s["name"] == "buy" and s["description"] == "Buy stock from the supplier."
    assert s["input_schema"]["properties"] == {"sku": {"type": "string"}, "qty": {"type": "integer"}, "notes": {"type": "array"}}
    assert s["input_schema"]["required"] == ["sku", "qty"]
    assert r.tools["buy"].tier == "irreversible" and r.tools["buy"].key == "sku"
    print("tools ok")
