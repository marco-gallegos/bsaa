"""Ingesta del manual PDF a `Document`: secciones con metadatos para ChromaDB.

El PDF de la guía está maquetado en InDesign: dos columnas en portadillas de capítulo,
barras laterales a la derecha y encabezados/pies repetidos en todas las páginas. Extraer
con `pdftotext` a secas mezcla las barras laterales con el protocolo y deja los
encabezados dentro del texto.

Por eso se trabaja con bloques de PyMuPDF (como en el repo de referencia):

* se descartan encabezados (`y1 <= 45`) y pies (`y0 >= 725`);
* se separa la barra lateral (columna derecha angosta) del cuerpo;
* se detectan niveles por tamaño y peso de fuente;
* se eliminan los avisos genéricos repetidos en casi todas las páginas
  ("ANTES DE ACTUAR, RECUERDE", "MEMORIA ÚTIL") pero se conservan las notas
  específicas de una página;
* se corta una sección nueva en cada título de tema para que la cita sea un protocolo,
  no una página.

Cada sección se convierte en un `Document` con el mismo `doc_id` del archivo y
metadatos escalares listos para la colección de ChromaDB.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pymupdf

# Geometría de la maqueta (puntos; la página mide 581 × 765).
HEADER_MAX_Y = 45.0
FOOTER_MIN_Y = 725.0
SIDEBAR_X = 420.0
NARROW_SIDEBAR_X = 320.0
NARROW_SIDEBAR_WIDTH = 220.0
TWO_COLUMN_LEFT_MAX_X = 200.0
TWO_COLUMN_SECOND_MIN_X = 280.0
TWO_COLUMN_SECOND_MAX_X = 320.0
TWO_COLUMN_SECOND_MIN_WIDTH = 220.0
TITLE_MIN_SIZE = 28.0
H1_MIN_SIZE = 19.0
H2_MIN_SIZE = 14.5
TITLE_MERGE_GAP = 12.0
REPEATED_SIDEBAR_MIN_PAGES = 8

DEFAULT_START_PAGE = 13
DEFAULT_END_PAGE = 257

DOCUMENTO = "guia-escolar"
VERSION = "v1"

# IDs del golden que no coinciden con el slug automático del encabezado.
SECTION_ID_ALIASES: dict[str, str] = {
    "Acoso escolar cibernético o ciberacoso": "acoso-escolar-cibernetico",
    "Ausencia o desaparición inexplicable": "ausencia-o-desaparicion",
    "Entrega de alumnos al terminar la jornada escolar": "entrega-de-alumnos",
    "Portación de armas en la escuela": "portacion-de-armas",
}

_CHAPTER_HEADER = re.compile(r"^(\d+)\.\s*(.*)$")
_NUMERIC_HEADING = re.compile(r"^\d+\.?$")
_HAS_WORD = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{3,}")
_HYPHEN_BREAK = re.compile(r"^[a-záéíóúñü0-9]")
_BULLET_FONT_MARKERS = ("wingding", "bullet")
_SPACES = re.compile(r"\s+")


class IngestError(RuntimeError):
    """El archivo no se puede ingerir o no produjo secciones."""


@dataclass(frozen=True)
class Document:
    """Unidad de ingesta: ruta lógica + texto limpio + metadatos escalares."""

    doc_id: str
    texto: str
    metadatos: dict[str, Any]


@dataclass
class Section:
    titulo: str
    seccion: str
    nivel: int
    paginas: list[int]
    texto: str
    capitulo: str
    grupo: str | None = None
    es_grupo: bool = False


@dataclass(frozen=True)
class _Page:
    number: int  # 1-based, como lo muestra el visor
    header: str | None
    main: list[tuple[float, float, dict[str, Any], str]]
    side: list[tuple[float, float, dict[str, Any], str]]


@dataclass(frozen=True)
class PdfInfo:
    page_count: int
    edicion: str | None


def normalize_space(text: str) -> str:
    return _SPACES.sub(" ", text).strip()


def strip_accents(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("utf-8")


def slugify(text: str) -> str:
    ascii_text = strip_accents(text).lower()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")


def clean_heading(text: str) -> str:
    text = normalize_space(text)
    text = re.sub(r"\s+\d+\.$", "", text)
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"\s+\)", ")", text)
    return text


def _is_bullet_span(span: dict[str, Any]) -> bool:
    font = str(span.get("font", "")).lower()
    return any(marker in font for marker in _BULLET_FONT_MARKERS)


def _segments(block: dict[str, Any]) -> list[tuple[str, str]]:
    """Devuelve segmentos `("p" | "li", texto)` de un bloque.

    Los viñetas son glifos de fuentes Wingdings/PizzaDudeBullets: se usan como
    separador de elementos de lista, no como texto.
    """
    segments: list[tuple[str, str]] = []
    current: list[str] = []
    kind = "p"

    def flush() -> None:
        text = normalize_space("".join(current))
        if text:
            segments.append((kind, text))
        current.clear()

    for line in block.get("lines", []):
        line_parts: list[str] = []
        for span in line.get("spans", []):
            if _is_bullet_span(span):
                flush()
                kind = "li"
                continue
            piece = str(span.get("text", ""))
            if piece:
                # No se descartan los spans de solo espacios: separan palabras que
                # InDesign partió en dos spans.
                line_parts.append(piece)
        if not line_parts:
            continue
        text = "".join(line_parts).strip()
        if not text:
            continue
        if current:
            previous = current[-1].rstrip()
            if previous.endswith("-") and _HYPHEN_BREAK.match(text):
                current[-1] = previous[:-1] + text
            else:
                current.append(" ")
                current.append(text)
        else:
            current.append(text)
    flush()
    return segments


def _block_text(block: dict[str, Any]) -> str:
    return normalize_space(" ".join(text for _, text in _segments(block)))


def _heading(block: dict[str, Any]) -> tuple[str, float] | None:
    """Clasifica un bloque como título si todas sus líneas son negritas grandes."""
    spans = [
        span
        for line in block.get("lines", [])
        for span in line.get("spans", [])
        if str(span.get("text", "")).strip()
    ]
    if not spans:
        return None
    if not all(("Bold" in str(s["font"]) or "Black" in str(s["font"])) for s in spans):
        return None
    size = max(float(span["size"]) for span in spans)
    text = clean_heading(_block_text(block))
    if not text or _NUMERIC_HEADING.match(text) or not _HAS_WORD.search(text):
        return None
    if size >= TITLE_MIN_SIZE:
        return ("title", size)
    if size >= H1_MIN_SIZE:
        return ("h1", size)
    if size >= H2_MIN_SIZE:
        return ("h2", size)
    return None


def _is_chapter_number_block(block: dict[str, Any]) -> bool:
    """El número decorativo de portadilla ("3.") no es texto del protocolo."""
    text = clean_heading(_block_text(block))
    if not _NUMERIC_HEADING.match(text):
        return False
    return any(
        float(span.get("size", 0)) >= TITLE_MIN_SIZE
        for line in block.get("lines", [])
        for span in line.get("spans", [])
        if str(span.get("text", "")).strip()
    )


def _is_sidebar(x0: float, x1: float) -> bool:
    width = x1 - x0
    return x0 >= SIDEBAR_X or (x0 >= NARROW_SIDEBAR_X and width < NARROW_SIDEBAR_WIDTH)


def _is_two_column(main: list[tuple[float, float, dict[str, Any], str]]) -> bool:
    has_right_column = any(
        TWO_COLUMN_SECOND_MIN_X <= x0 <= TWO_COLUMN_SECOND_MAX_X
        and (block["bbox"][2] - x0) > TWO_COLUMN_SECOND_MIN_WIDTH
        for _, x0, block, _ in main
    )
    has_left_column = any(x0 < 100 for _, x0, _, _ in main)
    return has_right_column and has_left_column


def _extract_pages(
    pdf_path: Path,
    *,
    start_page: int,
    end_page: int,
) -> list[_Page]:
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise IngestError(f"No existe el PDF: {pdf_path}")
    try:
        document = pymupdf.open(pdf_path)
    except Exception as error:  # PyMuPDF lanza varios tipos según el daño.
        raise IngestError(f"No se pudo abrir el PDF {pdf_path}: {error}") from error

    with document:
        if start_page < 1 or end_page > document.page_count or start_page > end_page:
            raise IngestError(
                f"Rango de páginas inválido {start_page}-{end_page}; "
                f"el PDF tiene {document.page_count} páginas."
            )
        pages: list[_Page] = []
        for number in range(start_page, end_page + 1):
            page = document[number - 1]
            header: str | None = None
            main: list[tuple[float, float, dict[str, Any], str]] = []
            side: list[tuple[float, float, dict[str, Any], str]] = []
            for block in page.get_text("dict").get("blocks", []):
                if block.get("type") != 0:
                    continue
                x0, y0, x1, y1 = block["bbox"]
                text = _block_text(block)
                if not text:
                    continue
                if y1 <= HEADER_MAX_Y:
                    header = normalize_space(f"{header} {text}" if header else text)
                    continue
                if y0 >= FOOTER_MIN_Y:
                    continue
                item = (float(y0), float(x0), block, text)
                if _is_sidebar(x0, x1):
                    side.append(item)
                else:
                    main.append(item)
            if _is_two_column(main):
                left = sorted(
                    (item for item in main if item[1] < TWO_COLUMN_LEFT_MAX_X),
                    key=lambda item: (item[0], item[1]),
                )
                right = sorted(
                    (item for item in main if item[1] >= TWO_COLUMN_LEFT_MAX_X),
                    key=lambda item: (item[0], item[1]),
                )
                main = left + right
            else:
                main.sort(key=lambda item: (item[0], item[1]))
            side.sort(key=lambda item: (item[0], item[1]))
            pages.append(_Page(number=number, header=header, main=main, side=side))
    return pages


def _repeated_sidebar_texts(pages: list[_Page]) -> set[str]:
    """Notas laterales completas repetidas en muchas páginas (relleno genérico)."""
    counts: Counter[str] = Counter()
    for page in pages:
        joined = normalize_space(
            " ".join(
                segment
                for _, _, block, _ in page.side
                for _, segment in _segments(block)
                if segment.strip()
            )
        )
        if joined:
            counts[joined] += 1
    # En rangos cortos (pruebas o re-ingesta parcial) no hay 8 páginas: se usa
    # un umbral proporcional para seguir detectando el relleno repetido.
    threshold = min(REPEATED_SIDEBAR_MIN_PAGES, max(3, len(pages) // 4))
    return {text for text, count in counts.items() if count >= threshold}


def _chapter_from_header(header: str | None, chapters: dict[int, str]) -> tuple[int, str] | None:
    if not header:
        return None
    match = _CHAPTER_HEADER.match(header)
    if not match:
        return None
    number = int(match.group(1))
    rest = normalize_space(match.group(2))
    if number not in chapters and rest:
        chapters[number] = normalize_space(f"{number}. {rest}")
    title = chapters.get(number)
    if not title:
        return None
    return number, title


def _build_sections(pages: list[_Page], aliases: dict[str, str]) -> list[Section]:
    dropped_side = _repeated_sidebar_texts(pages)
    sections: list[Section] = []
    chapters: dict[int, str] = {}
    current_chapter: str | None = None
    current_number: int | None = None
    current_group: str | None = None
    current: dict[str, Any] | None = None
    chapter_intro: list[str] = []
    chapter_intro_pages: list[int] = []

    def chapter_label() -> str:
        return current_chapter or "Preliminares"

    def emit_current() -> None:
        nonlocal current
        if current is None:
            return
        text = "\n\n".join(current["paras"]).strip()
        if text:
            sections.append(
                Section(
                    titulo=current["titulo"],
                    seccion="",
                    nivel=current["nivel"],
                    paginas=sorted(set(current["paginas"])),
                    texto=text,
                    capitulo=current["capitulo"],
                    grupo=current["grupo"],
                    es_grupo=current["es_grupo"],
                )
            )
        current = None

    def emit_chapter_intro() -> None:
        nonlocal chapter_intro, chapter_intro_pages
        if current_chapter and chapter_intro:
            sections.append(
                Section(
                    titulo=current_chapter,
                    seccion="",
                    nivel=0,
                    paginas=[min(chapter_intro_pages), max(chapter_intro_pages)],
                    texto="\n\n".join(chapter_intro).strip(),
                    capitulo=current_chapter,
                    grupo=None,
                    es_grupo=False,
                )
            )
        chapter_intro = []
        chapter_intro_pages = []

    def new_section(
        title: str,
        level: int,
        page_number: int,
        *,
        group: str | None = None,
        is_group: bool = False,
    ) -> None:
        nonlocal current
        emit_current()
        current = {
            "titulo": clean_heading(title),
            "nivel": level,
            "paginas": [page_number],
            "paras": [],
            "capitulo": chapter_label(),
            "grupo": group,
            "es_grupo": is_group,
        }

    def add_paragraph(
        text: str,
        page_number: int,
        *,
        list_item: bool = False,
        indent: float | None = None,
    ) -> None:
        nonlocal current, chapter_intro
        text = normalize_space(text)
        if not text:
            return
        if list_item:
            text = f"- {text}"
        if current is None:
            if current_chapter is None:
                new_section("Preliminares", 1, page_number)
            else:
                chapter_intro.append(text)
                chapter_intro_pages.append(page_number)
                return
        assert current is not None
        if page_number not in current["paginas"]:
            current["paginas"].append(page_number)
        paragraphs: list[str] = current["paras"]
        if not list_item and paragraphs and not paragraphs[-1].startswith(("#### ", "> ")):
            previous = paragraphs[-1].rstrip()
            # La continuación de una viñeta llega en un bloque sangrado y puede
            # empezar con mayúscula ("... de\nProtección Civil.").
            if previous.startswith("- ") and indent is not None and indent >= 55:
                paragraphs[-1] = f"{previous} {text}"
                return
            if text[:1].islower() and (
                previous.startswith("- ")
                or not previous.endswith((".", "!", "?", ":", ";"))
            ):
                paragraphs[-1] = f"{previous} {text}"
                return
        paragraphs.append(text)

    def handle_heading(kind: str, text: str, page_number: int) -> None:
        nonlocal current_group
        if kind == "title":
            if current_chapter is None:
                new_section(text, 1, page_number)
            return
        if kind == "h1":
            if current_number in (5, 6, 7):
                emit_chapter_intro()
                current_group = clean_heading(text)
                new_section(
                    current_group,
                    1,
                    page_number,
                    group=current_group,
                    is_group=True,
                )
            else:
                emit_chapter_intro()
                new_section(text, 1, page_number)
            return
        # h2
        if current_number in (5, 6, 7):
            emit_chapter_intro()
            new_section(text, 2, page_number, group=current_group)
        elif current is not None:
            current["paras"].append(f"#### {clean_heading(text)}")
        elif current_chapter is None:
            new_section(text, 2, page_number)
        else:
            emit_chapter_intro()
            new_section(text, 2, page_number)

    for page in pages:
        parsed = _chapter_from_header(page.header, chapters)
        if parsed is not None:
            number, chapter = parsed
            if chapter != current_chapter:
                emit_current()
                emit_chapter_intro()
                current_chapter = chapter
                current_number = number
                current_group = None

        pending_title: dict[str, Any] | None = None

        def flush_pending_title() -> None:
            nonlocal pending_title
            if pending_title is not None:
                handle_heading("title", pending_title["text"], pending_title["page"])
                pending_title = None

        for y0, x0, block, text in page.main:
            heading = _heading(block)
            if heading and heading[0] == "title":
                if pending_title and y0 - pending_title["y1"] <= TITLE_MERGE_GAP:
                    pending_title["text"] = normalize_space(f"{pending_title['text']} {text}")
                    pending_title["y1"] = max(pending_title["y1"], float(block["bbox"][3]))
                else:
                    flush_pending_title()
                    pending_title = {
                        "text": text,
                        "y0": y0,
                        "y1": float(block["bbox"][3]),
                        "page": page.number,
                    }
                continue
            flush_pending_title()
            if heading:
                handle_heading(heading[0], text, page.number)
                continue
            if _is_chapter_number_block(block):
                continue
            for kind, segment in _segments(block):
                add_paragraph(
                    segment,
                    page.number,
                    list_item=(kind == "li"),
                    indent=x0,
                )
        flush_pending_title()

        notes = normalize_space(
            " ".join(
                segment
                for _, _, block, _ in page.side
                for _, segment in _segments(block)
            )
        )
        for boilerplate in sorted(dropped_side, key=len, reverse=True):
            notes = normalize_space(notes.replace(boilerplate, " "))
        if notes and current is not None:
            add_paragraph("> " + notes, page.number)

    emit_current()
    emit_chapter_intro()

    used: set[str] = set()
    for section in sections:
        base = aliases.get(section.titulo) or slugify(section.titulo) or "seccion"
        section_id = base
        suffix = 2
        while section_id in used:
            section_id = f"{base}-{suffix}"
            suffix += 1
        section.seccion = section_id
        used.add(section_id)

    if not sections:
        raise IngestError("El rango del PDF no produjo secciones con texto.")
    return sections


def read_pdf_info(pdf_path: Path) -> PdfInfo:
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise IngestError(f"No existe el PDF: {pdf_path}")
    try:
        document = pymupdf.open(pdf_path)
    except Exception as error:
        raise IngestError(f"No se pudo abrir el PDF {pdf_path}: {error}") from error
    with document:
        edition: str | None = None
        for index in range(min(6, document.page_count)):
            text = document[index].get_text()
            match = re.search(r"(PRIMERA\s+EDICI[OÓ]N[^\n]*)", text, re.IGNORECASE)
            if match:
                edition = normalize_space(match.group(1))
                break
        return PdfInfo(page_count=document.page_count, edicion=edition)


def extract_sections(
    pdf_path: Path,
    *,
    start_page: int = DEFAULT_START_PAGE,
    end_page: int = DEFAULT_END_PAGE,
    aliases: dict[str, str] | None = None,
) -> list[Section]:
    """PDF → secciones del manual (protocolos y bloques con título propio)."""
    pages = _extract_pages(pdf_path, start_page=start_page, end_page=end_page)
    return _build_sections(pages, {**SECTION_ID_ALIASES, **(aliases or {})})


def load_pdf(path: Path, doc_id: str) -> list[Document]:
    """Un `Document` por sección; todas comparten `doc_id` y el hash del archivo."""
    path = Path(path)
    sections = extract_sections(path)
    info = read_pdf_info(path)
    digest = hashlib.sha256(
        "\n\n".join(section.texto for section in sections).encode("utf-8")
    ).hexdigest()
    documents: list[Document] = []
    for section in sections:
        first, last = section.paginas[0], section.paginas[-1]
        metadatos: dict[str, Any] = {
            "fuente": doc_id,
            "tipo_doc": "guia_escolar",
            "documento": DOCUMENTO,
            "version": VERSION,
            "titulo": section.titulo,
            "seccion": section.seccion,
            "capitulo": section.capitulo,
            "paginas": f"{first}-{last}" if last != first else str(first),
            "pagina_inicio": first,
            "pagina_fin": last,
            "nivel": section.nivel,
            "es_grupo": section.es_grupo,
            "citation": f"{DOCUMENTO}/{VERSION}.md#{section.seccion}",
            "hash": digest,
        }
        if section.grupo:
            metadatos["grupo"] = section.grupo
        if info.edicion:
            metadatos["edicion"] = info.edicion
        documents.append(Document(doc_id=doc_id, texto=section.texto, metadatos=metadatos))
    return documents


LOADERS = {".pdf": load_pdf}


def load_path(path: Path, root: Path) -> list[Document]:
    """Carga un archivo; `doc_id` es su ruta relativa a `root` con '/'."""
    suffix = path.suffix.lower()
    loader = LOADERS.get(suffix)
    if loader is None:
        raise IngestError(f"formato no soportado: {suffix or path.name}")
    doc_id = path.relative_to(root).as_posix()
    return loader(path, doc_id)


def corpus_files(root: Path) -> list[Path]:
    """PDFs del corpus en orden estable (ordenados por ruta)."""
    return sorted(
        path
        for path in root.rglob("*.pdf")
        if path.is_file() and not path.name.startswith(".")
    )


def load_dir(root: Path) -> list[Document]:
    """Todos los documentos de `root`, recorridos en orden estable."""
    return [doc for path in corpus_files(root) for doc in load_path(path, root)]
