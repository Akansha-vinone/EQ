import re, fitz, sqlite3, os
from langchain_core.messages import ToolMessage, HumanMessage, AIMessage
from langchain_core.runnables import RunnableLambda
from langgraph.prebuilt import ToolNode
from openai import OpenAI
from dotenv import load_dotenv
load_dotenv()

def normalize_markdown_tables(markdown_text: str) -> str:
    markdown_text = markdown_text.replace('\xa0', ' ')

    markdown_text = re.sub(r'\.+', '.', markdown_text)
    markdown_text = re.sub(r'(?m)^\s*-+\s*$', '', markdown_text)
    
    lines = markdown_text.split('\n')
    normalized_lines = []
    
    in_skip_block = False 
    in_process_block = False 

    last_row_values = []
    inside_table = False
    
    separator_pattern = re.compile(r'^[\s|:-]+$')

    for line in lines:
        stripped_line = line.strip()

        if stripped_line.startswith("```"):
            if in_skip_block:
                in_skip_block = False
                normalized_lines.append(line)
                inside_table = False
                last_row_values = []
                continue
            
            if in_process_block:
                in_process_block = False
                normalized_lines.append(line)
                inside_table = False
                last_row_values = []
                continue
            
            tag = stripped_line.lstrip("`").strip().lower()
            
            if tag in ["markdown", "md"]:
                in_process_block = True
                normalized_lines.append(line)
                inside_table = False
                last_row_values = []
                continue
            else:
                in_skip_block = True
                normalized_lines.append(line)
                inside_table = False
                last_row_values = []
                continue
        
        if in_skip_block:
            normalized_lines.append(line)
            continue

        if stripped_line.startswith('|') and stripped_line.endswith('|'):
            inside_table = True
            
            if separator_pattern.match(stripped_line) and '-' in stripped_line:
                last_row_values = []
                continue 

            cells = stripped_line.split('|')
            
            if cells and cells[0].strip() == '':
                cells = cells[1:]
            if cells and cells[-1].strip() == '':
                cells = cells[:-1]
            
            cleaned_cells = [cell.strip() for cell in cells]
            
            if last_row_values:
                filled_cells = []
                for i, cell in enumerate(cleaned_cells):
                    if cell == "" and i < len(last_row_values):
                        filled_cells.append(last_row_values[i])
                    else:
                        filled_cells.append(cell)
                cleaned_cells = filled_cells
            
            last_row_values = cleaned_cells
            
            new_line = "| " + " | ".join(cleaned_cells) + " |"
            normalized_lines.append(new_line)
        
        else:
            normalized_lines.append(line)
            inside_table = False
            last_row_values = []

    return "\n".join(normalized_lines)

def split_markdown_tables(content: str, max_rows=10):
    lines = content.split('\n')
    output_lines = []
    i = 0
    
    while i < len(lines):
        line = lines[i]
        
        if '|' in line and line.strip().startswith('|'):
            table_lines = [line]
            i += 1
            
            while i < len(lines) and '|' in lines[i]:
                table_lines.append(lines[i])
                i += 1
            
            if len(table_lines) >= 2:
                header = table_lines[0]
                data_rows = table_lines[1:]
                
                if len(data_rows) > max_rows:
                    for chunk_start in range(0, len(data_rows), max_rows):
                        chunk_end = min(chunk_start + max_rows, len(data_rows))
                        chunk = data_rows[chunk_start:chunk_end]
                        
                        output_lines.append(header)
                        output_lines.extend(chunk)
                        
                        if chunk_end < len(data_rows):
                            output_lines.append('###  ')
                else:
                    output_lines.extend(table_lines)
            else:
                output_lines.extend(table_lines)
        else:
            output_lines.append(line)
            i += 1
    
    # with open(output_file, 'w', encoding='utf-8') as f:
    #     f.write('\n'.join(output_lines))
    
    print("Processing complete.")
    return '\n'.join(output_lines)

def get_blank_pages(pdf_path, text_threshold=1):
    doc = fitz.open(pdf_path)
    blank_pages = []

    for i, page in enumerate(doc):
        # Get page text
        text = page.get_text().strip()

        # Extract all drawing objects (lines, images, shapes)
        drawings = page.get_drawings()
        images = page.get_images(full=True)
        print(len(drawings))

        # Check conditions for blank page
        if (
            len(text) <= text_threshold and
            len(drawings) == 0 and
            len(images) == 0
        ):
            blank_pages.append(i)  # index starting at 0

    return blank_pages

