"""Тесты простого keyword-поиска по chunks базы знаний."""
import uuid
from types import SimpleNamespace

from app.services.runtime_service import simple_search_knowledge_chunks


class _ScalarResult:
    def __init__(self, items):
        self._items = items

    def all(self):
        return self._items


class _FakeDb:
    def __init__(self, chunks):
        self._chunks = chunks

    def scalars(self, _stmt):
        return _ScalarResult(self._chunks)


def _chunk(title=None, heading_path=None, content=""):
    return SimpleNamespace(
        id=uuid.uuid4(),
        title=title,
        heading_path=heading_path,
        content=content,
        chunk_index=0,
        file_id=uuid.uuid4(),
    )


def test_title_match_scores_higher_than_content_only_match():
    title_chunk = _chunk(title="Проверка автомобиля", content="Описание услуги")
    content_chunk = _chunk(title="Диагностика", content="проверка автомобиля перед покупкой")
    db = _FakeDb([content_chunk, title_chunk])

    results = simple_search_knowledge_chunks(db, uuid.uuid4(), "проверка", limit=2)

    assert results[0].chunk is title_chunk
    assert results[0].score > results[1].score


def test_search_fallback_returns_first_chunks_when_no_matches():
    first = _chunk(title="Первый", content="Один")
    second = _chunk(title="Второй", content="Два")
    third = _chunk(title="Третий", content="Три")
    db = _FakeDb([first, second, third])

    results = simple_search_knowledge_chunks(db, uuid.uuid4(), "несовпадение", limit=2)

    assert [item.chunk for item in results] == [first, second]
    assert all(item.score == 0 for item in results)
