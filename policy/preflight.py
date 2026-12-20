"""Run from a trusted base checkout or extract with git show before testing a PR."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args])


def check(ok, message):
    if not ok:
        raise ValueError(message)


def preflight(base, merge_parent=None):
    commit = git("rev-parse", "HEAD").decode().strip()
    check(re.fullmatch("[0-9a-f]{40}", base), "expected full base SHA")
    git("merge-base", "--is-ancestor", base, commit)
    if merge_parent:
        parents = git("show", "-s", "--format=%P", commit).decode().split()
        check(parents == [base, merge_parent], "unexpected prospective merge parents")
    check(not git("status", "--porcelain", "--untracked-files=normal"), "dirty checkout")
    raw = git("show", base + ":policy/v17.json")
    policy = json.loads(raw)
    pins = dict(policy["files"])
    for key in ("reference", "macro"):
        pins[policy[key]] = policy[key + "_sha256"]
    for name in ("policy/v17.json", "policy/preflight.py", ".gitattributes"):
        pins[name] = hashlib.sha256(git("show", base + ":" + name)).hexdigest()
    # A pull request must not add a local module that shadows a dependency.
    sources = git("ls-tree", "-rz", "--name-only", commit, "--", "tests", "scripts", "policy")
    for path in sources.decode().split("\0"):
        if path:
            check(path in pins, "unexpected verification input " + path)
    for name, expected in pins.items():
        entry = git("ls-tree", "-z", commit, "--", name)
        check(entry.startswith(b"100644 blob ") and entry.endswith(b"\t" + name.encode() + b"\0"),
              "missing, executable or non-regular input " + name)
        data = git("show", commit + ":" + name)
        check(hashlib.sha256(data).hexdigest() == expected, "protected bytes changed " + name)
        check(Path(name).read_bytes() == data, "working file differs from Git " + name)
    return {"base": base, "commit": commit, "tree": git("rev-parse", "HEAD^{tree}").decode().strip(),
            "head": merge_parent or commit, "files": pins}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head")
    args = parser.parse_args()
    print(json.dumps(preflight(args.base, args.head), indent=2))
