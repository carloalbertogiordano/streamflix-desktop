"""Lists what StreamFlix Reborn changed in providers and extractors and StreamFlix Desktop may want: python3 tools/reborn_report.py
Prints Markdown. With --new it prints only the commits of the last 7 days, or nothing.
Needs the full history, with Desktop at refs/reborn-report/desktop and Reborn at refs/reborn-report/reborn."""
import datetime
import re
import subprocess
import sys
import tempfile
from pathlib import Path

DESKTOP, REBORN = "refs/reborn-report/desktop", "refs/reborn-report/reborn"
COMMIT = "https://git.gay/streamflix-reborn2/streamflix/commit/"
CODE = re.compile(r"[mM]ain/.*/(providers|extractors)/\w+\.kt$")


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True, errors="replace").stdout


def name(path):
    return path.rsplit("/", 1)[-1][:-3]


def files(ref):
    """The two projects keep the same files in different folders, so they are matched by name."""
    return {name(path): path for path in git("ls-tree", "-r", "--name-only", ref).splitlines() if CODE.search(path)}


def merges(desktop, base, reborn):
    with tempfile.TemporaryDirectory() as folder:
        paths = [Path(folder, str(i)) for i in range(3)]
        for path, text in zip(paths, (desktop, base, reborn)):
            path.write_text(text)
        return subprocess.run(["git", "merge-file", "-p", *paths], capture_output=True).returncode == 0


def commits(base, since=None):
    log = git("log", "--no-merges", "--name-only", "--format=%x00%h%x01%cs%x01%s", *(["--since=" + since] if since else []),
              "%s..%s" % (base, REBORN))
    for entry in log.split("\0")[1:]:
        head, *paths = entry.strip().splitlines()
        names = sorted({name(path) for path in paths if CODE.search(path)})
        if names:
            yield (*head.split("\1"), names)


def line(commit):
    sha, day, subject, names = commit
    # As code, or a subject could mention people and link to unrelated issues.
    return "- %s [%s](%s%s) `%s`: %s" % (day, sha, COMMIT, sha, subject.replace("`", "'")[:100], ", ".join(names))


def report():
    base = git("merge-base", DESKTOP, REBORN).strip()
    old, desktop, reborn = files(base), files(DESKTOP), files(REBORN)
    changed = {}
    for commit in commits(base):
        for file in commit[3]:
            changed.setdefault(file, commit[1])
    clean, conflicts = [], []
    for file in sorted(changed, key=changed.get, reverse=True):
        if file in old and file in desktop and file in reborn:
            texts = [git("show", "%s:%s" % (ref, paths[file])) for ref, paths in ((DESKTOP, desktop), (base, old), (REBORN, reborn))]
            if texts[0] != texts[2]:
                (clean if merges(*texts) else conflicts).append("%s (%s)" % (file, changed[file]))
    missing = sorted(set(reborn) - set(old) - set(desktop))
    recent = [line(commit) for commit in commits(base, "30 days ago")]
    parts = [
        "Updated on %s. Changes are counted from %s, when the two projects separated."
        % (datetime.date.today(), git("log", "-1", "--format=%cs", base).strip()),
        "A fix that Desktop wrote in its own way is still listed here. \"No conflicts\" does not mean that it compiles or works.",
        "## Last 30 days in Reborn", "\n".join(recent) or "Nothing.",
        "## Changed in Reborn, merges with no conflicts", ", ".join(clean) or "None.",
        "## Changed in Reborn, conflicts with Desktop", ", ".join(conflicts) or "None.",
        "## Only in Reborn", ", ".join(missing) or "None.",
    ]
    return "\n\n".join(parts)


if __name__ == "__main__":
    if "--new" in sys.argv:
        print("\n".join(line(commit) for commit in commits(git("merge-base", DESKTOP, REBORN).strip(), "7 days ago")))
    else:
        print(report())
