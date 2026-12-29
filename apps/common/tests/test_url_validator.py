from django.test import SimpleTestCase

from common.utils.url_validator import ALLOWED_DOWNLOAD_HOSTS, validate_trusted_url


class ValidateTrustedUrlTestCase(SimpleTestCase):
    def test_accepts_trusted_https_url(self):
        self.assertTrue(
            validate_trusted_url("https://apps-assets.fit2cloud.com/tool/icon.png", ALLOWED_DOWNLOAD_HOSTS)
        )
        # Hostname matching is case-insensitive.
        self.assertTrue(
            validate_trusted_url("https://APPS-ASSETS.FIT2CLOUD.COM/tool/icon.png", ALLOWED_DOWNLOAD_HOSTS)
        )

    def test_rejects_untrusted_or_unsafe_urls(self):
        cases = [
            "http://apps-assets.fit2cloud.com/tool/icon.png",
            "https://example.com/tool/icon.png",
            "https://user:pass@apps-assets.fit2cloud.com/tool/icon.png",
            "https://apps-assets.fit2cloud.com:443/tool/icon.png",
            "",
            None,
        ]
        for url in cases:
            with self.subTest(url=url):
                self.assertFalse(validate_trusted_url(url, ALLOWED_DOWNLOAD_HOSTS))

    def test_malformed_port_returns_false_instead_of_raising(self):
        # urllib raises ValueError when .port is accessed for these;
        # the validator must reject them, not propagate the exception.
        cases = [
            "https://apps-assets.fit2cloud.com:abc/tool/icon.png",
            "https://apps-assets.fit2cloud.com:99999/tool/icon.png",
        ]
        for url in cases:
            with self.subTest(url=url):
                self.assertFalse(validate_trusted_url(url, ALLOWED_DOWNLOAD_HOSTS))
