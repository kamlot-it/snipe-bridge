"""Copy the documentation into a clone of the GitHub wiki.

Usage: python3 scripts/sync_wiki.py PATH_TO_WIKI_CLONE

Pages and images that exist only in the wiki are left as they are.
"""

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "https://github.com/kamlot-it/snipe-bridge"
SIDEBAR = f"""## Snipe Bridge

- [Home](Home)
- [Installation](installation)
- [Configuration](configuration)
- [Authentication and OIDC](authentication)
- [User guide](user-guide)
- [Instrukcja użytkownika PL](user-guide-pl)
- [Administration](administration)
- [Troubleshooting](troubleshooting)
- [Development](development)
- [Changelog](CHANGELOG)
- [Contributing](CONTRIBUTING)

---

[Main repository]({REPOSITORY})
"""


def wiki_sources() -> dict[Path, str]:
    """Documentation files and the names of their wiki pages."""
    sources = {path: path.stem for path in sorted((ROOT / "docs").glob("*.md"))}
    sources[ROOT / "docs" / "README.md"] = "Home"
    for name in ("CHANGELOG", "CONTRIBUTING"):
        sources[ROOT / f"{name}.md"] = name
    return sources


def wiki_page(source: Path, sources: dict[Path, str]) -> str:
    """Page text with links that work in the wiki, where all pages are together."""

    def convert(match: re.Match[str]) -> str:
        address, separator, anchor = match.group(1).partition("#")
        if not address or re.match(r"[a-z]+:", address):
            return match.group(0)
        target = (source.parent / address).resolve()
        if not target.exists():
            raise FileNotFoundError(f"{source.name} links to a missing file: {address}")
        if target in sources:
            address = sources[target]
        elif target.parent == ROOT / "docs" / "images":
            address = f"images/{target.name}"
        else:
            address = f"{REPOSITORY}/blob/main/{target.relative_to(ROOT).as_posix()}"
        return f"]({address}{separator}{anchor})"

    return re.sub(r"\]\(([^)\s]+)\)", convert, source.read_text("utf-8"))


def sync(wiki: Path) -> None:
    sources = wiki_sources()
    pages = {name: wiki_page(source, sources) for source, name in sources.items()}
    pages["_Sidebar"] = SIDEBAR
    for name, text in pages.items():
        (wiki / f"{name}.md").write_text(text, "utf-8")
    images = wiki / "images"
    images.mkdir(exist_ok=True)
    for image in (ROOT / "docs" / "images").iterdir():
        shutil.copy(image, images)


if __name__ == "__main__":
    sync(Path(sys.argv[1]))
