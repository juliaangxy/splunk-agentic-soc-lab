"""Optional settings file for the facilitator scripts, so the passwords and the key don't have to be typed every time.

Each script calls load() first. It reads facilitator/lab.env, or the file named by SOCLAB_ENV (one per stack, e.g.
SOCLAB_ENV=~/soclab/stack-07.env), and sets every KEY=value in it that the environment doesn't already have: a variable
set in the shell always wins. No file, no change. The file holds secrets: keep it out of git (lab.env and *.env are
git-ignored) and readable only by you (chmod 600); a file others can read is refused. Template: lab.env.example.
"""

import os, pathlib, stat, sys

DEFAULT = pathlib.Path(__file__).resolve().parent / "lab.env"


def load():
    path = pathlib.Path(os.path.expanduser(os.environ.get("SOCLAB_ENV") or str(DEFAULT)))
    if not path.is_file():
        if os.environ.get("SOCLAB_ENV"):
            sys.exit("SOCLAB_ENV=%s: no such file" % path)
        return
    if path.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        sys.exit("%s can be read by other users: run  chmod 600 %s" % (path, path))
    for n, line in enumerate(path.read_text().splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.removeprefix("export ").partition("=")
        key, value = key.strip(), value.strip()
        if not sep or not key.isidentifier():
            sys.exit("%s line %d: expected KEY=value" % (path, n))
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        os.environ.setdefault(key, value)
