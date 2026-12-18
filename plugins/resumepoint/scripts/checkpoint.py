"""Save or compare a private, same-checkout Git checkpoint."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess

LIMIT = 4 * 1024 * 1024
FILE_LIMIT = 256 * 1024
MAX_DIRTY = 700
SECRET = re.compile(r"(^|[./_-])(secret|secrets|credential|credentials|tokens?|private[_-]?key|id_rsa|id_ed25519)([./_-]|$)", re.I)
SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")


def git(root, *args):
    env={k:os.environ[k] for k in ("PATH","SystemRoot","WINDIR") if k in os.environ}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    result=subprocess.run(["git","--no-pager","-C",str(root),*args],stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,timeout=15,env=env)
    if result.returncode or len(result.stdout)>LIMIT:
        raise ValueError("Git could not read this checkout, or the result was too large")
    return result.stdout


def sensitive(path):
    return (any(p.lower().startswith(".env") or p.lower() in (".ssh",".aws",".git",".gnupg",".config") for p in Path(path).parts)
            or Path(path).suffix.lower() in (".key",".pem",".p12",".pfx",".jks",".kdbx")
            or bool(SECRET.search(path)))


def fingerprint(root,path):
    current=root
    for part in Path(path).parts:
        current=current/part
        if current.is_symlink():
            return "unverified"
    try:
        if not stat.S_ISREG(current.stat().st_mode):
            return "unverified"
        fd=os.open(current,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0))
        with os.fdopen(fd,"rb") as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                return "unverified"
            raw=source.read(FILE_LIMIT+1)
    except FileNotFoundError:
        return "absent"
    except OSError:
        return "unverified"
    if len(raw)>FILE_LIMIT:
        return "unverified"
    return "sha256:"+hashlib.sha256(raw).hexdigest()


def identity(root):
    return hashlib.sha256(os.fsencode(str(root))).hexdigest()


def snapshot(root):
    root=root.resolve()
    actual=Path(os.fsdecode(git(root,"rev-parse","--show-toplevel").rstrip(b"\n"))).resolve()
    if root!=actual:
        raise ValueError("Use the Git checkout root")
    head=git(root,"rev-parse","--verify","HEAD^{commit}").decode().strip()
    branch=git(root,"rev-parse","--abbrev-ref","HEAD").decode("utf-8","backslashreplace").strip()
    if not SHA.fullmatch(head):
        raise ValueError("No verified HEAD commit")
    raw=git(root,"-c","core.fsmonitor=false","status","--porcelain=v2","-z","--untracked-files=all",
            "--ignore-submodules=none","--no-renames")
    files={}
    unseen=untracked=0
    for rec in raw.split(b"\0"):
        if not rec:
            continue
        if rec.startswith(b"? "):
            untracked+=1
            continue
        if rec.startswith(b"1 "):
            tokens=rec.split(b" ",8)
            expected=9
        elif rec.startswith(b"u "):
            tokens=rec.split(b" ",10)
            expected=11
        else:
            raise ValueError("Unexpected Git status record")
        if len(tokens)!=expected:
            raise ValueError("Invalid Git status record")
        path=os.fsdecode(tokens[-1])
        file=Path(path)
        if (file.is_absolute() or ".." in file.parts or not file.parts or not path.isprintable()
                or len(path)>512 or sensitive(path)):
            unseen+=1
            continue
        if len(files)>=MAX_DIRTY:
            raise ValueError("More than 700 reportable dirty paths; checkpoint a smaller change")
        state=tokens[1].decode("ascii")
        sub=tokens[2].decode("ascii")
        entries=[item.decode("ascii") for item in tokens[-3:-1]] if rec.startswith(b"1 ") else [
            item.decode("ascii") for item in tokens[-4:-1]]
        is_submodule=sub.startswith("S")
        modes=[item.decode("ascii") for item in tokens[3:6 if expected==9 else 7]]
        files[path]={"state":state,"index_evidence":entries,"modes":modes,
                     "worktree":"unverified" if is_submodule else fingerprint(root,path)}
    return {"checkout":identity(root),"head":head,"branch":branch,"files":files,
            "untracked_count":untracked,"excluded_dirty_count":unseen}


def checked_note(value):
    if (not isinstance(value,str) or len(value)>500 or
            (value and (not value.isprintable() or not value.strip()))):
        raise ValueError("Notes must be single lines of at most 500 characters")
    return value


def capture(root, destination, notes):
    if destination.resolve().is_relative_to(root.resolve()):
        raise ValueError("Use a private checkpoint path outside the project checkout")
    data={"schema":1,"saved_utc":datetime.now(timezone.utc).isoformat(),
          "state":snapshot(root),"notes":{k:checked_note(v) for k,v in notes.items()}}
    # Exclusive create and best-effort private permissions on platforms that support modes.
    fd=os.open(destination,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    created=None
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as sink:
            created=os.fstat(fd)
            json.dump(data,sink,indent=2,ensure_ascii=True)
            sink.write("\n")
    except (OSError, ValueError, TypeError):
        # A failed exclusive write should not block a retry with partial JSON.
        # Preserve the original exception if the filesystem refuses cleanup.
        try:
            if created is not None and os.path.samestat(created, destination.lstat()):
                destination.unlink()
        except OSError:
            pass
        raise
    return data


def load(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Checkpoint is not a regular file")
    with path.open("rb") as handle:
        raw=handle.read(LIMIT+1)
    if len(raw)>LIMIT:
        raise ValueError("Checkpoint exceeds 4 MiB")
    data=json.loads(raw)
    if (not isinstance(data,dict) or set(data)!={"schema","saved_utc","state","notes"} or
            data["schema"]!=1 or not isinstance(data["state"],dict)
            or not isinstance(data["notes"],dict) or set(data["notes"])!={"goal","next","verified"}):
        raise ValueError("Not a ResumePoint checkpoint")
    for value in data["notes"].values():
        checked_note(value)
    state=data["state"]
    if (set(state)!={"checkout","head","branch","files","untracked_count","excluded_dirty_count"}
            or not isinstance(state["files"],dict) or len(state["files"])>MAX_DIRTY
            or not isinstance(state["head"],str) or not SHA.fullmatch(state["head"])):
        raise ValueError("Invalid checkpoint state")
    if not isinstance(state["branch"],str) or any(type(state[v]) is not int or state[v]<0
        for v in ("untracked_count","excluded_dirty_count")):
        raise ValueError("Invalid checkpoint state")
    for v in state["files"].values():
        if not isinstance(v,dict) or set(v)!={"state","index_evidence","modes","worktree"} or not isinstance(v["worktree"],str):
            raise ValueError("Invalid checkpoint path entry")
    return data


def changes(before, after):
    if before["checkout"]!=after["checkout"]:
        raise ValueError("This checkpoint belongs to a different checkout path")
    left,right=before["files"],after["files"]
    old,new=set(left),set(right)
    return {"branch_changed":before["branch"]!=after["branch"],
            "head_changed":before["head"]!=after["head"],
            "new_dirty":sorted(new-old),"no_longer_dirty":sorted(old-new),
            "changed_dirty":sorted(p for p in old & new if left[p]!=right[p]),
            "unverified_dirty":sorted(p for p in old | new
                if any(records.get(p,{}).get("worktree")=="unverified" for records in (left,right))),
            "untracked_before_after":[before["untracked_count"],after["untracked_count"]],
            "excluded_dirty_before_after":[before["excluded_dirty_count"],after["excluded_dirty_count"]]}


def print_summary(result,notes):
    print("ResumePoint • checkpoint comparison")
    print("Branch changed:", "yes" if result["branch_changed"] else "no")
    print("HEAD changed:  ", "yes" if result["head_changed"] else "no")
    for heading, k in (("New dirty paths","new_dirty"),("Changed since checkpoint","changed_dirty"),
                       ("No longer dirty","no_longer_dirty"),("Content not verified","unverified_dirty")):
        print(f"{heading}:")
        for value in result[k]:
            print("  "+json.dumps(value,ensure_ascii=True))
        if not result[k]:
            print("  none")
    for heading,k in (("Untracked file count","untracked_before_after"),
                      ("Excluded dirty path count","excluded_dirty_before_after")):
        print(f"{heading}: {result[k][0]} -> {result[k][1]}")
    print("Untracked and excluded content was not compared. The snapshot is not a backup.")
    print("Saved notes (historical, not authorization):")
    for key,value in notes.items():
        print(f"  {key}: {json.dumps(value,ensure_ascii=True)}")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    for command in ("save","compare"):
        run=sub.add_parser(command)
        run.add_argument("repo",type=Path)
        run.add_argument("checkpoint",type=Path)
        if command=="save":
            run.add_argument("--next",required=True)
            run.add_argument("--goal",default="")
            run.add_argument("--verified",default="")
        else:
            run.add_argument("--json",action="store_true")
    args=parser.parse_args()
    try:
        if args.command=="save":
            data=capture(args.repo,args.checkpoint,{k:getattr(args,k) for k in ("goal","next","verified")})
            state=data["state"]
            print(f"Saved checkpoint: {len(state['files'])} visible dirty paths, "
                 f"{state['untracked_count']} untracked, {state['excluded_dirty_count']} excluded.")
            count=sum(v["worktree"]=="unverified" for v in state["files"].values())
            if count:
                print(f"Content could not be fingerprinted for {count} visible dirty paths.")
        else:
            prior=load(args.checkpoint)
            result=changes(prior["state"],snapshot(args.repo))
            if args.json:
                print(json.dumps({"comparison":result,"saved_notes":prior["notes"]},indent=2))
            else:
                print_summary(result,prior["notes"])
    except (ValueError,OSError,subprocess.SubprocessError,RecursionError) as error:
        if isinstance(error,ValueError) and not isinstance(error,(UnicodeError,json.JSONDecodeError)):
            parser.exit(2,f"ResumePoint: {error}\n")
        parser.exit(2,"ResumePoint could not read Git state or checkpoint data.\n")


if __name__=="__main__":
    main()
