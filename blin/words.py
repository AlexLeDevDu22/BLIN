"""Text to tokens and back, and the way a model wants a conversation written, for any model: its file holds the words, the rules
to cut a text into them (read by the engine) and a template of its conversations."""

import functools
import json
import secrets
import unicodedata
from datetime import datetime

from jinja2 import TemplateError, nodes
from jinja2.ext import Extension
from jinja2.sandbox import ImmutableSandboxedEnvironment
from jinja2.utils import Namespace

from blin.engines import LlamaCppShard, outline
from blin.weights import facts

PLAIN = "{% for m in messages %}{{ m.content }}\n\n{% endfor %}"  # a model that was never taught to talk


class Generation(Extension):
    """{% generation %} marks what a model learns from: it changes nothing of the text."""
    tags = {"generation"}

    def parse(self, parser):
        line = next(parser.stream).lineno
        return nodes.Scope(parser.parse_statements(["name:endgeneration"], drop_needle=True)).set_lineno(line)


class Values(Namespace):
    """The template of a model is code that somebody published: it must not reach the inside of Python."""
    def __init__(*args, **kwargs):
        if any(k.startswith("_") for k in dict(*args[1:], **kwargs)):
            raise TemplateError("a name that starts with _")
        Namespace.__init__(*args, **kwargs)

    def __setitem__(self, name, value):
        if name.startswith("_"):
            raise TemplateError("a name that starts with _")
        Namespace.__setitem__(self, name, value)


def template(source: str):
    def refuse(why):
        raise TemplateError(why)

    env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True, extensions=["jinja2.ext.loopcontrols", Generation])
    env.filters["tojson"] = lambda x, ensure_ascii=False, indent=None, separators=None, sort_keys=False: json.dumps(
        x, ensure_ascii=ensure_ascii, indent=indent, separators=separators, sort_keys=sort_keys)
    env.globals |= {"raise_exception": refuse, "strftime_now": lambda f: datetime.now().strftime(f), "namespace": Values,
                    "dict": lambda *a, **k: dict(*a, **k)}
    return env.from_string(source)


class Words:
    def __init__(self, engine: LlamaCppShard, facts: dict):
        self.engine = engine
        self.bos, self.pieces, self.ends = engine.words()
        self.nfc = facts.get("tokenizer.ggml.normalizer.nfc", False)  # é is one character, not e and an accent
        name = lambda key: self.decode([i]) if (i := facts.get(f"tokenizer.ggml.{key}_token_id")) is not None else ""
        self.known = {"bos_token": name("bos"), "eos_token": name("eos")}
        self.template = template(facts.get("tokenizer.chat_template") or PLAIN)
        # what ends an answer in a conversation, if it is a word of its own: finds the conversations a line still holds
        ids = self.encode(self.chat([{"role": "user", "content": "x"}], more=True), start=False)
        self.close = self.decode(ids[:1]) if ids and ids[0] in self.ends else None

    def encode(self, text: str, start: bool = True) -> list[int]:
        """start: the text is not the rest of another one. Some models read a word of theirs before any text."""
        ids = self.engine.tokens(unicodedata.normalize("NFC", text) if self.nfc else text)
        return [self.bos, *ids] if start and self.bos >= 0 and ids[:1] != [self.bos] else ids

    def decode(self, ids) -> str:
        return b"".join(self.pieces[i] for i in ids).decode(errors="replace")

    def chat(self, messages: list[dict], more: bool = False) -> str:
        """The messages up to a question, as the model wants to read them before it answers. more: they follow an answer."""
        mark = secrets.token_hex(16)
        before = [{"role": "user", "content": "x"}, {"role": "assistant", "content": mark}] if more else []
        text = self.template.render(messages=before + messages, add_generation_prompt=True, enable_thinking=False, thinking=False,
                                    tools=None, documents=None, **self.known)
        return text.rsplit(mark, 1)[-1]


@functools.cache
def words(model: str, quant: str | None = None) -> Words:
    return Words(outline(model, quant), facts(model, quant))
