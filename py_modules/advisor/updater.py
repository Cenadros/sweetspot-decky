"""In-plugin updates from GitHub releases (SweetSpot is not on the Decky store, so Decky never announces them).

Pure functions here, the network and Decky's installer stay in main.py / the panel:

- `parse(v)` / `newer_than(a, b)`: semantic versions, pre-releases ("0.3.1-dev.4", "0.3.0-beta.1") below their
  release.
- `pending(releases, current)`: the published stable releases newer than `current`, newest first, each with its
  notes split by language and its "Important" items.
- `asset_urls(release)`: the zip and its .sha256 file.

The release body is the CHANGELOG section of that version: "### What's new" (English) and "### Novedades"
(Spanish), "- " items; an item starting "**Important" / "**Importante" is shown highlighted.
"""
import re

REPO = "Cenadros/sweetspot-decky"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
ZIP = "sweetspot.zip"
HEADS = {"en": "### What's new", "es": "### Novedades"}
IMPORTANT = re.compile(r"^\*\*(important|importante)\b[^*]*\*\*:?\s*", re.I)


def parse(v: str) -> tuple | None:
    """'v0.3.0-beta.1' → ((0, 3, 0), ('beta', 1)); a release has an empty pre-release part, which sorts last."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+.*)?", (v or "").strip())
    if not m:
        return None
    pre = tuple(int(x) if x.isdigit() else x for x in m.group(4).split(".")) if m.group(4) else ()
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))), pre


def _key(v: tuple):
    core, pre = v
    # release (no pre-release) above any of its pre-releases; numbers below words, as semver orders identifiers
    return core, (1,) if not pre else (0,) + tuple((0, x, "") if isinstance(x, int) else (1, 0, x) for x in pre)


def newer_than(a: str, b: str) -> bool:
    pa, pb = parse(a), parse(b)
    return bool(pa and pb and _key(pa) > _key(pb))


def is_test_build(v: str) -> bool:
    p = parse(v)
    return bool(p and p[1])


def split_notes(body: str) -> dict:
    """{"en": [items], "es": [items], "important": {"en": [...], "es": [...]}} from a release body."""
    body = (body or "").replace("\r\n", "\n")
    out = {"en": [], "es": [], "important": {"en": [], "es": []}}
    for lang, head in HEADS.items():
        m = re.search(rf"^{re.escape(head)}\s*\n(.*?)(?=^### |\Z)", body, re.M | re.S)
        if not m:
            continue
        items = [re.sub(r"\s*\n\s+", " ", it).strip() for it in re.split(r"^- ", m.group(1), flags=re.M)[1:]]
        for it in items:
            if IMPORTANT.match(it):
                out["important"][lang].append(IMPORTANT.sub("", it))
            else:
                out[lang].append(it)
    if not out["en"] and not out["es"] and body.strip():  # not in the expected shape: show it as it is
        out["en"] = [ln.lstrip("-* ").strip() for ln in body.splitlines() if ln.strip() and not ln.startswith("#")]
    return out


def asset_urls(release: dict) -> tuple[str | None, str | None]:
    assets = {a.get("name"): a.get("browser_download_url") for a in release.get("assets") or []}
    return assets.get(ZIP), assets.get(ZIP + ".sha256")


DOWNLOADS = f"https://github.com/{REPO}/releases/download/"
PAGES = f"https://github.com/{REPO}/"


def pending(releases, current: str, trusted: str = DOWNLOADS) -> list[dict]:
    """Stable, published releases newer than `current`, with an installable zip, newest first.

    The zip and its hash must come from this repository's release downloads (`trusted`): Decky installs the zip as
    root, and the hash only proves it is the file the list points at. A malformed release is skipped, not fatal."""
    if not isinstance(releases, list):
        raise ValueError("unexpected releases payload")
    out = []
    for r in releases:
        try:
            tag = r.get("tag_name") or ""
            if not isinstance(tag, str) or r.get("draft") or r.get("prerelease") or is_test_build(tag) \
                    or not newer_than(tag, current):
                continue
            zip_url, sha_url = asset_urls(r)
            if not all(isinstance(u, str) and u.startswith(trusted) for u in (zip_url, sha_url)):
                continue
            page = r.get("html_url")
            out.append({"version": tag.lstrip("v"), "date": str(r.get("published_at") or "")[:10],
                        "url": page if isinstance(page, str) and page.startswith(PAGES) else PAGES + "releases",
                        "zip": zip_url, "sha_url": sha_url, "notes": split_notes(str(r.get("body") or ""))})
        except (AttributeError, TypeError, ValueError):
            continue
    out.sort(key=lambda x: _key(parse(x["version"])), reverse=True)
    return out


def parse_sha(text: str) -> str | None:
    """The hash from a `sha256sum` line ("<64 hex>  sweetspot.zip")."""
    m = re.match(r"\s*([0-9a-fA-F]{64})\b", text or "")
    return m.group(1).lower() if m else None
