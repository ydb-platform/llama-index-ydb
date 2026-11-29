"""Download one Russian YDB documentation revision using its published Markdown index."""

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent / "ydb-docs-ru"
BASE = "https://ydb.tech/docs/ru/"
VERSION = "v26.3"
REVISION = "0c1fe3abe22e79dcae73d3d42a31f00f0b4234f3"
QUERY = f"?version={VERSION}&revision={REVISION}"


def download(url):
    for attempt in range(4):
        try:
            req = Request(url, headers={"User-Agent": "ydb-docs-search-demo/1.0"})
            with urlopen(req, timeout=40) as response:
                return response.read().decode("utf-8")
        except (HTTPError, URLError, TimeoutError) as exc:
            if (
                attempt == 3
                or isinstance(exc, HTTPError)
                and 400 <= exc.code < 500
                and exc.code != 429
            ):
                raise
            time.sleep(2**attempt)


def write_text(path, text):
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as out:
        tmp = Path(out.name)
        try:
            out.write(text)
            out.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def page_section(path):
    return path.split("/")[0] if "/" in path else "overview"


def manifest():
    ROOT.mkdir(exist_ok=True, parents=True)
    cached = ROOT / "manifest.json"
    if cached.is_file():
        catalog = json.loads(cached.read_text(encoding="utf-8"))
        if catalog.get("version") == VERSION and catalog.get("revision") == REVISION:
            return catalog

    source = BASE + "llms.txt" + QUERY
    index = download(source)
    entries = {}
    for title, url in re.findall(r"^- \[(.*)\]\((https://[^)]+)\)", index, re.M):
        parsed = urlsplit(url)
        if parsed.netloc != "ydb.tech" or not parsed.path.startswith("/docs/ru/"):
            continue
        path = parsed.path.removeprefix("/docs/ru/")
        if (
            path.endswith(".md")
            and not Path(path).is_absolute()
            and ".." not in Path(path).parts
        ):
            entries.setdefault(path, title)
    if not entries:
        raise ValueError("The documentation index has no Markdown articles")

    pages = []
    for path, title in entries.items():
        relative = path.removesuffix(".md")
        link = (
            relative.removesuffix("index") if relative.endswith("/index") else relative
        )
        pages.append(
            {
                "path": path,
                "title": title,
                "section": page_section(path),
                "url": BASE + link + "?version=" + VERSION,
            }
        )
    catalog = {
        "version": VERSION,
        "revision": REVISION,
        "source": source,
        "directory": f"{VERSION}/{REVISION}",
        "pages": pages,
    }
    write_text(cached, json.dumps(catalog, ensure_ascii=False, indent=2) + "\n")
    return catalog


def ensure_article(path):
    dest = ROOT / VERSION / REVISION / path
    if dest.is_file():
        return dest
    page = download(BASE + path + QUERY)
    before, separator, body = page.partition("\n---\n")
    if not separator or not before.startswith("---\n") or REVISION not in before:
        raise ValueError(f"Unexpected Markdown version or format: {path}")
    body = re.sub(r"^> \*\*Documentation Index:\*\*[^\n]*\n", "", body.lstrip()).strip()
    if not body:
        raise ValueError(f"Empty article: {path}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    write_text(dest, body + "\n")
    return dest


def main():
    pages = manifest()["pages"]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for count, _ in enumerate(
            pool.map(ensure_article, (p["path"] for p in pages)), 1
        ):
            if count % 100 == 0:
                print(f"{count}/{len(pages)}", flush=True)
    print(f"{len(pages)} articles in {ROOT / VERSION / REVISION}")


if __name__ == "__main__":
    main()
