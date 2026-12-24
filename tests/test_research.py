import unittest
from unittest.mock import patch
from moneyagent.research import _validate_public_url, SearchParser, _TextParser, _SafeRedirectHandler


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
