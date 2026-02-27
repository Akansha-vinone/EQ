# import os
# import argparse
# from pathlib import Path
# from typing import Dict, Any, List
# import subprocess
# from docx import Document
# from docx.document import Document as _Document
# from docx.oxml.text.paragraph import CT_P
# from docx.oxml.table import CT_Tbl
# from docx.table import _Cell, Table
# from docx.text.paragraph import Paragraph

# class ShopperEQWordParser:
#     """
#     Parses .docx files into clean Markdown while preserving the order
#     of Text and Tables (critical for reasoning flow).
#     """

#     def __init__(self, output_dir: str = "markdown_output"):
#         self.output_dir = output_dir
#         os.makedirs(self.output_dir, exist_ok=True)

#     def convert_doc_to_docx(self, file_path: str) -> str:
#         """
#         Converts legacy .doc to .docx using LibreOffice (soffice).
#         Returns the path to the new .docx file.
#         """
#         if file_path.endswith(".docx"):
#             return file_path
        
#         print(f"Converting {file_path} to .docx...")
#         try:
#             subprocess.run(
#                 ["soffice", "--headless", "--convert-to", "docx", file_path, "--outdir", os.path.dirname(file_path)],
#                 check=True,
#                 stdout=subprocess.PIPE,
#                 stderr=subprocess.PIPE
#             )
#             return file_path + "x"  
#         except Exception as e:
#             print(f" Conversion failed: {e}")
#             return None

#     def iter_block_items(self, parent):
#         """
#         Yields Paragraphs and Tables in document order.
#         Standard python-docx separates them; this fixes that.
#         """
#         if isinstance(parent, _Document):
#             parent_elm = parent.element.body
#         elif isinstance(parent, _Cell):
#             parent_elm = parent._tc
#         else:
#             raise ValueError("Unsupported parent type")

#         for child in parent_elm.iterchildren():
#             if isinstance(child, CT_P):
#                 yield Paragraph(child, parent)
#             elif isinstance(child, CT_Tbl):
#                 yield Table(child, parent)

#     def table_to_markdown(self, table: Table) -> str:
#         rows = []
#         for row in table.rows:
#             cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
#             rows.append(cells)

#         if not rows:
#             return ""

#         md_lines = []
#         headers = rows[0]
#         md_lines.append("| " + " | ".join(headers) + " |")
#         md_lines.append("|" + "|".join(["---"] * len(headers)) + "|")

#         for r in rows[1:]:
#             md_lines.append("| " + " | ".join(r) + " |")

#         return "\n".join(md_lines)

#     def parse(self, file_path: str) -> Dict[str, Any]:
        
#         docx_path = self.convert_doc_to_docx(file_path)
#         if not docx_path or not os.path.exists(docx_path):
#             raise FileNotFoundError(f"Could not process {file_path}")

#         doc = Document(docx_path)
#         content = []
        
#         for block in self.iter_block_items(doc):
            
#             if isinstance(block, Paragraph):
#                 text = block.text.strip()
#                 if not text:
#                     continue
                
#                 style_name = block.style.name.lower()
                
#                 if 'heading 1' in style_name or 'title' in style_name:
#                     content.append(f"\n# {text}\n")
#                 elif 'heading 2' in style_name:
#                     content.append(f"\n## {text}\n")
#                 elif 'heading 3' in style_name:
#                     content.append(f"\n### {text}\n")
#                 elif len(text) < 60 and text.isupper():
#                      content.append(f"\n## {text}\n")
#                 else:
#                     content.append(text)

#             elif isinstance(block, Table):
#                 md_table = self.table_to_markdown(block)
#                 if md_table:
#                     content.append(f"\n{md_table}\n")

#         if file_path.endswith(".doc") and docx_path != file_path:
#             try:
#                 os.remove(docx_path)
#             except:
#                 pass

#         full_text = "\n\n".join(content)

#         return {
#             "content": [{"unit": 1, "text": full_text}],
#             "metadata": {
#                 "source_file": os.path.basename(file_path),
#                 "total_units": 1
#             }
#         }

#     def save_markdown(self, parsed: Dict[str, Any]) -> str:
#         name = Path(parsed["metadata"]["source_file"]).stem + ".md"
#         path = os.path.join(self.output_dir, name)

#         with open(path, "w", encoding="utf-8") as f:
#             f.write(f"# Source: {parsed['metadata']['source_file']}\n\n")
#             for block in parsed["content"]:
#                 f.write(block["text"])
        
#         return path

# if __name__ == "__main__":
#     parser_obj = ShopperEQWordParser()
    
#     file_path = "Shopper EQ_Sample Word Doc_2.docx" 
    
#     if os.path.exists(file_path):
#         print(f"Parsing {file_path}...")
#         parsed = parser_obj.parse(file_path)
#         saved_path = parser_obj.save_markdown(parsed)
#         print(f"Saved Markdown at: {saved_path}")
#     else:
#         print("File not found. Please check the path.")



