import base64

from django.test import SimpleTestCase

from common.utils.rsa_util import generate, rsa_long_decrypt, rsa_long_encrypt


class RsaLongEncryptTestCase(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        key_pair = generate()
        cls.public_key = key_pair["key"].decode()
        cls.private_key = key_pair["value"].decode()

    def round_trip(self, message):
        encrypted = rsa_long_encrypt(message, public_key=self.public_key)
        return rsa_long_decrypt(encrypted, pri_key=self.private_key)

    def test_round_trips_non_ascii_text_longer_than_one_rsa_block(self):
        cases = [
            "密" * 100,
            "这是一个包含中文的较长凭证说明。" * 30,
            "emoji 🔐 and 中文 mixed " * 40,
            "a" * 1000,
            "",
            "short",
        ]
        for message in cases:
            with self.subTest(message=message[:20]):
                self.assertEqual(self.round_trip(message), message)

    def test_ascii_segmentation_is_unchanged(self):
        encrypted = rsa_long_encrypt("a" * 401, public_key=self.public_key)
        self.assertEqual(len(base64.b64decode(encrypted)), 3 * 256)
