#!/usr/bin/env python3
"""Build a static, chapter-based reading site from the book's DOCX source."""

from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path
from typing import Any

from docx import Document


ARABIC_CHARS = r"\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF"
ARABIC_RE = re.compile(f"[{ARABIC_CHARS}]")
ARABIC_RUN_RE = re.compile(f"[{ARABIC_CHARS}]+(?:\\s+[{ARABIC_CHARS}]+)*")
TOC_STYLES = {"toc 1", "toc 2", "toc 21"}


def has_arabic(text: str) -> bool:
    return bool(ARABIC_RE.search(text))


def is_arabic_paragraph(text: str, style_name: str) -> bool:
    if style_name.lower() == "arabic":
        return True
    letters = [char for char in text if char.isalpha()]
    return bool(letters) and sum(has_arabic(char) for char in letters) / len(letters) >= 0.6


def normalized(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def rich_text(paragraph: Any, *, wrap_arabic: bool = True) -> str:
    pieces: list[str] = []
    runs = paragraph.runs
    if not runs or "".join(run.text for run in runs) != paragraph.text:
        runs = [None]

    for run in runs:
        text = run.text if run is not None else paragraph.text
        if not text:
            continue
        escaped = html.escape(text, quote=False)
        if wrap_arabic:
            escaped = ARABIC_RUN_RE.sub(
                lambda match: f'<bdi lang="ar" dir="rtl">{match.group(0)}</bdi>',
                escaped,
            )
        if run is not None and text.strip():
            if run.bold:
                escaped = f"<strong>{escaped}</strong>"
            if run.italic:
                escaped = f"<em>{escaped}</em>"
            if run.underline:
                escaped = f"<u>{escaped}</u>"
            if run.font.superscript:
                escaped = f"<sup>{escaped}</sup>"
            elif run.font.subscript:
                escaped = f"<sub>{escaped}</sub>"
        pieces.append(escaped)
    return "".join(pieces)


def paragraph_markup(
    paragraph: Any,
    section_id: str,
    index: int,
    current_file: str,
    link_targets: dict[str, str],
) -> str:
    text = paragraph.text.strip()
    if not text:
        return ""
    style_name = paragraph.style.name if paragraph.style else "Normal"
    style_lower = style_name.lower()
    anchor = f"{section_id}-p{index}"
    direction = "rtl" if is_arabic_paragraph(text, style_name) else "auto"
    language = "ar" if direction == "rtl" else "bn"
    classes = ["book-paragraph"]
    if direction == "rtl":
        classes.append("arabic-block")
    if style_lower in TOC_STYLES:
        classes.append("printed-toc-entry")

    alignment = paragraph.alignment
    if alignment == 1:
        classes.append("align-center")
    elif alignment == 2:
        classes.append("align-right")

    content = rich_text(paragraph, wrap_arabic=direction != "rtl")
    if style_lower in TOC_STYLES:
        lookup_text = re.sub(r"[\s\t]+[\d\u09e6-\u09ef]+\s*$", "", text)
        target = link_targets.get(normalized(text)) or link_targets.get(normalized(lookup_text))
        if target:
            target_file, _, target_anchor = target.partition("#")
            href = relative_url(current_file, target_file, target_anchor)
            content = f'<a href="{html.escape(href, quote=True)}">{content}</a>'

    if style_lower.startswith("heading"):
        level_match = re.search(r"\d+", style_lower)
        level = max(2, min(int(level_match.group()) if level_match else 2, 6))
        return f'<h{level} id="{anchor}" dir="{direction}" lang="{language}">{content}</h{level}>'

    return (
        f'<p id="{anchor}" class="{" ".join(classes)}" '
        f'dir="{direction}" lang="{language}">{content}</p>'
    )


def render_paragraphs(section: dict[str, Any], link_targets: dict[str, str]) -> str:
    markup = []
    for index, paragraph in enumerate(section["paragraphs"]):
        rendered = paragraph_markup(
            paragraph,
            section["id"],
            index,
            section["file"],
            link_targets,
        )
        if rendered:
            markup.append(rendered)
    return "\n".join(markup)


def create_sections(document: Any) -> tuple[str, list[dict[str, Any]]]:
    book_title = next(
        (p.text.strip() for p in document.paragraphs if p.style and p.style.name == "Title" and p.text.strip()),
        document.core_properties.title or "দলীলসহ নামাযের মাসায়েল",
    )
    sections: list[dict[str, Any]] = [
        {"id": "cover", "title": book_title, "file": "index.html", "paragraphs": []}
    ]
    current = sections[0]

    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        style_name = paragraph.style.name if paragraph.style else "Normal"
        if style_name == "Heading 1" and text:
            number = len(sections)
            current = {
                "id": f"chapter-{number:02d}",
                "title": text,
                "file": f"chapters/{number:02d}.html",
                "paragraphs": [],
                "subheadings": [],
            }
            sections.append(current)
        else:
            current["paragraphs"].append(paragraph)

    return book_title, sections


def relative_url(from_file: str, to_file: str, anchor: str = "") -> str:
    import os

    start = Path(from_file).parent
    target = Path(to_file)
    value = Path(os.path.relpath(target, start)).as_posix()
    return f"{value}#{anchor}" if anchor else value


def build_navigation(sections: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    toc: list[dict[str, Any]] = []
    link_targets: dict[str, str] = {}

    for section in sections:
        entry = {
            "title": section["title"],
            "url": section["file"],
            "children": [],
        }
        toc.append(entry)
        link_targets.setdefault(normalized(section["title"]), section["file"])

        if section["id"] == "cover":
            continue

        active_h2: dict[str, Any] | None = None
        for index, paragraph in enumerate(section["paragraphs"]):
            text = paragraph.text.strip()
            if not text:
                continue
            style = paragraph.style.name if paragraph.style else "Normal"
            style_lower = style.lower()
            anchor = f'{section["id"]}-p{index}'
            target = f'{section["file"]}#{anchor}'

            if style == "Heading 2":
                active_h2 = {"title": text, "url": target, "children": []}
                entry["children"].append(active_h2)
                section["subheadings"].append(active_h2)
            elif style == "Heading 3":
                subheading = {"title": text, "url": target, "children": []}
                if active_h2 is not None:
                    active_h2["children"].append(subheading)
                else:
                    entry["children"].append(subheading)
            if style.startswith("Heading"):
                link_targets.setdefault(normalized(text), target)

    return toc, link_targets


def make_shell(
    *,
    book_title: str,
    page_title: str,
    page_url: str,
    body: str,
    asset_prefix: str,
    description: str,
) -> str:
    body = body.strip()
    return f"""<!doctype html>
<html lang="bn" dir="ltr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#f5f1e8">
  <meta name="description" content="{html.escape(description, quote=True)}">
  <title>{html.escape(page_title)} · {html.escape(book_title)}</title>
  <link rel="stylesheet" href="{asset_prefix}assets/site.css">
  <script src="{asset_prefix}assets/site.js" defer></script>
</head>
<body data-current="{html.escape(page_url, quote=True)}">
  <a class="skip-link" href="#reader">মূল লেখায় যান</a>
  <progress class="reading-progress" id="reading-progress" max="100" value="0" aria-label="পড়ার অগ্রগতি"></progress>
  <div class="app-shell">
    <aside class="sidebar" id="sidebar" aria-label="বইয়ের সূচিপত্র">
      <div class="sidebar-top">
        <a class="brand" href="{asset_prefix}index.html">{html.escape(book_title)}</a>
        <button class="icon-button mobile-close" id="sidebar-close" type="button" aria-label="সূচিপত্র বন্ধ করুন">×</button>
      </div>
      <label class="search-label" for="book-search">বইয়ে খুঁজুন</label>
      <div class="search-wrap">
        <input id="book-search" type="search" placeholder="শব্দ বা বাক্য লিখুন" autocomplete="off">
        <kbd>Ctrl K</kbd>
      </div>
      <p class="search-status" id="search-status" role="status" aria-live="polite"></p>
      <div class="search-results" id="search-results" hidden></div>
      <nav class="toc" id="table-of-contents" aria-label="সূচিপত্র">
        <p class="muted">সূচিপত্র লোড হচ্ছে…</p>
      </nav>
      <section class="bookmarks" aria-labelledby="bookmarks-title">
        <h2 id="bookmarks-title">সংরক্ষিত পৃষ্ঠা</h2>
        <ul id="bookmark-list"><li class="muted">এখনো কোনো বুকমার্ক নেই</li></ul>
      </section>
      <div class="sidebar-footer">এই সংস্করণটি বইয়ের DOCX উৎস থেকে তৈরি।</div>
    </aside>
    <div class="backdrop" id="backdrop" aria-hidden="true"></div>
    <main class="main" id="reader">
      <header class="toolbar">
        <button class="icon-button sidebar-toggle" id="sidebar-toggle" type="button" aria-expanded="true" aria-controls="sidebar" aria-label="সূচিপত্র দেখান বা লুকান">☰ <span>সূচিপত্র</span></button>
        <div class="toolbar-controls">
          <button class="text-button" id="bookmark-toggle" type="button" aria-pressed="false">☆ <span>বুকমার্ক</span></button>
          <label class="theme-control"><span class="sr-only">পড়ার থিম</span>
            <select id="theme-select" aria-label="পড়ার থিম">
              <option value="light">আলো</option>
              <option value="sepia">সেপিয়া</option>
              <option value="dark">অন্ধকার</option>
            </select>
          </label>
          <div class="font-controls" aria-label="লেখার আকার">
            <button class="text-button" id="font-smaller" type="button" aria-label="লেখা ছোট করুন">A−</button>
            <button class="text-button" id="font-larger" type="button" aria-label="লেখা বড় করুন">A+</button>
          </div>
        </div>
      </header>
      <article class="reader-content">
        {body}
      </article>
      <footer class="reader-footer">
        <span>HTML5 · Cloudflare Pages উপযোগী</span>
      </footer>
    </main>
  </div>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to the v02 DOCX source")
    parser.add_argument("--output", type=Path, default=Path("site"), help="Static-site output directory")
    args = parser.parse_args()

    if not args.source.is_file():
        parser.error(f"DOCX source not found: {args.source}")

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    chapters_dir = output / "chapters"
    chapters_dir.mkdir(parents=True, exist_ok=True)

    document = Document(args.source)
    book_title, sections = create_sections(document)
    toc, link_targets = build_navigation(sections)
    (output / "toc.json").write_text(json.dumps(toc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    search_records: list[dict[str, str]] = []

    # Keep generated directories deterministic when a chapter title changes.
    for old_page in chapters_dir.glob("*.html"):
        old_page.unlink()

    paragraphs_text = [p for p in sections[0]["paragraphs"] if p.text.strip()]
    cover_markup = []
    for index, paragraph in enumerate(paragraphs_text):
        if paragraph.style.name == "Title":
            title_html = rich_text(paragraph)
            cover_markup.append(
                f'<h1 class="book-title" id="cover-p{index}">{title_html}</h1>'
            )
        else:
            cover_markup.append(
                paragraph_markup(paragraph, "cover", index, "index.html", link_targets)
            )
    cover_content = "\n".join(cover_markup)
    for index, paragraph in enumerate(paragraphs_text):
        if paragraph.text.strip():
            search_records.append({
                "title": book_title,
                "text": paragraph.text.strip()[:1200],
                "url": f"index.html#cover-p{index}",
            })
    cover_body = f"""
        <section class="cover-card">
          <div class="cover-details">{cover_content}</div>
          <a class="primary-button" href="{html.escape(sections[1]["file"], quote=True)}">পড়া শুরু করুন <span aria-hidden="true">→</span></a>
          <a class="resume-link" id="home-resume-link" href="#" hidden>আগের জায়গা থেকে পড়া চালিয়ে যান</a>
        </section>
    """
    (output / "index.html").write_text(
        make_shell(
            book_title=book_title,
            page_title=book_title,
            page_url="index.html",
            body=cover_body,
            asset_prefix="",
            description=f"{book_title} — অনলাইন পাঠ সংস্করণ",
        ),
        encoding="utf-8",
    )

    for index, section in enumerate(sections[1:], start=1):
        body_paragraphs = render_paragraphs(section, link_targets)
        previous_file = sections[index - 1]["file"]
        next_file = sections[index + 1]["file"] if index + 1 < len(sections) else ""
        title_direction = "rtl" if is_arabic_paragraph(section["title"], "") else "auto"
        title_language = "ar" if title_direction == "rtl" else "bn"
        title_markup = rich_text_from_string(
            section["title"],
            wrap_arabic=title_direction != "rtl",
        )
        nav_links = [
            f'<a class="chapter-nav previous" href="{html.escape(relative_url(section["file"], previous_file), quote=True)}">← আগের অংশ</a>'
        ]
        if next_file:
            nav_links.append(
                f'<a class="chapter-nav next" href="{html.escape(relative_url(section["file"], next_file), quote=True)}">পরের অংশ →</a>'
            )
        body = f"""
          <header class="chapter-header">
            <p class="eyebrow">অধ্যায় {index} / {len(sections) - 1}</p>
            <h1 dir="{title_direction}" lang="{title_language}">{title_markup}</h1>
          </header>
          <div class="chapter-body">{body_paragraphs}</div>
          <nav class="chapter-navigation" aria-label="অধ্যায় নেভিগেশন">{''.join(nav_links)}</nav>
        """
        page = make_shell(
            book_title=book_title,
            page_title=section["title"],
            page_url=section["file"],
            body=body,
            asset_prefix="../",
            description=f"{section['title']} — {book_title}",
        )
        (output / section["file"]).parent.mkdir(parents=True, exist_ok=True)
        (output / section["file"]).write_text(page, encoding="utf-8")

        context = section["title"]
        for paragraph_index, paragraph in enumerate(section["paragraphs"]):
            text = paragraph.text.strip()
            if not text:
                continue
            style = paragraph.style.name if paragraph.style else "Normal"
            if style.startswith("Heading"):
                context = text
                continue
            search_records.append({
                "title": context,
                "text": text[:1200],
                "url": f'{section["file"]}#{section["id"]}-p{paragraph_index}',
            })

    (output / "search-index.json").write_text(
        json.dumps(search_records, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    (output / "404.html").write_text(
        make_shell(
            book_title=book_title,
            page_title="পৃষ্ঠা পাওয়া যায়নি",
            page_url="404.html",
            body=f'<section class="not-found"><h1>পৃষ্ঠা পাওয়া যায়নি</h1><a class="primary-button" href="index.html">বইয়ের প্রচ্ছদে ফিরুন</a></section>',
            asset_prefix="",
            description="পৃষ্ঠা পাওয়া যায়নি",
        ),
        encoding="utf-8",
    )

    print(f"Built {len(sections) - 1} chapter pages and one cover page in {output}")
    print(f"Source paragraphs: {len(document.paragraphs)}")
    print(f"Navigation entries: {sum(1 for _ in walk_toc(toc))}")


def rich_text_from_string(text: str, *, wrap_arabic: bool) -> str:
    escaped = html.escape(text, quote=False)
    if not wrap_arabic:
        return escaped
    return ARABIC_RUN_RE.sub(
        lambda match: f'<bdi lang="ar" dir="rtl">{match.group(0)}</bdi>',
        escaped,
    )


def walk_toc(entries: list[dict[str, Any]]):
    for entry in entries:
        yield entry
        yield from walk_toc(entry["children"])


if __name__ == "__main__":
    main()
