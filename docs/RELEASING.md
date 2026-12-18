# Releasing SweetSpot

SweetSpot is not on the Decky store; it is published as GitHub releases. Every release is a tag on `main`, built
and published by `.github/workflows/release.yml`.

## Versions

[Semantic Versioning](https://semver.org/), with the version in `package.json` only (Decky reads it from there):

- **patch** (0.2.1): fixes, new built-in game profiles.
- **minor** (0.3.0): new features or UI changes.
- **major** (1.0.0): a change that needs the user to do something, or drops a supported device.

A suffix (`0.3.0-beta.1`) makes it a pre-release: test builds for our own handhelds before the stable one.

## Steps

1. Every change goes through a pull request; `Check` (type-check, build, tests on Python 3.11 and 3.14) must pass.
   Each PR that users will notice adds a line under `## [Unreleased]` in `CHANGELOG.md`.
2. Release PR, from an up-to-date `main`:
   - `package.json`: the new version.
   - `CHANGELOG.md`: rename `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD` and add a new empty `## [Unreleased]`
     above it. Pre-releases get their own section too (`## [0.3.0-beta.1]`).
3. Test the release build on both handhelds (`scripts/package.sh`, then `sweetspot-actualizar --sin-compilar`, and
   with `--host` on the Deck), in real gameplay for anything about FPS or power.
4. Merge, then tag the merge commit and push the tag:

   ```bash
   git checkout main && git pull
   git tag -a vX.Y.Z -m "SweetSpot X.Y.Z" && git push origin vX.Y.Z
   ```

5. The workflow checks that the tag matches `package.json` and that the changelog has notes for it, runs the checks,
   builds `sweetspot.zip` with its `.sha256`, and publishes the release.

## If something goes wrong

- The workflow failed before publishing: fix it in a PR, delete the tag (`git push origin :vX.Y.Z`,
  `git tag -d vX.Y.Z`) and tag again.
- A published release is broken: never replace its zip. Publish a fixed patch version; meanwhile mark the broken
  one as a pre-release so it stops being "latest", and users can reinstall the previous zip from its release page.
