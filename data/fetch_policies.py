"""Download the real old/new policy pairs from the Wayback Machine into data/<company>/.

Run from the project root:  python data/fetch_policies.py
Uses only the Python standard library. Each page is fetched with the Wayback
"id_" form (the original HTML, without the archive toolbar), menus/footers are
dropped, and each paragraph / list item / heading becomes one block separated
by a blank line, which is what analyzer/segment.py expects.
Snapshot dates and links are listed in data/SOURCES.md.
"""
import gzip
import re
import sys
import zlib
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
WB = "https://web.archive.org/web/{ts}id_/{url}"

# Per company:
#   start       block text where the policy begins (first match, or last match if start_last=True)
#   stop        block texts where it ends (optional; the policy runs to the end of the page otherwise)
#   old / new   (Wayback timestamp, original URL) of each snapshot
POLICIES = {
    "x": dict(
        start=["X Privacy Policy", "Twitter Privacy Policy"],
        stop=["View previous policies", "Take control of your privacy"],
        old=("20221231234405", "https://twitter.com/en/privacy"),
        new=("20261202033402", "https://x.com/en/privacy"),
    ),
    "reddit": dict(
        start=["Reddit Privacy Policy"], start_last=True,
        old=("20221231234408", "https://www.reddit.com/policies/privacy-policy"),
        new=("20261201172138", "https://www.reddit.com/policies/privacy-policy"),
    ),
    "google": dict(
        start=["Google Privacy Policy"],
        stop=["Related privacy practices"],
        old=("20221231225430", "https://policies.google.com/privacy?hl=en-US"),
        new=("20261201222231", "https://policies.google.com/privacy?hl=en-US"),
    ),
    "zoom": dict(
        start=["ZOOM TERMS OF SERVICE"],
        stop=["Terms of Service Update Notes:"],
        old=("20230101074007", "https://explore.zoom.us/en/terms/"),
        new=("20261201211244", "https://www.zoom.com/en/trust/terms/"),
    ),
}

# Tags whose content is never policy text.
SKIP = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form",
        "button", "svg", "iframe", "template", "select"}
# Tags that start a new block (paragraph) in the output.
BLOCK = {"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th", "dt", "dd",
         "blockquote", "div", "section", "article", "ul", "ol", "dl", "table",
         "tr", "main", "br", "hr", "pre", "tbody", "thead"}
# Tags that never have an end tag.
VOID = {"br", "hr", "img", "input", "meta", "link", "source", "wbr", "area",
        "base", "col", "embed", "param", "track"}


class Node:
    """A minimal HTML element: tag name, parent, and children (Nodes or text)."""

    def __init__(self, tag, parent=None):
        self.tag, self.parent, self.children = tag, parent, []

    def text_len(self):
        return sum(len(c) if isinstance(c, str) else c.text_len() for c in self.children)


class TreeBuilder(HTMLParser):
    """Builds a Node tree from HTML, tolerating unclosed and stray tags."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = self.cur = Node("#root")

    def handle_starttag(self, tag, attrs):
        node = Node(tag, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_endtag(self, tag):
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:  # ignore stray end tags
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.children.append(data)


def find_all(node, tags, out):
    """Collect every descendant whose tag is in `tags`, skipping SKIP subtrees."""
    for c in node.children:
        if isinstance(c, Node) and c.tag not in SKIP:
            if c.tag in tags:
                out.append(c)
            find_all(c, tags, out)
    return out


def html_to_blocks(html: str) -> list[str]:
    """Turn a page into a list of text blocks, one per paragraph, list item or heading.

    Only the largest <main>/<article> element is used when the page has one.
    """
    tb = TreeBuilder()
    tb.feed(html)
    cands = find_all(tb.root, {"main", "article"}, [])
    root = max(cands, key=Node.text_len) if cands else tb.root
    out, buf = [], []

    def flush():
        t = re.sub(r"\s+", " ", "".join(buf)).strip()
        if t and (not out or out[-1] != t):
            out.append(t)
        buf.clear()

    def walk(n):
        if isinstance(n, str):
            buf.append(n)
            return
        if n.tag in SKIP:
            return
        block = n.tag in BLOCK
        if block:
            flush()
        for c in n.children:
            walk(c)
        if block:
            flush()

    walk(root)
    flush()
    return out


def trim(blocks, start, stop=(), start_last=False):
    """Keep only the blocks from the policy title up to (not including) the first stop text found."""
    hits = [i for i, b in enumerate(blocks) if b in start]
    if not hits:
        raise ValueError(f"start text {start} not found")
    s = hits[-1] if start_last else hits[0]
    e = len(blocks)
    for st in stop:
        j = max((i for i, b in enumerate(blocks) if b == st), default=-1)
        if j > s:
            e = j
            break
    return blocks[s:e]


def fetch(url: str) -> str:
    """Download a page as text, retrying a few times and undoing gzip/deflate compression."""
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (policy-research script)",
        "Accept-Encoding": "gzip, deflate",
    })
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
                enc = (r.headers.get("Content-Encoding") or "").lower()
            # Wayback replays the archived bytes, which can still be compressed.
            if raw[:2] == b"\x1f\x8b" or "gzip" in enc:
                raw = gzip.decompress(raw)
            elif "deflate" in enc:
                raw = zlib.decompress(raw, -zlib.MAX_WBITS if raw[:1] != b"x" else zlib.MAX_WBITS)
            return raw.decode("utf-8", errors="replace")
        except Exception as e:  # Wayback is sometimes briefly 503
            if attempt == 3:
                raise
            print(f"  retry after error: {e}")
            time.sleep(5 * (attempt + 1))


def main(only=None):
    """Fetch every company in POLICIES, or only the names in `only`."""
    for company, cfg in POLICIES.items():
        if only and company not in only:
            continue
        folder = DATA_DIR / company
        folder.mkdir(exist_ok=True)
        for which in ("old", "new"):
            ts, url = cfg[which]
            print(f"{company}/{which}.txt  <-  {url} @ {ts}")
            html = fetch(WB.format(ts=ts, url=url))
            all_blocks = html_to_blocks(html)
            try:
                blocks = trim(all_blocks, cfg["start"], cfg.get("stop", ()), cfg.get("start_last", False))
            except ValueError:
                debug = DATA_DIR / "_debug"
                debug.mkdir(exist_ok=True)
                (debug / f"{company}_{which}.html").write_text(html, encoding="utf-8")
                (debug / f"{company}_{which}_blocks.txt").write_text("\n\n".join(all_blocks), encoding="utf-8")
                print(f"  could not find the policy start; saved the page to data/_debug/ for checking")
                continue
            (folder / f"{which}.txt").write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
            print(f"  {len(blocks)} blocks, {sum(map(len, blocks))} chars")


if __name__ == "__main__":
    main(sys.argv[1:])
