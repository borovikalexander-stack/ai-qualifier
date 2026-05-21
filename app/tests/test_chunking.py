"""Тесты нарезки markdown-документов на chunks."""
from app.services.knowledge_service import CHUNK_SIZE, split_markdown_into_chunks


def test_short_document_without_headings_creates_one_chunk():
    text = "Короткая база знаний без заголовков."

    chunks = split_markdown_into_chunks(text)

    assert len(chunks) == 1
    assert chunks[0]["title"] is None
    assert chunks[0]["heading_path"] is None
    assert text in chunks[0]["content"]


def test_long_document_without_headings_creates_chunks_with_overlap():
    text = "".join(f"строка-{index:04d}: описание услуги\n" for index in range(400))

    chunks = split_markdown_into_chunks(text)

    assert len(chunks) >= 3
    assert all(chunk["content"].strip() for chunk in chunks)
    assert chunks[0]["content"][-120:] in chunks[1]["content"]


def test_headings_create_correct_heading_path():
    text = """# Услуги
## Проверка автомобиля
### Стоимость
Цена услуги зависит от выбранного пакета.
"""

    chunks = split_markdown_into_chunks(text)

    assert any(
        chunk["heading_path"] == "Услуги > Проверка автомобиля > Стоимость"
        for chunk in chunks
    )


def test_large_heading_block_splits_to_sub_chunks_with_same_metadata():
    content = "Подробное описание услуги. " * ((9000 // len("Подробное описание услуги. ")) + 1)
    text = f"# Большой раздел\n{content}"

    chunks = split_markdown_into_chunks(text)

    assert len(chunks) > 1
    assert all(chunk["title"] == "Большой раздел" for chunk in chunks)
    assert all(chunk["heading_path"] == "Большой раздел" for chunk in chunks)
    assert all(chunk["content"].strip() for chunk in chunks)
    assert all(chunk["char_count"] <= CHUNK_SIZE for chunk in chunks)
