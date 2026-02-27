import os, base64, fitz, time
from pathlib import Path
from typing import List, Tuple, Dict, Any
from openai import OpenAI
from utilities import analyse_markdown, clean_markdown_fitz, expand_markdown_tables, clean_markdown_openai
from configuration import current_config
from openai import AzureOpenAI
import os

class DynamicDocumentParser:
    def __init__(self, base_upload_dir: str = "static_uploads"):
        self.base_dir = base_upload_dir

    def encode_image(self, image_path: str) -> str:
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode('utf-8')

    def setup_directories(self, pdf_id: str):
        base = os.path.join(self.base_dir, pdf_id)
        
        images_dir = os.path.join(base, "pages")
        
        Path(images_dir).mkdir(parents=True, exist_ok=True)
            
        return base, images_dir

    def get_blank_pages(self, pdf_path: str, text_threshold: int = 1) -> List[int]:
        """
        Identifies blank pages in the PDF. Returns a list of 0-based indices.
        """
        doc = fitz.open(pdf_path)
        blank_pages = []

        for i, page in enumerate(doc):
            # Get page text
            text = page.get_text().strip()

            # Extract all drawing objects (lines, images, shapes)
            drawings = page.get_drawings()
            images = page.get_images(full=True)

            # Check conditions for blank page
            if (
                len(text) <= text_threshold and
                len(drawings) == 0 and
                len(images) == 0
            ):
                blank_pages.append(i)  # index starting at 0

        doc.close()
        return blank_pages

    def generate_page_images(self, pdf_path: str, images_dir: str, blank_pages: List[int]) -> Dict[str, str]:
        """
        Generates temporary resources and initializes the map.
        Skips pages identified in the blank_pages list.
        """
        start_time = time.perf_counter()
        doc = fitz.open(pdf_path)
        total_pages = len(doc)
        page_images_map = {}
        pad = len(str(total_pages))

        # Convert blank pages list to a set for O(1) lookup
        blank_pages_set = set(blank_pages)

        # 300 dpi
        zoom_x = 300 / 72
        zoom_y = 300 / 72
        mat = fitz.Matrix(zoom_x, zoom_y)

        for page_index in range(total_pages):
            page_num = page_index + 1
            if page_index in blank_pages_set:
                print(f"Skipping blank page: {page_num}")
                continue
        
            page = doc.load_page(page_index)

            img_name = f"page_{str(page_num).zfill(pad)}.png"
            img_path = os.path.join(images_dir, img_name)

            pix = page.get_pixmap(matrix=mat)
            pix.save(img_path)

            pix = None

            rel_path = os.path.relpath(img_path, start="static_uploads")
            page_images_map[str(page_num)] = rel_path

        doc.close()
        end_time = time.perf_counter()
        total_time = round(end_time - start_time, 2)
        print(f"Image generation time: {total_time}s")
        return page_images_map

    def extract_text_with_pymupdf(self, pdf_path: str, blank_pages: List[int]) -> Dict[int, Any]:
        """
        Extracts markdown text from PDF using pymupdf4llm, page by page.
        Returns a list of dicts with page number, markdown text, and has_image flag.
        Skips blank pages.
        """
        import pymupdf.layout
        import pymupdf4llm
        start_time = time.perf_counter()
        doc = pymupdf.open(pdf_path)
        structured_pages = []
        blank_pages_set = set(blank_pages)
        
        for page in doc.pages():
            page_num = page.number
            if page_num in blank_pages_set:
                print(f"Skipping blank page: {page_num + 1}")
                continue
            try:
                md = pymupdf4llm.to_markdown(doc, pages=[page_num])
                
                has_image = analyse_markdown(md)
                clean_md = clean_markdown_fitz(md)
                final_md = expand_markdown_tables(clean_md)                                
                structured_pages.append({
                    "page": page_num + 1,
                    "text": final_md,
                    "has_image": has_image
                })

            except Exception as e:
                print(f"Error extracting page {page_num}: {e}")
                structured_pages.append({
                    "page": page_num + 1,
                    "text": "",
                    "has_image": False
                })
        
        doc.close()
        end_time = time.perf_counter()
        total_time = round(end_time - start_time, 2)
        print(f"Text extraction time: {total_time}s")
        return structured_pages

    def refine_content_with_vision(self, structured_pages: List[Dict[str, Any]], page_images_map: Dict[str, str]) -> List[Dict[str, Any]]:
        """
        Uses OpenAI Vision to refine text for pages that have images.
        Only processes pages where has_image is True.
        """
        refined_pages = []

        # client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        # print("-=-=-=-=-=-=-=-=-=-=",client)
        
        

        client = AzureOpenAI(
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),  # fetched from Key Vault ideally
            api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT")
        )
        
        print("-------->>>>>>>>>>>>",client)
        for page_data in structured_pages:
            page_num = page_data["page"]
            raw_text = page_data["text"]
            has_image = page_data["has_image"]

            # Only use vision refinement if page has images
            if has_image and str(page_num) in page_images_map:
                try:
                    image_path = os.path.join("static_uploads", page_images_map[str(page_num)])
                    base64_image = self.encode_image(image_path)
                    response = client.chat.completions.create(
                        model=current_config["parsing_model"],
                        messages=[
                            {"role": "system", "content": current_config["parsing_prompt"]},
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": f"Refine this extracted text:\n\n{raw_text}"},
                                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{base64_image}"}},
                                ],
                            }
                        ],
                        max_completion_tokens=7000
                    )
                    refined_text = response.choices[0].message.content
                    clean_text = clean_markdown_openai(refined_text)
                    refined_pages.append({
                        "page": page_num, 
                        "text": clean_text,
                        "has_image": has_image
                    })
                    time.sleep(2)
                except Exception as e:
                    print(f"LLM Error on page {page_num}: {e}")
                    # Fallback to raw text
                    refined_pages.append(page_data)
            else:
                # No images, use raw text as-is
                refined_pages.append(page_data)
        return refined_pages

    def process(self, pdf_path: str, pdf_id: str, use_vision_refinement: bool = False) -> Tuple[List[Dict[str, Any]], Dict[str, str]]:
        # 1. Setup
        base, images_dir = self.setup_directories(pdf_id)
        
        try:
            # 2. Identify blank pages
            blank_pages = self.get_blank_pages(pdf_path)
            print(f"Found {len(blank_pages)} blank pages")

            # 3. Extract text using pymupdf4llm
            structured_pages = self.extract_text_with_pymupdf(pdf_path, blank_pages)
            
            # 4. Generate images for pages (for vision refinement or reference)
            page_images_map = self.generate_page_images(pdf_path, images_dir, blank_pages)
            
            print("-------------------->>>>>>>>>>>>>>>>>>>BEFOre Refinement")
            # 5. Optional: Refine with vision for pages with images
            if use_vision_refinement:
                print("==============================")
                structured_pages = self.refine_content_with_vision(structured_pages, page_images_map)
    
            return structured_pages, page_images_map

        except Exception as e:
            print(f"Error processing PDF: {e}")
            raise



if __name__ == "__main__":

    parser = DynamicDocumentParser()

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    print("-=-=-==========...............",client)
    structured_pages, _ = parser.process(
        pdf_path="Shopper EQ_Sample Pdf Doc_1.pdf",
        pdf_id="test_doc",
        use_vision_refinement=True
    )

    # Combine markdown
    full_markdown = "\n\n".join(
        f"# Page {p['page']}\n\n{p['text']}"
        for p in structured_pages
    )

    # Save
    with open("output.md", "w", encoding="utf-8") as f:
        f.write(full_markdown)

    print("Done.")