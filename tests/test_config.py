import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from moneyagent.config import load_config


class ConfigFeedTests(unittest.TestCase):
    def test_rss_feed_urls_are_read_from_local_environment(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict(os.environ, {"BUYER_RSS_FEEDS": "https://example.com/a; https://example.com/b"}, clear=False):
                config = load_config(Path(temp))
            self.assertEqual(config.buyer_rss_feeds,
                             ("https://example.com/a", "https://example.com/b"))

    def test_freehire_refresh_defaults_to_enabled(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("FREEHIRE_AUTO_REFRESH", None)
                config = load_config(Path(temp))
            self.assertTrue(config.freehire_auto_refresh)

    def test_freehire_refresh_can_be_disabled(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict(os.environ, {"FREEHIRE_AUTO_REFRESH": "false"}, clear=False):
                config = load_config(Path(temp))
            self.assertFalse(config.freehire_auto_refresh)

    def test_openradar_and_himalayas_refresh_default_to_enabled(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("OPENRADAR_AUTO_REFRESH", None)
                os.environ.pop("HIMALAYAS_AUTO_REFRESH", None)
                config = load_config(Path(temp))
            self.assertTrue(config.openradar_auto_refresh)
            self.assertTrue(config.himalayas_auto_refresh)

    def test_public_sources_can_be_disabled(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict(os.environ, {
                "OPENRADAR_AUTO_REFRESH": "0",
                "HIMALAYAS_AUTO_REFRESH": "false",
            }, clear=False):
                config = load_config(Path(temp))
            self.assertFalse(config.openradar_auto_refresh)
            self.assertFalse(config.himalayas_auto_refresh)

    def test_taskmarket_refresh_defaults_to_disabled(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("TASKMARKET_AUTO_REFRESH", None)
                config = load_config(Path(temp))
            self.assertFalse(config.taskmarket_auto_refresh)

    def test_taskmarket_refresh_can_be_enabled(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict(os.environ, {"TASKMARKET_AUTO_REFRESH": "true"}, clear=False):
                config = load_config(Path(temp))
            self.assertTrue(config.taskmarket_auto_refresh)

    def test_missing_rss_feed_setting_defaults_to_empty(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("BUYER_RSS_FEEDS", None)
                config = load_config(Path(temp))
            self.assertEqual(config.buyer_rss_feeds, ())


if __name__ == "__main__":
    unittest.main()
