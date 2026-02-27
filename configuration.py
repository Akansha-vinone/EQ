current_config = {
    "agent_model": "gpt-4o-mini",
    "agent_prompt": "You are ai agent.",
    "parsing_model": "gpt-4o-mini",
    "parsing_prompt": """You are parsing agent.
    Reconstruct this PDF page into clean, well-structured Markdown using the image and extracted text.
    Preserve exact wording, hierarchy, numbers, tables, and visible labels.
    If the page contains charts or diagrams, extract readable data and describe trends only if numbers are unclear.
    Reconstruct structured content. If a chart is present, summarize key trends instead of extracting every number.
    Do not add or assume anything. Return only Markdown.""",
    "dense_top_k": 10,
    "sparse_top_k": 10,
    "final_hybrid_top_k": 10,
    "reranking": False,
    "collection": "midea",
    "use_vision_refinement": False,
}