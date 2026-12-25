from pathlib import Path

import pytest

from app.version import __version__

ROOT_VERSION = Path(__file__).resolve().parents[2] / "VERSION"


def test_version_endpoint_reports_bundled_version(client):
    response = client.get("/api/version")

    assert response.status_code == 200
    assert response.json()["version"] == __version__


@pytest.mark.skipif(not ROOT_VERSION.exists(), reason="repository VERSION file not available")
def test_bundled_version_matches_repository_version_file():
    expected = ROOT_VERSION.read_text().strip()
    assert __version__ == expected, (
        f"backend/app/version.py says {__version__} but VERSION says {expected}. "
        "Update both when releasing."
    )
