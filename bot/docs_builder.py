"""Build downloadable pre-arrival / ops documents from retrieved context."""

from __future__ import annotations

import io
import re
from datetime import date
from typing import Any


def _scrub_vessel_names(text: str) -> str:
    text = re.sub(
        r"\bM\.?\s*V\.?\s*STAR\s*CHALLENGER\b",
        "[VESSEL NAME]",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"\bM\.?\s*V\.?\s*ZHONG\s*CHANG\s*528\b",
        "[VESSEL NAME]",
        text,
        flags=re.I,
    )
    text = re.sub(r"\bCapt\.?\s+[A-Z][a-z]+(?:\s+[A-Z]\.?\s*)?[A-Z][a-z]+\b", "[MASTER]", text)
    return text


def extract_checklist_items(hits: list[dict]) -> list[str]:
    """Pull bullet-like document requirements from retrieved chunks."""
    items: list[str] = []
    seen: set[str] = set()
    for h in hits:
        text = _scrub_vessel_names(h.get("text") or "")
        for line in text.splitlines():
            line = line.strip(" -\t•*")
            line = re.sub(r"^\d+[\).\]]\s*", "", line).strip()
            if len(line) < 8 or len(line) > 220:
                continue
            low = line.lower()
            if any(
                k in low
                for k in (
                    "document",
                    "certificate",
                    "list",
                    "form",
                    "fal",
                    "psw",
                    "crew",
                    "passport",
                    "manifest",
                    "bill of",
                    "insurance",
                    "class",
                    "iocp",
                    "isps",
                    "smc",
                    "doc ",
                    "safe manning",
                    "derat",
                    "garbage",
                    "bunker",
                    "ballast",
                )
            ):
                key = re.sub(r"\s+", " ", low)
                if key in seen:
                    continue
                seen.add(key)
                items.append(line)
            if len(items) >= 40:
                return items
    return items


def build_prearrival_document(
    hits: list[dict],
    *,
    vessel: str = "[VESSEL NAME]",
    master: str = "[MASTER]",
) -> dict[str, Any]:
    items = extract_checklist_items(hits)
    if not items:
        items = [
            "Crew list / passenger list (as applicable)",
            "Ship particulars / ISPS / Safe Manning documents",
            "Statutory certificates as per agent checklist",
            "Cargo documents / manifests as applicable",
            "PSW / FAL forms as required for Pakistan call",
        ]
    title = f"Pakistan Call — Pre-arrival Ship Documents Checklist — {vessel}"
    lines = [
        title,
        f"Date: {date.today().isoformat()}",
        f"Vessel: {vessel}",
        f"Master: {master}",
        "",
        "Dear Captain,",
        "",
        "Good day. Please find below the standard pre-arrival document checklist for the Pakistan call. "
        "Kindly arrange the complete set at the earliest so we may process formalities.",
        "",
        "Required documents / items:",
    ]
    for i, item in enumerate(items, 1):
        lines.append(f"{i}. {item}")
    lines.extend(
        [
            "",
            "Please confirm safe receipt and advise any missing items.",
            "",
            "Thanks & Regards,",
            "Alpine Marine Services (Private) Limited",
            "36-A/5 Beach Hotel Road, Lalazar Drive, Karachi",
            "",
            "Note: Stage 1 draft document — not sent. Confirm with ops before client issue.",
        ]
    )
    body = "\n".join(lines)
    sources = []
    for h in hits:
        src = h.get("source") or ""
        if src and src not in sources:
            sources.append(src)
    return {
        "title": title,
        "filename": "Pakistan_PreArrival_Documents_Checklist.docx",
        "text": body,
        "items": items,
        "sources": sources[:6],
    }


def text_to_docx_bytes(title: str, body: str) -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading(title, level=1)
    for para in body.split("\n"):
        doc.add_paragraph(para)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def extract_upload_text(filename: str, data: bytes) -> str:
    name = (filename or "").lower()
    if name.endswith(".txt") or name.endswith(".md") or name.endswith(".csv"):
        return data.decode("utf-8", errors="ignore")
    if name.endswith(".docx"):
        from docx import Document

        doc = Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    if name.endswith(".eml"):
        import email
        from email import policy

        msg = email.message_from_bytes(data, policy=policy.default)
        parts = [str(msg.get("subject") or ""), str(msg.get("from") or "")]
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain":
                    parts.append(part.get_content())
        else:
            parts.append(msg.get_content() if hasattr(msg, "get_content") else str(msg.get_payload()))
        return "\n".join(parts)
    # fallback
    return data.decode("utf-8", errors="ignore")
