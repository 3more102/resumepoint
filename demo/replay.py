"""Replay a local synthetic pause/resume session, changing no real checkout."""
from pathlib import Path
import subprocess
import sys
import tempfile

BASE = Path(__file__).resolve().parents[1]
CHECKER = BASE/"plugins/resumepoint/scripts/checkpoint.py"


def git(repo,*args):
    subprocess.run(["git","-C",str(repo),*args],check=True,stdout=subprocess.DEVNULL)


with tempfile.TemporaryDirectory(prefix="resumepoint-demo-") as temp:
    temp=Path(temp)
    repo=temp/"fixture"
    repo.mkdir()
    git(repo,"init","-q","-b","topic/search")
    for f in ("search.py","cases.txt"):
        (repo/f).write_text("baseline\n")
    git(repo,"add","search.py","cases.txt")
    git(repo,"-c","user.name=Demo","-c","user.email=demo@example.invalid","commit","-qm","Baseline")
    (repo/"search.py").write_text("prefix search prototype\n")
    saved=temp/"private.json"
    subprocess.run([sys.executable,str(CHECKER),"save",str(repo),str(saved),
        "--goal","Finish the prefix-search prototype.",
        "--verified","Only the baseline was committed; no prototype tests were run.",
        "--next","Review the matcher and add the empty-query test."],check=True)
    (repo/"search.py").write_text("prefix search prototype\nempty query handled\n")
    (repo/"cases.txt").write_text("baseline\nempty query\n")
    (repo/"scratch-note.txt").write_text("local note not collected\n")
    subprocess.run([sys.executable,str(CHECKER),"compare",str(repo),str(saved)],check=True)
