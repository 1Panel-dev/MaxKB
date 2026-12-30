"""Trusted download/callback URL validation (SSRF guard)."""

from django.test import SimpleTestCase

from common.utils.url_validator import ALLOWED_CALLBACK_HOSTS, ALLOWED_DOWNLOAD_HOSTS, validate_trusted_url


class ValidateTrustedUrlTests(SimpleTestCase):
    def test_allowed_https_host_is_accepted(self):
        self.assertTrue(validate_trusted_url("https://apps-assets.fit2cloud.com/a.zip", ALLOWED_DOWNLOAD_HOSTS))
        self.assertTrue(validate_trusted_url("https://apps.fit2cloud.com/callback", ALLOWED_CALLBACK_HOSTS))

    def test_invalid_port_is_rejected_not_raised(self):
        # urlparse defers port validation to the .port property, which raises
        # ValueError for non-numeric / out-of-range ports. The validator must
        # reject such URLs (False) so callers raise their friendly
        # "Illegal download url" error instead of an unhandled 500.
        for url in (
            "https://apps-assets.fit2cloud.com:99999/a.zip",
            "https://apps-assets.fit2cloud.com:abc/a.zip",
            "https://apps.fit2cloud.com:99999/callback",
        ):
            hosts = ALLOWED_CALLBACK_HOSTS if "apps.fit2cloud" in url else ALLOWED_DOWNLOAD_HOSTS
            self.assertFalse(validate_trusted_url(url, hosts), url)

    def test_explicit_port_and_other_hosts_are_rejected(self):
        self.assertFalse(validate_trusted_url("https://apps-assets.fit2cloud.com:443/a.zip", ALLOWED_DOWNLOAD_HOSTS))
        self.assertFalse(validate_trusted_url("https://evil.example.com/a.zip", ALLOWED_DOWNLOAD_HOSTS))
        self.assertFalse(validate_trusted_url("http://apps-assets.fit2cloud.com/a.zip", ALLOWED_DOWNLOAD_HOSTS))
        self.assertFalse(validate_trusted_url("https://user@apps-assets.fit2cloud.com/a.zip", ALLOWED_DOWNLOAD_HOSTS))
