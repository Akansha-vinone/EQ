# import os
# import io
# import subprocess
# import base64
# import time
# from pathlib import Path
# from typing import Dict, Any, List

# from PIL import Image
# from pdf2image import convert_from_path
# from docx import Document
# from docx.document import Document as _Document
# from docx.oxml.text.paragraph import CT_P
# from docx.oxml.table import CT_Tbl
# from docx.table import _Cell, Table
# from docx.text.paragraph import Paragraph

# from dotenv import load_dotenv
# from llm import AzureLLMClient

# load_dotenv()


# class SmartDocxParser:

#     def __init__(self, output_dir="markdown_output"):

#         self.output_dir = output_dir
#         os.makedirs(output_dir, exist_ok=True)

#         self.llm = AzureLLMClient()

#         # logo filtering threshold
#         self.min_width = 150
#         self.min_height = 150


#     # -----------------------------
#     # DOCX → PDF
#     # -----------------------------

#     def convert_docx_to_pdf(self, docx_path):

#         pdf_path = docx_path.replace(".docx", ".pdf")

#         subprocess.run([
#             "soffice",
#             "--headless",
#             "--convert-to",
#             "pdf",
#             docx_path,
#             "--outdir",
#             os.path.dirname(docx_path)
#         ], check=True)

#         return pdf_path


#     # -----------------------------
#     # iterate blocks
#     # -----------------------------

#     def iter_block_items(self, parent):

#         if isinstance(parent, _Document):
#             parent_elm = parent.element.body

#         elif isinstance(parent, _Cell):
#             parent_elm = parent._tc

#         else:
#             raise ValueError("Unsupported parent")

#         for child in parent_elm.iterchildren():

#             if isinstance(child, CT_P):
#                 yield Paragraph(child, parent)

#             elif isinstance(child, CT_Tbl):
#                 yield Table(child, parent)


#     # -----------------------------
#     # table → markdown
#     # -----------------------------

#     def table_to_markdown(self, table):

#         rows = []

#         for row in table.rows:
#             cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
#             rows.append(cells)

#         if not rows:
#             return ""

#         md = []
#         md.append("| " + " | ".join(rows[0]) + " |")
#         md.append("|" + "|".join(["---"] * len(rows[0])) + "|")

#         for r in rows[1:]:
#             md.append("| " + " | ".join(r) + " |")

#         return "\n".join(md)


#     # -----------------------------
#     # check image size
#     # -----------------------------

#     def is_large_image(self, image_bytes):

#         img = Image.open(io.BytesIO(image_bytes))

#         w, h = img.size

#         if w >= self.min_width and h >= self.min_height:
#             return True

#         return False


#     # -----------------------------
#     # analyze page image with LLM
#     # -----------------------------

#     def analyze_page_image(self, image_bytes):

#         base64_img = base64.b64encode(image_bytes).decode()

#         messages = [{
#             "role": "user",
#             "content": [
#                 {
#                     "type": "text",
#                     "text": "Analyze this document page and extract charts, diagrams, tables and their meaning."
#                 },
#                 {
#                     "type": "image_url",
#                     "image_url": {
#                         "url": f"data:image/png;base64,{base64_img}"
#                     }
#                 }
#             ]
#         }]

#         response = self.llm.chat_completion(messages, max_tokens=1000)

#         return response["choices"][0]["message"]["content"]


#     # -----------------------------
#     # convert specific PDF page → image
#     # -----------------------------

#     def pdf_page_to_image_bytes(self, pdf_path, page_number):

#         images = convert_from_path(
#             pdf_path,
#             dpi=300,
#             first_page=page_number,
#             last_page=page_number
#         )

#         img = images[0]

#         buffer = io.BytesIO()
#         img.save(buffer, format="PNG")

#         return buffer.getvalue()


#     # -----------------------------
#     # parse DOCX
#     # -----------------------------

#     def parse(self, file_path):

#         doc = Document(file_path)

#         markdown = []

#         pages_for_llm = set()
#         page_index = 1


#         for block in self.iter_block_items(doc):

#             if isinstance(block, Paragraph):

#                 blips = block._element.xpath(".//a:blip")

#                 for blip in blips:

#                     rId = blip.get(
#                         "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
#                     )

#                     image_bytes = doc.part.related_parts[rId].blob

#                     if self.is_large_image(image_bytes):

#                         print("Large image detected → mark page", page_index)

#                         pages_for_llm.add(page_index)

#                     else:
#                         print("Ignoring logo / small image")


#                 text = block.text.strip()

#                 if text:
#                     markdown.append(text)


#             elif isinstance(block, Table):

