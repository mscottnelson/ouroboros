"""bin/rename-upstream: upstream's names become Ouroboros's, the same way every time, and main keeps none of them."""
import home_guard  # noqa: F401  (first: every test on a throwaway home, never the real one)
import importlib.machinery
import importlib.util
import os
import re
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "bin", "rename-upstream")
_loader = importlib.machinery.SourceFileLoader("rename_upstream", SCRIPT)
_spec = importlib.util.spec_from_loader("rename_upstream", _loader)
R = importlib.util.module_from_spec(_spec)
_loader.exec_module(R)
UP = "eliasstravik/" + "shep" + "herdr"   # split: this file is renamed too


class Rules(unittest.TestCase):
    def test_each_casing_maps_to_its_own(self):
        old = "shep" + "herdr"
        self.assertEqual(R.renamed(f"{old} {old.capitalize()} {old.upper()} {old}_task"),
                         "ouroboros Ouroboros OUROBOROS ouroboros_task")

    def test_upstreams_repo_becomes_ours_except_where_it_names_upstream(self):
        self.assertEqual(R.renamed(f"git clone https://github.com/{UP}"), "git clone https://github.com/mscottnelson/ouroboros")
        link = f"[x](https://github.com/{UP}/blob/v3.2.27/docs/upgrading.md#from-herdr--becomes-{'shep' + 'herdr'}-)"
        for path in R.KEEP_UPSTREAM_LINKS:
            self.assertEqual(R.renamed(link, path), link, path)

    def test_the_old_data_folder_becomes_ours_and_herdrs_own_names_stay(self):
        for old, new in (("~/.herdr/tasks", "~/.ouroboros/tasks"), ('LEGACY = ".herdr"', 'LEGACY = ".ouroboros"'),
                         ("$HOME/.herdr/sync-hold", "$HOME/.ouroboros/sync-hold"), (r"/(\.herdr|x)\//", r"/(\.ouroboros|x)\//")):
            self.assertEqual(R.renamed(old), new)
        for same in ("self.herdr", 'p + ".herdr-new"', "~/.config/herdr-core/templates", "~/.config/herdr-app", "herdr.space"):
            self.assertEqual(R.renamed(same), same)


class Main(unittest.TestCase):
    def test_the_tree_has_none_of_upstreams_names_left(self):
        r = subprocess.run([SCRIPT, "--check"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr)

    def test_no_name_hides_split_across_string_literals(self):
        """A rename can't see 'or Sh' 'epherdr': join adjacent literals and look again. A test's deliberate split says
        `split:` on its line."""
        join = re.compile(r"""(['"`])\s*\+?\s*(\\?\n\s*)?\+?\s*(['"`])""")
        files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
        hidden = []
        for path in filter(None, files):
            if path in R.EXEMPT:
                continue
            try:
                text = open(os.path.join(ROOT, path), encoding="utf-8").read()
            except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
                continue
            text = "\n".join(line for line in text.split("\n") if "split:" not in line)
            if len(R.ANY.findall(join.sub("", text))) > len(R.ANY.findall(text)):
                hidden.append(path)
        self.assertEqual(hidden, [])

    def test_renaming_the_committed_tree_changes_nothing(self):
        head = subprocess.run(["git", "rev-parse", "HEAD^{tree}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        r = subprocess.run([SCRIPT, "--tree", "HEAD"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, head), r.stderr)


if __name__ == "__main__":
    unittest.main()
