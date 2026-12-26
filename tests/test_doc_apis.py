"""The CLAIMS table in scripts/check_doc_apis.py must track what the docs say.

Offline and dependency-free, so it runs in the ordinary per-PR gate. It checks
the *table*, not the libraries: `check_doc_apis.py` needs healpix-geo installed
and so runs in its own environment.

The point is to close the loop. A table that silently stops covering the docs
is a check that passes while guarding nothing, which is how the original
`ang2pix` bug would have survived even with a checker in place.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from check_doc_apis import CLAIMS  # noqa: E402


def _docs_text(paths: list[str]) -> str:
    return "\n".join((ROOT / p).read_text(encoding="utf-8") for p in paths)


def test_every_claimed_doc_exists():
    for claim in CLAIMS:
        for p in claim["documented_in"]:
            assert (ROOT / p).is_file(), f"{claim['module']} claims to be documented in {p}, which is missing"


def test_claimed_symbols_appear_in_their_docs():
    """A symbol in the table that no doc mentions is dead weight in the check."""
    for claim in CLAIMS:
        text = _docs_text(claim["documented_in"])
        for attr in claim["must_exist"]:
            assert attr in text, (
                f"{claim['module']}.{attr} is in CLAIMS but appears in none of "
                f"{claim['documented_in']} -- stale entry, or the doc changed"
            )


def test_forbidden_symbols_are_not_taught_for_healpix_geo():
    """The bug #47 fixed: DOMAIN.md teaching healpy's API under healpix-geo's name.

    `ang2pix` may legitimately appear in prose (healpy uses it, and DOMAIN.md
    contrasts the two), so this looks only at python code blocks, and only at
    lines that are a healpix-geo call.
    """
    for claim in CLAIMS:
        if not claim["module"].startswith("healpix_geo"):
            continue
        for path in claim["documented_in"]:
            text = (ROOT / path).read_text(encoding="utf-8")
            for block in re.findall(r"```python\n(.*?)```", text, re.S):
                for line in block.splitlines():
                    if "hp." in line or line.lstrip().startswith("#"):
                        continue
                    for forbidden in claim["must_not_exist"]:
                        assert f".{forbidden}(" not in line, (
                            f"{path} calls {forbidden}() outside a healpy context: {line.strip()!r}. "
                            f"healpix-geo has no {forbidden}; use lonlat_to_healpix / healpix_to_lonlat."
                        )


def test_healpix_geo_calls_in_docs_are_all_covered():
    """A new healpix-geo call added to a doc must be added to CLAIMS too.

    Without this the table silently stops covering the docs as they grow.
    """
    covered = {a for c in CLAIMS if c["module"].startswith("healpix_geo") for a in c["must_exist"]}
    for path in sorted({p for c in CLAIMS for p in c["documented_in"]}):
        text = (ROOT / path).read_text(encoding="utf-8")
        for block in re.findall(r"```python\n(.*?)```", text, re.S):
            if "healpix_geo" not in block:
                continue
            for call in re.findall(r"\b(?:nested|hgn|hg)\.([a-z_]+)\(", block):
                assert call in covered, (
                    f"{path} calls healpix-geo's {call}(), which CLAIMS does not cover. "
                    f"Add it to scripts/check_doc_apis.py so the check still guards this doc."
                )


def test_documented_parameter_names_are_plausible():
    """Guards the other half of #47: `level=` where the parameter is `depth`."""
    for claim in CLAIMS:
        if claim["module"] != "healpix_geo.nested":
            continue
        for attr, params in claim["must_exist"].items():
            assert "depth" in params, f"{attr} must document `depth`, not `level`"
            assert "level" not in params, f"{attr} lists `level`; healpix-geo has no such parameter"


def test_claims_table_is_syntactically_sound():
    """The script must stay importable without its libraries present."""
    src = (ROOT / "scripts" / "check_doc_apis.py").read_text(encoding="utf-8")
    ast.parse(src)
    for claim in CLAIMS:
        assert set(claim) >= {"module", "documented_in", "must_exist", "must_not_exist"}
        assert claim["documented_in"], f"{claim['module']} cites no doc"
