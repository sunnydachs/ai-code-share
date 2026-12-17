#!/usr/bin/env python3
"""Count lines in a repo's HEAD that a coding agent actually wrote.

Evidence source: raw agent session logs (Codex rollout JSONL).
Reads apply_patch payloads, keeps the added lines, and checks whether each
still exists in the file at HEAD. Counts only; no repo content is printed.

Usage: recount_codex_lines.py <repo> <sessions_root> <out.json>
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


def parse_patch(text, added):
    """Extract (path, added_line) pairs from an apply_patch body."""
    path = None
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if line.startswith("*** Update File: "):
            path = line[len("*** Update File: "):].strip()
        elif line.startswith("*** Add File: "):
            path = line[len("*** Add File: "):].strip()
        elif line.startswith("*** Delete File: "):
            path = None
        elif line.startswith("*** End Patch"):
            path = None
        elif path and line.startswith("+") and not line.startswith("+++"):
            content = line[1:]
            if content.strip():
                added.setdefault(path, set()).add(content.rstrip())


def patch_texts(payload):
    """Yield raw apply_patch bodies found in a function_call payload."""
    name = payload.get("name") or ""
    args = payload.get("arguments") or ""
    if not isinstance(args, str):
        args = json.dumps(args, ensure_ascii=False)
    if name == "apply_patch":
        try:
            cmd = json.loads(args).get("command")
        except Exception:
            cmd = None
        if isinstance(cmd, list):
            cmd = "\n".join(str(x) for x in cmd)
        if isinstance(cmd, str) and "*** Begin Patch" in cmd:
            yield cmd
        return
    # agent shells out to apply_patch as a command
    if "apply_patch" in args and "*** Begin Patch" in args:
        yield args


def main():
    repo, sessions_root, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    repo = os.path.abspath(repo)
    files = sorted(glob.glob(os.path.join(sessions_root, "**", "*.jsonl"), recursive=True))

    sessions_total = 0
    sessions_in_repo = 0
    sessions_with_edits = 0
    added = {}
    cwd_hits = {}

    for path in files:
        cwd = None
        file_added = {}
        try:
            with open(path, "r", errors="replace") as fh:
                for line in fh:
                    if '"session_meta"' in line:
                        try:
                            d = json.loads(line)
                            cwd = (d.get("payload") or {}).get("cwd")
                        except Exception:
                            pass
                        continue
                    if '"function_call"' not in line:
                        continue
                    try:
                        d = json.loads(line)
                    except Exception:
                        continue
                    p = d.get("payload") or {}
                    if p.get("type") != "function_call":
                        continue
                    for body in patch_texts(p):
                        parse_patch(body, file_added)
        except OSError:
            continue
        sessions_total += 1
        if cwd:
            cwd_hits[cwd] = cwd_hits.get(cwd, 0) + 1
            if os.path.abspath(cwd) == repo:
                sessions_in_repo += 1
        if file_added:
            sessions_with_edits += 1
            for f, lines in file_added.items():
                added.setdefault(f, set()).update(lines)

    # HEAD content per tracked text file
    tracked = subprocess.run(
        ["git", "-C", repo, "ls-files"], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    head_lines_total = 0
    head_code_lines = 0
    file_lines = {}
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
        lines = [l.rstrip() for l in blob.splitlines() if l.strip()]
        head_lines_total += len(lines)
        if os.path.splitext(rel)[1].lower() in CODE_EXT:
            head_code_lines += len(lines)
        file_lines[rel] = lines

    matched = []
    unique = 0
    for f, lines in added.items():
        rel = os.path.relpath(f, repo) if os.path.isabs(f) else f
        head = file_lines.get(rel)
        if head is None:
            continue
        counts = {}
        for l in head:
            counts[l] = counts.get(l, 0) + 1
        for line in lines:
            if line in counts:
                matched.append({"file": rel, "line": line})
                if counts[line] == 1:
                    unique += 1

    result = {
        "repo": repo,
        "sessions_total": sessions_total,
        "sessions_in_repo": sessions_in_repo,
        "sessions_with_edits": sessions_with_edits,
        "distinct_files_touched": len(added),
        "head_lines_total": head_lines_total,
        "head_code_lines": head_code_lines,
        "matched_added_lines": len(matched),
        "matched_unique_in_file": unique,
        "pct_all_lines": round(100.0 * len(matched) / head_lines_total, 2) if head_lines_total else None,
        "pct_code_lines": round(100.0 * len(matched) / head_code_lines, 2) if head_code_lines else None,
        "top_cwds": sorted(cwd_hits.items(), key=lambda kv: -kv[1])[:5],
    }
    with open(out_path, "w") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
