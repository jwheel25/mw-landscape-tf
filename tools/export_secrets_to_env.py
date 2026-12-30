#!/usr/bin/env python3
"""Write every repository/org secret from the GitHub Actions `secrets`
context into $GITHUB_ENV, so later steps in the same job see them as
plain process environment variables.

Why this exists: scripts/*/*.sh reference secrets as __SECRET:NAME__
tokens, which tools/terraform_manifest.py substitutes from os.environ at
manifest-generation time. Previously every new secret needed a matching
"NAME: ${{ secrets.NAME }}" line added by hand to each deploy/reconcile
workflow's manifest-generation step - missed three times in a row
(TENABLE_LINKING_KEY, DRUVA_TOKEN, then three CrowdStrike secrets), each
time breaking CI with "... references __SECRET:NAME__ but the NAME
environment variable is not set." Now a script's secret only needs the
matching GitHub repo secret added; this step forwards all of them
automatically, so no workflow edit is needed per secret.

GitHub still masks every secret value in logs: redaction is keyed off a
secret's literal value being read from the `secrets` context anywhere in
the workflow - here, via toJSON(secrets) in the calling step's `env:` -
not off how many separate `secrets.NAME` references appear in the YAML.
This doesn't newly expose anything either: any step in a job that can
read the `secrets` context at all could already reference any secret by
name directly.

Run with SECRETS_JSON set to toJSON(secrets) and GITHUB_ENV set (always
true inside a GitHub Actions job).
"""
import json
import os
import sys


def main() -> int:
    payload = os.environ.get("SECRETS_JSON")
    github_env = os.environ.get("GITHUB_ENV")
    if not payload or not github_env:
        print("ERROR: SECRETS_JSON and GITHUB_ENV must both be set", file=sys.stderr)
        return 1

    data = json.loads(payload)
    with open(github_env, "a", encoding="utf-8") as f:
        for key, value in data.items():
            if not key.isidentifier() or not isinstance(value, str):
                continue
            delimiter = f"GHADELIM_{key}"
            f.write(f"{key}<<{delimiter}\n{value}\n{delimiter}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
