import os
import re
import json
import uuid
from llm import AzureLLMClient


OUTPUT_DIR = "generated_files"
os.makedirs(OUTPUT_DIR, exist_ok=True)

azure_client = AzureLLMClient()


# HELPER: Safe JSON parse

def parse_json_safe(text: str):
    text = text.strip()
    # Strip ```json fences
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try extracting first {...} block
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
    return None


# STEP 1: Get outline from LLM (small response)

# def get_outline(user_input: str) -> dict:
#     """
#     Ask LLM for just the document outline (title, file_type, section headings).
#     This is a SHORT response — no truncation risk.
#     """
#     prompt = f"""
# The user wants: "{user_input}"

# Respond ONLY in valid JSON with this structure (no extra text, no markdown fences):

# {{
#   "generate_file": true,
#   "file_type": "pdf",
#   "file_name": "snake_case_name",
#   "title": "Document Title",
#   "sections": [
#     {{"heading": "Introduction", "level": 1}},
#     {{"heading": "Section 2",    "level": 1}},
#     {{"heading": "Subsection",   "level": 2}},
#     {{"heading": "Conclusion",   "level": 1}}
#   ]
# }}

# Rules:
# - file_type: "pdf" (default) | "docx" | "txt" | "md"
# - level 1 = main heading, level 2 = subheading, level 3 = sub-subheading
# - Include 5-8 sections based on the user's request
# - NO content yet — just headings and levels
# - If user is just chatting (no file request), respond: {{"generate_file": false}}
# """
#     response = azure_client.chat_completion([{"role": "user", "content": prompt}])
#     raw = response["choices"][0]["message"]["content"].strip()
#     print(f"\nOutline received ({len(raw)} chars)")
#     return parse_json_safe(raw)


def get_outline(user_input: str) -> dict:
    prompt = f"Topic: {user_input}\nReturn ONLY JSON: {{\"generate_file\":bool,\"file_type\":\"pdf|docx|txt|md\",\"file_name\":\"name\",\"title\":\"Title\",\"sections\":[{{\"heading\":\"str\",\"level\":int}}]}}. Max 8 sections. If no file request, {{\"generate_file\":false}}."
    
    response = azure_client.chat_completion([{"role": "user", "content": prompt}])
    raw = response["choices"][0]["message"]["content"].strip()
    return parse_json_safe(raw)

# =========================================
# STEP 2: Fill each section one by one
# =========================================

# def fill_section(title: str, heading: str, level: int, user_topic: str) -> str:
#     """
#     Ask LLM to write content for ONE section only.
#     Small focused call — no truncation.
#     """
#     level_name = {1: "main section", 2: "subsection", 3: "sub-subsection"}.get(level, "section")

#     prompt = f"""
# You are writing a {level_name} for a document titled: "{title}"
# Topic of the full document: {user_topic}

# Write ONLY the content for this section: "{heading}"

# Rules:
# - Write 3-5 detailed, informative sentences (or bullet points if it's a list section)
# - For bullet point sections, start each line with "- "
# - Do NOT include the heading itself — only the body content
# - Do NOT add any JSON, markdown headers, or extra formatting
# - Plain text only
# """
#     response = azure_client.chat_completion([{"role": "user", "content": prompt}])
#     content = response["choices"][0]["message"]["content"].strip()
#     print(f"  ✍️  Filled: '{heading}' ({len(content)} chars)")
#     return content


def fill_section(title: str, heading: str, level: int, user_topic: str) -> str:
    lvl = "main" if level == 1 else "sub"
    
    # Intention: Minimalist instruction
    prompt = f"Doc: {title} ({user_topic})\nSection: {heading} ({lvl})\nWrite 3-5 info-rich bullet points or sentences. Body only. No headers."
    
    response = azure_client.chat_completion([{"role": "user", "content": prompt}])
    return response["choices"][0]["message"]["content"].strip()


# =========================================
# MAIN LLM ORCHESTRATOR
# =========================================

def call_llm(user_input: str) -> dict:
    # Step 1: Get outline
    outline = get_outline(user_input)

    if not outline:
        print("❌ Could not parse outline from LLM.")
        return {"generate_file": False, "content": "Could not generate outline."}

    if not outline.get("generate_file"):
        # User was just chatting
        response = azure_client.chat_completion([{"role": "user", "content": user_input}])
        return {"generate_file": False, "content": response["choices"][0]["message"]["content"]}

    title    = outline.get("title", "Document")
    sections = outline.get("sections", [])

    print(f"\n📝 Filling {len(sections)} sections for: '{title}'")

    # Step 2: Fill each section individually
    for sec in sections:
        heading = sec.get("heading", "")
        level   = sec.get("level", 1)
        if heading:
            sec["content"] = fill_section(title, heading, level, user_input)
        else:
            sec["content"] = ""

    outline["sections"] = sections
    return outline


# =========================================
# PDF WRITER
# =========================================