#                 markdown.append(self.table_to_markdown(block))


#         # -----------------------------
#         # Vision pipeline
#         # -----------------------------

#         if pages_for_llm:

#             pdf_path = self.convert_docx_to_pdf(file_path)

#             for page in pages_for_llm:

#                 print("Sending page to LLM:", page)

#                 image_bytes = self.pdf_page_to_image_bytes(pdf_path, page)

#                 vision_text = self.analyze_page_image(image_bytes)

#                 markdown.append(f"\n## Vision Analysis Page {page}\n")
#                 markdown.append(vision_text)

#                 time.sleep(2)


#         return "\n\n".join(markdown)


#     # -----------------------------
#     # save markdown
#     # -----------------------------

#     def save_markdown(self, markdown, original_file):

#         path = os.path.join(
#             self.output_dir,
#             Path(original_file).stem + ".md"
#         )

#         with open(path, "w", encoding="utf-8") as f:
#             f.write(markdown)

#         return path


# # -----------------------------
# # run
# # -----------------------------

# if __name__ == "__main__":

#     file = "Shopper EQ_Sample Word Doc_2.docx"

#     parser = SmartDocxParser()

#     md = parser.parse(file)

#     path = parser.save_markdown(md, file)

#     print("Markdown saved:", path)





import os
import io
import base64
import time
from pathlib import Path
from typing import Dict, Any, List

from docx import Document
from docx.document import Document as _Document
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P

from PIL import Image
from dotenv import load_dotenv

from llm import AzureLLMClient

load_dotenv()


