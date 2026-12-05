# ResumePoint

**Close the session. Don't lose your place.**

ResumePoint is a Claude Code plugin for interrupted work. Save a private
checkpoint with your goal, next step, and what you verified. When you return,
it compares the current Git checkout and shows what moved before you continue.

| Command | What it does |
| --- | --- |
| `/resumepoint:pause` | Saves a private, non-overwriting checkpoint outside your checkout. |
| `/resumepoint:resume` | Checks branch and HEAD, then lists newly dirty, changed, and no-longer-dirty files. |

## Install in Claude Code

```text
/plugin marketplace add 3more102/resumepoint
/plugin install resumepoint@resumepoint-marketplace
```

Or [download the tested ZIP](https://raw.githubusercontent.com/3more102/resumepoint/main/downloads/ResumePoint_Claude_Code_v0.1.0.zip).

## Try it locally from the ZIP

Requires Git, Python 3.10+, and Claude Code. Unzip the package and start
a Claude Code session **in your project checkout** with:

```sh
claude --plugin-dir /absolute/path/to/ResumePoint/plugins/resumepoint
```

Run `/resumepoint:pause` with the next step, then `/resumepoint:resume` with
the checkpoint path after reopening the session. This uses Claude Code's
[local plugin loading](https://code.claude.com/docs/en/plugins/create).

The bundled [demo output](demo/example.md) shows what happens when a
collaborator edits a file that was already dirty. Replay it on temporary
synthetic data with `python3 demo/replay.py`.

## Scope

ResumePoint never stages, commits, stashes, or restores project files. Use
it on trusted checkouts: Git itself can invoke configured helpers. The tool
snapshots Git state, reads up to 256 KiB per eligible dirty file
for a fingerprint, and stores no file contents. It skips identifiable
credential paths, does not follow symlinks, and counts untracked files
without comparing their names or contents. This heuristic does not identify
every sensitive path. Checkpoints may still contain private names and notes.
Keep them private, and don't put secrets in notes.

Checkpoints are bound to the same checkout path and are not backups.
Stop writing files while saving or comparing if you need a stable view.
`No observed drift` does not verify untracked, excluded, or oversized paths.

```sh
python3 -m unittest discover -s tests -v
claude plugin validate plugins/resumepoint
```
