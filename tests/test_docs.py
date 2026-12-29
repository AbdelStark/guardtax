"""Check the maintained guides without contacting a publisher or model endpoint."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


@pytest.mark.skipif(not (ROOT / "results").exists(), reason="source distributions omit repository-only material")
def test_local_guide_links() -> None:
  guides = [
    *ROOT.glob("*.md"),
    *ROOT.glob("docs/*.md"),
    *ROOT.glob("results/**/README.md"),
    ROOT / "paper/final/README.md",
    ROOT / "paper/integrity/README.md",
  ]
  for guide in guides:
    for link in re.findall(r"\]\(([^ )]+)\)", guide.read_text(encoding="utf-8")):
      if "://" in link or link.startswith("mailto:"):
        continue
      name, _, fragment = link.partition("#")
      target = guide.parent / name if name else guide
      assert target.exists(), (guide, link)
      if fragment:
        titles = re.findall(r"^#+ +(.+)$", target.read_text(encoding="utf-8"), flags=re.MULTILINE)
        anchors = {re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-") for title in titles}
        assert fragment in anchors, (guide, link)


@pytest.mark.parametrize("guide", ["API.md", "EXTENDING.md"])
def test_offline_python_examples(guide: str, tmp_path: Path) -> None:
  source = (ROOT / "docs" / guide).read_text(encoding="utf-8")
  examples = re.findall(r"(?ms)^```python\n(.*?)^```$", source)
  assert examples
  # Only versioned code examples, never provider replies or archived study materials.
  for number, example in enumerate(examples, 1):
    script = tmp_path / f"example_{number}.py"
    script.write_text(example, encoding="utf-8")
    subprocess.run(
      [sys.executable, str(script)],
      check=True,
      cwd=tmp_path,
      env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
      timeout=15,
    )
