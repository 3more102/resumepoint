import importlib.util
import json
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("resumepoint",ROOT/"plugins/resumepoint/scripts/checkpoint.py")
rp=importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)


class Checkpoint(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.repo=self.folder/"repo"
        self.repo.mkdir()
        self.git("init","-q","-b","base")
        for name in ("a file.py","b.py",".env.example"):
            (self.repo/name).write_text("old\n")
        self.git("add",".")
        self.git("-c","user.name=Test","-c","user.email=test@example.invalid","commit","-qm","Fixture")
        self.notes={"goal":"Finish feature","next":"Add boundary test","verified":"Not run"}

    def git(self,*args):
        return subprocess.run(["git","-C",str(self.repo),*args],check=True,capture_output=True).stdout

    def test_detects_changed_contents_without_stashing(self):
        path=self.repo/"a file.py"
        path.write_text("first version\n")
        checkpoint=self.folder/"checkpoint.json"
        rp.capture(self.repo,checkpoint,self.notes)
        path.write_text("second version\n")
        (self.repo/"b.py").write_text("new dirty\n")
        result=rp.changes(rp.load(checkpoint)["state"],rp.snapshot(self.repo))
        self.assertEqual(result["changed_dirty"],["a file.py"])
        self.assertEqual(result["new_dirty"],["b.py"])
        self.assertFalse(result["head_changed"])
        self.assertEqual(path.read_text(),"second version\n")
        self.assertEqual(self.git("stash","list"),b"")
        self.assertNotIn("first version",checkpoint.read_text())
        with self.assertRaises(FileExistsError):
            rp.capture(self.repo,checkpoint,self.notes)

    def test_separates_staging_and_branch_switch(self):
        p=self.repo/"b.py"
        (self.repo/"a file.py").write_text("edited\n")
        p.write_text("changed\n")
        earlier=rp.snapshot(self.repo)
        self.git("add","b.py")
        self.git("switch","-qc","topic")
        (self.repo/"a file.py").write_text("old\n")
        delta=rp.changes(earlier,rp.snapshot(self.repo))
        self.assertEqual(delta["changed_dirty"],["b.py"])
        self.assertEqual(delta["no_longer_dirty"],["a file.py"])
        self.assertTrue(delta["branch_changed"])
        self.assertFalse(delta["head_changed"])

    def test_detects_branch_changes_with_valid_unicode_spaces(self):
        earlier = rp.snapshot(self.repo)
        for branch in ("base\u00a0", "\u2003base"):
            with self.subTest(branch=branch):
                self.git("switch", "-qc", branch)
                later = rp.snapshot(self.repo)
                self.assertEqual(later["branch"], branch)
                difference = rp.changes(earlier, later)
                self.assertTrue(difference["branch_changed"])
                self.assertFalse(difference["head_changed"])

    def test_untracked_and_excluded_paths_are_count_only(self):
        (self.repo/".env.example").write_text("DEMO_VALUE=example\n")
        (self.repo/"untracked-note.txt").write_text("example local note\n")
        result=rp.snapshot(self.repo)
        self.assertEqual(result["untracked_count"],1)
        self.assertEqual(result["excluded_dirty_count"],1)
        self.assertNotIn("untracked-note",json.dumps(result))
        self.assertNotIn(".env.example",json.dumps(result))

    def test_large_content_is_explicitly_unverified(self):
        (self.repo/"b.py").write_bytes(b"A"*(rp.FILE_LIMIT+1))
        state=rp.snapshot(self.repo)
        delta=rp.changes(state,state)
        self.assertEqual(delta["unverified_dirty"],["b.py"])
        self.assertEqual(delta["changed_dirty"],[])

    def test_checkpoint_must_stay_outside_repo_and_match_checkout(self):
        with self.assertRaisesRegex(ValueError,"outside"):
            rp.capture(self.repo,self.repo/"checkpoint.json",self.notes)
        p=self.folder/"checkpoint.json"
        rp.capture(self.repo,p,self.notes)
        state=rp.load(p)["state"]
        other={**state,"checkout":"different"}
        with self.assertRaisesRegex(ValueError,"different checkout"):
            rp.changes(state,other)


if __name__=="__main__":
    unittest.main()
