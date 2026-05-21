"""Сервис базы знаний агента на основе markdown-файлов."""
import hashlib
import re
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.knowledge import AgentFile, KnowledgeChunk
from app.services import agent_service
from app.services.agent_service import AgentNotFoundError


MAX_FILE_SIZE_BYTES = 2 * 1024 * 1024  # 2 MiB
CHUNK_SIZE = 3000
CHUNK_OVERLAP = 300
MAX_HEADING_BLOCK = 4000
HEADING_PATH_SEP = " > "
ALLOWED_EXTENSIONS = {".md"}

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*#*\s*$")
_UNSAFE_FILENAME_RE = re.compile(r"[^\w.\- ]+", re.UNICODE)


class KnowledgeFileError(Exception):
    """Базовая ошибка работы с файлом базы знаний."""


class InvalidFileExtension(KnowledgeFileError):
    """Файл имеет неподдерживаемое расширение."""


class EmptyFile(KnowledgeFileError):
    """Файл пустой."""


class FileTooLarge(KnowledgeFileError):
    """Файл превышает допустимый размер."""


class InvalidEncoding(KnowledgeFileError):
    """Файл не удалось декодировать как UTF-8."""


class DuplicateFileHash(KnowledgeFileError):
    """Файл с таким содержимым уже загружен для агента."""


class AgentFileNotFound(KnowledgeFileError):
    """Файл базы знаний не найден."""


def validate_markdown_file(filename: str, data: bytes) -> None:
    """Проверяет расширение, пустоту и размер markdown-файла."""
    extension = _get_extension(filename)
    if extension not in ALLOWED_EXTENSIONS:
        raise InvalidFileExtension()
    if not data:
        raise EmptyFile()
    if len(data) > MAX_FILE_SIZE_BYTES:
        raise FileTooLarge()


def sanitize_filename(name: str) -> str:
    """Очищает имя файла от путей и небезопасных символов."""
    basename = re.split(r"[\\/]+", name or "")[-1]
    cleaned = _UNSAFE_FILENAME_RE.sub("_", basename)
    cleaned = re.sub(r"_+", "_", cleaned).strip(" ._")
    if not cleaned:
        return "knowledge.md"
    return _limit_filename(cleaned)


def decode_utf8(data: bytes) -> str:
    """Декодирует байты файла как UTF-8."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InvalidEncoding() from exc


def normalize_markdown_text(text: str) -> str:
    """Нормализует переносы строк и лишние пустые строки."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = "\n".join(line.rstrip() for line in normalized.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", normalized).strip()


