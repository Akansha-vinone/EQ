import os
import io
import time
import json
import base64
import subprocess
import zipfile
from pathlib import Path
from typing import Dict, Any, List
from datetime import datetime, timezone
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from PIL import Image
from dotenv import load_dotenv
from llm import AzureLLMClient

load_dotenv()


class ShopperEQPowerPointParser:
    def __init__(self, output_dir: str = "structured_output"):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

        self.llm_client = AzureLLMClient()

    # -----------------------------
    # FILE CONVERSION
    # -----------------------------
    def convert_to_pptx_if_needed(self, file_path: str) -> str:
        if file_path.lower().endswith(".pptx") and zipfile.is_zipfile(file_path):
            return file_path

        try:
            subprocess.run(
                ["soffice", "--headless", "--convert-to", "pptx", file_path,
                 "--outdir", os.path.dirname(file_path)],
                check=True
            )
            return str(Path(file_path).with_suffix(".pptx"))
        except Exception as e:
            print(f"Conversion failed: {e}")
            return None

    # -----------------------------
    # IMAGE VISION ANALYSIS
    # -----------------------------
    def generate_slide_insight(self, slide_data: Dict[str, Any]) -> str:
        try:
            prompt = f"""
            You are a senior business strategy consultant.

            Analyze the following slide content and provide:

            1. Executive Summary
            2. Core Business Insight
            3. Strategic Risk or Opportunity
            4. Recommended Action

            Slide Content:
            Texts: {slide_data["texts"]}

            Tables: {json.dumps(slide_data["tables"], indent=2)}

            Charts: {json.dumps(slide_data["charts"], indent=2)}

            Speaker Notes: {slide_data["speaker_notes"]}

            Provide structured response.
        """

            messages = [
                {"role": "system", "content": "You are a strategic business analyst."},
                {"role": "user", "content": prompt}
            ]

            response = self.llm_client.chat_completion(
                messages,
                temperature=0.2,
                max_tokens=700
            )

            return response["choices"][0]["message"]["content"]

        except Exception as e:
            print("Slide reasoning error:", e)
            return ""

    # -----------------------------
    # TABLE EXTRACTION
    # -----------------------------
    def extract_table(self, shape) -> List[List[str]]:
        table_data = []
        for row in shape.table.rows:
            row_data = [
                cell.text_frame.text.strip().replace("\n", " ")
                for cell in row.cells
            ]
            table_data.append(row_data)
        return table_data

    # -----------------------------
    # CHART EXTRACTION
    # -----------------------------
    def extract_chart(self, chart) -> Dict[str, Any]:
        chart_data = {"series": []}

        try:
            categories = []
            if chart.plots and chart.plots[0].categories:
                categories = [c.label for c in chart.plots[0].categories]

            for series in chart.series:
                chart_data["series"].append({
                    "name": series.name,
                    "values": list(series.values)
                })

            chart_data["categories"] = categories
        except Exception:
            pass

        return chart_data

    # -----------------------------
    # RECURSIVE SHAPE EXTRACTION
    # -----------------------------
    def extract_shapes(self, shapes, slide_data):

        for shape in shapes:

            # GROUPED SHAPES
            if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                self.extract_shapes(shape.shapes, slide_data)

            # TEXT
            elif shape.has_text_frame:
                text = shape.text.strip()
                if text:
                    slide_data["texts"].append(text)

            # TABLE
            elif shape.has_table:
                slide_data["tables"].append(self.extract_table(shape))

            # CHART
            elif shape.shape_type == MSO_SHAPE_TYPE.CHART:
                slide_data["charts"].append(self.extract_chart(shape.chart))

            # IMAGE
            elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                slide_data["images"].append("Visual element detected")

    # -----------------------------
    # MAIN PARSER
    # -----------------------------
    def parse(self, file_path: str) -> Dict[str, Any]:

        pptx_path = self.convert_to_pptx_if_needed(file_path)
        if not pptx_path:
            raise FileNotFoundError("File access failed.")

        prs = Presentation(pptx_path)

        slides_output = []

        for idx, slide in enumerate(prs.slides):

            slide_data = {
                "slide_number": idx + 1,
                "texts": [],
                "tables": [],
                "charts": [],
                "images": [],
                "speaker_notes": "",
                "business_analysis": ""
            }

            self.extract_shapes(slide.shapes, slide_data)

            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    slide_data["speaker_notes"] = notes

            # ONE LLM CALL PER SLIDE
            slide_data["business_analysis"] = self.generate_slide_insight(slide_data)

            time.sleep(1)

            slides_output.append(slide_data)

        return {
            "metadata": {
                "source_file": os.path.basename(file_path),
                "total_slides": len(slides_output)
            },
            "slides": slides_output
        }

    # -----------------------------
    # SAVE STRUCTURED MARKDOWN
    # -----------------------------
    def save_markdown(self, parsed: Dict[str, Any]) -> str:

        filename = Path(parsed["metadata"]["source_file"]).stem + "_structured.md"
        path = os.path.join(self.output_dir, filename)

        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# Source File: {parsed['metadata']['source_file']}\n\n")
            f.write(f"Total Slides: {parsed['metadata']['total_slides']}\n\n")
            f.write("---\n\n")

            for slide in parsed["slides"]:
                f.write(f"## Slide {slide['slide_number']}\n\n")

                f.write("### Business Analysis\n")
                f.write(slide["business_analysis"])
                f.write("\n\n")

                f.write("### Texts\n")
                for t in slide["texts"]:
                    f.write(f"- {t}\n")

                f.write("\n### Tables\n")
                f.write(json.dumps(slide["tables"], indent=2))

                f.write("\n\n### Charts\n")
                f.write(json.dumps(slide["charts"], indent=2))

                f.write("\n\n### Image Insights\n")
                for img in slide["images"]:
                    f.write(f"- {img}\n")

                if slide["speaker_notes"]:
                    f.write("\n\n### Speaker Notes\n")
                    f.write(slide["speaker_notes"])

                f.write("\n\n---\n\n")

        return path


if __name__ == "__main__":
    parser = ShopperEQPowerPointParser()
    file_to_parse = "Shopper EQ__Sample Deck PPT_1 (1).pptx"

    if os.path.exists(file_to_parse):
        result = parser.parse(file_to_parse)
        saved_path = parser.save_markdown(result)
        print(f"Structured Extraction Complete. Saved to {saved_path}")