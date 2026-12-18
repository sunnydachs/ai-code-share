---
title: AI-written code: what percent? It depends on the evidence
description: Two tools measured the AI-written share of one repo: 2.43% versus "none detected". The number depends on which evidence you count.
tags: ai, agents, testing, git
series: problem-to-oss
---

What percent of a repository is AI-written? Ask two tools and you get two different numbers, and both of them can be defended.

I measured my own repo (57 commits) with two tools and with my own re-implementation of one of their published rules. The answers were `none detected`, 2.43%, and 2.43% - for the same repository, on the same day. The code I measured with, and the raw outputs, are public:

{% embed https://github.com/sunnydachs/ai-code-share %}

## Three tools measured the same repo

The first tool (causari 0.5.0) reads git metadata. It looks for AI signatures and traces of bot authorship.

```text
AI-tagged (metadata matched): none detected
```

That does not mean 0%. It means UNKNOWN. The tool says so itself in its own output: it cannot claim "no line was written by AI", and it is not proof that a human wrote the lines either.

The second tool (aishare 0.1.0) crosses session logs with `git blame`, the git feature that shows which commit wrote each line.

- 772 / 31,783 lines = 2.43%
- via session logs: 772 lines
- via commit signatures: 0 lines

The third instrument is my own re-implementation of the second tool's published rule, and it produced the same number: 772 / 31,783 = 2.43%, an exact match.

```text
same HEAD, same 57 commits
          |
          +-- A (git metadata) ----> none detected (UNKNOWN)
          +-- B (session logs) ----> 772 lines / 2.43%
          +-- C (my re-impl) ------> 772 lines / 2.43%
```

## The number moves with which evidence you count

Tool B and tool C change their number depending on how they pick up the evidence of a write:

- R1, explicit `apply_patch` calls only: 0 lines (0.00%)

- R2, plus patches handed over through a shell command: 772 lines (2.43%)

- R3, plus patches invoked through JavaScript: 772 lines (2.43%)

- loose version (also counting lines that show up in read output): 6,837 lines (19.5%)

An implementation that only sees R1 reports 0 lines.

- Across all sessions: 7 R1 patches, 274 R2 patches, 91 R3 patches.

- In this repository: 7 R2 patches and 8 R3 patches.

- The 8 R3 patches wrote to files that were never tracked, so they are not in HEAD and cannot be counted.

There were also three possible denominators:

- 31,783 lines (substantive lines only)

- 35,059 lines (all non-blank lines)

- 9,040 lines (code file extensions only)

Numbers on their own are not comparable. You have to write the denominator and the definition of the window next to them, or the number does not travel.

> The percentage is decided by how much evidence you pick up, not by which instrument you measure with.

My previous article was about switching adjudicators and watching precision move: [62 AI Bug Reports, 4 Adjudicators: Precision 6.6% to 20.9%](https://dev.to/sunnydachs/62-ai-bug-reports-4-adjudicators-precision-66-to-209-2ob2). This time I change the other side, the counting rule, which is the evidence window.

## All 772 lines were in one file

100% of the 772 lines were in one file: `scripts/live_coach.py`. So the "2.4% of the repo" is really one file's worth of lines, not a share spread across the codebase.

If you only say "2.4% was written by AI", the whole content hides inside one file and everything else just looks human-written.

## Rewrite the history and the evidence disappears silently

A tool that reads git metadata has one more weakness.

First, I made a commit with an AI signature. It was a throwaway repo with two lines.

```text
1 commits, 2 introduced, 2 survived
```

Then I rewrote the history without changing a single byte of the code. Only the signature was removed.

```text
none detected
```

Same code. No error, no warning.

In other words, evidence that "AI wrote this" cannot be attached later.

## How to reproduce it, and what I did not measure

1. Count the tracked files and narrow the target down to one repository.

2. Run at least two tools, and write down their versions before you run them.

3. Next to every number, write which evidence you counted.

4. Write the denominator too (substantive lines / all non-blank lines / code lines).

> Steps 3 and 4 are the actual method: decide what counts as evidence before you ask who wrote it.

The two existing tools I used:

https://github.com/croviatrust/causari

https://pypi.org/project/aishare/

To try the same thing:

```bash
pip install aishare==0.1.0
# causari 0.5.0: place the official release binary first, then run the audit
```

The counting window was aishare's default window: from the start of the year to the run date.

A line counts as "written by AI" when three conditions hold:

- the write record in the session log contains that line in that same file

- the line is still present in HEAD

- the write timestamp is before the commit that introduced the line (with 120 seconds of slack)

On top of that, I count only the lines that my own commits introduced.

The object is one repository, 57 commits. I do not extrapolate this into a general "AI usage rate".

- Line matching means the content is the same.

- It does not mean the code behaves the same when you run it.

Only one agent's logs were present in this repository. If logs from another agent were included, the counted lines can only grow, so the share goes up, not down.

When you talk about the share of AI-written code, name the window along with the number. The number alone does not tell anyone which evidence you counted.

The code and the raw outputs are public: https://github.com/sunnydachs/ai-code-share

*This is a personal OSS project - no warranty; issues and improvement ideas are welcome.*
