import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

SPEC = importlib.util.spec_from_file_location("stats", Path(__file__).parents[1] / "scripts/generate_stats.py")
stats = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(stats)
NOW = datetime(2026, 12, 7, tzinfo=timezone.utc)


def event(days=0, public=True):
    return {"public": public, "created_at": (NOW - timedelta(days=days)).isoformat()}


class StatsTests(unittest.TestCase):
    def test_pagination_excludes_private_repos_fork_stars_and_old_events(self):
        first_page = [{"private": False, "fork": False, "stargazers_count": 2}] * 100
        second_page = [{"private": False, "fork": True, "stargazers_count": 50},
                       {"private": True, "fork": False, "stargazers_count": 80}]
        with patch.object(stats, "fetch", side_effect=[first_page, second_page,
                                                      [event()] * 100, [event(31), event(1, False), event(30)]] ) as fetch:
            result = stats.collect("example", NOW)
        self.assertEqual(result, {"repositories": 101, "stars": 200, "events": 101})
        self.assertIn("page=2", fetch.call_args_list[1].args[0])
        self.assertIn("page=2", fetch.call_args_list[3].args[0])

    def test_activity_is_capped_at_three_pages(self):
        with patch.object(stats, "fetch", side_effect=[[], [event()] * 100,
                                                       [event()] * 100, [event()] * 100]) as fetch:
            self.assertEqual(stats.collect("example", NOW)["events"], 300)
        self.assertEqual(fetch.call_count, 4)

    def test_empty_account_and_both_svg_themes(self):
        with patch.object(stats, "fetch", side_effect=[[], []]):
            result = stats.collect("example", NOW)
        self.assertEqual(result, {"repositories": 0, "stars": 0, "events": 0})
        for dark in (False, True):
            svg = stats.render("example", result, NOW, dark)
            self.assertEqual(ET.fromstring(svg).tag, "{http://www.w3.org/2000/svg}svg")
            self.assertIn("2026-12-07", svg)
            self.assertIn("30 days", svg)

    def test_api_failure_preserves_existing_images(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder, "github-stats.svg")
            target.write_text("previous image")
            with patch("sys.argv", ["generate_stats.py", "--output-dir", folder]), \
                    patch.object(stats, "fetch", side_effect=RuntimeError("rate limited")):
                with self.assertRaises(RuntimeError):
                    stats.main()
            self.assertEqual(target.read_text(), "previous image")
            self.assertEqual(list(Path(folder).iterdir()), [target])

    def test_success_writes_two_valid_cards(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch("sys.argv", ["generate_stats.py", "--output-dir", folder]), \
                    patch.object(stats, "fetch", side_effect=[[], []]):
                stats.main()
            self.assertEqual(len(list(Path(folder).glob("*.svg"))), 2)
            for card in Path(folder).glob("*.svg"):
                ET.parse(card)


if __name__ == "__main__":
    unittest.main()