class ProductionDocxParser:

    def __init__(self, output_dir: str = "markdown_output"):

        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

        self.llm = AzureLLMClient()

        # image filtering thresholds
        self.min_width = 300
        self.min_height = 300
        self.min_bytes = 30000

    # ---------------------------------------------------
    # ITERATE BLOCKS (Paragraph + Table)
    # ---------------------------------------------------

    def iter_block_items(self, parent):

        if isinstance(parent, _Document):
            parent_elm = parent.element.body

        elif isinstance(parent, _Cell):
            parent_elm = parent._tc

        else:
            raise ValueError("Unsupported parent")

        for child in parent_elm.iterchildren():

            if isinstance(child, CT_P):
                yield Paragraph(child, parent)

            elif isinstance(child, CT_Tbl):
                yield Table(child, parent)

    # ---------------------------------------------------
    # TABLE → MARKDOWN
    # ---------------------------------------------------

    def table_to_markdown(self, table: Table) -> str:

        rows = []

        for row in table.rows:

            cells = [
                cell.text.strip().replace("\n", " ").replace("|", "\\|")
                for cell in row.cells
            ]

            rows.append(cells)

        if not rows:
            return ""

        md = []

        md.append("| " + " | ".join(rows[0]) + " |")
        md.append("|" + "|".join(["---"] * len(rows[0])) + "|")

        for r in rows[1:]:
            md.append("| " + " | ".join(r) + " |")

        return "\n".join(md)

    # ---------------------------------------------------
    # IMAGE FILTER
    # ---------------------------------------------------

    def is_valid_image(self, image_bytes: bytes) -> bool:

        if len(image_bytes) < self.min_bytes:
            return False

        try:

            img = Image.open(io.BytesIO(image_bytes))
            w, h = img.size

            if w < self.min_width or h < self.min_height:
                return False

            return True

        except:
            return False

    # ---------------------------------------------------
    # VISION LLM CALL
    # ---------------------------------------------------

    def analyze_image(self, image_bytes: bytes) -> str:

        base64_img = base64.b64encode(image_bytes).decode("utf-8")

        messages = [
            {
                "role": "system",
                "content": "You are a document analysis assistant. Extract all meaningful information from diagrams, charts, or images."
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": """
                            Analyze this document figure.

                            Extract:
                            - Chart type (bar, pie, line etc)
                            - Data values
                            - Labels
                            - Insights
                            - Key takeaway

                            Return structured explanation.
                            """
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{base64_img}"
                        }
                    }
                ]
            }
        ]

        try:

            response = self.llm.chat_completion(
                messages=messages,
                temperature=0.1,
                max_tokens=800
            )

            return response["choices"][0]["message"]["content"]

        except Exception as e:
            print("Vision error:", e)
            return "Image analysis failed."

    # ---------------------------------------------------
    # EXTRACT IMAGE FROM PARAGRAPH
    # ---------------------------------------------------

    def extract_images(self, paragraph, doc) -> List[str]:

        results = []

        # blips = paragraph._element.xpath(".//a:blip")
        blips = paragraph._element.xpath('.//*[local-name()="blip"]')

        for blip in blips:

            rId = blip.get(
                "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
            )

            # image_bytes = doc.part.related_parts[rId].blob
            if rId not in doc.part.related_parts:
                continue

            image_bytes = doc.part.related_parts[rId].blob

            if not self.is_valid_image(image_bytes):
                continue

            print("Sending image to Vision LLM...")

            text = self.analyze_image(image_bytes)

            results.append(f"\n> **Image Analysis**:\n{text}\n")

            time.sleep(1)

        return results


    #----------------------------------------------------
    # HEADER-FOOTER PARSER
    #----------------------------------------------------
    def extract_headers_footers(self, doc):

        content = []

        for section in doc.sections:

            header = section.header
            footer = section.footer

            for p in header.paragraphs:
                txt = p.text.strip()
                if txt:
                    content.append(f"\n**Header:** {txt}\n")

            for p in footer.paragraphs:
                txt = p.text.strip()
                if txt:
                    content.append(f"\n**Footer:** {txt}\n")

        return content
    

    # ---------------------------------------------------
    # TEXTBOXES PARSER
    # ---------------------------------------------------

    def extract_textboxes(self, doc):

        content = []

        # find textboxes (ignore namespace)
        textboxes = doc.element.xpath('.//*[local-name()="txbxContent"]')

        for box in textboxes:

            texts = box.xpath('.//*[local-name()="t"]')

            merged_text = " ".join(
                t.text.strip() for t in texts if t.text and t.text.strip()
            )

            if merged_text and len(merged_text) > 10:
                content.append(f"\n{merged_text}\n")

        return content
    

    def clean_markdown(self, text):

        lines = text.split("\n")

        cleaned = []

        for line in lines:

            line = line.strip()

            if not line:
                continue

            # remove single characters
            if len(line) == 1:
                continue

            cleaned.append(line)

        return "\n\n".join(cleaned)
    

    # ---------------------------------------------------
    # PARAGRAPH PARSER
    # ---------------------------------------------------

    def parse_paragraph(self, paragraph, doc):

        content = []

        images = self.extract_images(paragraph, doc)

        if images:
            content.extend(images)

        text = paragraph.text.strip()

        if not text:
            return content

        style = paragraph.style.name.lower()

        if "heading 1" in style or "title" in style:

            content.append(f"\n# {text}\n")

        elif "heading 2" in style:

            content.append(f"\n## {text}\n")

        elif "heading 3" in style:

            content.append(f"\n### {text}\n")

        else:

            content.append(text)

        return content

    # ---------------------------------------------------
    # MAIN PARSER
    # ---------------------------------------------------


    def parse(self, file_path: str):

        doc = Document(file_path)

        content = []

        # headers
        content.extend(self.extract_headers_footers(doc))

        # textboxes
        content.extend(self.extract_textboxes(doc))

        for block in self.iter_block_items(doc):

            if isinstance(block, Paragraph):

                parsed = self.parse_paragraph(block, doc)

                content.extend(parsed)

            elif isinstance(block, Table):

                md_table = self.table_to_markdown(block)

                if md_table:
                    content.append("\n" + md_table + "\n")

        markdown = "\n\n".join(content)

        markdown = self.clean_markdown(markdown)
        return {
            "filename": os.path.basename(file_path),
            "markdown": markdown
        }
    # def parse(self, file_path: str) -> Dict[str, Any]:

    #     doc = Document(file_path)

    #     content = []

    #     for block in self.iter_block_items(doc):

    #         if isinstance(block, Paragraph):

    #             parsed = self.parse_paragraph(block, doc)

    #             content.extend(parsed)

    #         elif isinstance(block, Table):

    #             md_table = self.table_to_markdown(block)

    #             if md_table:
    #                 content.append("\n" + md_table + "\n")

    #     markdown = "\n\n".join(content)

    #     return {
    #         "filename": os.path.basename(file_path),
    #         "markdown": markdown
    #     }

    # ---------------------------------------------------
    # SAVE MARKDOWN
    # ---------------------------------------------------

    def save_markdown(self, parsed):

        filename = Path(parsed["filename"]).stem + ".md"

        path = os.path.join(self.output_dir, filename)

        with open(path, "w", encoding="utf-8") as f:
            f.write(parsed["markdown"])

        return path


# ---------------------------------------------------
# MAIN
# ---------------------------------------------------

if __name__ == "__main__":

    parser = ProductionDocxParser()

    file = "Shopper EQ_Sample Word Doc_4.docx"

    if os.path.exists(file):

        result = parser.parse(file)

        saved = parser.save_markdown(result)

        print("Markdown saved:", saved)

    else:

        print("File not found")