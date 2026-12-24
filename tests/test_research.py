import unittest
from unittest.mock import patch
from moneyagent.research import _validate_public_url, SearchParser, _TextParser, _SafeRedirectHandler, parse_rss_feed, PublicResearch


class FeedParsingTests(unittest.TestCase):
    def test_parses_rss_items_and_sanitizes_html(self):
        xml = """<?xml version="1.0"?>
        <rss version="2.0"><channel>
          <item><title>Translate a short guide</title>
            <link>https://example.com/jobs/1</link>
            <description><![CDATA[<p>Translate a guide.</p><script>steal()</script>Budget: 40 EUR]]></description>
            <pubDate>Wed, 24 Dec 2026 10:00:00 GMT</pubDate>
          </item>
        </channel></rss>"""
        rows = parse_rss_feed(xml)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["url"], "https://example.com/jobs/1")
        self.assertIn("Translate a guide", rows[0]["text"])
        self.assertNotIn("steal()", rows[0]["text"])
        self.assertIn("40 EUR", rows[0]["snippet"])

    def test_parses_atom_alternate_link(self):
        xml = """<feed xmlns="http://www.w3.org/2005/Atom">
          <entry><title>Data cleanup project</title>
            <link rel="self" href="https://example.com/feed/1"/>
            <link rel="alternate" href="https://example.com/jobs/2"/>
            <summary>Clean a synthetic CSV dataset.</summary>
            <updated>2026-12-24T10:00:00Z</updated>
          </entry>
        </feed>"""
        rows = parse_rss_feed(xml)
        self.assertEqual(rows[0]["url"], "https://example.com/jobs/2")
        self.assertIn("synthetic CSV", rows[0]["text"])

    def test_rejects_dtd_and_non_feed_xml(self):
        with self.assertRaises(ValueError):
            parse_rss_feed('<!DOCTYPE rss [<!ENTITY x "boom">]><rss><channel/></rss>')
        with self.assertRaises(ValueError):
            parse_rss_feed("<html><body>not a feed</body></html>")

    def test_feed_fetch_normalizes_and_deduplicates_without_exposing_feed_url(self):
        xml = """<rss><channel>
          <item><title>Job one</title><link>https://example.com/jobs/1</link><description>Need one</description></item>
          <item><title>Duplicate</title><link>https://example.com/jobs/1</link></item>
          <item><title>Job two</title><link>https://example.com/jobs/2</link></item>
        </channel></rss>"""
        research = PublicResearch()
        private_feed_url = "https://example.com/private-feed?token=secret"
        with patch.object(research, "_get_feed", return_value=xml), \
             patch("moneyagent.research._validate_public_url", side_effect=lambda url: url):
            rows = research.research_feeds([private_feed_url], limit=5)
        self.assertEqual([row["url"] for row in rows],
                         ["https://example.com/jobs/1", "https://example.com/jobs/2"])
        self.assertTrue(all(row["source_type"] == "rss" for row in rows))
        self.assertNotIn(private_feed_url, repr(rows))
        self.assertNotIn("secret", repr(rows))


class URLSafetyTests(unittest.TestCase):
    def test_rejects_localhost(self):
        with self.assertRaises(ValueError):
            _validate_public_url("http://localhost/admin")

    def test_rejects_private_ip(self):
        with self.assertRaises(ValueError):
            _validate_public_url("http://127.0.0.1/")

    def test_rejects_non_http(self):
        with self.assertRaises(ValueError):
            _validate_public_url("file:///C:/Windows/win.ini")

    @patch("moneyagent.research.socket.getaddrinfo")
    def test_accepts_public_https_host(self, resolver):
        resolver.return_value = [(None, None, None, None, ("93.184.216.34", 0))]
        self.assertTrue(_validate_public_url("https://example.com/").startswith("https://"))



    def test_redirect_to_localhost_is_rejected(self):
        handler = _SafeRedirectHandler()
        request = type("RequestStub", (), {"full_url": "https://example.com/start"})()
        with self.assertRaises(ValueError):
            handler.redirect_request(request, None, 302, "Found", {}, "http://localhost/admin")

    def test_search_parser_extracts_result(self):
        html = """
        <div class="result">
          <div class="result__body">
            <a class="result__a" href="https://example.org/page">Example title</a>
            <div class="result__snippet">Useful public summary</div>
          </div>
        </div>
        """
        parser = SearchParser()
        parser.feed(html)
        self.assertEqual(len(parser.results), 1)
        self.assertEqual(parser.results[0]["title"], "Example title")
        self.assertEqual(parser.results[0]["snippet"], "Useful public summary")

    def test_text_parser_ignores_scripts(self):
        parser = _TextParser()
        parser.feed("<p>Visible text</p><script>secret()</script>")
        result = "".join(parser.parts)
        self.assertIn("Visible text", result)
        self.assertNotIn("secret", result)


if __name__ == "__main__":
    unittest.main()
