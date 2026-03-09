import os
import io
import time
import subprocess
from pathlib import Path
from typing import Dict, Any
import base64
# Azure OpenAI aur Image Processing
from openai import AzureOpenAI
from PIL import Image
from docx import Document
from docx.document import Document as _Document
from docx.oxml.text.paragraph import CT_P
from docx.oxml.table import CT_Tbl
from docx.table import _Cell, Table
from docx.text.paragraph import Paragraph
from dotenv import load_dotenv

load_dotenv()

class ShopperEQWordParser:
    def __init__(self, output_dir: str = "markdown_output"):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

        # Azure OpenAI Configuration
        self.client = AzureOpenAI(
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),  
            api_version="2024-06-01", 
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT")
        )
        self.model_name = os.getenv("AZURE_DEPLOYMENT_NAME") 

    def convert_doc_to_docx(self, file_path: str) -> str:
        if file_path.endswith(".docx"): return file_path
        try:
            subprocess.run(["soffice", "--headless", "--convert-to", "docx", file_path, "--outdir", os.path.dirname(file_path)], check=True)
            return file_path + "x"
        except Exception as e:
            print(f"Conversion failed: {e}"); return None

    def iter_block_items(self, parent):
        """Word body ke main items iterate karta hai (Header/Footer automatically exclude ho jate hain)"""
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

    def table_to_markdown(self, table: Table) -> str:
        rows = []
        for row in table.rows:
            # Sanitizing '|' to prevent breaking MD tables
            cells = [cell.text.strip().replace("\n", " ").replace("|", "\\|") for cell in row.cells]
            rows.append(cells)
        if not rows: return ""
        
        md_lines = ["| " + " | ".join(rows[0]) + " |", "|" + "|".join(["---"] * len(rows[0])) + "|"]
        for r in rows[1:]:
            md_lines.append("| " + " | ".join(r) + " |")
        return "\n".join(md_lines)

    def process_image_with_azure(self, image_bytes: bytes) -> str:
        """Azure OpenAI GPT-4o Vision call for image analysis"""
        try:
            base64_image = base64.b64encode(image_bytes).decode('utf-8')
            
            # Token Saving Prompt: Sirf zaroori info mangna
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Describe this image briefly. Focus on charts/data."},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{base64_image}"}}
                        ],
                    }
                ],
                max_tokens=300 
            )
            return response.choices[0].message.content
        except Exception as e:
            print(f"Azure Vision Error: {e}")
            return "Visual content extraction failed."

    def parse(self, file_path: str) -> Dict[str, Any]:
        import base64
        docx_path = self.convert_doc_to_docx(file_path)
        doc = Document(docx_path)
        content = []

        # Note: self.iter_block_items(doc) sirf main body extract karta hai, 
        # isme headers aur footers nahi aate.
        
        for block in self.iter_block_items(doc):
            if isinstance(block, Paragraph):
                # --- Image Extraction with Filtering ---
                blips = block._element.xpath(".//a:blip")
                for blip in blips:
                    rId = blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
                    image_bytes = doc.part.related_parts[rId].blob
                    
                    # LOGO FILTER (100x100 check)
                    img = Image.open(io.BytesIO(image_bytes))
                    w, h = img.size
                    if w < 100 or h < 100:
                        print(f"Skipping logo ({w}x{h})")
                        continue
                    
                    print(f"Processing Image ({w}x{h}) via Azure...")
                    vision_txt = self.process_image_with_azure(image_bytes)
                    content.append(f"\n> **Image Analysis:** {vision_txt}\n")
                    time.sleep(2) # Azure rate limits ke liye chhota delay

                # --- Text Processing ---
                text = block.text.strip()
                if not text: continue
                
                style = block.style.name.lower()
                if "heading 1" in style or "title" in style:
                    content.append(f"\n# {text}\n")
                elif "heading 2" in style or (len(text) < 60 and text.isupper()):
                    content.append(f"\n## {text}\n")
                else:
                    content.append(text)

            elif isinstance(block, Table):
                md_table = self.table_to_markdown(block)
                if md_table: content.append(f"\n{md_table}\n")

        return {"markdown": "\n\n".join(content), "filename": os.path.basename(file_path)}

    def save_markdown(self, parsed: Dict[str, Any]):
        path = os.path.join(self.output_dir, Path(parsed["filename"]).stem + ".md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(parsed["markdown"])
        return path

if __name__ == "__main__":
    parser = ShopperEQWordParser()
    file = "Shopper EQ_Sample Word Doc_4.docx"
    if os.path.exists(file):
        res = parser.parse(file)
        print(f"Saved: {parser.save_markdown(res)}")