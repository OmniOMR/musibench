"""Building HTML: elements with their text escaped, as a small builder.

`Html` is markup that is already safe to put into the page. Any plain `str`
given as a child is text and is escaped, so a page name or an error message
from a model can never break the report.

    el("td", "a < b", class_="number")   ->   <td class="number">a &lt; b</td>
"""

import html
from collections.abc import Iterable


class Html(str):
    """Markup that is already escaped."""


def escape(text: object) -> Html:
    return Html(html.escape(str(text), quote=True))


def raw(markup: str) -> Html:
    """Markup written by Musibench itself, e.g. an SVG chart."""
    return Html(markup)


def render_child(child: object) -> str:
    if child is None:
        return ""
    if isinstance(child, Html):
        return child
    if isinstance(child, str | int | float):
        return escape(child)
    if isinstance(child, Iterable):
        return "".join(render_child(item) for item in child)
    raise TypeError(f"not a child of an element: {child!r}")


VOID = {"br", "img", "meta", "hr", "col"}


def el(tag: str, *children: object, **attributes: object) -> Html:
    """An element. `class_` is `class`; `None` and `False` leave an attribute out."""
    parts = [tag]
    for name, value in attributes.items():
        if value is None or value is False:
            continue
        name = name.rstrip("_").replace("_", "-")
        parts.append(name if value is True else f'{name}="{escape(value)}"')
    opening = f"<{' '.join(parts)}>"
    if tag in VOID:
        return Html(opening)
    return Html(f"{opening}{render_child(children)}</{tag}>")


def join(*children: object) -> Html:
    return Html(render_child(children))
