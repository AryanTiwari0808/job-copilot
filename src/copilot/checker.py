"""Rules that text must pass before it reaches a person. Plain Python, no LLM."""

import re

_PLACEHOLDER = re.compile(r"\[[A-Za-z][^\[\]\n]*\](?!\()|\{\{[^{}\n]+\}\}")


def find_placeholders(text: str) -> list[str]:
    """Return leftover template text such as "[Your Name]" or "{{company}}".

    Markdown links like [GitHub](https://...) are not placeholders.
    """
    return _PLACEHOLDER.findall(text)
