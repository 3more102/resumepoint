---
name: pause
description: >-
  Save a private coding checkpoint, including the intended next step and
  the current Git state, so work can resume in a later Claude Code session.
disable-model-invocation: true
---

# Pause work

Use only trusted Git checkouts; Git can invoke configured helpers.

Confirm which checkout is active. Capture one concrete next step, the current goal,
and a short, verified checkpoint of what ran or remains unverified. Do not copy
chat history, source code, secret values, command output, or entire logs into the
note. If a next step is not established, say so rather than inventing one.

Store the checkpoint at a new user-chosen path outside the checkout. If the user
leaves the path open, use a new descriptive filename under their private
`~/.resumepoint/` directory. The user invoking this command authorizes saving
the new checkpoint, not altering branches, files or history.

Use the bundled helper:

```sh
python3 "${CLAUDE_SKILL_DIR}/../../scripts/checkpoint.py" save REPO CHECKPOINT --next 'next step' --goal 'goal' --verified 'verified status'
```

Give the user the saved filename and next step. Warn when the tool says it did
not fingerprint some dirty paths. It counts untracked files but does not save
their names or contents. A checkpoint is not a backup or a patch.
