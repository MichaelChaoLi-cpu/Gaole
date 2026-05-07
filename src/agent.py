import json
import os
import re

from dotenv import load_dotenv
from google import genai

# Load .env from project root (one level up from src/)
_SRC_DIR = os.path.dirname(__file__)
_PROJECT_ROOT = os.path.abspath(os.path.join(_SRC_DIR, ".."))
load_dotenv(os.path.join(_PROJECT_ROOT, ".env"))

_GEMINI_KEY = os.getenv("GEMINI_KEY")
_MODEL = "gemini-2.5-flash"


def _get_client() -> genai.Client:
    return genai.Client(api_key=_GEMINI_KEY)


def extract_paper_info(docx_text: str, filename: str) -> dict:
    """
    Send docx text to Gemini and extract structured paper metadata.

    Returns a dict with keys:
        paper_id, title, status, journal, stage, requirements
    """
    truncated = docx_text[:8000]

    prompt = f"""你是一个学术论文管理助手。请从以下论文内容中提取关键信息，并以 JSON 格式返回。

文件名: {filename}

论文内容（前8000字符）:
{truncated}

请返回如下 JSON（只返回 JSON，不要其他内容）：
{{
  "paper_id": "论文代号，如果文中没有明确代号则返回空字符串",
  "title": "论文标题",
  "status": "论文状态，从以下选项中选择：草稿、投稿中、已接受、已拒绝、已发表",
  "journal": "当前投稿的期刊名称，如果没有则返回空字符串",
  "stage": "当前阶段，从以下选项中选择：初稿、修改中、终稿",
  "requirements": "当前投稿需求或备注，如果没有则返回空字符串"
}}"""

    client = _get_client()
    response = client.models.generate_content(
        model=_MODEL,
        contents=prompt,
    )

    raw = response.text.strip()

    # Strip ```json ... ``` fences if present
    if raw.startswith("```"):
        lines = raw.splitlines()
        # Remove first and last fence lines
        inner_lines = []
        in_block = False
        for line in lines:
            if line.startswith("```") and not in_block:
                in_block = True
                continue
            if line.startswith("```") and in_block:
                break
            if in_block:
                inner_lines.append(line)
        raw = "\n".join(inner_lines)

    result = json.loads(raw)
    return result


def chat_with_papers(user_message: str, papers: list) -> str:
    """
    Send a user message to Gemini with context of all current papers.
    Returns the model's text response.
    """
    papers_json = json.dumps(papers, ensure_ascii=False, indent=2)

    prompt = f"""你是一个学术论文管理助手。以下是当前系统中所有论文的信息：

{papers_json}

用户问题：{user_message}

请根据论文信息回答用户的问题。"""

    client = _get_client()
    response = client.models.generate_content(
        model=_MODEL,
        contents=prompt,
    )
    return response.text


def parse_deadline_from_email(email_text: str) -> str:
    """Extract revision/submission deadline from email text. Returns YYYY-MM-DD or ''."""
    prompt = f"""从以下邮件内容中找出截止日期（修改截止日期、revision deadline、due date、请在XX前提交等）。
只返回 YYYY-MM-DD 格式的日期字符串，找不到则返回空字符串，不要任何其他内容。

邮件内容：
{email_text[:4000]}"""

    client = _get_client()
    response = client.models.generate_content(model=_MODEL, contents=prompt)
    raw = response.text.strip().strip('"\'').strip()
    return raw if re.match(r'^\d{4}-\d{2}-\d{2}$', raw) else ""