import os
import base64
import subprocess
from pathlib import Path
from typing import Dict, Any

from google import genai

from docx import Document
from docx.document import Document as _Document
from docx.oxml.text.paragraph import CT_P
from docx.oxml.table import CT_Tbl
from docx.table import _Cell, Table
from docx.text.paragraph import Paragraph
from dotenv import load_dotenv
from google.genai import types
from PIL import Image
import io
import time
load_dotenv()


class ShopperEQWordParser:
    """
    Parses .docx files into clean Markdown while preserving order
    of text, tables, and images (Gemini Vision processed).
    """

        

    def __init__(self, output_dir: str = "markdown_output"):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

        api_key = os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError("GOOGLE_API_KEY not set.")

        self.client = genai.Client(api_key=api_key)


    def convert_doc_to_docx(self, file_path: str) -> str:
        if file_path.endswith(".docx"):
            return file_path

        print(f"Converting {file_path} to .docx...")

        try:
            subprocess.run(
                [
                    "soffice",
                    "--headless",
                    "--convert-to",
                    "docx",
                    file_path,
                    "--outdir",
                    os.path.dirname(file_path),
                ],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            return file_path + "x"
        except Exception as e:
            print(f"Conversion failed: {e}")
            return None


    def iter_block_items(self, parent):
        if isinstance(parent, _Document):
            parent_elm = parent.element.body
        elif isinstance(parent, _Cell):
            parent_elm = parent._tc
        else:
            raise ValueError("Unsupported parent type")

        for child in parent_elm.iterchildren():
            if isinstance(child, CT_P):
                yield Paragraph(child, parent)
            elif isinstance(child, CT_Tbl):
                yield Table(child, parent)


    def table_to_markdown(self, table: Table) -> str:
        rows = []
        for row in table.rows:
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            rows.append(cells)

        if not rows:
            return ""

        md_lines = []
        headers = rows[0]

        md_lines.append("| " + " | ".join(headers) + " |")
        md_lines.append("|" + "|".join(["---"] * len(headers)) + "|")

        for r in rows[1:]:
            md_lines.append("| " + " | ".join(r) + " |")

        return "\n".join(md_lines)



    def process_image_with_vision(self, image_bytes: bytes) -> str:
        try:
            prompt = "Analyze this image and provide a detailed structured markdown description."

            response = self.client.models.generate_content(
                # 'gemini-1.5-flash' ki jagah 'gemini-2.0-flash' use karein
                model="gemini-2.0-flash", 
                contents=[
                    prompt,
                    types.Part.from_bytes(
                        data=image_bytes,
                        mime_type="image/png",
                    ),
                ],
            )
            return response.text

        except Exception as e:
            print(f"Vision processing failed: {e}")
            return "Image detected but Gemini vision processing failed."


    def parse(self, file_path: str) -> Dict[str, Any]:

        docx_path = self.convert_doc_to_docx(file_path)
        if not docx_path or not os.path.exists(docx_path):
            raise FileNotFoundError(f"Could not process {file_path}")

        doc = Document(docx_path)
        content = []

        for block in self.iter_block_items(doc):
            if isinstance(block, Paragraph):
                # --- IMAGE DETECTION START ---
                blips = block._element.xpath(".//a:blip")
                if blips:
                    for blip in blips:
                        rId = blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
                        image_part = doc.part.related_parts[rId]
                        image_bytes = image_part.blob

                        # 1. IMAGE FILTERING (Logos skip karne ke liye)
                        img = Image.open(io.BytesIO(image_bytes))
                        width, height = img.size
                        
                        # Agar image 100x100 pixels se choti hai toh usey logo maan kar skip karein
                        if width < 100 or height < 100:
                            print(f"Skipping small image/logo: {width}x{height}")
                            continue

                        # 2. RATE LIMIT HANDLING
                        print(f"Large image detected ({width}x{height}) → sending to Gemini Vision...")
                        vision_output = self.process_image_with_vision(image_bytes)
                        
                        # Markdown mein result add karein
                        content.append("\n---\n")
                        content.append("## Extracted Visual Content\n")
                        content.append(vision_output)
                        content.append("\n---\n")

                        # 15 seconds ka wait taaki '429 Resource Exhausted' error na aaye
                        print("Waiting 15s for API quota...")
                        time.sleep(15)
                # --- IMAGE DETECTION END ---

                text = block.text.strip()
                if not text:
                    continue

                # Heading detection logic (Same as before)
                style_name = block.style.name.lower()
                if "heading 1" in style_name or "title" in style_name:
                    content.append(f"\n# {text}\n")
                elif "heading 2" in style_name:
                    content.append(f"\n## {text}\n")
                elif len(text) < 60 and text.isupper():
                    content.append(f"\n## {text}\n")
                else:
                    content.append(text)

            elif isinstance(block, Table):
                md_table = self.table_to_markdown(block)
                if md_table:
                    content.append(f"\n{md_table}\n")

        # Cleanup and Return logic
        full_text = "\n\n".join(content)
        return {
            "content": [{"unit": 1, "text": full_text}],
            "metadata": {"source_file": os.path.basename(file_path), "total_units": 1},
        }


    def save_markdown(self, parsed: Dict[str, Any]) -> str:
        name = Path(parsed["metadata"]["source_file"]).stem + ".md"
        path = os.path.join(self.output_dir, name)

        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# Source: {parsed['metadata']['source_file']}\n\n")
            for block in parsed["content"]:
                f.write(block["text"])

        return path


if __name__ == "__main__":

    parser_obj = ShopperEQWordParser()

    file_path = "Shopper EQ_Sample Word Doc_4.docx"

    if os.path.exists(file_path):
        print(f"Parsing {file_path}...")
        parsed = parser_obj.parse(file_path)
        saved_path = parser_obj.save_markdown(parsed)
        print(f"Saved Markdown at: {saved_path}")
    else:
        print("File not found. Please check the path.")


















#####PPTX PARSING CODE

import os
import re
import argparse
import subprocess
import zipfile
from pathlib import Path
from typing import Dict, Any, List

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

class ShopperEQPowerPointParser:
    """
    Parses .ppt and .pptx into Markdown.
    Detects images, handles tables, and preserves reading order.
    """

    def __init__(self, output_dir: str = "markdown_output"):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    # Helper: Universal Format Handler (PPT -> PPTX)
    def convert_to_pptx_if_needed(self, file_path: str) -> str:
        """Converts legacy .ppt to .pptx using LibreOffice."""
        is_binary_ppt = file_path.lower().endswith(".ppt")
        is_valid_zip = zipfile.is_zipfile(file_path)

        if is_binary_ppt or not is_valid_zip:
            print(f"Converting {file_path} to modern .pptx...")
            try:
                subprocess.run(
                    ["soffice", "--headless", "--convert-to", "pptx", file_path, "--outdir", os.path.dirname(file_path)],
                    check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
                )
                return str(Path(file_path).with_suffix(".pptx"))
            except Exception as e:
                print(f"Conversion failed. Ensure LibreOffice is installed: {e}")
                return None
        return file_path

    def table_to_markdown(self, shape) -> str:
        table = shape.table
        rows = []
        for row in table.rows:
            cells = [cell.text_frame.text.strip().replace("\n", " ") for cell in row.cells]
            if any(cells):
                rows.append(cells)
        
        if not rows: return ""

        md = ["| " + " | ".join(rows[0]) + " |", "|" + "|".join(["---"] * len(rows[0])) + "|"]
        for r in rows[1:]:
            md.append("| " + " | ".join(r) + " |")
        return "\n".join(md)


    def parse(self, file_path: str) -> Dict[str, Any]:
        pptx_path = self.convert_to_pptx_if_needed(file_path)
        if not pptx_path: raise FileNotFoundError("Target file could not be accessed.")

        prs = Presentation(pptx_path)
        content = []
        img_count = 0

        for i, slide in enumerate(prs.slides):
            content.append(f"\n\n--- ---\n")
            
            sorted_shapes = sorted(slide.shapes, key=lambda s: (s.top, s.left))

            for shape in sorted_shapes:
                if shape.has_text_frame:
                    for paragraph in shape.text_frame.paragraphs:
                        text = paragraph.text.strip()
                        if not text: continue
                        
                        if shape == sorted_shapes[0] or (text.isupper() and len(text) < 100):
                            content.append(f"## {text}")
                        else:
                            content.append(text)

                elif shape.has_table:
                    md_table = self.table_to_markdown(shape)
                    if md_table: content.append(f"\n{md_table}\n")

                elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    img_count += 1
                    content.append(f"\n![image_slide_{i+1}_ref_{img_count}]\n")

        if pptx_path != file_path:
            try: os.remove(pptx_path)
            except: pass

        return {  }

    def save_markdown(self, parsed: Dict[str, Any]) -> str:
        name = Path(parsed["metadata"]["source_file"]).stem + ".md"
        path = os.path.join(self.output_dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# PowerPoint Source: {parsed['metadata']['source_file']}\n")
            f.write(parsed["content"][0]["text"])
        return path

if __name__ == "__main__":
    parser = ShopperEQPowerPointParser()
    path = "Presentation_Framework.pptx"
    if os.path.exists(path):
        data = parser.parse(path)
        print(f"Extracted {data['metadata']['total_slides']} slides and {data['metadata']['image_count']} images.")
        print(f"Saved to: {parser.save_markdown(data)}")
