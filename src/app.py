import io, json, os, re, sys
from flask import Flask, jsonify, render_template, request

_SRC_DIR = os.path.dirname(__file__)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from storage import load_papers, save_papers, create_paper_folder, save_docx_to_folder
from agent import extract_paper_info, chat_with_papers, parse_deadline_from_email

app = Flask(__name__, template_folder="templates")

@app.route("/")
def index():
    return render_template("index.html")

def _extract_last_journal(log_path: str) -> str:
    """Parse submission_log.txt and return the journal name from the last entry."""
    try:
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            lines = [l.strip() for l in f if l.strip()]
        if not lines:
            return ""
        patterns = [
            r'投稿[至到：:\s]\s*(.+)',
            r'[Ss]ubmit(?:ted)?\s+to\s+(.+)',
            r'[Jj]ournal[：:\s]+(.+)',
            r'期刊[：:\s]+(.+)',
            r'→\s*(.+)',
        ]
        for line in reversed(lines):
            for pat in patterns:
                m = re.search(pat, line)
                if m:
                    return m.group(1).strip().rstrip('。.,;；，')
        # Fallback: last non-date-only line
        for line in reversed(lines):
            if not re.match(r'^[\d\-/\s年月日]+$', line):
                return line
        return ""
    except Exception:
        return ""

@app.route("/api/papers", methods=["GET"])
def get_papers():
    papers = load_papers()
    for p in papers:
        fb = p.get("folder_base", "")
        log_path = os.path.join(fb, "submission_log.txt") if fb else ""
        has_log = bool(fb and os.path.isfile(log_path))
        p["has_log"] = has_log
        if has_log:
            last_journal = _extract_last_journal(log_path)
            p["last_journal"] = last_journal
    return jsonify(papers)

@app.route("/api/papers/<paper_id>/submission-log", methods=["GET"])
def get_submission_log(paper_id):
    paper = next((p for p in load_papers() if p.get("paper_id") == paper_id), None)
    if not paper:
        return jsonify({"error": "论文不存在"}), 404
    fb = paper.get("folder_base", "")
    if not fb:
        return jsonify({"error": "未设置文件夹位置"}), 404
    log_path = os.path.join(fb, "submission_log.txt")
    if not os.path.isfile(log_path):
        return jsonify({"error": "未找到 submission_log.txt"}), 404
    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    return jsonify({"content": content})

@app.route("/api/papers/parse", methods=["POST"])
def parse_paper():
    """Accept multipart file OR JSON {path: ...} to parse a docx."""
    try:
        if "file" in request.files:
            f = request.files["file"]
            from docx import Document
            doc = Document(io.BytesIO(f.read()))
            text = "\n".join(p.text for p in doc.paragraphs)
            info = extract_paper_info(text, f.filename)
        else:
            data = request.get_json(force=True)
            path = data.get("path", "").strip()
            if not path or not os.path.isfile(path):
                return jsonify({"error": f"找不到文件：{path}"}), 400
            from docx import Document
            doc = Document(path)
            text = "\n".join(p.text for p in doc.paragraphs)
            info = extract_paper_info(text, os.path.basename(path))
        return jsonify(info)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/papers/register", methods=["POST"])
def register_paper():
    """Register a paper. Accepts multipart (file + JSON fields) or JSON."""
    try:
        if request.content_type and "multipart" in request.content_type:
            paper = json.loads(request.form.get("paper", "{}"))
            file_bytes = request.files["file"].read() if "file" in request.files else None
            filename = request.files["file"].filename if "file" in request.files else ""
        else:
            data = request.get_json(force=True)
            paper = data.get("paper", {})
            source_path = data.get("source_path", "")
            if source_path and os.path.isfile(source_path):
                with open(source_path, "rb") as f:
                    file_bytes = f.read()
                filename = os.path.basename(source_path)
                paper["source_path"] = source_path
            else:
                file_bytes = None
                filename = ""

        papers = load_papers()
        papers.append(paper)
        save_papers(papers)

        paper_id = paper.get("paper_id", "")
        folder = create_paper_folder(paper_id)
        if file_bytes and filename:
            save_docx_to_folder(paper_id, file_bytes, filename)

        return jsonify({"ok": True, "folder": folder})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/papers/<paper_id>", methods=["DELETE"])
def delete_paper(paper_id):
    papers = [p for p in load_papers() if p.get("paper_id") != paper_id]
    save_papers(papers)
    return jsonify({"ok": True})

@app.route("/api/papers/<paper_id>", methods=["PUT"])
def update_paper(paper_id):
    data = request.get_json(force=True)
    papers = load_papers()
    for i, p in enumerate(papers):
        if p.get("paper_id") == paper_id:
            papers[i] = {**p, **data, "paper_id": paper_id}
            save_papers(papers)
            return jsonify({"ok": True})
    return jsonify({"error": "论文不存在"}), 404

@app.route("/api/path-complete")
def path_complete():
    partial = request.args.get("path", "")
    partial = os.path.expanduser(partial)
    if os.path.isdir(partial):
        directory, prefix = partial, ""
    else:
        directory = os.path.dirname(partial) or "/"
        prefix = os.path.basename(partial)
    if not os.path.isdir(directory):
        return jsonify([])
    try:
        results = []
        for name in sorted(os.listdir(directory)):
            if name.startswith("."):
                continue
            if prefix and not name.lower().startswith(prefix.lower()):
                continue
            full = os.path.join(directory, name)
            if os.path.isdir(full):
                results.append(full + "/")
        return jsonify(results[:18])
    except PermissionError:
        return jsonify([])

@app.route("/api/folders")
def list_folders():
    path = request.args.get("path", "~")
    path = os.path.expanduser(path)
    if not os.path.isdir(path):
        return jsonify({"path": path, "dirs": []}), 400
    try:
        dirs = sorted([
            d for d in os.listdir(path)
            if os.path.isdir(os.path.join(path, d)) and not d.startswith(".")
        ])
    except PermissionError:
        dirs = []
    return jsonify({"path": path, "dirs": dirs})

@app.route("/api/parse-deadline", methods=["POST"])
def parse_deadline():
    data = request.get_json(force=True)
    text = data.get("text", "").strip()
    if not text:
        return jsonify({"error": "内容为空"}), 400
    try:
        date_str = parse_deadline_from_email(text)
        return jsonify({"date": date_str})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(force=True)
    msg = data.get("message", "")
    try:
        papers = load_papers()
        reply = chat_with_papers(msg, papers)
        return jsonify({"reply": reply})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(debug=True, port=8192)
