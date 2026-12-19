
from __future__ import annotations

from flask import Flask, abort, jsonify, redirect, render_template, url_for

from book import Book, Chapter, load_book
from characters import CHARACTERS

app = Flask(__name__)
app.json.ensure_ascii = False

BOOK: Book = load_book()

# Ключевые точки свитка: каждая ведёт в эпизод, где происходит событие.
TIMELINE = (
    {
        "key": "1-1",
        "title": "Весть о мятеже",
        "event": (
            "После кончины Первого государя-инока столица наполняется мятежниками; "
            "судей рассылают к заставам."
        ),
        "outcome": "Мотомори получает приказ перекрыть дорогу в Удзи.",
    },
    {
        "key": "1-2",
        "title": "Ночной совет",
        "event": "Канцлер созывает сановников и готовит указ схватить мятежников.",
        "outcome": "Конфликт двух государей переходит от слухов к официальному указу.",
    },
    {
        "key": "1-3",
        "title": "Хоссёдзи",
        "event": "У храма Мотомори встречает около тридцати воинов из земли Ямато.",
        "outcome": "Дорога в Удзи становится местом первого столкновения.",
    },
    {
        "key": "1-5",
        "title": "Новый государь",
        "event": "Тикахару отвечает, что идёт на помощь Новому государю-иноку.",
        "outcome": "Он открыто выбирает сторону, враждебную правящему государю.",
    },
    {
        "key": "1-9",
        "title": "Минамото не служат двум господам",
        "event": "Тикахару называет своих предков и отказывается идти во дворец.",
        "outcome": "Словесный спор перерастает в решительный прорыв.",
    },
    {
        "key": "1-10",
        "title": "Прорыв",
        "event": "Тикахару с криком пробивает сотню Мотомори и разгоняет его воинов.",
        "outcome": "Победа кажется полной, но Мотомори ещё не проиграл.",
    },
    {
        "key": "1-12",
        "title": "Хватайте их!",
        "event": "Мотомори выезжает на пригорок, осматривается и приказывает напасть.",
        "outcome": "Воины собираются снова, и инициатива меняется.",
    },
    {
        "key": "1-13",
        "title": "Западная тюрьма",
        "event": "Тикахару и шестнадцать его воинов пленены и доставлены во дворец.",
        "outcome": "Эпизод заканчивается допросом и ссылкой в Западную тюрьму.",
    },
)


def reader_url(left_key: str, right_key: str | None = None) -> str:
    if right_key:
        return url_for("read_pair", left=left_key, right=right_key)
    return url_for("read_one", left=left_key)


def require_chapter(key: str) -> Chapter:
    chapter = BOOK.get(key)
    if chapter is None:
        abort(404)
    return chapter


def pane_context(chapter: Chapter | None, other: Chapter | None) -> dict:
    if chapter is None:
        return {"chapter": None, "prev": None, "next": None}
    return {
        "chapter": chapter,
        "prev": BOOK.prev(chapter.key),
        "next": BOOK.next(chapter.key),
        "other": other,
    }


def characters_payload() -> list[dict]:
    """Данные карточек в формате, который ожидает клиентский JS."""
    return [
        {
            "key": character.key,
            "name": character.name,
            "fullName": character.full_name,
            "role": character.role,
            "info": character.info,
            "status": character.status,
            "relations": list(character.relations),
            "initial": character.initial,
        }
        for character in CHARACTERS
    ]


def render_reader(left: Chapter, right: Chapter | None):
    left_ctx = pane_context(left, right)
    right_ctx = pane_context(right, left)

    first = BOOK.chapters[0]
    following = BOOK.next(first.key)
    start_url = reader_url(first.key, following.key if following else None)

    return render_template(
        "read.html",
        book_title=BOOK.title,
        parts=BOOK.parts,
        total=BOOK.total_chapters,
        left=left,
        right=right,
        left_ctx=left_ctx,
        right_ctx=right_ctx,
        chapters_meta=BOOK.meta_with_nav(),
        characters=characters_payload(),
        start_url=start_url,
        pair_url=reader_url,
    )


@app.get("/")
def index():
    first = BOOK.chapters[0]
    next_chapter = BOOK.next(first.key)

    chapters = []
    chapter_urls = {}
    for chapter in BOOK.chapters:
        following = BOOK.next(chapter.key)
        url = reader_url(chapter.key, following.key if following else None)
        chapter_urls[chapter.key] = url
        chapters.append({"key": chapter.key, "label": chapter.label, "url": url})

    timeline = []
    for point in TIMELINE:
        chapter = BOOK.get(point["key"])
        if chapter is None:
            continue
        timeline.append({
            **point,
            "chapter": chapter.label,
            "url": chapter_urls[chapter.key],
        })

    return render_template(
        "index.html",
        book_title=BOOK.title,
        part_title=BOOK.parts[0].title,
        chapters=chapters,
        timeline=timeline,
        start_url=reader_url(first.key, next_chapter.key if next_chapter else None),
    )


@app.get("/read")
def read_default():
    first = BOOK.chapters[0]
    second = BOOK.next(first.key)
    return redirect(reader_url(first.key, second.key if second else None))


@app.get("/read/<left>")
def read_one(left: str):
    return render_reader(require_chapter(left), None)


@app.get("/read/<left>/<right>")
def read_pair(left: str, right: str):
    return render_reader(require_chapter(left), require_chapter(right))


@app.get("/api/chapter/<key>")
def api_chapter(key: str):
    chapter = BOOK.get(key)
    if chapter is None:
        return jsonify(error="Эпизод не найден"), 404

    prev_chapter = BOOK.prev(key)
    next_chapter = BOOK.next(key)

    response = jsonify(
        **chapter.meta(),
        html=chapter.html,
        prev=prev_chapter.meta() if prev_chapter else None,
        next=next_chapter.meta() if next_chapter else None,
    )
    response.headers["Cache-Control"] = "public, max-age=86400"
    return response


@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
