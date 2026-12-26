"""Check that the library APIs the docs teach actually exist.

DOMAIN.md and docs/ tell users to call specific functions with specific keyword
arguments. Nothing ever executed those examples, which is how a `healpix-geo`
block calling an `ang2pix` the library has never had survived long enough to be
copied into every repo generated from this template (fixed in #47).

This is the API analogue of `check_template_drift.py`. That one guards the FORRT
chain templates, which are the schema for the nanopub steps, against drift in
their upstream. This one guards the *library* APIs the docs teach, against drift
in theirs. Same failure mode, different upstream: the docs keep saying something
that stopped being true, or was never true.

It checks claims, not prose. Each entry names a module, the attributes that MUST
exist, the ones that MUST NOT, and the parameter names a documented call relies
on. A library that is not installed is SKIPPED and reported, never failed --
`healpix-geo` is a domain dependency, commented out in pixi.toml, so most
environments legitimately lack it.

    pixi run -e docapi check-doc-apis

The companion `tests/test_doc_apis.py` runs offline with no library at all: it
checks that this table still matches what the docs actually say, so a doc edit
that introduces a new call cannot quietly escape the net.
"""

from __future__ import annotations

import importlib
import inspect
import sys

# Every claim below is traceable to a line in the docs. `params` lists parameter
# names a documented call passes by keyword, or relies on positionally -- naming
# them here is what catches `healpix_to_lonlat(..., level=12)`, which raises
# TypeError because the parameter is `depth`.
CLAIMS: list[dict] = [
    {
        "module": "healpix_geo.nested",
        "documented_in": ["DOMAIN.md", "docs/eopf-zarr-conversion.md"],
        "must_exist": {
            "lonlat_to_healpix": ["longitude", "latitude", "depth", "ellipsoid"],
            "healpix_to_lonlat": ["ipix", "depth", "ellipsoid"],
        },
        # The healpy API, which healpix-geo deliberately does not mirror. If one
        # of these ever appears, DOMAIN.md's "there is no ang2pix" is wrong.
        "must_not_exist": ["ang2pix", "pix2ang"],
    },
    {
        "module": "healpix_geo",
        "documented_in": ["DOMAIN.md"],
        "must_exist": {"nested": None, "ring": None},
        "must_not_exist": ["ang2pix", "pix2ang"],
    },
    {
        "module": "healpy",
        "documented_in": ["DOMAIN.md", "docs/domain-flavours/biodiversity-earth-observation.md"],
        "must_exist": {
            "ang2pix": ["nside", "nest"],
            "pix2ang": ["nside", "nest"],
            "boundaries": ["nside", "nest"],
        },
        "must_not_exist": [],
    },
]


def _behavioural(report) -> None:
    """The three traps DOMAIN.md documents, asserted rather than asserted-in-prose.

    These are the subtle ones. A wrong ellipsoid does not raise, it returns a
    different cell, so only a numeric check catches it going stale.
    """
    try:
        import numpy as np
        from healpix_geo import nested
    except ImportError as exc:
        report("SKIP", "behavioural checks", f"{exc.name} not installed")
        return

    lon, lat, depth = np.array([-7.5]), np.array([50.0]), 10

    wgs = nested.lonlat_to_healpix(lon, lat, depth, ellipsoid="WGS84")
    sph = nested.lonlat_to_healpix(lon, lat, depth)
    if int(wgs[0]) == int(sph[0]):
        report("FAIL", "ellipsoid default",
               "the sphere default now agrees with WGS84; DOMAIN.md says it silently differs")
    else:
        report("ok", "ellipsoid default",
               f"sphere {int(sph[0])} != WGS84 {int(wgs[0])}, as DOMAIN.md warns")

    try:
        nested.lonlat_to_healpix(lon, lat, depth, ellipsoid="wgs84")
    except Exception:
        report("ok", "ellipsoid case", '"wgs84" still raises; "WGS84" is required')
    else:
        report("FAIL", "ellipsoid case",
               'lowercase "wgs84" now works; DOMAIN.md says it raises')

    out_lon, _ = nested.healpix_to_lonlat(wgs, depth, ellipsoid="WGS84")
    if float(np.asarray(out_lon)[0]) > 180.0:
        report("ok", "longitude range", "still returns [0, 360), as DOMAIN.md warns")
    else:
        report("FAIL", "longitude range",
               "no longer returns [0, 360); DOMAIN.md's wrap advice is now wrong")


def main() -> int:
    failures: list[str] = []
    skipped: list[str] = []

    def report(status: str, what: str, detail: str) -> None:
        print(f"  [{status:4}] {what}: {detail}")
        if status == "FAIL":
            failures.append(f"{what}: {detail}")
        elif status == "SKIP":
            skipped.append(what)

    for claim in CLAIMS:
        name = claim["module"]
        print(f"\n{name}  (documented in {', '.join(claim['documented_in'])})")
        try:
            mod = importlib.import_module(name)
        except ImportError:
            report("SKIP", name, "not installed in this environment")
            continue

        for attr, params in claim["must_exist"].items():
            if not hasattr(mod, attr):
                report("FAIL", f"{name}.{attr}", "documented but does not exist")
                continue
            if not params:
                report("ok", f"{name}.{attr}", "exists")
                continue
            try:
                sig = inspect.signature(getattr(mod, attr))
            except (TypeError, ValueError):
                report("ok", f"{name}.{attr}", "exists (signature not introspectable)")
                continue
            missing = [p for p in params if p not in sig.parameters]
            if missing:
                report("FAIL", f"{name}.{attr}",
                       f"documented parameter(s) {missing} absent; real signature is {sig}")
            else:
                report("ok", f"{name}.{attr}", f"{sig}")

        for attr in claim["must_not_exist"]:
            if hasattr(mod, attr):
                report("FAIL", f"{name}.{attr}",
                       "exists, but the docs say it does not -- the guidance is now wrong")
            else:
                report("ok", f"{name}.{attr}", "absent, as documented")

    print("\nbehavioural claims")
    _behavioural(report)

    print()
    if failures:
        print(f"{len(failures)} doc API claim(s) are no longer true:")
        for f in failures:
            print(f"  - {f}")
        print("\nFix the docs, then update CLAIMS in this script to match.")
        return 1
    if skipped:
        print(f"All checked claims hold. Skipped (not installed): {', '.join(sorted(set(skipped)))}")
    else:
        print("All doc API claims hold.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
