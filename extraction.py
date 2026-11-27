import re
from codecs import lookup

from bs4 import BeautifulSoup
from charset_normalizer import from_bytes
from trafilatura import extract

from .network import verification_page


def decode(body, charset):
    meta = re.search(rb"<meta[^>]+charset\s*=\s*[\"']?([\w-]+)", body[:8192], re.I)
    encodings = ["utf-8-sig"] if body.startswith(b"\xef\xbb\xbf") else []
    if body.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings.append("utf-16")
    encodings.extend([charset, meta.group(1).decode("ascii") if meta else "", "utf-8"])
    for name in encodings:
        try:
            encoding = lookup(name).name
            if encoding in ("gb2312", "gbk"):
                encoding = "gb18030"
            return body.decode(encoding)
        except (LookupError, UnicodeError):
            continue
    match = from_bytes(body).best()
    return str(match) if match is not None else body.decode("utf-8", "replace")


def clean_text(raw):
    soup = BeautifulSoup(raw, "html.parser")
    for node in soup.select(
        "script, style, nav, footer, header, aside, noscript, form, svg, [role=navigation]"
    ):
        node.decompose()
    main = soup.find("article") or soup.find("main") or soup.body or soup
    for node in main.select("p, div, li, h1, h2, h3, h4, blockquote, br, pre, tr"):
        node.append("\n")
    return "\n".join(line for part in main.get_text().splitlines() if (line := " ".join(part.split())))


def extract_page(body, charset, content_type, minimum):
    if verification_page(body):
        raise ValueError("blocked")
    raw = decode(body, charset)
    content_type = content_type.lower()
    if "html" not in content_type and not raw.lstrip().lower().startswith(("<!doctype", "<html")):
        if content_type and not content_type.startswith("text/"):
            raise ValueError("unsupported_content")
        text = raw.strip()
        if len(text) < minimum:
            raise ValueError("empty_content")
        return "", text, ""
    if verification_page(raw.encode()):
        raise ValueError("blocked")
    soup = BeautifulSoup(raw, "html.parser")
    text = extract(raw, include_comments=False, favor_precision=True)
    if not text:
        text = extract(raw, include_comments=False, favor_recall=True)
    if not text:
        text = clean_text(raw)
    if not text or len(text) < minimum:
        raise ValueError("empty_content")
    meta = soup.select_one('meta[property="article:published_time"], meta[name="date"]')
    return (
        soup.title.get_text(strip=True) if soup.title else "",
        text,
        str(meta.get("content") or "") if meta else "",
    )
