from __future__ import annotations

import re

from scripts.sync_wiki import ROOT, sync


def test_wiki_has_every_page_with_working_links(tmp_path):
    (tmp_path / "Own-page.md").write_text("Written in the wiki", "utf-8")
    sync(tmp_path)
    assert (tmp_path / "Own-page.md").read_text("utf-8") == "Written in the wiki"
    assert (tmp_path / "Home.md").exists()
    for page in tmp_path.glob("*.md"):
        for address in re.findall(r"\]\(([^)\s]+)\)", page.read_text("utf-8")):
            if address.startswith(("http", "#")):
                continue
            name = address.partition("#")[0]
            assert (tmp_path / name).exists() or (tmp_path / f"{name}.md").exists(), (
                f"{page.name}: {address}"
            )
    for image in (ROOT / "docs" / "images").iterdir():
        assert (tmp_path / "images" / image.name).read_bytes() == image.read_bytes()
