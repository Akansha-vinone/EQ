# import os
# import re
# import fitz
# import argparse
# from pathlib import Path
# from typing import Dict, Any


# class ShopperEQPDFParser:
#     """
#     Production-grade PDF → Markdown parser for ShopperEQ
#     """

#     MIN_TEXT_LEN = 40

#     def __init__(self, output_dir: str = "markdown_output"):
#         self.output_dir = output_dir
#         os.makedirs(self.output_dir, exist_ok=True)

#     # -------------------------------------------------
#     # Page utilities
#     # -------------------------------------------------

#     def is_blank_page(self, page: fitz.Page) -> bool:
#         text = page.get_text().strip()
#         drawings = page.get_drawings()
#         images = page.get_images(full=True)

#         return (
#             len(text) < 5
#             and len(drawings) == 0
#             and len(images) == 0
#         )

#     def remove_page_numbers(self, text: str) -> str:
#         lines = text.splitlines()
#         cleaned = []

#         for line in lines:
#             s = line.strip()
#             if re.fullmatch(r"\d+", s):
#                 continue
#             if re.fullmatch(r"page\s*\d+", s.lower()):
#                 continue
#             cleaned.append(line)

#         return "\n".join(cleaned)

#     # -------------------------------------------------
#     # Heading detection
#     # -------------------------------------------------

#     def is_heading(self, line: str) -> bool:
#         line = line.strip()

#         if len(line) < 4:
#             return False
#         if line.isupper():
#             return True
#         if line.endswith(":"):
#             return True
#         if re.match(r"^[A-Z][A-Za-z0-9\s\-&,]{4,}$", line):
#             return True

#         return False

#     # -------------------------------------------------
#     # Markdown normalization
#     # -------------------------------------------------

#     def normalize_markdown(self, raw_text: str) -> str:
#         lines = [l.strip() for l in raw_text.splitlines()]
#         blocks = []
#         buffer = []

#         for line in lines:
#             if not line:
#                 if buffer:
#                     blocks.append(" ".join(buffer))
#                     buffer = []
#                 continue

#             if self.is_heading(line):
#                 if buffer:
#                     blocks.append(" ".join(buffer))
#                     buffer = []
#                 blocks.append(f"## {line}")
#             else:
#                 buffer.append(line)

#         if buffer:
#             blocks.append(" ".join(buffer))

#         return "\n\n".join(blocks).strip()

#     # -------------------------------------------------
#     # Identify Table
#     # ------------------------------------------------

#     def extract_tables(self, page: fitz.Page) -> list[str]:
#         blocks = page.get_text("dict")["blocks"]
#         text_blocks = []

#         for b in blocks:
#             if b["type"] != 0:
#                 continue
#             for line in b["lines"]:
#                 for span in line["spans"]:
#                     text_blocks.append({
#                         "text": span["text"].strip(),
#                         "x0": span["bbox"][0],
#                         "y0": span["bbox"][1]
#                     })

#         # group by row (y-position)
#         rows = {}
#         for item in text_blocks:
#             key = round(item["y0"] / 5) * 5  # y clustering
#             rows.setdefault(key, []).append(item)

#         table_rows = []
#         for y in sorted(rows.keys()):
#             row = sorted(rows[y], key=lambda x: x["x0"])
#             if len(row) >= 3:  # heuristic: table row
#                 table_rows.append([c["text"] for c in row])

#         if len(table_rows) < 2:
#             return []

#         # build markdown table
#         header = table_rows[0]
#         md = []
#         md.append("| " + " | ".join(header) + " |")
#         md.append("|" + "|".join([" --- "] * len(header)) + "|")

#         for r in table_rows[1:]:
#             md.append("| " + " | ".join(r) + " |")

#         return ["\n".join(md)]
    

#     # -------------------------------------------------
#     # Core parsing
#     # -------------------------------------------------

#     def parse(self, pdf_path: str) -> Dict[str, Any]:
#         doc = fitz.open(pdf_path)
#         units = []

#         for page_index, page in enumerate(doc):
#             if self.is_blank_page(page):
#                 continue

#             tables = self.extract_tables(page)

#             raw_text = page.get_text("text")
#             raw_text = self.remove_page_numbers(raw_text)

                
#             if len(raw_text.strip()) < self.MIN_TEXT_LEN:
#                 continue

#             clean_md = self.normalize_markdown(raw_text)

#             if tables:
#                 clean_md += "\n\n" + "/n/n".join(tables)

#             units.append({
#                 "unit": page_index + 1,
#                 "text": clean_md,
#                 "has_images": len(page.get_images(full=True)) > 0
#             })

#         doc.close()

#         return {
#             "content": units,
#             "metadata": {
#                 "source_file": os.path.basename(pdf_path),
#                 "total_units": len(units)
#             }
#         }

#     # -------------------------------------------------
#     # Save markdown
#     # -------------------------------------------------

#     def save_markdown(self, parsed: Dict[str, Any]) -> str:
#         name = Path(parsed["metadata"]["source_file"]).stem + ".md"
#         path = os.path.join(self.output_dir, name)

#         with open(path, "w", encoding="utf-8") as f:
#             for block in parsed["content"]:
#                 f.write(f"\n\n---\n<!-- PAGE {block['unit']} -->\n\n")
#                 f.write(block["text"])