def handle_tool_error(state) -> dict:
    error = state.get("error")
    tool_calls = state["messages"][-1].tool_calls
    return {
        "messages": [
            ToolMessage(
                content=f"Error: {repr(error)}\n please fix your mistakes.",
                tool_call_id=tc["id"],
            )
            for tc in tool_calls
        ]
    }

def create_tool_node_with_fallback(tools: list) -> dict:
    return ToolNode(tools).with_fallbacks(
        [RunnableLambda(handle_tool_error)], exception_key="error"
    )

def check_conversation_exists(thread_id: str) -> bool:
    conn = sqlite3.connect('./checkpoints.sqlite')
    cursor = conn.cursor()

    # 1. Check if table exists
    cursor.execute("""
        SELECT name 
        FROM sqlite_master 
        WHERE type='table' AND name='checkpoints';
    """)
    table = cursor.fetchone()

    if table is None:
        conn.close()
        return False  # Table does not exist → no conversation can exist

    # 2. Check if row with thread_id exists
    cursor.execute(
        "SELECT 1 FROM checkpoints WHERE thread_id = ? LIMIT 1",
        (thread_id,)
    )
    result = cursor.fetchone()

    conn.close()

    return result is not None

def extract_model_matches(text: str):
    # Regex breakdown:
    # \b[A-Z0-9\-/()]{3,}\b : Finds strings at least 3 chars long with allowed symbols
    pattern = r'\b[A-Z0-9\-/()]{4,}\b'
    matches = re.findall(pattern, text)
    
    cleaned_models = []
    for model in matches:
        cleaned = re.sub(r'[^A-Z0-9]', '', model.upper())
        
        if (cleaned.startswith('M') and 
            len(cleaned) >= 4 and 
            any(c.isdigit() for c in cleaned)):
            cleaned_models.append(cleaned)

    return list(dict.fromkeys(cleaned_models))

def trim_history(messages: list) -> list:
    """
    Returns a list of messages starting from the second-to-last HumanMessage.
    If there are fewer than 2 HumanMessages, returns the original list.
    """
    # 1. Identify indices of all HumanMessages
    human_indices = [i for i, msg in enumerate(messages) if isinstance(msg, HumanMessage)]

    # 2. Check if we have at least 2 Human messages
    if len(human_indices) >= 2:
        # Get the index of the second to last HumanMessage
        start_index = human_indices[-2]
        return messages[start_index:]
    
    return messages

def analyse_markdown(md_text: str) -> bool:
    """
    Analyzes the markdown string to detect if it contains significant images.
    
    It looks for the pattern: **==> picture [Width x Height] intentionally omitted <==**
    
    Returns:
        True if an image exists where either width or height is >= 100px.
        False if no images are found, or if all images are small (both dimensions < 100px).
    """
    # Regex pattern to match the specific string and capture width/height
    # \d+ matches one or more digits
    pattern = r"\*\*==> picture \[(\d+)\s+x\s+(\d+)\] intentionally omitted <==\*\*"
    
    # Find all matches in the text
    matches = re.findall(pattern, md_text)
    
    for w_str, h_str in matches:
        width = int(w_str)
        height = int(h_str)
        
        if width >= 100 and height >= 100:
            return True
            
    return False

def clean_markdown_fitz(markdown_text: str):
    try:
        # Remove specific lines starting with **==> and ending with <==**
        pattern_remove = r"^\s*\*\*==>.*?<==\*\*\s*$"
        text = re.sub(pattern_remove, "", markdown_text, flags=re.MULTILINE)

        picture_pattern = r"\*\*----- Start of picture text -----\*\*.*?\*\*----- End of picture text -----\*\*"
        text = re.sub(picture_pattern, "", text, flags=re.DOTALL)

        # Clear all **
        text = text.replace("**", "")

        # Remove underscores eg. markdown italic
        text = re.sub(r"_(.*?)_", r"\1", text)

        # Replace <br> tags with a single whitespace
        text = re.sub(r"<br\s*/?>", " ", text)

        # Replace multiple dots (e.g., .. or ...) with a single dot (.)
        text = re.sub(r"\.{2,}", ".", text)

        # Remove lines with only pipes and empty lines
        text = re.sub(r"^\s*\|[\s|]*$\n?", "", text, flags=re.MULTILINE)
        stripped_lines = [line.lstrip() for line in text.splitlines() if line.strip()]
        text = "\n".join(stripped_lines)

        # Remove date and page number
        prefix = text[:-50]
        suffix = text[-50:]
        suffix = re.sub(r"\b\d{4}(0[1-9]|1[0-2])\b", "", suffix)

        clean_lines = []
        for line in suffix.splitlines():
            stripped = line.strip()
            if stripped.isdigit() and len(stripped) <= 3:
                continue
            clean_lines.append(line)
        suffix = "\n".join(clean_lines)
        text = prefix + suffix

        # Replace multiple horizontal spaces with a single space
        text = re.sub(r"[^\S\r\n]+", " ", text)

        # Replace multiple newlines with a single newline
        text = re.sub(r"\n\s*\n+", "\n", text)

        return text.strip()
    except Exception as e:
        print("Error in clean_markdown: ", str(e))
        return text

