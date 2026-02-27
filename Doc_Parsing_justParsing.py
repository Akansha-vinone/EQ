import os
from pathlib import Path
from typing import Dict, Any, List


# -------------------- Base Parser --------------------

class BaseParser:
    def parse(self, file_path: str) -> Dict[str, Any]:
        raise NotImplementedError


# -------------------- PDF Parser --------------------

class PDFParser(BaseParser):
    def parse(self, file_path: str) -> Dict[str, Any]:
        import fitz
        import pymupdf4llm

        doc = fitz.open(file_path)
        pages = []

        for i in range(len(doc)):
            try:
                md = pymupdf4llm.to_markdown(doc, pages=[i])
                text = md.strip()
            except Exception:
                text = ""

            pages.append({
                "unit": i + 1,
                "text": text
            })

        doc.close()

        return {
            "content": pages,
            "metadata": {
                "type": "pdf",
                "source_file": os.path.basename(file_path),
                "total_pages": len(pages)
            }
        }


# -------------------- DOC / DOCX Parser --------------------

class DocParser(BaseParser):
    def __init__(self):
        from docling.document_converter import DocumentConverter
        self.converter = DocumentConverter()

    def parse(self, file_path: str) -> Dict[str, Any]:
        result = self.converter.convert(file_path)
        markdown = result.document.export_to_markdown().strip()

        return {
            "content": [
                {"unit": 1, "text": markdown}
            ],
            "metadata": {
                "type": "doc",
                "source_file": os.path.basename(file_path)
            }
        }


# -------------------- PPT / PPTX Parser --------------------

class PPTParser(BaseParser):
    def __init__(self):
        from docling.document_converter import DocumentConverter
        self.converter = DocumentConverter()

    def parse(self, file_path: str) -> Dict[str, Any]:
        result = self.converter.convert(file_path)
        markdown = result.document.export_to_markdown()

        slides = [s.strip() for s in markdown.split("\n---\n") if s.strip()]
        content = []

        for idx, slide in enumerate(slides):
            content.append({
                "unit": idx + 1,
                "text": slide
            })

        return {
            "content": content,
            "metadata": {
                "type": "ppt",
                "source_file": os.path.basename(file_path),
                "total_slides": len(content)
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
            raise ValueError(f"Unsupported file format: {ext}")


# -------------------- Unified Parser + Cleaner --------------------

class UnifiedDocumentParser:
    EMPTY_TEXT_THRESHOLD = 30  # chars

    def parse(self, file_path: str) -> Dict[str, Any]:
        if not os.path.exists(file_path):
            raise FileNotFoundError(file_path)

        parser = DocumentParserFactory.get_parser(file_path)
        result = parser.parse(file_path)

        # 🔹 Remove empty / near-empty units
        cleaned_content = [
            c for c in result["content"]
            if len(c["text"].strip()) >= self.EMPTY_TEXT_THRESHOLD
        ]

        result["content"] = cleaned_content
        result["metadata"]["clean_units"] = len(cleaned_content)

        return result

    def save_as_markdown(self, parsed: Dict[str, Any], output_dir: str = "markdown_output") -> str:
        os.makedirs(output_dir, exist_ok=True)

        source = parsed["metadata"]["source_file"]
        md_name = Path(source).stem + ".md"
        md_path = os.path.join(output_dir, md_name)

        with open(md_path, "w", encoding="utf-8") as f:
            for block in parsed["content"]:
                f.write(f"\n\n---\n<!-- UNIT {block['unit']} -->\n\n")
                f.write(block["text"])

        return md_path



if __name__ == "__main__":
    parser = UnifiedDocumentParser()

    output = parser.parse("Content_Retrieval_and_Answering_Guidelines.pdf")
    md_file = parser.save_as_markdown(output)

    print("Parsed units:", output["metadata"]["clean_units"])
    print("Markdown saved at:", md_file)

    total_chars = sum(len(c["text"]) for c in output["content"])
    print("Total extracted characters:", total_chars)