def calculate_content_hash(text: str) -> str:
    """Возвращает sha256-хеш нормализованного текста."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def split_markdown_into_chunks(text: str) -> list[dict]:
    """Разбивает markdown-документ на фрагменты с учетом заголовков H1-H3."""
    normalized_text = text.strip()
    if not normalized_text:
        return []

    blocks, has_headings = _split_markdown_into_heading_blocks(normalized_text)
    if not has_headings:
        return _split_large_block(normalized_text, title=None, heading_path=None)

    chunks: list[dict] = []
    for block in blocks:
        content = block["content"].strip()
        if not content:
            continue
        if len(content) <= MAX_HEADING_BLOCK:
            chunks.append(
                {
                    "title": block["title"],
                    "heading_path": block["heading_path"],
                    "content": content,
                    "char_count": len(content),
                }
            )
            continue
        chunks.extend(
            _split_large_block(
                content,
                title=block["title"],
                heading_path=block["heading_path"],
            )
        )
    return chunks


def create_agent_file_with_chunks(
    db: Session, agent_id: uuid.UUID, filename: str, data: bytes
) -> AgentFile:
    """Создает файл базы знаний и его chunks в одной транзакции."""
    agent_service.get_agent(db, agent_id)
    validate_markdown_file(filename, data)
    text = normalize_markdown_text(decode_utf8(data))
    if not text:
        raise EmptyFile()
    content_hash = calculate_content_hash(text)

    existing_file = db.scalar(
        select(AgentFile).where(
            AgentFile.agent_id == agent_id,
            AgentFile.content_hash == content_hash,
        )
    )
    if existing_file is not None:
        raise DuplicateFileHash()

    agent_file = AgentFile(
        agent_id=agent_id,
        file_name=sanitize_filename(filename),
        original_file_name=_limit_filename(filename or "knowledge.md"),
        content=text,
        size_bytes=len(data),
        content_hash=content_hash,
        status="uploaded",
    )

    try:
        db.add(agent_file)
        db.flush()
        for chunk_index, chunk in enumerate(split_markdown_into_chunks(text)):
            db.add(_build_chunk(agent_id, agent_file.id, chunk_index, chunk))
        agent_file.status = "indexed"
        agent_file.error_message = None
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_duplicate_hash_error(exc):
            raise DuplicateFileHash() from exc
        raise
    except Exception:
        db.rollback()
        raise

    db.refresh(agent_file)
    return agent_file


def delete_agent_file(db: Session, agent_id: uuid.UUID, file_id: uuid.UUID) -> None:
    """Удаляет файл базы знаний агента вместе с chunks."""
    try:
        agent_file = _get_agent_file(db, agent_id, file_id)
        db.delete(agent_file)
        db.commit()
    except Exception:
        db.rollback()
        raise


def reindex_agent_file(db: Session, agent_id: uuid.UUID, file_id: uuid.UUID) -> AgentFile:
    """Удаляет старые chunks файла и создает новые из сохраненного markdown."""
    try:
        agent_file = _get_agent_file(db, agent_id, file_id)
        db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.file_id == file_id))
        for chunk_index, chunk in enumerate(split_markdown_into_chunks(agent_file.content)):
            db.add(_build_chunk(agent_id, agent_file.id, chunk_index, chunk))
        agent_file.status = "indexed"
        agent_file.error_message = None
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(agent_file)
    return agent_file


def list_agent_files(db: Session, agent_id: uuid.UUID) -> list[dict]:
    """Возвращает файлы агента с количеством chunks без N+1-запросов."""
    agent_service.get_agent(db, agent_id)
    chunks_count = (
        select(
            KnowledgeChunk.file_id.label("file_id"),
            func.count(KnowledgeChunk.id).label("chunks_count"),
        )
        .group_by(KnowledgeChunk.file_id)
        .subquery()
    )
    stmt = (
        select(AgentFile, func.coalesce(chunks_count.c.chunks_count, 0).label("chunks_count"))
        .outerjoin(chunks_count, AgentFile.id == chunks_count.c.file_id)
        .where(AgentFile.agent_id == agent_id)
        .order_by(AgentFile.created_at.desc())
    )
    return [
        _file_to_dict(agent_file, int(count))
        for agent_file, count in db.execute(stmt).all()
    ]


def list_agent_chunks(
    db: Session,
    agent_id: uuid.UUID,
    file_id: uuid.UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[KnowledgeChunk]:
    """Возвращает chunks агента для API."""
    agent_service.get_agent(db, agent_id)
    if file_id is not None:
        _get_agent_file(db, agent_id, file_id)

    safe_limit = min(max(limit, 1), 500)
    safe_offset = max(offset, 0)
    stmt = select(KnowledgeChunk).where(KnowledgeChunk.agent_id == agent_id)
    if file_id is not None:
        stmt = stmt.where(KnowledgeChunk.file_id == file_id)
    stmt = (
        stmt.order_by(KnowledgeChunk.file_id.asc(), KnowledgeChunk.chunk_index.asc())
        .limit(safe_limit)
        .offset(safe_offset)
    )
    return list(db.scalars(stmt).all())


def list_agent_chunks_preview(
    db: Session, agent_id: uuid.UUID, limit: int = 20
) -> list[KnowledgeChunk]:
    """Возвращает первые chunks для HTML-превью базы знаний."""
    agent_service.get_agent(db, agent_id)
    safe_limit = max(limit, 1)
    stmt = (
        select(KnowledgeChunk)
        .join(AgentFile, AgentFile.id == KnowledgeChunk.file_id)
        .where(KnowledgeChunk.agent_id == agent_id)
        .order_by(AgentFile.created_at.desc(), KnowledgeChunk.chunk_index.asc())
        .limit(safe_limit)
    )
    return list(db.scalars(stmt).all())


def _get_agent_file(db: Session, agent_id: uuid.UUID, file_id: uuid.UUID) -> AgentFile:
    agent_file = db.scalar(
        select(AgentFile).where(
            AgentFile.id == file_id,
            AgentFile.agent_id == agent_id,
        )
    )
    if agent_file is None:
        raise AgentFileNotFound()
    return agent_file


def _get_extension(filename: str) -> str:
    basename = re.split(r"[\\/]+", filename or "")[-1]
    dot_index = basename.rfind(".")
    if dot_index == -1:
        return ""
    return basename[dot_index:].lower()


def _limit_filename(filename: str) -> str:
    if len(filename) <= 255:
        return filename
    dot_index = filename.rfind(".")
    if dot_index <= 0:
        return filename[:255]
    stem = filename[:dot_index]
    extension = filename[dot_index:]
    return f"{stem[: 255 - len(extension)]}{extension}"


def _limit_text(value: str, max_length: int) -> str:
    return value if len(value) <= max_length else value[:max_length]


def _split_markdown_into_heading_blocks(text: str) -> tuple[list[dict], bool]:
    blocks: list[dict] = []
    headings: list[str] = []
    has_headings = False
    current_title: str | None = None
    current_heading_path: str | None = None
    current_lines: list[str] = []
    in_fence = False

    def flush_block() -> None:
        content = "\n".join(current_lines).strip()
        if content:
            blocks.append(
                {
                    "title": current_title,
                    "heading_path": current_heading_path,
                    "content": content,
                }
            )

    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            current_lines.append(line)
            in_fence = not in_fence
            continue

        match = _HEADING_RE.match(line) if not in_fence else None
        if match is None:
            current_lines.append(line)
            continue

        flush_block()
        has_headings = True
        level = len(match.group(1))
        title = _limit_text(match.group(2).strip(), 255)
        headings = headings[: level - 1]
        headings.append(title)
        current_title = title
        current_heading_path = _limit_text(HEADING_PATH_SEP.join(headings), 1000)
        current_lines = []

    flush_block()
    return blocks, has_headings


def _split_large_block(
    text: str, title: str | None, heading_path: str | None
) -> list[dict]:
    chunks: list[dict] = []
    start = 0
    text_length = len(text)
    while start < text_length:
        end = min(start + CHUNK_SIZE, text_length)
        content = text[start:end].strip()
        if content:
            chunks.append(
                {
                    "title": title,
                    "heading_path": heading_path,
                    "content": content,
                    "char_count": len(content),
                }
            )
        if end >= text_length:
            break
        start = max(end - CHUNK_OVERLAP, start + 1)
    return chunks


def _build_chunk(
    agent_id: uuid.UUID, file_id: uuid.UUID, chunk_index: int, chunk: dict
) -> KnowledgeChunk:
    return KnowledgeChunk(
        agent_id=agent_id,
        file_id=file_id,
        chunk_index=chunk_index,
        title=chunk["title"],
        heading_path=chunk["heading_path"],
        content=chunk["content"],
        char_count=chunk["char_count"],
        meta={"chunker": "markdown_heading_v1"},
    )


def _file_to_dict(agent_file: AgentFile, chunks_count: int) -> dict:
    return {
        "id": agent_file.id,
        "agent_id": agent_file.agent_id,
        "file_name": agent_file.file_name,
        "original_file_name": agent_file.original_file_name,
        "size_bytes": agent_file.size_bytes,
        "content_hash": agent_file.content_hash,
        "status": agent_file.status,
        "error_message": agent_file.error_message,
        "chunks_count": chunks_count,
        "created_at": agent_file.created_at,
        "updated_at": agent_file.updated_at,
    }


def _is_duplicate_hash_error(exc: IntegrityError) -> bool:
    message = str(exc.orig) if exc.orig is not None else str(exc)
    return "uq_agent_files_agent_hash" in message or "content_hash" in message
