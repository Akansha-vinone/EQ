import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

try:
    from docling.document_converter import (
    DocumentConverter, 
    PdfFormatOption, 
    WordFormatOption, 
    PowerpointFormatOption, 
    ExcelFormatOption, 
    ImageFormatOption
)
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, EasyOcrOptions
except ImportError:
    raise ImportError(
        "Docling is not installed.  Run:  pip install docling"
    )


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("doc_parser")



ALLOWED_EXTENSIONS = {
    ".pdf", ".doc", ".docx",
    ".ppt", ".pptx",
    ".xlsx",
    ".jpg", ".jpeg", ".png",
}

BLANK_PAGE_WORD_LIMIT = 15

@dataclass
class ParseResult:
    file_name:   str
    file_format: str
    title:       str
    markdown:    str
    sections:    list[dict]  = field(default_factory=list)
    tables:      list[list]  = field(default_factory=list)
    blank_pages: list[int]   = field(default_factory=list)
    errors:      list[str]   = field(default_factory=list)
    duration_s:  float       = 0.0



class FileNotFoundError_(Exception):
    """The requested file does not exist on disk."""

class FileNotSupportedError(Exception):
    """The file extension is not in ALLOWED_EXTENSIONS."""

class ParseFailedError(Exception):
    """Docling could not parse the file."""



def validate_file(file_path: Path) -> None:
    """
    Validates the file existence and file extension supports.
    """
    if not file_path.exists() or not file_path.is_file():
        raise FileNotFoundError_(f"File not found: {file_path}")

    if file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise FileNotSupportedError(
            f"'{file_path.suffix}' is not supported. "
            f"Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )


def run_docling(file_path: Path):
    ocr_options = EasyOcrOptions(lang=["en"])

    ocr_pipeline_options = PdfPipelineOptions(
        do_ocr=True, 
        do_table_structure=True,
        ocr_options= ocr_options,
        images_scale=2.0
    )
    
    converter = DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=ocr_pipeline_options),
            InputFormat.IMAGE: ImageFormatOption(pipeline_options=ocr_pipeline_options),
            
            InputFormat.DOCX: WordFormatOption(),
            InputFormat.PPTX: PowerpointFormatOption(),
            InputFormat.XLSX: ExcelFormatOption(),
        }
    )

    try:
        result = converter.convert(str(file_path))
        return result
    except Exception as exc:
        raise ParseFailedError(f"Docling could not parse '{file_path.name}': {exc}")


def is_blank_text(text: str) -> bool:
    """
    Simple rule: fewer than BLANK_PAGE_WORD_LIMIT words → blank.
    Same rule used for every format — no special cases needed.
    """
    return len(text.split()) < BLANK_PAGE_WORD_LIMIT


def find_blank_pages(docling_document) -> list[int]:
    blank = []
    pages = docling_document.pages
    
    for page_no in pages.keys():
        # Check for Text
        has_text = any(item.prov[0].page_no == page_no for item in docling_document.texts if item.prov)
        # Check for Tables 
        has_tables = any(item.prov[0].page_no == page_no for item in docling_document.tables if item.prov)
        # Check for Images
        has_images = any(item.prov[0].page_no == page_no for item in docling_document.pictures if item.prov)

        if not (has_text or has_tables or has_images):
            blank.append(page_no)
            log.info(f"  Confirmed Blank Page: {page_no}")
            
    return sorted(blank)


def remove_blank_sections(markdown: str, blank_pages: list[int]) -> str:
    """
    Docling's Markdown export sometimes includes page-separator comments like:
        <!-- Page 2 -->

    For every blank page number we found, we cut out the block between that
    page's comment and the next page's comment (or end of document).

    If the document has no such comments (common for DOCX/PPTX/XLSX), this
    function returns the Markdown unchanged — no harm done.
    """
    if not blank_pages:
        return markdown

    for page_no in blank_pages:
        # Match everything from <!-- Page N --> up to the next <!-- Page ... -->
        pattern = rf"<!--\s*[Pp]age\s+{page_no}\s*-->.*?(?=<!--\s*[Pp]age\s+\d+\s*-->|$)"
        markdown = re.sub(pattern, "", markdown, flags=re.DOTALL)

    return markdown.strip()



def extract_title(markdown: str, fallback_name: str) -> str:
    """
    Use the first '# Heading' line as the document title.
    If there is no heading, turn the file stem into a readable title:
        "quarterly_report_2024"  →  "Quarterly Report 2024"
    """
    for line in markdown.splitlines():
        if line.startswith("# "):
            return line[2:].strip()

    return fallback_name.replace("_", " ").replace("-", " ").title()



