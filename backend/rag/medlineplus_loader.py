import html
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Optional


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def clean_html_text(raw_html: str) -> str:
    """Strip HTML tags and normalize whitespace from MedlinePlus XML summaries."""
    unescaped = html.unescape(raw_html or "")
    no_tags = _TAG_RE.sub(" ", unescaped)
    return _WS_RE.sub(" ", no_tags).strip()


def load_medlineplus_topics(
    xml_path: str | Path,
    language: str = "English",
    limit: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Stream-parse MedlinePlus health-topics XML into clean medical reference records."""
    path = Path(xml_path)
    if not path.exists():
        raise FileNotFoundError(f"MedlinePlus XML file not found: {path}")

    topics: list[dict[str, Any]] = []
    # Use iterparse so the ~30 MB XML file is parsed with minimal memory
    for _event, elem in ET.iterparse(path, events=("end",)):
        if elem.tag != "health-topic":
            continue

        if language and elem.attrib.get("language") != language:
            elem.clear()
            continue

        title = (elem.attrib.get("title") or "").strip()
        url = (elem.attrib.get("url") or "").strip() or None
        date_created = (elem.attrib.get("date-created") or "").strip() or None
        summary_elem = elem.find("full-summary")
        summary_text = clean_html_text(summary_elem.text if summary_elem is not None else "")

        if title and summary_text:
            topics.append(
                {
                    "title": title,
                    "source": "MedlinePlus",
                    "source_url": url,
                    "date_created": date_created,
                    "document_type": "health_topic",
                    "text": f"{title}\n\n{summary_text}",
                }
            )

        elem.clear()
        if limit is not None and len(topics) >= limit:
            break

    return topics