#         return path


# # -------------------------------------------------
# # MAIN FUNCTION
# # -------------------------------------------------

# def main():
#     import argparse
#     import os

#     parser = argparse.ArgumentParser(
#         description="ShopperEQ PDF → Markdown Parser"
#     )

#     parser.add_argument(
#         "pdf_path",
#         help="Path to PDF file"
#     )

#     parser.add_argument(
#         "--out",
#         default="markdown_output",
#         help="Output directory for markdown"
#     )

#     args = parser.parse_args()

#     if not os.path.exists(args.pdf_path):
#         raise FileNotFoundError(args.pdf_path)

#     pdf_parser = ShopperEQPDFParser(output_dir=args.out)

#     print("📄 Parsing PDF...")
#     parsed = pdf_parser.parse(args.pdf_path)

#     print(f"✅ Extracted units: {parsed['metadata']['total_units']}")

#     md_path = pdf_parser.save_markdown(parsed)

#     print(f"📝 Markdown saved at: {md_path}")


# if __name__ == "__main__":
#     main()












import pymupdf
import os
import re
import argparse
from pathlib import Path
from typing import Dict, Any, List

class ShopperEQPDFParser:
    """
    Production-grade PDF → Markdown parser using Layout Analysis.
    Resolves issues with:
    1. Broken tables (uses find_tables instead of y-clustering).
    2. Missing headings (uses font attributes instead of ALL CAPS).
    3. Duplicate text (filters out text already inside tables).
    """

    def __init__(self, output_dir: str = "markdown_output"):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    def _is_in_table(self, bbox, table_bboxes):
        """
        Returns True if the text block's bounding box is inside any detected table.
        """
        block_rect = pymupdf.Rect(bbox)
        for table_rect in table_bboxes:
            if block_rect.intersects(table_rect):
                return True
        return False

    # Core Parsing Logic
    def parse_page(self, page: pymupdf.Page) -> str:
        """
        Parses a single page into clean Markdown.
        """
        tables = page.find_tables()
        table_bboxes = [pymupdf.Rect(t.bbox) for t in tables]
        md_tables = [t.to_markdown() for t in tables]
        
        blocks = page.get_text("dict")["blocks"]
        
        page_content = []
        table_index = 0
        
        for b in blocks:
            if self._is_in_table(b["bbox"], table_bboxes):
                if table_index < len(md_tables):
                    current_table_rect = table_bboxes[table_index]
                    if pymupdf.Rect(b["bbox"]).intersects(current_table_rect):
                        page_content.append("\n" + md_tables[table_index] + "\n")
                        table_index += 1
                continue  
            
            # 4. Handle Text & Headings
            if b["type"] == 0:  
                block_text = []
                for line in b["lines"]:
                    for span in line["spans"]:
                        text = span["text"].strip()
                        if not text:
                            continue
                        
                        is_bold = "bold" in span["font"].lower()
                        is_large = span["size"] > 11.5  
                        
                        if is_large or is_bold:
                            block_text.append(f"## {text}")
                        else:
                            block_text.append(text)
                
                if block_text:
                    page_content.append(" ".join(block_text))
            
            elif b["type"] == 1:
                page_content.append(f"\n![image_block_{b['number']}]\n")

        return "\n\n".join(page_content)

    def parse(self, pdf_path: str) -> Dict[str, Any]:
        """
        Main entry point to parse the PDF.
        """
        doc = pymupdf.open(pdf_path)
        units = []

        print(f"Processing {len(doc)} pages...")

        for i, page in enumerate(doc):
            if not page.get_text().strip():
                continue

            clean_md = self.parse_page(page)
            
            units.append({
                "unit": i + 1,
                "text": clean_md
            })

        return {
            "content": units,
            "metadata": {
                "source_file": os.path.basename(pdf_path),
                "total_units": len(units)
            }
        }

    def save_markdown(self, parsed: Dict[str, Any]) -> str:
        """
        Saves the parsed content to a .md file.
        """
        name = Path(parsed["metadata"]["source_file"]).stem + ".md"
        path = os.path.join(self.output_dir, name)

        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# Parsed: {parsed['metadata']['source_file']}\n\n")
            
            for block in parsed["content"]:
                f.write(f"\n\n---\n\n\n")
                f.write(block["text"])

        return path

# Main Execution
def main():
    parser = argparse.ArgumentParser(description="ShopperEQ PDF Parser (Improved)")
    parser.add_argument("pdf_path", help="Path to PDF file")
    parser.add_argument("--out", default="markdown_output", help="Output directory")

    args = parser.parse_args()

    if not os.path.exists(args.pdf_path):
        print(f"Error: File not found at {args.pdf_path}")
        return

    pdf_parser = ShopperEQPDFParser(output_dir=args.out)
    
    try:
        parsed = pdf_parser.parse(args.pdf_path)
        md_path = pdf_parser.save_markdown(parsed)
        print(f"Success! Markdown saved at: {md_path}")
        print(f"Extracted {parsed['metadata']['total_units']} pages.")
    except Exception as e:
        print(f"Error during parsing: {e}")

if __name__ == "__main__":
    main()