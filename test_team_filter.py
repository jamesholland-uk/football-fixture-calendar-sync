"""Prove another team's fixtures are never taken as ours.

FA drops the team filter without saying so when another filter in the URL is no longer
valid, and shows every team in the league. No network calls.

    pip install beautifulsoup4
    python3 -m unittest test_team_filter
"""

from __future__ import annotations

import io
import sys
import types
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch


def _install_import_stubs() -> None:
    """main.py imports browser and API clients at import time. Stub all but bs4."""

    def stub(name: str, **attrs: object) -> None:
        module = types.ModuleType(name)
        for key, value in attrs.items():
            setattr(module, key, value)
        sys.modules[name] = module

    stub("schedule")
    stub("playwright")
    stub("playwright.sync_api", sync_playwright=lambda: None)
    stub("google")
    stub("google.oauth2", service_account=None)
    stub("googleapiclient")
    stub("googleapiclient.discovery", build=None)
    stub("googleapiclient.errors", HttpError=Exception)
    stub("spond", spond=object)


_install_import_stubs()
import main  # noqa: E402

URL = "https://fulltime.thefa.com/fixtures.html?selectedSeason=1&selectedTeam=111&itemsPerPage=25"
OURS = '<option value="111">Example Owls U13</option>'
OURS_SELECTED = '<option value="111" selected="selected">Example Owls U13</option>'
OTHER = '<option value="222">Other Town U15</option>'


def _page(team_options: str | None, season: str = "") -> str:
    picker = ""
    if team_options is not None:
        picker = (
            f'<select name="selectedTeam"><option value="">All</option>{team_options}</select>'
        )
    return f"""{season}{picker}
    <div class="fixtures-table"><table><tbody><tr>
      <td>L</td>
      <td class="left"><a href="/displayFixture.html?id=1"><span>05/12/26</span><span>10:30</span></a></td>
      <td class="home-team">Home Side</td><td>VS</td><td class="road-team">Away Side</td>
      <td>EXAMPLE PARK Pitch 1</td><td>League</td>
    </tr></tbody></table></div>"""


def _fetch(html: str, url: str = URL):
    playwright = MagicMock()
    browser = playwright.return_value.__enter__.return_value.chromium.launch.return_value
    page = browser.new_context.return_value.new_page.return_value
    page.content.return_value = html
    page.locator.return_value.first.is_visible.return_value = True
    with patch.object(main, "sync_playwright", playwright), redirect_stdout(io.StringIO()):
        return main.fetch_fixtures(url)


class TeamFilterTests(unittest.TestCase):
    def test_our_team_selected_returns_its_fixtures(self) -> None:
        fixtures, error = _fetch(_page(OURS_SELECTED + OTHER))
        self.assertIsNone(error)
        self.assertEqual([f["home_team"] for f in fixtures], ["Home Side"])

    def test_team_not_listed_means_no_upcoming_fixtures(self) -> None:
        self.assertEqual(_fetch(_page(OTHER)), ([], None))

    def test_team_not_listed_on_an_old_season_is_an_error(self) -> None:
        season = (
            '<select name="selectedSeason"><option selected="selected">2025-26</option>'
            "<option>2026-27</option></select>"
        )
        fixtures, error = _fetch(_page(OTHER, season))
        self.assertIsNone(fixtures)
        self.assertIn("2026-27", error)

    def test_team_listed_but_not_selected_is_an_error(self) -> None:
        fixtures, error = _fetch(_page(OURS + OTHER))
        self.assertIsNone(fixtures)
        self.assertIn("ignored", error)

    def test_missing_team_picker_is_an_error(self) -> None:
        fixtures, error = _fetch(_page(None))
        self.assertIsNone(fixtures)
        self.assertTrue(error)

    def test_url_without_a_team_is_not_checked(self) -> None:
        fixtures, error = _fetch(_page(OTHER), URL.replace("selectedTeam=111", "selectedTeam="))
        self.assertIsNone(error)
        self.assertEqual(len(fixtures), 1)


if __name__ == "__main__":
    unittest.main()
