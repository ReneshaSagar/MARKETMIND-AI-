"""
Multi-Format Document Parsing Engine
Supports PDF, DOCX, TXT, Markdown, CSV, and JSON while preserving structure and headings.
"""

from pathlib import Path
from typing import List, Dict, Any, Optional
import json
import csv
import re
from pypdf import PdfReader
import docx


class ParsedSection:
    def __init__(
        self,
        content: str,
        section_title: str = "General",
        page_number: Optional[int] = None,
        level: int = 1,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.content = content.strip()
        self.section_title = section_title
        self.page_number = page_number
        self.level = level
        self.metadata = metadata or {}


class DocumentParser:
    """Extracts structured text and hierarchy across diverse document formats."""

    @classmethod
    def parse(cls, file_path: Path) -> List[ParsedSection]:
        ext = file_path.suffix.lower()
        if ext == ".pdf":
            return cls.parse_pdf(file_path)
        elif ext == ".docx":
            return cls.parse_docx(file_path)
        elif ext in [".md", ".markdown"]:
            return cls.parse_markdown(file_path)
        elif ext in [".txt", ".text"]:
            return cls.parse_text(file_path)
        elif ext == ".csv":
            return cls.parse_csv(file_path)
        elif ext == ".json":
            return cls.parse_json(file_path)
        else:
            raise ValueError(f"Unsupported file format: {ext}")

    @classmethod
    def parse_pdf(cls, file_path: Path) -> List[ParsedSection]:
        sections: List[ParsedSection] = []
        reader = PdfReader(str(file_path))
        for page_idx, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            if not text.strip():
                continue
            
            # Simple heading heuristic: line with <60 chars and starting capital
            lines = text.split("\n")
            current_heading = f"Page {page_idx + 1}"
            current_buffer = []

            for line in lines:
                line_str = line.strip()
                if line_str.isupper() and 3 < len(line_str) < 60:
                    if current_buffer:
                        sections.append(ParsedSection(
                            content="\n".join(current_buffer),
                            section_title=current_heading,
                            page_number=page_idx + 1,
                        ))
                        current_buffer = []
                    current_heading = line_str
                else:
                    current_buffer.append(line)

            if current_buffer:
                sections.append(ParsedSection(
                    content="\n".join(current_buffer),
                    section_title=current_heading,
                    page_number=page_idx + 1,
                ))
        return sections

    @classmethod
    def parse_docx(cls, file_path: Path) -> List[ParsedSection]:
        doc = docx.Document(str(file_path))
        sections: List[ParsedSection] = []
        current_heading = "Introduction"
        current_buffer = []

        for p in doc.paragraphs:
            text = p.text.strip()
            if not text:
                continue
            if p.style.name.startswith("Heading"):
                if current_buffer:
                    sections.append(ParsedSection(
                        content="\n".join(current_buffer),
                        section_title=current_heading,
                    ))
                    current_buffer = []
                current_heading = text
            else:
                current_buffer.append(text)

        if current_buffer:
            sections.append(ParsedSection(
                content="\n".join(current_buffer),
                section_title=current_heading,
            ))
        return sections

    @classmethod
    def parse_markdown(cls, file_path: Path) -> List[ParsedSection]:
        text = file_path.read_text(encoding="utf-8")
        sections: List[ParsedSection] = []
        
        # Split by markdown headers (#, ##, ###)
        header_regex = re.compile(r"^(#{1,6})\s+(.*)$", re.MULTILINE)
        splits = list(header_regex.finditer(text))
        
        if not splits:
            return [ParsedSection(content=text, section_title="Main")]

        for i, match in enumerate(splits):
            level = len(match.group(1))
            title = match.group(2).strip()
            start = match.end()
            end = splits[i + 1].start() if i + 1 < len(splits) else len(text)
            body = text[start:end].strip()
            if body:
                sections.append(ParsedSection(
                    content=body,
                    section_title=title,
                    level=level,
                ))
        return sections

    @classmethod
    def parse_text(cls, file_path: Path) -> List[ParsedSection]:
        text = file_path.read_text(encoding="utf-8")
        # Split on double newlines / numbered sections
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        return [ParsedSection(content=p, section_title=f"Section {i+1}") for i, p in enumerate(paragraphs)]

    @classmethod
    def parse_csv(cls, file_path: Path) -> List[ParsedSection]:
        sections: List[ParsedSection] = []
        with open(file_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                content = " | ".join(f"{k}: {v}" for k, v in row.items())
                sections.append(ParsedSection(
                    content=content,
                    section_title=f"Record {i+1}",
                    metadata=dict(row),
                ))
        return sections

    @classmethod
    def parse_json(cls, file_path: Path) -> List[ParsedSection]:
        data = json.loads(file_path.read_text(encoding="utf-8"))
        sections: List[ParsedSection] = []
        if isinstance(data, list):
            for i, item in enumerate(data):
                sections.append(ParsedSection(
                    content=json.dumps(item, indent=2),
                    section_title=f"Item {i+1}",
                ))
        elif isinstance(data, dict):
            for k, v in data.items():
                sections.append(ParsedSection(
                    content=f"{k}: {json.dumps(v, indent=2)}",
                    section_title=str(k),
                ))
        return sections
