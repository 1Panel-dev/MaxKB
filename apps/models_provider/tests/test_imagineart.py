# coding=utf-8
"""ImagineArt provider contract tests.

All HTTP is mocked: these tests pin the submit/poll wire shape, they do
not run a live generation.
"""

import unittest
from unittest.mock import Mock, patch

CLIENT = "models_provider.impl.imagineart_model_provider.model.client"


def _response(status_code, body):
    response = Mock()
    response.status_code = status_code
    response.json.return_value = body
    response.text = str(body)
    return response


class ImagineArtClientTest(unittest.TestCase):
    def _client(self):
        from models_provider.impl.imagineart_model_provider.model.client import ImagineArtClient

        return ImagineArtClient("test-key")

    def test_image_submit_and_poll(self):
        posts, gets = [], []

        def fake_post(url, headers=None, json=None, timeout=None):
            posts.append((url, headers, json))
            return _response(202, {"status": "success", "data": {"id": "job-1", "status": "queued"}})

        statuses = iter(
            [
                _response(200, {"data": {"id": "job-1", "status": "running"}}),
                _response(
                    200,
                    {"data": {"id": "job-1", "status": "completed", "images": [{"url": "https://cdn.example/a.png"}]}},
                ),
            ]
        )

        def fake_get(url, headers=None, timeout=None, params=None):
            gets.append(url)
            return next(statuses)

        with patch(f"{CLIENT}.requests.post", side_effect=fake_post), patch(
            f"{CLIENT}.requests.get", side_effect=fake_get
        ), patch(f"{CLIENT}.time.sleep"):
            urls = self._client().generate(
                "image", "imagineart-2.0", {"prompt": "a cat", "aspect_ratio": "16:9"}, timeout_seconds=60
            )

        self.assertEqual(urls, ["https://cdn.example/a.png"])
        self.assertEqual(posts[0][0], "https://api.imagine.art/v1/image/generate")
        self.assertEqual(posts[0][1]["Authorization"], "Bearer test-key")
        self.assertEqual(
            posts[0][2], {"model": "imagineart-2.0", "input": {"prompt": "a cat", "aspect_ratio": "16:9"}}
        )
        self.assertEqual(gets, ["https://api.imagine.art/v1/generations/job-1/status"] * 2)

    def test_failed_job_raises_with_detail(self):
        with patch(
            f"{CLIENT}.requests.post",
            return_value=_response(202, {"data": {"id": "job-2", "status": "queued"}}),
        ), patch(
            f"{CLIENT}.requests.get",
            return_value=_response(200, {"data": {"status": "failed", "message": "prompt rejected"}}),
        ), patch(f"{CLIENT}.time.sleep"):
            with self.assertRaisesRegex(RuntimeError, "prompt rejected"):
                self._client().generate("video", "happy-wan", {"prompt": "x"}, timeout_seconds=60)

    def test_poll_timeout_raises(self):
        with patch(
            f"{CLIENT}.requests.post",
            return_value=_response(202, {"data": {"id": "job-3", "status": "queued"}}),
        ), patch(
            f"{CLIENT}.requests.get",
            return_value=_response(200, {"data": {"status": "running"}}),
        ), patch(f"{CLIENT}.time.sleep"):
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                self._client().generate("image", "imagineart-2.0", {"prompt": "x"}, timeout_seconds=0)

    def test_check_auth_rejects_invalid_key(self):
        with patch(f"{CLIENT}.requests.get", return_value=_response(401, {"message": "invalid key"})):
            with self.assertRaisesRegex(RuntimeError, "rejected the API key"):
                self._client().check_auth()


class ImagineArtClassifyTest(unittest.TestCase):
    def test_dynamic_item_types(self):
        from models_provider.base_model_provider import ModelTypeConst
        from models_provider.impl.imagineart_model_provider.imagineart_model_provider import (
            ImagineArtModelProvider,
        )

        provider = ImagineArtModelProvider()
        image = {"id": "imagineart-2.0", "type": "image", "inputs": [{"name": "prompt", "required": True}]}
        edit = {
            "id": "imagineart-2.0-edit",
            "type": "image",
            "inputs": [{"name": "prompt", "required": True}, {"name": "image_urls", "required": True}],
        }
        video = {"id": "happy-wan", "type": "video", "inputs": [{"name": "prompt", "required": True}]}
        frames = {
            "id": "happy-wan-frames",
            "type": "video",
            "inputs": [{"name": "image_url", "required": True}, {"name": "prompt", "required": True}],
        }
        self.assertIs(provider.classify_dynamic_item(image), ModelTypeConst.TTI)
        self.assertIsNone(provider.classify_dynamic_item(edit))
        self.assertIs(provider.classify_dynamic_item(video), ModelTypeConst.TTV)
        self.assertIs(provider.classify_dynamic_item(frames), ModelTypeConst.ITV)