def extract_sections(markdown: str) -> list[dict]:
    """
    Split the Markdown into logical sections using heading lines.
    """
    sections = []
    current  = None
    buffer   = []

    for line in markdown.splitlines():
        if line.startswith("#"):
            # Save whatever we were building before
            if current is not None:
                current["content"] = "\n".join(buffer).strip()
                sections.append(current)

            level = len(line) - len(line.lstrip("#"))
            current = {"level": level, "heading": line.lstrip("#").strip(), "content": ""}
            buffer  = []
        else:
            buffer.append(line)

    # Save the final section
    if current is not None:
        current["content"] = "\n".join(buffer).strip()
        sections.append(current)

    return sections


def extract_tables(markdown: str) -> list[list[list[str]]]:
    """
    Find all Markdown pipe-tables and return them as a list of 2-D arrays.
    """
    tables  = []
    current = []

    for line in markdown.splitlines():
        stripped = line.strip()

        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            # Skip separator rows like | --- | --- |
            if all(set(c) <= set("-: ") for c in cells):
                continue
            current.append(cells)
        else:
            if current:
                tables.append(current)
                current = []

    if current:
        tables.append(current)

    return tables


# def extract_image_ocr_text(doc_obj):
#     """
#     Extract OCR text only from image blocks.
#     """
#     image_texts = []
#     print("-=-=-=-=-=-=-=>>>>>>>>>>>>",doc_obj.pictures)
#     for picture in doc_obj.pictures:
#         if hasattr(picture, "ocr_text") and picture.ocr_text:
#             image_texts.append(picture.ocr_text.strip())

#         elif hasattr(picture, "caption") and picture.caption:
#             image_texts.append(picture.caption.strip())

#     print("----->>>",image_texts)
#     return image_texts


def extract_image_ocr_text(doc_obj):
    """
    Extract OCR text from picture child text references.
    """
    image_texts = []

    print("Pictures found:", len(doc_obj.pictures))

    for picture in doc_obj.pictures:
        for child in picture.children:
            # cref looks like "#/texts/21"
            if child.cref.startswith("#/texts/"):
                text_index = int(child.cref.split("/")[-1])
                text_item = doc_obj.texts[text_index]

                if text_item.text.strip():
                    image_texts.append(text_item.text.strip())

    print("----->>>", image_texts)
    return image_texts
    

def parse(file_path_str: str) -> ParseResult:
    """
    Parse a document end-to-end and return a ParseResult.
    """
    file_path  = Path(file_path_str).resolve()
    start_time = time.perf_counter()

    log.info("Parsing: %s", file_path.name)

    # Step 1 — validate
    validate_file(file_path)

    # Step 2 — parse with Docling (single call, one read of the file)
    conversion  = run_docling(file_path)
    doc_obj     = conversion.document          # Docling's structured Document
    raw_markdown = doc_obj.export_to_markdown()

    image_ocr_texts = extract_image_ocr_text(doc_obj)

    print("--=-=-=-=-=-=-=-=-=-=-=-////",image_ocr_texts)
  

    for ocr_text in image_ocr_texts:
        raw_markdown = raw_markdown.replace(
        "<!-- image -->",
        f"\n\n**[Extracted Image Text]**\n\n{ocr_text}\n\n",
        1  # replace one image at a time (important)
    )
        
    print("Pictures:", len(doc_obj.pictures))
    print("Markdown contains image placeholder?:", "<!-- image -->" in raw_markdown)
    
    # Step 3 — find blank pages using Docling's own page structure
    blank_pages = find_blank_pages(doc_obj)
    if blank_pages:
        log.info("  Blank pages found: %s — removing them", blank_pages)

    # Step 4 — remove blank page content from the Markdown text
    clean_markdown = remove_blank_sections(raw_markdown, blank_pages)

    # Step 5-7 — extract structured data from the clean Markdown
    title    = extract_title(clean_markdown, file_path.stem)
    sections = extract_sections(clean_markdown)
    tables   = extract_tables(clean_markdown)

    duration = round(time.perf_counter() - start_time, 2)
    log.info(
        "  Done in %.2fs — %d section(s), %d table(s), %d blank page(s) removed",
        duration, len(sections), len(tables), len(blank_pages)
    )

    final_result = ParseResult(
        file_name   = file_path.name,
        file_format = file_path.suffix.lower(),
        title       = title,
        markdown    = clean_markdown,
        sections    = sections,
        tables      = tables,
        blank_pages = blank_pages,
        duration_s  = duration,
    )
    output_file = Path('/home/akansha/shoppersEQ/markdown_output') / f"{file_path.stem}.md"
    save_to_markdown(final_result, str(output_file))
    return ParseResult(
        file_name   = file_path.name,
        file_format = file_path.suffix.lower(),
        title       = title,
        markdown    = clean_markdown,
        sections    = sections,
        tables      = tables,
        blank_pages = blank_pages,
        duration_s  = duration,
    )


