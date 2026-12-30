"""Common robustness: SystemEncoder NUL handling and silk any_to_mp3."""

import json
import os
import tempfile
from unittest import TestCase
from unittest.mock import patch

from common.encoder.encoder import SystemEncoder
from common.utils import common as common_utils


class SystemEncoderTests(TestCase):
    def test_literal_backslash_u0000_text_is_preserved(self):
        value = {"text": r"a\u0000b"}
        encoded = json.dumps(value, cls=SystemEncoder)
        self.assertEqual(json.loads(encoded), value)

    def test_actual_nul_characters_are_removed(self):
        value = {"text": "a\x00b", "items": ["x\x00y", {"k\x00ey": "v\x00"}]}
        encoded = json.dumps(value, cls=SystemEncoder)
        self.assertEqual(json.loads(encoded), {"text": "ab", "items": ["xy", {"key": "v"}]})


class AnyToMp3SilkTests(TestCase):
    def test_silk_branch_converts_via_wav_temp_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            silk_path = os.path.join(tmp, "voice.silk")
            mp3_path = os.path.join(tmp, "voice.mp3")
            with open(silk_path, "wb") as f:
                f.write(b"silk-data")

            def fake_sil_to_wav(source, target):
                with open(target, "wb") as f:
                    f.write(b"wav-data")

            class FakeSegment:
                def set_frame_rate(self, rate):
                    return self

                def export(self, target, format=None):
                    with open(target, "wb") as f:
                        f.write(b"mp3-data")

            def fake_from_file(path):
                # The old code passed the not-yet-created mp3 path here.
                assert os.path.exists(path), f"from_file got missing path: {path}"
                assert path != mp3_path
                return FakeSegment()

            with (
                patch.object(common_utils, "sil_to_wav", side_effect=fake_sil_to_wav),
                patch.object(common_utils.AudioSegment, "from_file", side_effect=fake_from_file),
            ):
                common_utils.any_to_mp3(silk_path, mp3_path)

            with open(mp3_path, "rb") as f:
                self.assertEqual(f.read(), b"mp3-data")
            with open(silk_path, "rb") as f:
                self.assertEqual(f.read(), b"silk-data")
