# Script layout and naming convention

Each Landscape script lives under `scripts/<category>/` and is paired with a
metadata sidecar of the same name with a `.meta.yaml` extension.

```
scripts/
  enrollment/
    enrollment-join-domain.sh
    enrollment-join-domain.meta.yaml
  install/
    install-chrome.sh
    install-chrome.meta.yaml
  uninstall/
  config/
  maintenance/
```

## Category prefixes

The filename must start with the category name as a prefix so the script's
purpose is clear from its name alone, e.g. `install-chrome.sh`,
`enrollment-join-domain.sh`, `uninstall-legacy-agent.ps1`,
`config-set-timezone.sh`, `maintenance-clear-temp.sh`.

| Folder         | Prefix         | Used for                                          |
|----------------|----------------|----------------------------------------------------|
| `enrollment/`  | `enrollment-`  | First-run / onboarding of a new managed machine     |
| `install/`     | `install-`     | Installing software or agents                       |
| `uninstall/`   | `uninstall-`   | Removing software or agents                         |
| `config/`      | `config-`      | Configuration changes on already-managed machines   |
| `maintenance/` | `maintenance-` | Recurring cleanup / health-check scripts            |

## Metadata sidecar (`*.meta.yaml`)

```yaml
title: "Install Chrome"            # Landscape script title (must be unique)
description: "Installs Google Chrome via the corporate repo."  # not sent to Landscape, docs only
time_limit: 300                    # seconds
username: root                    # user the script runs as on the client
access_group: null                 # optional: the single Landscape Access Group that owns this script
enabled: true                      # set to false to skip deployment without deleting the file
```

The script file itself must start with a shebang (`#!/bin/bash`,
`#!/usr/bin/env python3`, etc.) — Landscape uses it to pick the interpreter.

## Creating or editing a script through the form

The "Create or edit script" GitHub Actions workflow
(`.github/workflows/create-script.yml`) lets you write a script's `.sh` +
`.meta.yaml` (and an optional attachment) without hand-editing files, and
opens a PR with the result. It has an `existing_script` dropdown (kept in
sync automatically — see `tools/sync_profile_dropdowns.py`) to edit a
script already in the repo instead of creating a new one.

GitHub's "Run workflow" popup has no real file-upload control, so the
script body and attachment each support three ways in instead:

1. **Paste it** into the `code` input (text only, so this applies to the
   script itself, not a binary attachment).
2. **Give a URL** to download it from (`code_url` / `attachment_url`), e.g.
   a raw GitHub link or a release asset.
3. **Upload the real file.** Use GitHub's own browser upload — "Add file →
   Upload files" (or drag-and-drop) on a branch — to put the actual `.sh`
   or `.tar.gz`/`.zip` file at `scripts/<category>/` on that branch, then
   pick that branch from the **"Use workflow from"** ref picker above the
   form's inputs when you run the workflow, leaving `code`/`code_url`/
   `attachment_url` blank. No base64 anywhere — that only ever happens
   automatically at apply time, for Terraform's string-only attachment
   content (see "Attaching installer files" below).

If the uploaded file wasn't named to match the script (e.g. you uploaded
`chrome-install.sh` while creating `install-chrome`), the workflow renames
it for you rather than erroring — as long as there's no more than one
unclaimed file that looks like a script (starts with a shebang) and no
more than one unclaimed file that doesn't, sitting in that category
folder.

## How deployment works

- `tools/validate_scripts.py` runs on every pull request and checks: correct
  folder/prefix match, a shebang line, and a valid metadata sidecar for every
  script (and no orphaned sidecars).
