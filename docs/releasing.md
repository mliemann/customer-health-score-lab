# Releasing

Two repositories, one history:

| Repository | Role |
|---|---|
| Working repo (organisation, private) | All work: branches, pull requests, reviews, CI on self-hosted runners. `main` here is the source of truth. |
| `github.com/mliemann/customer-health-score-lab` | The release copy readers see. It only ever receives fast-forwards of the working repo's `main`. Nobody commits to it directly. |

The same `.github/workflows/check.yml` runs in both. Its jobs use the organisation's
self-hosted runners (labels `ci-linux`, `ci-windows`, `ci-macos`) only when the repository owner
is that organisation; anywhere else they run on GitHub-hosted `ubuntu-latest`, `windows-latest`
and `macos-latest`.

## Publishing

From an up-to-date clone of the working repo, on any OS:

```
git switch main
git pull --ff-only
python tools/publish_release.py            # dry run: checks everything, pushes nothing
python tools/publish_release.py --push     # push main to the release copy
```

Set `PRIVACY_TERMS_FILE` to the personal-terms list (kept outside the repository). The target
defaults to `https://github.com/mliemann/customer-health-score-lab.git`; pass another URL as the
first argument to use a different copy.

### What the script checks before anything is pushed

1. It fetches `origin/main`. The local `main` must equal it exactly, and the working tree must be clean.
2. It runs the full-history privacy scan (`tools/privacy_scan.py --history --require-terms`), so a
   missing terms list also refuses.
3. Every commit's author and committer email on `main` must be listed in
   `tools/privacy_identities.txt` or be `noreply@github.com` (GitHub's committer for merges made in
   the web UI).
4. The release copy's `main` must be an ancestor of the local `main` (or not exist yet, for the first
   push), so the push is a fast-forward. If the copy has diverged, the script stops and says so.

It never force-pushes. Exit codes: `0` ok (pushed, up to date, or dry run), `1` refused or a git step
failed (the reason is printed), `2` usage error.

## After publishing

- Check that CI on the release copy's `main` is green on all jobs (it runs on GitHub-hosted runners there).
- The owner reviews the README on the release copy. Changing its visibility is the owner's step.

## Live demo on GitHub Pages

`.github/workflows/pages.yml` publishes the demo to
<https://mliemann.github.io/customer-health-score-lab/>. It runs only in the release copy (the
working repo skips it), on pushes to `main` and on manual dispatch. It rebuilds the page from the
synthetic generator, checks it matches the committed `docs/index.html`, and deploys with
`actions/upload-pages-artifact` and `actions/deploy-pages`.

**Pages is turned on only after the release copy is public**: Settings > Pages > Source: GitHub
Actions. Until then the workflow builds the demo, notes that Pages is off, and skips the deploy, so
the run stays green. After turning Pages on, sync once more (or run the workflow by hand) to deploy.
