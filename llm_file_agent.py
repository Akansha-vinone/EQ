import os
import json
import uuid
from docx import Document
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch

from llm import AzureLLMClient


# =========================================
# CONFIG
# =========================================

OUTPUT_DIR = "generated_files"
os.makedirs(OUTPUT_DIR, exist_ok=True)

azure_client = AzureLLMClient()

# =========================================
# LLM CALL USING AZURE
# =========================================

def call_llm(user_input: str):

    system_prompt = """
You are a content generation system.

If the user requests a downloadable file,
respond ONLY in valid JSON format like this:

{
  "generate_file": true,
  "file_type": "pdf" | "docx" | "txt" | "md",
  "file_name": "short_file_name_without_extension",
  "content": "full generated content"
}

If the user does NOT request a file,
respond normally in plain text.
"""

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_input}
    ]

    response = azure_client.chat_completion(messages)

    message_content = response["choices"][0]["message"]["content"].strip()

    # Try parsing JSON
    try:
        return json.loads(message_content)
    except json.JSONDecodeError:
        return {"generate_file": False, "content": message_content}


# =========================================
# FILE WRITERS
# =========================================

def write_pdf(content: str, path: str):
    doc = SimpleDocTemplate(path)
    styles = getSampleStyleSheet()
    elements = []

    for line in content.split("\n"):
        elements.append(Paragraph(line, styles["Normal"]))
        elements.append(Spacer(1, 0.2 * inch))

    doc.build(elements)


def write_docx(content: str, path: str):
    doc = Document()
    for line in content.split("\n"):
        doc.add_paragraph(line)
    doc.save(path)


def write_txt(content: str, path: str):
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def write_md(content: str, path: str):
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


# =========================================
# MAIN PROCESS
# =========================================

def process_request(user_input: str):

    llm_result = call_llm(user_input)

    if llm_result.get("generate_file"):

        file_type = llm_result["file_type"]
        content = llm_result["content"]
        file_name = llm_result.get("file_name", str(uuid.uuid4()))

        file_path = os.path.join(OUTPUT_DIR, f"{file_name}.{file_type}")

        if file_type == "pdf":
            write_pdf(content, file_path)
        elif file_type == "docx":
            write_docx(content, file_path)
        elif file_type == "txt":
            write_txt(content, file_path)
        elif file_type == "md":
            write_md(content, file_path)
        else:
            raise ValueError("Unsupported file type")

        print("\n✅ File Generated Successfully!")
        print("📂 Saved at:", file_path)

    else:
        print("\n💬 LLM Response:")
        print(llm_result["content"])


# =========================================
# RUN
# =========================================

if __name__ == "__main__":
    print("\n===== AZURE LLM FILE GENERATOR =====\n")
    user_input = input("Enter your request: ")
    process_request(user_input)