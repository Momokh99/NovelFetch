# Releasing NovelFetch

How a version is bumped, tagged, and published to PyPI. The upload is done by
[`.github/workflows/pypi-publish.yml`](../.github/workflows/pypi-publish.yml)
using **Trusted Publishing** (OIDC), so there is no API token in the repo.

`novelfetch` is a single distribution: the TUI is installed by default and the
KivyMD desktop GUI is the `gui` extra. The Android APK, AppImage, and Windows
binaries are separate artifacts built by `release.yml`.

## Versioning

The version lives in two places and they must always agree:

- `pyproject.toml`: `[project] version`
- `buildozer.spec`: `version`

The tag must be `vX.Y.Z` matching both. Both PyPI and TestPyPI are **immutable**:
the same version cannot be uploaded twice, so bump before every publish.

```bash
make bump-release VERSION=X.Y.Z
# or: python packaging/release.py --bump X.Y.Z
```

## Release a version

1. Start from an up-to-date `main`:

   ```bash
   git switch main
   git pull
   git status          # must be clean
   ```

2. Bump and validate the version:

   ```bash
   make bump-release VERSION=X.Y.Z
   python packaging/release.py --check     # prints X.Y.Z
   make pkg                                # wheel + sdist + twine check
   ```

3. Commit and tag:

   ```bash
   git commit -am "Bump to X.Y.Z"
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin main
   git push origin vX.Y.Z
   ```

4. The tag push runs **Publish to PyPI** and uploads to production PyPI. If the
   `pypi` environment has a required reviewer, approve the `publish` job.

5. Verify (see below).

## Rehearse on TestPyPI (optional)

PyPI versions are immutable, so rehearse an upload on TestPyPI first when the
packaging changed. Do this **after pushing the bump commit to `main` but before
pushing the tag**. Tag pushes go straight to production PyPI and cannot be
rehearsed afterwards:

```bash
git push origin main                     # bump commit only
gh workflow run pypi-publish.yml --ref main -f repository=testpypi
```

Or open **Actions**, select **Publish to PyPI**, and choose **Run workflow**.
Select `main` and set **Target index** to `testpypi`. A dispatch does not move
the tag; it builds and uploads the selected ref. Once TestPyPI looks right, push
the tag:

```bash
git push origin vX.Y.Z
```

If `main` has advanced past the release commit, rehearse from a temporary
branch at that commit instead.

TestPyPI only hosts `novelfetch` itself, not its dependencies, so install with
the real index as a fallback:

```bash
pip install --index-url https://test.pypi.org/simple/ \
            --extra-index-url https://pypi.org/simple/ novelfetch==X.Y.Z
```

## Verify a release

```bash
python -m venv /tmp/nf-verify
/tmp/nf-verify/bin/pip install novelfetch==X.Y.Z
cd /tmp && /tmp/nf-verify/bin/python /path/to/NovelFetch/packaging/smoke_check.py
/tmp/nf-verify/bin/novelfetch              # TUI (alias of novelfetch-tui)
/tmp/nf-verify/bin/novelfetch-gui          # without [gui]: exit 1 + install hint
```

`smoke_check.py` also asserts that the wheel installs all three console scripts
(`novelfetch`, `novelfetch-tui`, `novelfetch-gui`).

Also check <https://pypi.org/project/novelfetch/> renders the README and lists
the wheel/sdist. `packaging/smoke_check.py` must be run from outside the repo
root so it imports the installed package, not the checkout.

## Manual fallback

If GitHub Actions is unavailable, upload from a local `myenv`:

```bash
make pkg
TWINE_USERNAME=__token__ TWINE_PASSWORD=pypi-... make pkg-publish
```

The token comes from <https://pypi.org/manage/account/token/>. Never commit it
or paste it into the workflow.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `invalid-publisher`: no corresponding publisher | PyPI publisher fields don't match the claims. Check repo, workflow filename, and **environment** name. The pending publisher must be on `pypi.org`, not `test.pypi.org`. |
| `HTTPError: 403 ... project name not allowed` | Pending publisher missing, or created on the wrong index. |
| `File already exists` | That version is already on the index. Bump the version; you cannot overwrite it. |
| `version mismatch: tag ... != pyproject ...` | Tag, `pyproject.toml`, and `buildozer.spec` disagree. Re-tag only after fixing the version. |
| `smoke check failed: source registry is [...]` | A source was added/removed without updating `EXPECTED_SOURCES` in `packaging/smoke_check.py`. |
| Release job waits at `publish` | The `pypi` environment has a required reviewer; approve it. |

## One-time setup (already done for 2.0.9)

Trusted Publishing needs matching configuration on both sides. If the repo is
renamed or transferred, redo it:

- In **PyPI**, open **Your account**, then **Publishing** (not TestPyPI). Create
  a pending publisher with project `novelfetch`, owner `Momokh99`, repo
  `NovelFetch`, workflow `pypi-publish.yml`, and environment `pypi`. It converts
  to a normal publisher after the first successful upload.
- In **TestPyPI**, open **Your account**, then **Publishing**. Use the same
  values with environment `testpypi`.
- On **GitHub**, open **Settings**, then **Environments**, and create `pypi`
  (recommended: required reviewer) and `testpypi`.
