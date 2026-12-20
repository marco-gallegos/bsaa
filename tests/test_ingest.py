from __future__ import annotations

from pathlib import Path

import pytest

from bsaa.knowledge.ingest import (
    extract_sections,
    load_path,
    read_pdf_info,
    slugify,
)

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "Guia-de-Intervencion-para-Situaciones-de-Emergencia-Crisis.pdf"

pytestmark = pytest.mark.skipif(not PDF.exists(), reason="PDF de la guía no disponible")


def test_extract_sections_builds_sismos_without_layout_noise() -> None:
    sections = extract_sections(PDF, start_page=82, end_page=90)
    by_id = {section.seccion: section for section in sections}

    assert "sismos" in by_id
    sismos = by_id["sismos"]
    assert sismos.capitulo == "5. Fenómenos perturbadores"
    assert sismos.grupo == "Fenómenos geológicos"
    assert sismos.paginas == [86]
    assert "no correr, no gritar y no empujar" in sismos.texto
    assert "Respetar las indicaciones del personal de emergencia y de Protección Civil." in (
        sismos.texto
    )
    assert "SEGURIDAD TOTAL EN LA ESCUELA" not in sismos.texto
    assert "GRAPHIC WORKSHOP" not in sismos.texto
    assert "ANTES DE ACTUAR" not in sismos.texto
    assert "MEMORIA" not in sismos.texto


def test_group_intro_and_topics_are_separate_sections() -> None:
    sections = extract_sections(PDF, start_page=82, end_page=90)
    by_id = {section.seccion: section for section in sections}

    assert by_id["fenomenos-geologicos"].es_grupo is True
    assert "Fenómenos geológicos" in by_id["fenomenos-geologicos"].titulo
    assert by_id["sismos"].nivel == 2
    assert len({section.seccion for section in sections}) == len(sections)


def test_aliases_override_golden_section_ids() -> None:
    sections = extract_sections(PDF, start_page=197, end_page=199)
    assert "ausencia-o-desaparicion" in {section.seccion for section in sections}


def test_slugify_strips_accents_and_punctuation() -> None:
    assert slugify("Riñas entre alumnos") == "rinas-entre-alumnos"
    assert slugify("Estado de choque (shock)") == "estado-de-choque-shock"


def test_read_pdf_info_detects_edition_and_page_count() -> None:
    info = read_pdf_info(PDF)
    assert info.page_count == 276
    assert info.edicion is not None
    assert "PRIMERA EDICIÓN" in info.edicion


def test_load_path_returns_section_documents_with_scalar_metadata() -> None:
    docs = load_path(PDF, PDF.parent)
    by_section = {doc.metadatos["seccion"]: doc for doc in docs}

    assert len(docs) == 187
    assert "sismos" in by_section
    sismos = by_section["sismos"]
    assert sismos.doc_id == PDF.name
    assert sismos.metadatos["tipo_doc"] == "guia_escolar"
    assert sismos.metadatos["citation"] == "guia-escolar/v1.md#sismos"
    assert sismos.metadatos["paginas"] == "86"
    assert sismos.metadatos["pagina_inicio"] == 86
    assert len({doc.metadatos["hash"] for doc in docs}) == 1
    assert all(
        isinstance(value, (str, int, float, bool))
        for doc in docs
        for value in doc.metadatos.values()
    )
