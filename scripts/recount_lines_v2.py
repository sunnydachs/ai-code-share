#!/usr/bin/env python3
"""Independent cross-check: how many HEAD lines appear in this repo's agent session logs?

Evidence source: raw coding-agent session logs (Codex rollout JSONL).
For every session whose cwd is the repo, collect every line of text that appears
anywhere in that session (tool arguments and outputs). Then count HEAD lines
whose content appears in that set. Counts only; no repo content is printed.

Usage: recount_lines_v2.py <repo> <sessions_root> <out.json>
"""
import glob
import json
import os
import subprocess
import sys

CODE_EXT = {
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".rs", ".java",
    ".rb", ".php", ".c", ".h", ".cpp", ".hpp", ".cs", ".sh", ".bash", ".sql",
    ".html", ".css", ".scss", ".vue", ".svelte", ".kt", ".swift", ".dart",
    ".ex", ".exs", ".lua", ".pl", ".r", ".jl", ".hs", ".scala", ".zig",
}


def strings_in(obj, out):
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            strings_in(v, out)
    elif isinstance(obj, list):
        for v in obj:
            strings_in(v, out)


def main():
    repo, sessions_root, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    repo = os.path.abspath(repo)
    files = sorted(glob.glob(os.path.join(sessions_root, "**", "*.jsonl"), recursive=True))

    session_lines = set()
    sessions_total = sessions_in_repo = sessions_with_content = 0
    per_session_files = {}

    for path in files:
        cwd = None
        try:
            with open(path, "r", errors="replace") as fh:
                first = fh.readline()
                d = json.loads(first)
                cwd = (d.get("payload") or {}).get("cwd")
        except Exception:
            cwd = None
        sessions_total += 1
        if not cwd or os.path.abspath(cwd) != repo:
            continue
        sessions_in_repo += 1
        buf = []
        try:
            with open(path, "r", errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        d = json.loads(line)
                    except Exception:
                        d = line
                    strings_in(d, buf)
        except OSError:
            continue
        if not buf:
            continue
        sessions_with_content += 1
        before = len(session_lines)
        for s in buf:
            for l in s.splitlines():
                l = l.strip()
                if l:
                    session_lines.add(l)
        # a file path appears in the session text -> this session touched it
        touched = set()
        prefix = repo + "/"
        for s in buf:
            if prefix in s:
                tail = s.split(prefix, 1)[1]
                touched.add(tail.split("\n", 1)[0].split(" ", 1)[0][:200])
        per_session_files[path] = len(touched)
        if len(session_lines) == before and not touched:
            sessions_with_content -= 1

    tracked = subprocess.run(
        ["git", "-C", repo, "ls-files"], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    head_lines_total = head_code_lines = 0
    matched = []
    unique = 0
    matched_code = 0
    for rel in tracked:
        try:
            blob = subprocess.run(
                ["git", "-C", repo, "show", f"HEAD:{rel}"],
                capture_output=True, check=True,
            ).stdout.decode("utf-8", "replace")
        except subprocess.CalledProcessError:
            continue
        if "\x00" in blob[:2048]:
            continue
        lines = [l.strip() for l in blob.splitlines() if l.strip()]
        head_lines_total += len(lines)
        is_code = os.path.splitext(rel)[1].lower() in CODE_EXT
        if is_code:
            head_code_lines += len(lines)
        counts = {}
        for l in lines:
            counts[l] = counts.get(l, 0) + 1
        for l in lines:
            if l in session_lines:
                matched.append({"file": rel, "line": l})
                if is_code:
                    matched_code += 1
                if counts[l] == 1:
                    unique += 1

    result = {
        "repo": repo,
        "sessions_total": sessions_total,
        "sessions_in_repo": sessions_in_repo,
        "sessions_with_repo_content": sessions_with_content,
        "distinct_session_lines": len(session_lines),
        "head_lines_total": head_lines_total,
        "head_code_lines": head_code_lines,
        "matched_head_lines": len(matched),
        "matched_head_lines_code_only": matched_code,
        "matched_unique_in_file": unique,
        "pct_all_lines": round(100.0 * len(matched) / head_lines_total, 2) if head_lines_total else None,
        "pct_code_lines": round(100.0 * matched_code / head_code_lines, 2) if head_code_lines else None,
    }
    with open(out_path, "w") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