def trim_history_last_4(messages: list) -> list:
    """
    Returns a list of messages starting from the 4th-to-last HumanMessage.
    
    - Messages between the 4th-to-last and 2nd-to-last HumanMessage:
      ToolMessage content is pruned to save tokens.
    - Messages from the 2nd-to-last HumanMessage onwards:
      Content is kept intact.
    - If fewer than 2 HumanMessages exist, returns the original list.
    """
    # 1. Identify indices of all HumanMessages
    human_indices = [i for i, msg in enumerate(messages) if isinstance(msg, HumanMessage)]

    # 2. Determine the 'Safe Zone' (Keep content intact)
    # We want to keep content starting from the 2nd to last HumanMessage
    if len(human_indices) >= 2:
        safe_index = human_indices[-2]
    else:
        # If fewer than 2 human messages, we return everything as is (no pruning)
        return messages

    # 3. Determine the 'Start Zone' (Where the list begins)
    # We want to include history starting from the 4th to last HumanMessage
    if len(human_indices) >= 4:
        start_index = human_indices[-4]
    else:
        # If fewer than 4 human messages, start from the beginning of the list
        start_index = 0

    # 4. Process the messages
    processed_messages = []
    
    for i in range(start_index, len(messages)):
        msg = messages[i]
        
        # If we are BEFORE the 2nd-to-last HumanMessage (the "pruning zone")
        if i < safe_index:
            if isinstance(msg, ToolMessage) and msg.name == "knowledge_base_search":
                msg = msg.model_copy(update={"content": "[Content pruned to save tokens.]", "artifact": []})
                updates = {"content": "[Knowledge base search results pruned.]"}
                if hasattr(msg, "artifact"):
                    updates["artifact"] = []
                
                msg = msg.model_copy(update=updates)
        
        processed_messages.append(msg)
    
    return processed_messages

