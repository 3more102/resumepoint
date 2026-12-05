# ResumePoint

Bookmark work in a trusted Git checkout without resetting, staging, or
stashing anything. Run `/resumepoint:pause` to save a private checkpoint and
`/resumepoint:resume` to compare the current checkout with it. The diff of
work states includes branch and commit drift and changes to tracked dirty
files. Git and Python 3.10 or later are required.
