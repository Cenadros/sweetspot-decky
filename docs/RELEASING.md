# Releasing SweetSpot

SweetSpot is not on the Decky store; it is published as GitHub releases. Every release is a tag on `main`, built
and published by `.github/workflows/release.yml`. Users install the `sweetspot.zip` of the latest release.

## Versions

[Semantic Versioning](https://semver.org/), with the version in `package.json` only (Decky reads it from there):

- **patch** (0.2.1): fixes, new built-in game profiles.
- **minor** (0.3.0): new features or UI changes.
- **major** (1.0.0): a change that needs the user to do something, or drops a supported device.

A suffix (`0.3.0-beta.1`) makes it a pre-release: a test build, not shown as the latest release.

## Changelog

Every pull request that users will notice adds one item under `## [Unreleased]` in `CHANGELOG.md`, in both
`### What's new` (English) and `### Novedades` (Spanish): the `Check` workflow fails if a language is missing or the
two have different numbers of items. The release workflow publishes the tagged version's section, both languages,
as the release notes; the plugin shows the one in the player's language.

- **Stable release**: rename `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD` and add a new empty `## [Unreleased]`
  above it. If there were betas of this version, delete their sections: the stable notes already list everything.
  In both READMEs, take out the note at the top once the summary it speaks of is published. What their sections say is
  still to be checked on a real handheld stays till it has been. `tests/test_readme.py` fails while the note is there and the changelog's Unreleased no longer has the summary, or the other way round.
- **Pre-release**: add `## [X.Y.Z-beta.N] - YYYY-MM-DD` with a copy of the Unreleased notes, and leave
  `## [Unreleased]` as it is, so the stable release still has all the notes.

An item that players must read before updating (a change in behaviour, data that is reset) starts with
`- **Important:** ` in English and `- **Importante:** ` in Spanish: the plugin's update window shows those in a
highlighted box above the rest of the notes.

Each version section has exactly those two `###` headings and nothing else (no `### Fixed`); items are `- ` bullets
and may wrap onto indented lines. `python3 scripts/release_notes.py --check` checks every section, as `Check` does.

## Test builds

To try a branch on a handheld without releasing anything: *Actions → Beta build → Run workflow*, pick the branch.
The run keeps `sweetspot.zip` as an artifact for 14 days, versioned `X.Y.(Z+1)-dev.N` (above the current release,
so going back to a release is a deliberate reinstall):

```bash
gh run download <run id> -n sweetspot-beta -D out/beta-<run id>
bash scripts/actualizar.sh --zip out/beta-<run id>/sweetspot.zip [--host NAME]
```

It is never published, so the in-plugin updater never offers it. A pre-release tag (`vX.Y.Z-beta.N`) is for a build
that other people should be able to install.

## Testing an update

The plugin checks `releases?per_page=30` on GitHub when it loads and offers the newest stable release with both
`sweetspot.zip` and `sweetspot.zip.sha256`; pre-releases are never offered. To try the whole flow without
publishing, serve a fake release from the handheld:

1. Install a test build (a `-dev.N` version, as the `Beta` workflow makes): only test builds honour the override
   below, so a release can never be pointed elsewhere by its settings file. Then build a zip with a higher version
   in `package.json` (do not commit it), and write `sweetspot.zip.sha256` next to it with `sha256sum`.
2. Write a `releases.json` with one release in GitHub's format (`tag_name`, `body`, `published_at`, `html_url`, and
   `assets` with both files' `browser_download_url` pointing at `http://127.0.0.1:…`, the only host a test list may use), and serve the folder with
   `python3 -m http.server 28765 --bind 127.0.0.1`.
3. Add `"api": "http://127.0.0.1:28765/releases.json"` to `~/homebrew/settings/sweetspot/updater.json` and reload
   the plugin. Remove it when done.

## Dependencies

Actions are pinned to a commit (with the version in a comment) so a changed tag upstream can't alter a release.
Dependabot opens weekly pull requests to update them and the npm packages; merge them like any other PR, after
`Check` passes.

## Saved data

The data lives outside the plugin folder (Decky's `settings/sweetspot` and `data/sweetspot`), so updates keep it.
When a change needs that data in another shape, add a migration:

1. Write a function in `main.py` that converts the old shape. It must be safe to run twice (a failed run is retried
   on the next start) and must not raise for one bad record: log it and go on, because a step that raises blocks
   every later version too.
2. Append it to `DATA_STEPS`; never reorder or remove a step. Its position is the new data version (a counter of
   its own, unrelated to the plugin's version).
3. Test it: `tests/test_device.py` shows how to import `main.py` with a stub `decky` (`import_main()`).
4. Keep reading the old shape too where it costs little: data from an older SweetSpot installed over a newer one is
   left as it is and not migrated again later.

How it runs: on start, before the plugin answers any call from the panel, `advisor/datastore.py` compares
`settings/sweetspot/data_version.json` with `DATA_STEPS` and runs the missing steps. Before the first one it
keeps a copy of both folders in `data/sweetspot/migrations/<date>-v<old version>.tar.gz` (without the graphics
`backups/`, which are copies already, and the downloadable `ludusavi.json.gz`); the last 3 copies are kept.
Fresh installs start at the latest version.

To restore a copy: uninstall nothing; stop Decky (`sudo systemctl stop plugin_loader`), extract the archive's
`settings/` into `~/homebrew/settings/sweetspot/` and its `runtime/` into `~/homebrew/data/sweetspot/`, and start
Decky again.

## Steps

1. Every change goes through a pull request; the `Check` workflow (type-check, build, tests on Python 3.11 and 3.14)
   must pass.
2. Release pull request, on a branch such as `release/vX.Y.Z` from an up-to-date `main`: the new version in
   `package.json` and the changelog as above.
3. Test the build on the handhelds you have, in real gameplay for anything about FPS or power:

   ```bash
   python3 -I tools/build_ludusavi.py      # once: the settings-location index the package needs (needs PyYAML)
   bash scripts/package.sh                 # out/sweetspot.zip; fails if something the plugin needs is missing
   bash scripts/actualizar.sh --no-build   # installs it here; add --host NAME for another handheld over SSH
   ```

   `actualizar.sh` needs Steam running with CEF remote debugging on port 8080 (Decky: *Settings → Developer → Allow
   remote CEF debugging*), and for `--host`, SSH key authentication to that handheld.
4. Merge the release pull request, then tag **its merge commit** (not whatever `main` points to later) and push the
   tag:

   ```bash
   git fetch origin
   git tag -a vX.Y.Z <merge-commit-sha> -m "SweetSpot X.Y.Z"
   git push origin vX.Y.Z
   ```

5. The workflow checks that the tag is on `main`, matches `package.json` and has notes; runs the checks; builds the
   settings-location index from the current Ludusavi manifest; packages `sweetspot.zip` with its `.sha256`; and
   publishes the release.
6. Check the result: the run is green in the *Actions* tab, the release page has `sweetspot.zip` and
   `sweetspot.zip.sha256`, and the published zip installs and opens on a handheld (Decky: *Install plugin from ZIP*,
   or from its URL). That is the build users get, not the local one from step 3.

## If something goes wrong

- **A step failed for a passing reason** (network, GitHub): *Re-run failed jobs* in the Actions tab.
- **The workflow failed because of the code or the changelog**: fix it in a pull request, then move the tag:

  ```bash
  gh release delete vX.Y.Z --yes          # only if a partial release was left behind; keeps the tag
  git push origin :vX.Y.Z && git tag -d vX.Y.Z
  ```

  and tag the fixed commit again (step 4).
- **A published release is broken**: never replace its zip. Point users back to the previous one and publish a fixed
  patch version:

  ```bash
  gh release edit vX.Y.Z --prerelease     # stops being the latest release
  gh release edit vPREVIOUS --latest
  ```
