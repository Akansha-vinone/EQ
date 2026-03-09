import os
import io
import time
import base64
import subprocess
import zipfile
from pathlib import Path
from typing import Dict, Any, List

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from openai import AzureOpenAI
from PIL import Image
from dotenv import load_dotenv

load_dotenv()

class ShopperEQPowerPointParser:
    def __init__(self, output_dir: str = "markdown_output"):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
        
        # Azure OpenAI Setup
        self.client = AzureOpenAI(
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            api_version="2024-02-15-preview",
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT")
        )
        self.model_name = os.getenv("AZURE_DEPLOYMENT_NAME")

    def convert_to_pptx_if_needed(self, file_path: str) -> str:
        if file_path.lower().endswith(".pptx") and zipfile.is_zipfile(file_path):
            return file_path
        
        print(f"Converting {file_path} to .pptx...")
        try:
            subprocess.run(
                ["soffice", "--headless", "--convert-to", "pptx", file_path, "--outdir", os.path.dirname(file_path)],
                check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
            )
            return str(Path(file_path).with_suffix(".pptx"))
        except Exception as e:
            print(f"Conversion failed: {e}")
            return None

    def process_image_with_azure(self, image_bytes: bytes) -> str:
        """Analyze image with Azure GPT-4o Vision"""
        try:
            base64_image = base64.b64encode(image_bytes).decode('utf-8')
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Describe this slide visual briefly. If it is a logo or decorative icon, say 'IGNORE'."},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{base64_image}", "detail": "low"}}
                    ]
                }],
                max_tokens=150
            )
            res = response.choices[0].message.content
            return "" if "IGNORE" in res.upper() else res
        except:
            return ""

    def table_to_markdown(self, shape) -> str:
        rows = []
        for row in shape.table.rows:
            cells = [cell.text_frame.text.strip().replace("\n", " ").replace("|", "\\|") for cell in row.cells]
            if any(cells): rows.append(cells)
        if not rows: return ""
        md = ["| " + " | ".join(rows[0]) + " |", "|" + "|".join(["---"] * len(rows[0])) + "|"]
        for r in rows[1:]: md.append("| " + " | ".join(r) + " |")
        return "\n".join(md)

    def parse(self, file_path: str) -> Dict[str, Any]:
        pptx_path = self.convert_to_pptx_if_needed(file_path)
        if not pptx_path: raise FileNotFoundError("File access failed.")

        prs = Presentation(pptx_path)
        full_content = []
        
        for i, slide in enumerate(prs.slides):
            full_content.append(f"\n## --- Slide {i+1} ---\n")
            
            # EDGE CASE 1: Spatial Sorting (Top to Bottom, Left to Right)
            # PPT shapes randomly order mein hote hain XML mein, sorting zaroori hai.
            sorted_shapes = sorted(slide.shapes, key=lambda s: (s.top, s.left))

            for shape in sorted_shapes:
                # 1. Text Frames & Grouped Text
                if shape.has_text_frame:
                    text = shape.text_frame.text.strip()
                    if text:
                        # Logic for Headings
                        if shape.top < 500000: # Typical Title position in EMUs
                            full_content.append(f"# {text}")
                        else:
                            full_content.append(text)

                # 2. Tables
                elif shape.has_table:
                    full_content.append(f"\n{self.table_to_markdown(shape)}\n")

                # 3. Images (Picture & Filter Logic)
                elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    image_bytes = shape.image.blob
                    
                    # EDGE CASE 2: Logo & Vector Filtering
                    img = Image.open(io.BytesIO(image_bytes))
                    w, h = img.size
                    
                    # Rule: 100x100 se choti ya extreme aspect ratio wali images decorative hoti hain
                    aspect_ratio = max(w, h) / min(w, h) if min(w, h) > 0 else 0
                    
                    if w < 100 or h < 100 or aspect_ratio > 10:
                        print(f"Skipping logo/decorative element: {w}x{h}")
                        continue

                    print(f"Processing Image on Slide {i+1}...")
                    description = self.process_image_with_azure(image_bytes)
                    if description:
                        full_content.append(f"\n> **Visual Analysis:** {description}\n")
                        time.sleep(1) # Azure throttle prevention

            # EDGE CASE 3: Speaker Notes (Often contains the real insight)
            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    full_content.append(f"\n> **Speaker Notes:** {notes}\n")

        if pptx_path != file_path:
            try: os.remove(pptx_path)
            except: pass

        return {
            "markdown": "\n\n".join(full_content),
            "metadata": {"source_file": os.path.basename(file_path), "total_slides": len(prs.slides)}
        }

    def save_markdown(self, parsed: Dict[str, Any]) -> str:
        name = Path(parsed["metadata"]["source_file"]).stem + ".md"
        path = os.path.join(self.output_dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# Source: {parsed['metadata']['source_file']}\n\n")
            f.write(parsed["markdown"])
        return path

if __name__ == "__main__":
    parser = ShopperEQPowerPointParser()
    file_to_parse = "Shopper EQ__Sample Deck PPT_1 (1).pptx"
    if os.path.exists(file_to_parse):
        result = parser.parse(file_to_parse)
        saved_path = parser.save_markdown(result)
        print(f"Parsing Complete. Saved to {saved_path}")










# import os
# import base64
# from pathlib import Path
# from typing import Dict, Any, List
# import requests
# from datetime import datetime, timedelta
# from llm import get_access_token
# from docling.datamodel.base_models import InputFormat
# from docling.document_converter import DocumentConverter
# from openai import AzureOpenAI
# from dotenv import load_dotenv
# from docling.document_converter import DocumentConverter
# from docling.datamodel.base_models import InputFormat
# load_dotenv()


# class DoclingShopperEQParser:

#     def __init__(self, output_dir: str = "markdown_output"):
#         self.output_dir = output_dir
#         os.makedirs(self.output_dir, exist_ok=True)

#         self.model_name = os.getenv("AZURE_DEPLOYMENT_NAME")
#         self.endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
#         self.api_version = os.getenv("AZURE_OPENAI_API_VERSION")

#         # Token cache
#         self._access_token = None
#         self._token_expiry = datetime.now()

#         self.converter = DocumentConverter(
#             allowed_formats=[InputFormat.PPTX, InputFormat.PDF]
#         )


    
#     # -----------------------------
#     # Slide Classification Logic
#     # -----------------------------
#     def is_dashboard_slide(self, markdown: str) -> bool:
#         percent_count = markdown.count("%")
#         number_count = sum(c.isdigit() for c in markdown)

#         short_lines = [
#             line for line in markdown.split("\n")
#             if len(line.strip()) < 40 and line.strip()
#         ]

#         if percent_count >= 4 and number_count > 15 and len(short_lines) > 8:
#             return True

#         return False

#     # -----------------------------
#     # Vision Analysis
#     # -----------------------------
#     def analyze_slide_with_vision(self, image_bytes: bytes) -> str:

#         access_token = get_access_token()

#         client = AzureOpenAI(
#             azure_endpoint=self.endpoint,
#             api_version=self.api_version,
#             azure_ad_token=access_token
#         )

#         prompt = """
#         This is a retail KPI/dashboard slide.
#         Extract all retailer-level metrics and format them into a clean Markdown table.

#         Columns required:
#         - Retailer
#         - Spirit Market %
#         - Tequila Shoppers %
#         - In-Store Conversion %
#         - Category Growth Opportunity %

#         If a main heading exists, include it above the table.
#         """

#         base64_img = base64.b64encode(image_bytes).decode("utf-8")

#         try:
#             response = client.chat.completions.create(
#                 model=self.model_name,
#                 messages=[
#                     {
#                         "role": "user",
#                         "content": [
#                             {"type": "text", "text": prompt},
#                             {
#                                 "type": "image_url",
#                                 "image_url": {
#                                     "url": f"data:image/png;base64,{base64_img}"
#                                 },
#                             },
#                         ],
#                     }
#                 ],
#                 temperature=0.1,
#             )

#             return response.choices[0].message.content

#         except Exception as e:
#             return f"\n> Vision Analysis Failed: {e}\n"

#     # -----------------------------
#     # Parse
#     # -----------------------------
#     def parse(self, file_path: str) -> Dict[str, Any]:
#         print(f"Processing: {file_path}")

#         try:
#             result = self.converter.convert(file_path)
#         except Exception as e:
#             raise RuntimeError(f"Docling conversion failed: {e}")

#         doc = result.document
#         full_markdown = doc.export_to_markdown()

#         slides = full_markdown.split("\n# ")

#         final_markdown_blocks = []

#         for idx, slide in enumerate(slides, start=1):
#             final_markdown_blocks.append(f"\n\n---\n## Slide {idx}\n")

#             if self.is_dashboard_slide(slide):
#                 final_markdown_blocks.append("> Detected Dashboard/KPI Slide\n")

#             final_markdown_blocks.append(slide)

#         metadata = {
#             "source_file": os.path.basename(file_path),
#             "total_slides_detected": len(slides),
#         }

#         return {
#             "markdown": "\n".join(final_markdown_blocks),
#             "metadata": metadata,
#         }

#     # -----------------------------
#     # Save
#     # -----------------------------
#     def save_markdown(self, parsed: Dict[str, Any]) -> str:
#         name = Path(parsed["metadata"]["source_file"]).stem + "_structured.md"
#         path = os.path.join(self.output_dir, name)

#         with open(path, "w", encoding="utf-8") as f:
#             f.write(parsed["markdown"])

#         return path


# # -----------------------------
# # Main
# # -----------------------------
# if __name__ == "__main__":

#     parser = DoclingShopperEQParser()

#     file_to_parse = "Shopper EQ__Sample Deck PPT_1 (1).pptx"

#     if os.path.exists(file_to_parse):
#         parsed = parser.parse(file_to_parse)
#         saved_path = parser.save_markdown(parsed)
#         print(f"\nParsing Complete. Saved to: {saved_path}")
#     else:
#         print("File not found.")