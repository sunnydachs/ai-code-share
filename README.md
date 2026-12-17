# AI-code share: which evidence window decides the number?

Two existing tools report "how much of this repository's code was written by an
AI agent". On the same repository, at the same HEAD, in the same time window,
they do not report the same thing — because each one counts a different kind of
evidence.

This repo holds the measurement that shows it:

- `scripts/recount_attribution.py` — an independent re-implementation of the
  published rule of the session-log-based tool. It requires an exact match with
  that tool before the number is claimed as reproduced.
- `scripts/recount_codex_lines.py` — counts lines that survive in HEAD and were
  added by an explicit patch call.
- `scripts/recount_lines_v2.py` — the deliberately loose variant: every line
  that appears anywhere in a session transcript, including lines the agent only
  read.
- `results/` — the raw outputs of one run of each script and of both tools.
- `articles/ai-code-share/` — the article draft, its note import file and the
  banner.

## Reproduce

```bash
# 1) metadata-based tool (git trailers, bot authors)
causari audit

# 2) session-log based tool
pip install aishare
aishare --json .
```

Then re-run the re-implementation against your own repository:

```bash
python3 scripts/recount_attribution.py <repo> <codex-sessions-dir> out.json
```

The scripts read only local files: the repository's git history and the agent's
own session logs. Nothing is uploaded, and no model is called.

## What the numbers mean

The scripts deliberately implement different evidence rules, so they print
different numbers for the same repository:

| rule | what counts as "the agent wrote this line" |
| --- | --- |
| R1 | an explicit patch call only |
| R2 | R1 plus patches passed through a shell command |
| R3 | R2 plus patches passed through a JavaScript wrapper |
| loose | any line whose text appears in a session transcript, reads included |

The headline result is not a percentage. It is that the percentage is a
function of the rule: for the measured repository the same HEAD yields 0.00%,
2.43% and 19.5% depending on which rule is applied, and the attributed lines
turn out to sit in a single file.

Read the article for the walk-through:

- Japanese: `articles/ai-code-share/ai-code-share-note.md`
- Note import file (WXR): `articles/ai-code-share/ai-code-share-note.xml`

## Limits

One repository, one HEAD, one time window, one agent family present in the
logs. A line match means the text is identical, not that the behaviour was
verified by running it. The metadata-based tool's "none detected" means UNKNOWN
by that tool's own definition, not 0%.
