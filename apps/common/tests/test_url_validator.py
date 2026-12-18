from common.utils.url_validator import ALLOWED_DOWNLOAD_HOSTS, validate_trusted_url
from django.test import SimpleTestCase


class ValidateTrustedUrlTests(SimpleTestCase):
    def test_allowlisted_https_url_is_trusted(self):
        self.assertTrue(validate_trusted_url("https://apps-assets.fit2cloud.com/tool.zip", ALLOWED_DOWNLOAD_HOSTS))

    def test_explicit_port_is_rejected(self):
        self.assertFalse(validate_trusted_url("https://apps-assets.fit2cloud.com:443/tool.zip", ALLOWED_DOWNLOAD_HOSTS))

    def test_out_of_range_port_is_rejected_instead_of_raising(self):
        self.assertFalse(
            validate_trusted_url("https://apps-assets.fit2cloud.com:99999/tool.zip", ALLOWED_DOWNLOAD_HOSTS)
        )

    def test_non_numeric_port_is_rejected_instead_of_raising(self):
        self.assertFalse(validate_trusted_url("https://apps-assets.fit2cloud.com:abc/tool.zip", ALLOWED_DOWNLOAD_HOSTS))