def save_to_markdown(result: ParseResult, output_path_str: str) -> Path:
    """
    Write the ParseResult to a neatly formatted Markdown file.

    Output structure:
      # Title
      > metadata block
      ## Summary         ← table: sections / tables / blank pages removed
      ## Document Content  ← all headings + prose from the document
      ## Extracted Tables  ← every table as a proper Markdown table
      ## Blank Pages Removed  ← list of page numbers (only if any)
      ## Errors           ← only if non-fatal issues were recorded
    """
    output_path = Path(output_path_str)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    lines = []

    # ── Title + metadata ─────────────────────────────────────────────────────
    lines += [
        f"# {result.title}",
        "",
        f"> **File:** `{result.file_name}`",
        f"> **Format:** `{result.file_format}`",
        f"> **Parsed:** {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"> **Duration:** {result.duration_s}s",
        "",
    ]

    # ── Summary table ────────────────────────────────────────────────────────
    lines += [
        "## Summary",
        "",
        "| Property | Value |",
        "| --- | --- |",
        f"| Sections found | {len(result.sections)} |",
        f"| Tables found | {len(result.tables)} |",
        f"| Blank pages removed | {len(result.blank_pages)} |",
        "",
    ]

    # ── Document content (sections) ──────────────────────────────────────────
    # if result.sections:
    #     lines += ["## Document Content", ""]
    #     for sec in result.sections:
    #         # Indent by 1 level so headings sit below the top-level "# Title"
    #         heading_prefix = "#" * min(sec["level"] + 1, 6)
    #         lines.append(f"{heading_prefix} {sec['heading']}")
    #         lines.append("")
    #         if sec["content"]:
    #             lines.append(sec["content"])
    #             lines.append("")

    # ── Tables ───────────────────────────────────────────────────────────────
    if result.tables:
        lines += ["---", "", "## Extracted Tables", ""]
        for idx, table in enumerate(result.tables, start=1):
            lines += [f"### Table {idx}", ""]
            if not table:
                continue
            header = table[0]
            lines.append("| " + " | ".join(header) + " |")
            lines.append("| " + " | ".join(["---"] * len(header)) + " |")
            for row in table[1:]:
                padded = row + [""] * (len(header) - len(row))  # pad short rows
                lines.append("| " + " | ".join(padded) + " |")
            lines.append("")

    # ── Blank pages notice ───────────────────────────────────────────────────
    if result.blank_pages:
        page_list = ", ".join(str(p) for p in result.blank_pages)
        lines += [
            "---", "",
            "## Blank Pages Removed",
            "",
            f"The following pages were detected as blank and excluded: **{page_list}**",
            "",
        ]

    # ── Errors ───────────────────────────────────────────────────────────────
    if result.errors:
        lines += ["---", "", "## Errors", ""]
        for err in result.errors:
            lines.append(f"- {err}")
        lines.append("")


    if result.sections:
        lines += ["## Document Content", ""]
        for sec in result.sections:
            heading_prefix = "#" * min(sec["level"] + 1, 6)
            lines.append(f"{heading_prefix} {sec['heading']}")
            lines.append("")
            if sec["content"]:
                lines.append(sec["content"])
                lines.append("")
    elif result.markdown:
        # AGAR SECTIONS NAHI MILE, TOH POORA MARKDOWN LIKH DO
        lines += ["## Document Content", ""]
        lines.append(result.markdown)
        lines.append("")

    output_path.write_text("\n".join(lines), encoding="utf-8")
    log.info("Saved → %s", output_path)
    return output_path



def parse_multiple(file_paths: list[str], output_dir: str = "parsed_output") -> None:
    """
    Parse a list of files and save each result as a Markdown file.

    Usage:
        parse_multiple(["report.pdf", "slides.pptx"], output_dir="results/")
    """
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    total   = len(file_paths)
    success = 0

    for i, path_str in enumerate(file_paths, start=1):
        src  = Path(path_str)
        print(f"\n[{i}/{total}] {src.name}")
        try:
            result   = parse(path_str)
            out_file = out_dir / f"{src.stem}_parsed.md"
            save_to_markdown(result, str(out_file))
            print(f"   Saved → {out_file}")
            success += 1
        except FileNotFoundError_ as exc:
            print(f"   File not found — {exc}")
        except FileNotSupportedError as exc:
            print(f"   Unsupported format — {exc}")
        except ParseFailedError as exc:
            print(f"   Parse error — {exc}")
        except Exception as exc:
            print(f"   Unexpected error — {exc}")

    print(f"\nDone: {success}/{total} file(s) parsed successfully.")



if __name__ == '__main__':
    print("------")

    # parse("Shopper EQ_Sample Word Doc_9.docx")
    # parse("Shopper EQ_Sample Word Doc_2.docx")
    parse("Shopper EQ_Sample Pdf Doc_1.pdf")

    print("------")