"""Rewrite only local Markdown and HTML destinations in a ZIP document."""

import re
from collections.abc import Iterable, Iterator, Set
from urllib.parse import urljoin

import uuid_utils.compat as uuid

# Keep the brackets around <destinations> and any title outside the replacement.
_DESTINATION = r"<[^<>\n]+>|(?:[^\s()<>\\]|\\.|\([^()\n]*\))+"
_TITLE = r"""(?:[ \t]+(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\([^()\n]*\)))?"""
_TOKEN = re.compile(
    r"(?P<skip>\\.|```[\s\S]*?```|~~~[\s\S]*?~~~|`[^`\n]*`|<!--[\s\S]*?-->)"
    r"""|(?P<tag><[a-zA-Z][\w:-]*(?=\s|/?>)(?:[^<>"']|"[^"]*"|'[^']*')*>)"""
    r"|^ {0,3}\[[^\[\]\n]+\]:[ \t]*"
    rf"(?P<definition>{_DESTINATION}){_TITLE}[ \t]*\r?$"
    r"|(?P<open>\[)"
    rf"|(?P<close>\])(?:\(\s*(?P<inline>{_DESTINATION}){_TITLE}\s*\))?",
    re.MULTILINE,
)
_ATTRIBUTE = re.compile(
    r"""\s(?P<name>[^\s"'<>/=]+)\s*=\s*(?:"(?P<double>[^"]*)"|'(?P<single>[^']*)'|(?P<bare>[^\s"'<>`]+))"""
)
_EXTERNAL = re.compile(r"(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//)")


def _destinations(content: str) -> Iterator[tuple[int, int]]:
    """Yield offsets in the original text, including both links in [![alt](thumb)](full)."""
    depth = 0
    for token in _TOKEN.finditer(content):
        kind = token.lastgroup
        if kind == "skip":
            continue
        if kind == "tag":
            # Read all attributes so text such as title='src="file.png"' is left intact.
            for attr in _ATTRIBUTE.finditer(content, token.start(), token.end()):
                if attr["name"].lower() in {"src", "href"}:
                    yield attr.span(attr.lastgroup)
            continue
        if kind == "open":
            depth += 1
            continue
        if kind in {"close", "inline"}:
            if not depth:
                continue
            depth -= 1
            if kind == "close":
                continue
        start, end = token.span(kind)
        if content[start] == "<":
            start, end = start + 1, end - 1
        yield start, end


def rewrite_zip_links(name: str, sections: Iterable[dict], paths: Set[str]) -> list[dict[str, str]]:
    """Resolve references once per document. Each section contains a content string."""
    file_ids = {}
    for section in sections:
        content = section.get("content", "")
        parts = []
        cursor = 0
        for start, end in _destinations(content):
            target = content[start:end]
            path = target.split("#", 1)[0].split("?", 1)[0].strip()
            if not path or _EXTERNAL.match(path):
                continue
            source = urljoin(name, "." + path if path.startswith("/") else path)
            # A link back to this document must not turn the document into its own attachment.
            if source == name or source not in paths or source.endswith("/"):
                continue
            if source not in file_ids:
                file_ids[source] = str(uuid.uuid7())
            # Preserve surrounding whitespace, query strings and fragments verbatim.
            start += target.index(path)
            parts.extend((content[cursor:start], f"./oss/file/{file_ids[source]}"))
            cursor = start + len(path)
        if parts:
            parts.append(content[cursor:])
            section["content"] = "".join(parts)
    return [{"source_file": path, "image_id": file_id} for path, file_id in file_ids.items()]
