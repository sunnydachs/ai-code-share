#!/usr/bin/env python3
"""Independent re-implementation of the "AI wrote this line" attribution rule,
with the write-evidence rules separated so each can be measured on its own.

Rules for what counts as "the agent wrote this line":
  R1  function_call name=apply_patch (patch in arguments.input / arguments.command)
  R2  shell-style call (exec_command / shell / shell_command / local_shell_call)
      whose command embeds an "*** Begin Patch" body
  R3  custom_tool_call name=exec whose input calls tools.apply_patch("*** Begin Patch ...")
      (the JS orchestrator form; not read by aishare 0.1.0)

Matching: a HEAD line counts as agent-written when the same normalized line was
written by the agent in that same file before the commit that introduced it.

Usage: recount_attribution.py <repo> <sessions_root> <out.json>
"""
import datetime
import glob
import json
import os
import re
import subprocess
import sys

PATCH_FILE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+)$")
GENERATED = re.compile(
    r"(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|uv\.lock|Cargo\.lock|"
    r"go\.sum|.*\.min\.(js|css)|.*\.map|.*\.svg|.*\.ipynb|.*\.snap|.*\.lock)$|"
    r"(^|/)(dist|build|vendor|node_modules|__snapshots__)/"
)


def norm(line):
    s = re.sub(r"\s+", " ", line.strip())
    if len(s) < 4 or not re.search(r"[A-Za-z0-9]{2}", s):
        return None
    return s


def git(repo, *args):
    p = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,
                       errors="replace", timeout=600)
    return p.stdout


def patch_files(patch):
    out = []
    for line in patch.splitlines():
        m = PATCH_FILE.match(line)
        if m:
            out.append((m.group(2).strip(), []))
        elif out and line.startswith("+") and not line.startswith("+++"):
            out[-1][1].append(line[1:])
    return out


