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

    def test_missing_rss_feed_setting_defaults_to_empty(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("BUYER_RSS_FEEDS", None)
                config = load_config(Path(temp))
            self.assertEqual(config.buyer_rss_feeds, ())


if __name__ == "__main__":
    unittest.main()