def write_pdf(title: str, sections: list, path: str):
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, ListFlowable, ListItem
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.lib.pagesizes import letter
    from reportlab.lib import colors

    doc = SimpleDocTemplate(path, pagesize=letter,
        rightMargin=inch, leftMargin=inch, topMargin=inch, bottomMargin=inch)
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle("DocTitle", parent=styles["Title"],
        fontSize=22, leading=28, spaceAfter=20,
        textColor=colors.HexColor("#1a1a2e"), fontName="Helvetica-Bold")
    h1_style = ParagraphStyle("H1", parent=styles["Heading1"],
        fontSize=16, leading=20, spaceBefore=18, spaceAfter=6,
        textColor=colors.HexColor("#16213e"), fontName="Helvetica-Bold")
    h2_style = ParagraphStyle("H2", parent=styles["Heading2"],
        fontSize=13, leading=17, spaceBefore=12, spaceAfter=4,
        textColor=colors.HexColor("#0f3460"), fontName="Helvetica-Bold")
    h3_style = ParagraphStyle("H3", parent=styles["Heading3"],
        fontSize=11, leading=15, spaceBefore=8, spaceAfter=3,
        textColor=colors.HexColor("#533483"), fontName="Helvetica-BoldOblique")
    body_style = ParagraphStyle("Body", parent=styles["Normal"],
        fontSize=11, leading=17, spaceAfter=8, fontName="Helvetica")
    bullet_style = ParagraphStyle("BulletItem", parent=styles["Normal"],
        fontSize=11, leading=16, leftIndent=20, fontName="Helvetica")

    heading_map = {1: h1_style, 2: h2_style, 3: h3_style}
    story = [Paragraph(title, title_style), Spacer(1, 0.15 * inch)]

    for section in sections:
        heading = section.get("heading", "")
        level   = section.get("level", 1)
        content = section.get("content", "")

        if heading:
            story.append(Paragraph(heading, heading_map.get(level, h1_style)))

        if content:
            lines       = content.split("\n")
            bullets     = [l[2:].strip() for l in lines if re.match(r"^-\s", l)]
            non_bullets = [l.strip()     for l in lines if not re.match(r"^-\s", l) and l.strip()]

            for line in non_bullets:
                story.append(Paragraph(line, body_style))
            if bullets:
                items = [ListItem(Paragraph(b, bullet_style),
                    bulletColor=colors.HexColor("#0f3460")) for b in bullets]
                story.append(ListFlowable(items, bulletType="bullet",
                    leftIndent=20, bulletFontSize=10))
                story.append(Spacer(1, 6))

    doc.build(story)


# =========================================
# DOCX WRITER
# =========================================

def write_docx(title: str, sections: list, path: str):
    from docx import Document
    from docx.shared import Pt, RGBColor, Inches

    doc = Document()
    for sec in doc.sections:
        sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = Inches(1)

    def set_color(run, hex_color):
        run.font.color.rgb = RGBColor(
            int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16))

    h = doc.add_heading(title, level=0)
    if h.runs:
        h.runs[0].font.size = Pt(22)
        set_color(h.runs[0], "1a1a2e")

    heading_colors = {1: "16213e", 2: "0f3460", 3: "533483"}
    heading_sizes  = {1: 16, 2: 13, 3: 11}

    for sec in sections:
        heading = sec.get("heading", "")
        level   = sec.get("level", 1)
        content = sec.get("content", "")

        if heading:
            hd = doc.add_heading(heading, level=level)
            if hd.runs:
                hd.runs[0].font.size = Pt(heading_sizes.get(level, 13))
                set_color(hd.runs[0], heading_colors.get(level, "16213e"))

        if content:
            for line in content.split("\n"):
                line = line.strip()
                if not line:
                    continue
                p = doc.add_paragraph(line[2:], style="List Bullet") \
                    if re.match(r"^-\s", line) else doc.add_paragraph(line)
                if p.runs:
                    p.runs[0].font.size = Pt(11)

    doc.save(path)


# =========================================
# TXT / MD WRITERS
# =========================================

def write_txt(title: str, sections: list, path: str):
    lines = [title, "=" * len(title), ""]
    for sec in sections:
        lines += ["#" * sec.get("level", 1) + " " + sec.get("heading", ""),
                  sec.get("content", ""), ""]
    open(path, "w", encoding="utf-8").write("\n".join(lines))


def write_md(title: str, sections: list, path: str):
    lines = [f"# {title}", ""]
    for sec in sections:
        lines += ["#" * (sec.get("level", 1) + 1) + " " + sec.get("heading", ""),
                  sec.get("content", ""), ""]
    open(path, "w", encoding="utf-8").write("\n".join(lines))


# =========================================
# MAIN PROCESS
# =========================================

def process_request(user_input: str):
    llm_result = call_llm(user_input)

    if not llm_result.get("generate_file"):
        print("\n💬 LLM Response:")
        print(llm_result.get("content", ""))
        return None

    file_type = llm_result.get("file_type", "pdf")
    title     = llm_result.get("title", "Document")
    sections  = llm_result.get("sections", [])
    file_name = re.sub(r"[^\w]", "_", llm_result.get("file_name", str(uuid.uuid4())))
    file_path = os.path.join(OUTPUT_DIR, f"{file_name}.{file_type}")

    print(f"\n🖨️  Writing {file_type.upper()} file...")

    if   file_type == "pdf":  write_pdf(title, sections, file_path)
    elif file_type == "docx": write_docx(title, sections, file_path)
    elif file_type == "txt":  write_txt(title, sections, file_path)
    elif file_type == "md":   write_md(title, sections, file_path)
    else: raise ValueError(f"Unsupported file type: {file_type}")

    print(f"\n✅ File Generated Successfully!")
    print(f"📂 Saved at: {file_path}")
    return file_path


# =========================================
# RUN
# =========================================

if __name__ == "__main__":
    print("\n===== LLM FILE GENERATOR =====\n")
    user_input = input("Enter your request: ")
    process_request(user_input)