def ts_of(d):
    try:
        return datetime.datetime.fromisoformat(str(d.get("timestamp")).replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0.0


def cmd_text(raw):
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            return raw
    if not isinstance(raw, dict):
        return ""
    cmd = raw.get("cmd", raw.get("command", raw.get("input", "")))
    if isinstance(cmd, list):
        if len(cmd) >= 3 and cmd[1] in ("-lc", "-c"):
            return str(cmd[2])
        return " ".join(str(x) for x in cmd)
    return str(cmd or "")


def collect(sessions_root):
    """rule -> {abs path: {normalized line: [timestamps]}}"""
    idx = {"R1": {}, "R2": {}, "R3": {}}
    counts = {"R1": 0, "R2": 0, "R3": 0}
    sessions = 0
    files = sorted(glob.glob(os.path.join(sessions_root, "**", "*.jsonl"), recursive=True))

    def add(rule, cwd, ts, body):
        for fpath, added in patch_files(body or ""):
            ap = fpath if os.path.isabs(fpath) else os.path.join(cwd or "", fpath)
            ap = os.path.normpath(ap)
            bucket = idx[rule].setdefault(ap, {})
            for l in added:
                n = norm(l)
                if n:
                    bucket.setdefault(n, []).append(ts)
            counts[rule] += 1

    for path in files:
        cwd = None
        try:
            with open(path, "r", errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        d = json.loads(line)
                    except Exception:
                        continue
                    typ, p = d.get("type"), d.get("payload") or {}
                    if typ == "session_meta":
                        cwd = p.get("cwd") or cwd
                    elif typ == "turn_context":
                        cwd = p.get("cwd") or cwd
                    elif typ == "response_item":
                        ptype, name = p.get("type"), p.get("name") or ""
                        raw = p.get("arguments") if ptype == "function_call" else p.get("input")
                        if ptype in ("function_call", "custom_tool_call") and name == "apply_patch":
                            body = ""
                            if isinstance(raw, str):
                                try:
                                    obj = json.loads(raw)
                                    body = obj.get("input") or obj.get("command") or ""
                                    if isinstance(body, list):
                                        body = "\n".join(str(x) for x in body)
                                except Exception:
                                    body = raw
                            else:
                                body = str(raw or "")
                            add("R1", cwd, ts_of(d), body)
                        elif ptype == "custom_tool_call" and name == "exec" and isinstance(raw, str) \
                                and "apply_patch(" in raw and "*** Begin Patch" in raw:
                            # JS orchestrator form: text(await tools.apply_patch("..."))
                            m = re.search(r"apply_patch\(\s*(\"|')", raw)
                            body = raw
                            if m:
                                q = m.group(1)
                                start = m.end()
                                end = raw.find(q, start)
                                body = raw[start:end] if end > start else raw
                            add("R3", cwd, ts_of(d), body.replace("\\n", "\n").replace('\\"', '"'))
                        elif ptype == "function_call" and name in (
                                "exec_command", "shell", "shell_command", "container.exec"):
                            cmd = cmd_text(raw)
                            if "apply_patch" in cmd and "*** Begin Patch" in cmd:
                                add("R2", cwd, ts_of(d), cmd)
                        elif ptype == "local_shell_call":
                            cmd = cmd_text(p.get("action") or {})
                            if "apply_patch" in cmd and "*** Begin Patch" in cmd:
                                add("R2", cwd, ts_of(d), cmd)
        except OSError:
            continue
        sessions += 1
    return idx, counts, sessions


def blame_lines(repo, rel):
    out = git(repo, "blame", "--line-porcelain", "-w", "HEAD", "--", rel)
    sha = mail = name = None
    t = 0
    for line in out.splitlines():
        if line.startswith("\t"):
            yield t, mail, name, line[1:]
            continue
        head, _, rest = line.partition(" ")
        if re.fullmatch(r"[0-9a-f]{40}", head):
            sha = head
        elif head == "author-mail":
            mail = rest.strip("<>").lower()
        elif head == "author":
            name = rest.lower()
        elif head == "author-time":
            t = int(rest)


def main():
    repo, sessions_root, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    repo = os.path.abspath(repo)
    since = 1767193200.0

    idx, counts, sessions = collect(sessions_root)
    variants = {
        "R1_only": {"R1"},
        "R1_R2": {"R1", "R2"},
        "R1_R2_R3": {"R1", "R2", "R3"},
    }
    merged = {k: {} for k in variants}
    for name, rules in variants.items():
        for rule in rules:
            for ap, lines in idx[rule].items():
                bucket = merged[name].setdefault(ap, {})
                for n, times in lines.items():
                    bucket.setdefault(n, []).extend(times)

    me = set()
    for key in ("user.email", "user.name"):
        v = git(repo, "config", "--global", key).strip().lower()
        if v:
            me.add(v)

    tracked = set(git(repo, "ls-files").splitlines())
    touched = set()
    for line in git(repo, "log", f"--since=@{int(since)}", "--name-only", "--format=", "HEAD").splitlines():
        if line and line in tracked and not GENERATED.search(line):
            touched.add(line)

    totals = {k: 0 for k in variants}
    hits = {k: 0 for k in variants}
    per_file = {k: {} for k in variants}
    for rel in sorted(touched):
        ap = os.path.normpath(os.path.join(repo, rel))
        for t, mail, name, content in blame_lines(repo, rel):
            if t < since:
                continue
            n = norm(content)
            if not n or not (mail in me or name in me):
                continue
            for key in variants:
                totals[key] += 1
                bucket = merged[key].get(ap, {})
                if any(ts <= t + 120 for ts in bucket.get(n, [])):
                    hits[key] += 1
                    per_file[key][rel] = per_file[key].get(rel, 0) + 1

    result = {
        "repo": repo,
        "sessions_scanned": sessions,
        "patch_blocks_by_rule": counts,
        "indexed_paths_by_rule": {r: len(idx[r]) for r in idx},
        "head_lines_counted_total": totals["R1_only"],
        "attributed": {k: hits[k] for k in variants},
        "pct": {k: (round(100.0 * hits[k] / totals[k], 2) if totals[k] else None) for k in variants},
        "top_files": {k: sorted(v.items(), key=lambda kv: -kv[1])[:8] for k, v in per_file.items()},
    }
    with open(out_path, "w") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
