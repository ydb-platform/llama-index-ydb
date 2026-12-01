"""Read the offline snapshot and split articles at Markdown headings."""

import re

from llama_index.core.schema import NodeRelationship, RelatedNodeInfo, TextNode

from fetch_docs import ensure_article
from fetch_docs import manifest as manifest

THEMES = (
    "vector",
    "fulltext",
    "hybrid",
    "json-index",
    "json_index",
    "json_search",
    "json-search",
    "secondary-index",
    "secondary_index",
    "/knn",
)
HEAD = re.compile(r"^#{1,6}\s+(.+)$")
LINK = re.compile(r"\[([^\]\n]+)\]\(https?://[^)\s]+\)")


def demo_page(page):
    return any(word in page["path"] for word in THEMES)


def sections(markdown, title):
    heading, anchor, lines, fence = title, "", [], ""
    for line in markdown.splitlines():
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            token = marker[1]
            if not fence:
                fence = token
            elif token.startswith(fence):
                fence = ""
            continue
        match = HEAD.match(line) if not fence else None
        if match:
            if lines:
                yield heading, anchor, "\n".join(lines)
            heading = match[1].strip()
            suffix = re.search(r"\s*\{#([^}]+)\}$", heading)
            anchor = ""
            if suffix:
                anchor = "#" + suffix[1]
                heading = heading[: suffix.start()].strip()
            lines = []
        else:
            lines.append(LINK.sub(r"\1", line))
    yield heading, anchor, "\n".join(lines)


def chunks(text, limit=1000):
    text = text.strip()
    while len(text) > limit:
        split = max(
            text.rfind("\n", limit // 2, limit), text.rfind(" ", limit // 2, limit)
        )
        split = split if split > 0 else limit
        yield text[:split].strip()
        text = text[split:].strip()
    if text:
        yield text


def page_nodes(page, catalog):
    markdown = ensure_article(page["path"]).read_text(encoding="utf-8")
    doc_id = page["path"]
    source = RelatedNodeInfo(node_id=doc_id)
    n = 0
    for heading, anchor, section_text in sections(markdown, page["title"]):
        for body in chunks(section_text):
            n += 1
            title = (
                page["title"]
                if heading == page["title"]
                else f"{page['title']} · {heading}"
            )
            yield TextNode(
                id_=f"{doc_id}#{n}",
                text=f"{title}\n\n{body}",
                metadata={
                    "title": page["title"],
                    "heading": heading,
                    "section": page["section"],
                    "url": page["url"] + anchor,
                    "version": catalog["version"],
                },
                relationships={NodeRelationship.SOURCE: source},
            )
