"""Safe, presentation-only rendering for program descriptions."""

import markdown
import nh3

_ALLOWED_TAGS = {
    "p", "br", "strong", "em", "h1", "h2", "h3", "ul", "ol", "li",
    "a", "blockquote", "hr", "code", "pre",
}
_ALLOWED_ATTRIBUTES = {"a": {"href", "title"}}


def render_description(value: str) -> str:
    rendered = markdown.markdown(
        value or "", extensions=["extra", "sane_lists", "nl2br"], output_format="html5"
    )
    return nh3.clean(
        rendered,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRIBUTES,
        url_schemes={"http", "https", "mailto"},
    )
