
from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape as escape_attr
from pathlib import Path
from xml.etree import ElementTree as ET

from characters import ID_TO_KEY, mark_character_names

XML_PATH = Path(__file__).resolve().parent / "gunki.xml"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"

_WS_RE = re.compile(r"\s+")
_WORD_RE = re.compile(r"[^\W\d_]+(?:[-—][^\W\d_]+)*", re.UNICODE)

# Заголовки тринадцати абзацев свитка — короче, чем весь текст абзаца.
CHAPTER_TITLES = (
    "Смерть государя-инока",
    "Ночной совет",
    "Встреча у Хоссёдзи",
    "Допрос на дороге",
    "На помощь Новому государю",
    "Государев указ",
    "Перед ответом",
    "Два господина",
    "Родословная Тикахару",
    "Прорыв",
    "Пригорок",
    "Хватайте их!",
    "Западная тюрьма",
)


def _clean(value: str | None) -> str:
    return _WS_RE.sub(" ", value or "")


def _plain(element: ET.Element) -> str:
    return _clean("".join(element.itertext()))


def _local(tag: object) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def _attr(element: ET.Element, name: str) -> str:
    value = element.get(XML_ID) if name == "xml:id" else element.get(name)
    return value or ""


def _escape_text(value: str | None, mark_names: bool = True) -> str:
    from html import escape

    text = escape(_clean(value), quote=False)
    return mark_character_names(text) if mark_names else text


def _character_key(element: ET.Element) -> str | None:
    ref = element.get("ref") or ""
    if ref.startswith("#"):
        key = ID_TO_KEY.get(ref[1:])
        if key:
            return key

    for name in ("xml:id", "name"):
        value = _attr(element, name)
        key = ID_TO_KEY.get(value)
        if key:
            return key
    return None


def _inline_html(element: ET.Element, mark_names: bool = True) -> str:
    parts: list[str] = [_escape_text(element.text, mark_names)]

    for child in element:
        if not isinstance(child.tag, str):
            parts.append(_escape_text(child.tail, mark_names))
            continue

        name = _local(child.tag)
        # Внутри <character> имена не размечаем повторно: обернём один раз ниже.
        inner = _inline_html(child, mark_names and name != "character")

        if name == "character":
            key = _character_key(child)
            if key:
                inner = f'<span class="char-name" data-char="{key}">{inner}</span>'
            else:
                aff = child.get("aff") or ""
                group = child.get("group") or ""
                cls = "person"
                if group:
                    cls += f" person--{escape_attr(group, quote=True)}"
                title = f' title="{escape_attr(aff, quote=True)}"' if aff else ""
                inner = f'<span class="{cls}"{title}>{inner}</span>'

        elif name == "loc":
            place = child.get("name") or ""
            kind = child.get("type") or ""
            attrs = ""
            if place:
                attrs += f' data-place="{escape_attr(place, quote=True)}"'
            if kind:
                attrs += f' data-kind="{escape_attr(kind, quote=True)}"'
            inner = f'<span class="place-name"{attrs}>{inner}</span>'

        elif name == "date":
            inner = f'<time class="date-name">{inner}</time>'

        elif name == "episode":
            kind = child.get("type") or ""
            subtype = child.get("subtype") or ""
            attrs = f' data-episode="{escape_attr(kind, quote=True)}"'
            if subtype:
                attrs += f' data-subtype="{escape_attr(subtype, quote=True)}"'
            inner = f'<span class="episode"{attrs}>{inner}</span>'

        parts.append(inner)
        parts.append(_escape_text(child.tail, mark_names))

    return "".join(parts)


@dataclass(frozen=True)
class Chapter:

    key: str
    part_n: int
    section_n: int
    part_title: str
    section_title: str
    index: int
    html: str
    words: int
    plain_text: str

    @property
    def label(self) -> str:
        return self.section_title

    def meta(self) -> dict:
        return {
            "key": self.key,
            "index": self.index,
            "label": self.label,
            "part_n": self.part_n,
            "section_n": self.section_n,
            "part_title": self.part_title,
            "section_title": self.section_title,
            "words": self.words,
        }


@dataclass(frozen=True)
class Part:

    n: int
    title: str
    description: str
    chapters: tuple[Chapter, ...]

    @property
    def words(self) -> int:
        return sum(chapter.words for chapter in self.chapters)


class Book:

    def __init__(
        self,
        title: str,
        parts: tuple[Part, ...],
    ) -> None:
        self.title = title
        self.parts = parts
        self.chapters: tuple[Chapter, ...] = tuple(
            chapter for part in parts for chapter in part.chapters
        )
        self._by_key = {chapter.key: chapter for chapter in self.chapters}
        self._position = {
            chapter.key: position for position, chapter in enumerate(self.chapters)
        }

    @property
    def total_chapters(self) -> int:
        return len(self.chapters)

    @property
    def total_words(self) -> int:
        return sum(chapter.words for chapter in self.chapters)

    def get(self, key: str) -> Chapter | None:
        return self._by_key.get(key)

    def prev(self, key: str) -> Chapter | None:
        position = self._position.get(key)
        if position is None or position == 0:
            return None
        return self.chapters[position - 1]

    def next(self, key: str) -> Chapter | None:
        position = self._position.get(key)
        if position is None or position == len(self.chapters) - 1:
            return None
        return self.chapters[position + 1]

    def meta_with_nav(self) -> list[dict]:
        result = []
        for chapter in self.chapters:
            item = chapter.meta()
            prev_chapter = self.prev(chapter.key)
            next_chapter = self.next(chapter.key)
            item["prev"] = prev_chapter.key if prev_chapter else None
            item["next"] = next_chapter.key if next_chapter else None
            result.append(item)
        return result


def load_book(path: Path = XML_PATH) -> Book:
    root = ET.parse(path).getroot()

    head = root.find("head")
    book_title = _plain(head) if head is not None else "Гунки"
    scroll = head.get("scroll") if head is not None else "1"
    part_number = head.get("part") if head is not None else "1"
    part_title = f"Свиток {scroll} · часть {part_number}"

    paragraphs = root.findall("p")
    if not paragraphs:
        raise ValueError("В XML не найдено ни одного абзаца (<p>)")

    chapters: list[Chapter] = []
    for index, paragraph in enumerate(paragraphs, 1):
        plain = _plain(paragraph)
        if not plain:
            continue

        title = CHAPTER_TITLES[index - 1] if index <= len(CHAPTER_TITLES) else f"Эпизод {index}"
        html = _inline_html(paragraph).strip()
        words = len(_WORD_RE.findall(plain))

        chapters.append(
            Chapter(
                key=f"{scroll}-{index}",
                part_n=1,
                section_n=index,
                part_title=part_title,
                section_title=f"§ {index}. {title}",
                index=index,
                html=html,
                words=words,
                plain_text=plain,
            )
        )

    if not chapters:
        raise ValueError("В XML не найдено ни одного непустого эпизода")

    part = Part(n=1, title=part_title, description=book_title, chapters=tuple(chapters))
    return Book(title=book_title, parts=(part,))
