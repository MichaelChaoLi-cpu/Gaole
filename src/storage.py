import json
import os

# Resolve paths relative to this file's location (src/), going up one level to project root
_SRC_DIR = os.path.dirname(__file__)
_PROJECT_ROOT = os.path.abspath(os.path.join(_SRC_DIR, ".."))
_LOCAL_DIR = os.path.join(_PROJECT_ROOT, "local")
_PAPERS_JSON = os.path.join(_LOCAL_DIR, "papers.json")


def load_papers() -> list:
    """Load all papers from local/papers.json. Returns empty list if file not found."""
    if not os.path.exists(_PAPERS_JSON):
        return []
    with open(_PAPERS_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def save_papers(papers: list) -> None:
    """Save list of paper dicts to local/papers.json."""
    os.makedirs(_LOCAL_DIR, exist_ok=True)
    with open(_PAPERS_JSON, "w", encoding="utf-8") as f:
        json.dump(papers, f, ensure_ascii=False, indent=2)


def create_paper_folder(paper_id: str) -> str:
    """Create local/{paper_id}/ directory and return its absolute path."""
    folder = os.path.join(_LOCAL_DIR, paper_id)
    os.makedirs(folder, exist_ok=True)
    return folder


def save_docx_to_folder(paper_id: str, docx_bytes: bytes, filename: str) -> str:
    """Save uploaded .docx bytes to local/{paper_id}/{filename}. Returns saved file path."""
    folder = create_paper_folder(paper_id)
    dest = os.path.join(folder, filename)
    with open(dest, "wb") as f:
        f.write(docx_bytes)
    return dest