- Deployment is Terraform-based (`terraform/`), using the
  [`jansdhillon/landscape`](https://registry.terraform.io/providers/jansdhillon/landscape)
  provider. `tools/terraform_manifest.py` turns every enabled script under
  `scripts/` into `terraform/.generated/manifest.json` (never committed — see
  below), which `terraform/scripts.tf` and `terraform/attachments.tf` read via
  `for_each` to declare one `landscape_script_v2` resource per script. CI runs
  this on push to `develop` (auto) and `main` (after the `production`
  environment's required-reviewer approval): `terraform apply` creates,
  updates, *and deletes* scripts to match what's in the repo — removing a
  script's files from `scripts/` removes its entry from the manifest, so the
  next apply destroys it in Landscape. No separate pruning step needed.

> **Important:** this only keeps each script's code/title/time_limit/
> username/access_group in sync in Landscape. Landscape has no persistent
> "run this on all matching machines" object at the API level — only
> `ExecuteScript` (run now, or once via `deliver_after`, against a
> computer-search query). **Pushing a script here does not make it run
> anywhere.** Actually executing it against machines is a separate, manual
> step in the Landscape UI (or a deliberately-written scheduled call), not
> something this pipeline does automatically.

## Attaching installer files (tar.gz, binaries, etc.)

Any file named `<script-name>.<ext>` sitting next to a script is uploaded as
a Landscape **script attachment**. The Landscape client does *not* put
attachments in the script's own working directory — it downloads them into a
separate per-run temp directory and points the script at it via the
`$LANDSCAPE_ATTACHMENTS` environment variable (see "you don't need to add
any reassembly code" below — this repo's tooling handles that for you). For
example:

```
scripts/install/
  install-warden.sh
  install-warden.meta.yaml
  install-warden.tar.gz        # <- uploaded as an attachment automatically
```

No extra metadata or config needed — `tools/terraform_manifest.py` picks up
any file matching that naming pattern next to a script and includes it.
`tools/validate_scripts.py` recognizes the same pattern, so an attachment
doesn't need its own shebang or `.meta.yaml` sidecar (and a file that
*doesn't* match either a script or an attachment naming pattern is flagged
as an error instead of silently ignored).

### Automatic chunking for large attachments

Landscape rejects attachments over a per-file size cap. To stay under it,
any attachment whose base64-encoded size would exceed 500,000 characters
(`LANDSCAPE_ATTACHMENT_CHUNK_BYTES` to change it) is automatically split into
`<filename>.partNNN` pieces (zero-padded, numbered from 0) before upload —
you don't need to pre-split anything yourself, just commit the whole file.
Every attachment's content — chunked or not — is base64 text, not raw
bytes: the `landscape_script_v2_attachment` Terraform resource's `content`
is a plain string the provider stores/returns verbatim, and Terraform can't
carry arbitrary binary through `file()`/JSON otherwise.

**You don't need to add any reassembly code to the script either.** Every
manifest-generation run rewrites the *copy of the script Terraform pushes to
Landscape* (never the file in this repo) to insert a few lines right after
the shebang that pull each attachment's part(s) — one part if it didn't need
splitting, several if it did — out of `$LANDSCAPE_ATTACHMENTS` and
base64-decode them, in order, into the original filename in the script's
working directory, before anything else runs. This only supports bash/sh
scripts — a non-shell script (e.g. a `.ps1` or Python script) with any
attachment fails manifest generation rather than guessing at how to inject
reassembly code for it.

### Large scripts

The Terraform provider's create/update call for a script sends every
field, including the script's own code, base64-encoded in the query
string of an HTTP GET — same as a script attachment. `tools/
legacy_action_shim.py` converts every one of these legacy-action GETs to
a POST at the transport layer before it reaches Landscape, so there's no
practical size limit on a script's code either: you don't need to do
anything to ship a large script, no matter how long it is.

(An earlier version of this pipeline shipped scripts over 6,000 bytes as
a `<script-name>.main.sh` attachment plus a small reassemble-and-exec
wrapper, back when the shim only converted attachment calls. See git
history for `MAX_INLINE_CODE_BYTES`/`wrap_large_code` in
`tools/terraform_manifest.py` if this ever needs resurrecting.)

## GitHub is the source of truth

Every script here is declared as a `landscape_script_v2` Terraform resource,
keyed by title, in `terraform/scripts.tf`. `terraform apply` is what makes
GitHub the source of truth: removing a script's files from `scripts/`
removes its entry from the generated manifest, so the next apply destroys
that resource in Landscape — no hidden marker comment or separate pruning
step, Terraform's own state diffing is the pruning. `.github/workflows/
reconcile.yml` runs this on a schedule (not just on push), so drift
introduced directly in Landscape — someone edits a script by hand, deletes
one, or deletes an attachment — gets corrected without anyone pushing a
commit. Deleting a script here means deleting its `.sh`/`.ps1`/etc. and
`.meta.yaml` files — setting `enabled: false` only pauses updates, it
doesn't delete anything.

## Embedding secrets in a script

Never hardcode a real credential in a script file. Instead, put a token like
`__SECRET:TENABLE_LINKING_KEY__` wherever the secret belongs in the script
body, and add a repository or environment-scoped GitHub Actions secret with
that same name (e.g. `TENABLE_LINKING_KEY`). `tools/terraform_manifest.py`
substitutes every `__SECRET:<NAME>__` token with the matching environment
variable while generating the manifest — the real value is only ever present
in the generated manifest (gitignored, never committed) and in Terraform
state (committed to this repo, but encrypted — see `terraform/backend.tf`
and `tools/encrypt_state.py`), never in this repo. Generation fails loudly if
a script references a token whose environment variable isn't set.

That's the only step needed — the `deploy-*.yml`/`reconcile-*.yml` workflows
export every repository secret into the job's environment automatically
before running `tools/terraform_manifest.py` (see
`tools/export_secrets_to_env.py`), and `validate.yml` sets a harmless
placeholder for every `__SECRET:<NAME>__` token any script references (see
`tools/list_referenced_secrets.py`). No workflow file needs editing just
because a script started referencing a new secret.
