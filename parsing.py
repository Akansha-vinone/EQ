import os
import re
from pathlib import Path
from typing import Dict, Any, List


# -------------------- Utils --------------------

def normalize_markdown(text: str) -> str:
    """
    1. Merge broken lines into paragraphs
    2. Preserve headings
    3. Remove excessive newlines
    """

    lines = [l.strip() for l in text.splitlines()]
    blocks = []
    buffer = []

    for line in lines:
        if not line:
            if buffer:
                blocks.append(" ".join(buffer))
                buffer = []
            continue

        # Heuristic: heading (ALL CAPS or ends with :)
        if (
            line.isupper()
            or re.match(r"^[A-Z][A-Za-z\s\-&]{3,}$", line)
            or line.endswith(":")
        ):
            if buffer:
                blocks.append(" ".join(buffer))
                buffer = []
            blocks.append(f"## {line}")
        else:
            buffer.append(line)

    if buffer:
        blocks.append(" ".join(buffer))

    return "\n\n".join(blocks).strip()


# -------------------- Base Parser --------------------

class BaseParser:
    def parse(self, file_path: str) -> Dict[str, Any]:
        raise NotImplementedError


# -------------------- PDF Parser --------------------

class PDFParser(BaseParser):
    EMPTY_THRESHOLD = 40

    def parse(self, file_path: str) -> Dict[str, Any]:
        import fitz
        import pymupdf4llm

        doc = fitz.open(file_path)
        pages = []

        for i in range(len(doc)):
            try:
                raw_md = pymupdf4llm.to_markdown(doc, pages=[i])
                clean_md = normalize_markdown(raw_md)
            except Exception:
                clean_md = ""

            if len(clean_md) >= self.EMPTY_THRESHOLD:
                pages.append({
                    "unit": i + 1,
                    "text": clean_md
                })

        doc.close()

        return {
            "content": pages,
            "metadata": {
                "type": "pdf",
                "source_file": os.path.basename(file_path),
                "total_units": len(pages)
            }
        }


# -------------------- DOC / DOCX Parser --------------------

class DocParser(BaseParser):
    def __init__(self):
        from docling import DocumentConverter
        self.converter = DocumentConverter()

    def parse(self, file_path: str) -> Dict[str, Any]:
        result = self.converter.convert(file_path)
        raw_md = result.document.export_to_markdown()
        clean_md = normalize_markdown(raw_md)

        return {
            "content": [{"unit": 1, "text": clean_md}],
            "metadata": {
                "type": "doc",
                "source_file": os.path.basename(file_path),
                "total_units": 1
            }
        }


# -------------------- PPT / PPTX Parser --------------------

class PPTParser(BaseParser):
    def __init__(self):
        from docling import DocumentConverter
        self.converter = DocumentConverter()

    def parse(self, file_path: str) -> Dict[str, Any]:
        result = self.converter.convert(file_path)
        raw_md = result.document.export_to_markdown()

        slides = [s.strip() for s in raw_md.split("\n---\n") if s.strip()]
        content = []

        for idx, slide in enumerate(slides):
            clean_md = normalize_markdown(slide)
            content.append({
                "unit": idx + 1,
                "text": clean_md
            })

        return {
            "content": content,
            "metadata": {
                "type": "ppt",
                "source_file": os.path.basename(file_path),
                "total_units": len(content)
            }
        }


# -------------------- Factory --------------------

class DocumentParserFactory:
    @staticmethod
    def get_parser(file_path: str) -> BaseParser:
        ext = Path(file_path).suffix.lower()

        if ext == ".pdf":
            return PDFParser()
        elif ext in [".doc", ".docx"]:
            return DocParser()
        elif ext in [".ppt", ".pptx"]:
            return PPTParser()
        else:
            raise ValueError(f"Unsupported format: {ext}")


# -------------------- Unified Parser --------------------

class UnifiedDocumentParser:

    def parse(self, file_path: str) -> Dict[str, Any]:
        if not os.path.exists(file_path):
            raise FileNotFoundError(file_path)

        parser = DocumentParserFactory.get_parser(file_path)
        return parser.parse(file_path)

    def save_markdown(self, parsed: Dict[str, Any], out_dir="markdown_output") -> str:
        os.makedirs(out_dir, exist_ok=True)

        name = Path(parsed["metadata"]["source_file"]).stem + ".md"
        path = os.path.join(out_dir, name)

        with open(path, "w", encoding="utf-8") as f:
            for block in parsed["content"]:
                f.write(f"\n\n---\n<!-- UNIT {block['unit']} -->\n\n")
                f.write(block["text"])

        return path


# -------------------- Run --------------------

if __name__ == "__main__":
    parser = UnifiedDocumentParser()
    parsed = parser.parse("Content_Retrieval_and_Answering_Guidelines.pdf")
    md_path = parser.save_markdown(parsed)

    print("Units:", parsed["metadata"]["total_units"])
    print("Markdown saved:", md_path)
