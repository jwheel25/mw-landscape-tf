#!/usr/bin/env python3
"""Print every __SECRET:NAME__ token's NAME referenced anywhere under
scripts/, one per line, sorted and de-duplicated.

validate.yml uses this to set a harmless placeholder value for each
secret terraform_manifest.py would otherwise demand, without anyone
having to update that workflow by hand every time a script starts
referencing a new secret (see tools/terraform_manifest.py's
SECRET_TOKEN_RE for the real substitution this mirrors).
"""
import re
import sys
from pathlib import Path

SECRET_TOKEN_RE = re.compile(r"__SECRET:([A-Z0-9_]+)__")
SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"


def main() -> int:
    names = set()
    for path in SCRIPTS_DIR.rglob("*"):
        if not path.is_file():
            continue
        try:
            text = path.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        names.update(SECRET_TOKEN_RE.findall(text))
    for name in sorted(names):
        print(name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