def expand_markdown_tables(text: str) -> str:
    """
    Parses markdown text, finds tables, and expands merged cells (empty cells).
    Horizontal expansion is performed first, followed by vertical expansion.
    """
    try:
        lines = text.split('\n')
        output_lines = []
        
        # Buffer to hold lines of a currently detected table
        table_buffer = []

        def is_table_row(line):
            # A simple check: valid markdown table rows start and end with '|'
            # (ignoring leading/trailing whitespace)
            stripped = line.strip()
            return stripped.startswith('|') and stripped.endswith('|')

        def is_separator_row(row_cells):
            # Checks if a row is a markdown separator (e.g., |---|---|)
            # We check if the content consists mainly of dashes/colons
            if not row_cells:
                return False
            for cell in row_cells:
                if not cell: continue
                if not all(c in '-: ' for c in cell):
                    return False
            return True

        def process_table(buffer):
            if not buffer:
                return []
            
            # 1. Parse table into a grid (list of lists)
            grid = []
            for line in buffer:
                # Split by pipe. 
                # Note: '|a|b|' splits to ['', 'a', 'b', ''] so we trim ends
                cells = line.strip().split('|')
                if len(cells) > 0 and cells[0] == '':
                    cells.pop(0)
                if len(cells) > 0 and cells[-1] == '':
                    cells.pop(-1)
                
                # Clean whitespace from cells (essential for detecting 'empty' cells)
                clean_cells = [c.strip() for c in cells]
                grid.append(clean_cells)

            # Normalize grid width (handle ragged tables)
            max_cols = max(len(row) for row in grid) if grid else 0
            for row in grid:
                while len(row) < max_cols:
                    row.append('')

            # Identify Separator Rows (indices to skip expansion)
            separator_indices = {i for i, row in enumerate(grid) if is_separator_row(row)}

            total_cells = 0
            empty_cells = 0

            for r in range(len(grid)):
                if r in separator_indices:
                    continue
                for c in range(len(grid[r])):
                    total_cells += 1
                    if grid[r][c] == '':
                        empty_cells += 1

            if total_cells > 0:
                empty_ratio = empty_cells / total_cells
            else:
                empty_ratio = 0

            should_expand = empty_ratio < 0.35

            if should_expand:
                # 2. Expand Horizontally
                # Logic: If cell is empty, take value from immediate left.
                for r in range(len(grid)):
                    if r == 0:
                        continue
                    if r in separator_indices:
                        continue
                    for c in range(1, len(grid[r])):
                        source_text = grid[r][c-1]
                        if grid[r][c] == '':
                            if len(source_text) <= 18:
                                grid[r][c] = source_text
                            else:
                                grid[r][c] = ''

                # 3. Expand Vertically
                # Logic: If cell is empty, take value from immediate top.
                # We skip merging across the separator line (headers don't merge into body).
                for r in range(1, len(grid)):
                    if r in separator_indices:
                        continue
                    
                    # If the row above is a separator, we cannot inherit from it.
                    if (r - 1) in separator_indices:
                        continue

                    for c in range(len(grid[r])):
                        source_text = grid[r-1][c]
                        if grid[r][c] == '':
                            if len(source_text) <= 18:
                                grid[r][c] = source_text
                            else:
                                grid[r][c] = ''

            # 4. Reconstruct Table
            new_table_lines = []
            for row in grid:
                # Recreate the | cell | cell | format
                # We add spaces for readability, similar to standard formatters
                formatted_row = '| ' + ' | '.join(row) + ' |'
                new_table_lines.append(formatted_row)
            
            return new_table_lines

        for line in lines:
            if is_table_row(line):
                table_buffer.append(line)
            else:
                # If we were processing a table, finish it now
                if table_buffer:
                    output_lines.extend(process_table(table_buffer))
                    table_buffer = []
                output_lines.append(line)

        # Handle case where text ends with a table
        if table_buffer:
            output_lines.extend(process_table(table_buffer))
    except Exception as e:
        print("Error in expand_markdown_tables: ", str(e))
        return text

    return '\n'.join(output_lines)

def clean_markdown_openai(text: str):
    try:
        normalized_lines = []
        text = re.sub(r'\n+', '\n', text)
        for line in text.splitlines():
            if line == "```markdown" or line == "```":
                continue
            line = re.sub(r'\s+', ' ', line).strip()
            line = re.sub(r'-{2,}', '---', line)
            line = re.sub(r"<br\s*/?>", " ", line)
            line = re.sub(r'\*\*', '', line)
            normalized_lines.append(line)
        text = "\n".join(normalized_lines)
        return text
    except Exception as e:
        print("Error in clean_markdown_openai: ", str(e))
        return text

def translate_from_english(english_text: str, curr_language: str):
    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    try:
        response = client.chat.completions.create(
            model="gpt-5.1", 
            messages=[
                {
                    "role": "system", 
                    "content": f"You are a professional translator. Translate the user's input from ENGLISH to {curr_language.upper()}. Ensure the translation is natural and grammatically correct. Do not use filler words just straight give the translation in Georgian."
                },
                {
                    "role": "user", 
                    "content": english_text
                }
            ],
            temperature=0.1,
        )
        translation = response.choices[0].message.content.strip()
        return translation
    except Exception as e:
        return f"Error during translation: {e}"

def translate_to_english(user_text: str, curr_language: str):
    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    try:
        response = client.chat.completions.create(
            model="gpt-5.2", 
            messages=[
                {
                    "role": "system", 
                    "content": f"You are a professional translator. Translate the user's input from {curr_language.upper()} exactly into ENGLISH. Do not change the meaning of the original message. Do not use filler words just straight give the translation in English. If it is already in ENGLISH then just return as it is."
                },
                {
                    "role": "user", 
                    "content": f'Translate this into ENGLISH: {user_text}'
                }
            ],
            temperature=0.1,
        )
        translation = response.choices[0].message.content.strip()
        return translation
    except Exception as e:
        return f"Error during translation: {e}"