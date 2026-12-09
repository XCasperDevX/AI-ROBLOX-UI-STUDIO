"""Offene Icon-Sets: Manifest, Lizenztexte, sichere Entpackung, Suche (ohne Netz)."""
import io
import json
import pathlib
import sys
import tarfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "assets" / "tools"))
import open_icons as oi  # noqa: E402

OPEN = {"ISC", "MIT", "Apache-2.0", "CC0-1.0"}


def test_manifest_only_open_licenses_with_license_text():
    for sid, spec in oi.manifest().items():
        assert spec["license"] in OPEN, sid
        assert spec["tarball"].startswith("https://registry.npmjs.org/"), sid
        assert spec["integrity"].startswith("sha512-"), sid
        lic = ROOT / "third_party" / "icons" / spec.get("licenseDir", sid) / "LICENSE"
        assert lic.exists() and lic.stat().st_size > 200, lic
    credits = (ROOT / "CREDITS.md").read_text(encoding="utf-8")
    for spec in oi.manifest().values():
        assert spec["title"] in credits


def _tgz(files):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name, data in files.items():
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


def test_extract_is_flat_and_safe(tmp_path):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><path fill="currentColor" d="M0 0h1v1z"/></svg>'
    data = _tgz({
        "package/assets/fill/heart-fill.svg": svg,
        "package/assets/fill/../../evil.svg": svg,
        "package/assets/fill/sub/x.svg": svg,
        "package/assets/fill/Bad Name.svg": svg,
        "package/assets/fill/bad.svg": b"<svg><script>alert(1)</script></svg>",
        "package/README.md": b"x",
    })
    spec = {"package": "p", "version": "1", "license": "MIT", "styles": {"fill": "package/assets/fill/"}}
    counts = oi.extract(data, "phosphor", spec, store=str(tmp_path))
    assert counts == {"fill": 1}
    assert (tmp_path / "phosphor" / "fill" / "heart.svg").exists()
    assert not list(tmp_path.rglob("evil.svg")) and not list(tmp_path.rglob("bad.svg"))
    r = oi.search("heart", store=str(tmp_path))
    assert r["treffer"] == ["phosphor/fill/heart"]


def test_integrity_check():
    with pytest.raises(oi.IconError):
        oi._check_integrity(b"abc", "sha512-AAAA")


def test_colorize():
    s = oi.colorize('<svg viewBox="0 0 1 1"><path d="M0 0"/></svg>', "#FF0000")
    assert s.startswith('<svg fill="#FF0000"')
    assert "#00FF00" in oi.colorize('<svg fill="none" stroke="currentColor"></svg>', "#00FF00")
    with pytest.raises(oi.IconError):
        oi.colorize("<svg/>", "red")
