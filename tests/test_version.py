"""Keeps the version in the backend, the frontend and the changelog in sync (SemVer)."""

import json
import re
from pathlib import Path

from app import __version__

ROOT = Path(__file__).resolve().parents[1]
SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)


def test_health_reports_the_package_version(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_openapi_reports_the_package_version(client):
    assert client.get("/openapi.json").json()["info"]["version"] == __version__


def test_version_is_valid_semver():
    assert SEMVER.match(__version__), f"{__version__!r} is not a valid SemVer version"


def test_frontend_package_version_matches():
    package = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    assert package["version"] == __version__


def test_newest_changelog_entry_matches():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    versions = re.findall(r"^## \[(\d+\.\d+\.\d+[^\]]*)\]", changelog, flags=re.MULTILINE)
    assert versions, "CHANGELOG.md has no '## [x.y.z]' release heading"
    assert versions[0] == __version__
