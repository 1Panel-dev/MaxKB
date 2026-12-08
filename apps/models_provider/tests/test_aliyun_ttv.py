import unittest
from types import SimpleNamespace
from unittest.mock import call, patch

from django.conf import settings


class AliyunBaiLianTtvTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not settings.configured:
            settings.configure(USE_I18N=False)

    def test_happyhorse_image_to_video_uses_media_payload(self):
        from models_provider.impl.aliyun_bai_lian_model_provider.model.ttv import GenerationVideoModel

        model = GenerationVideoModel(
            api_key="test-key",
            api_base="https://dashscope.aliyuncs.com/api/v1",
            model_name="happyhorse-1.1-i2v",
            params={},
        )
        submitted = SimpleNamespace(
            status_code=200,
            output=SimpleNamespace(task_id="task-1", task_status="PENDING"),
        )
        fetched = SimpleNamespace(status_code=200, output=SimpleNamespace(task_status="PENDING"))
        completed = SimpleNamespace(
            status_code=200,
            output=SimpleNamespace(task_status="SUCCEEDED", video_url="https://example.com/video.mp4"),
        )

        with (
            patch(
                "models_provider.impl.aliyun_bai_lian_model_provider.model.ttv.VideoSynthesis.async_call",
                return_value=submitted,
            ) as async_call,
            patch(
                "models_provider.impl.aliyun_bai_lian_model_provider.model.ttv.VideoSynthesis.fetch",
                return_value=fetched,
            ),
            patch(
                "models_provider.impl.aliyun_bai_lian_model_provider.model.ttv.VideoSynthesis.wait",
                return_value=completed,
            ),
        ):
            model.generate_video(
                "animate the image",
                negative_prompt="blur",
                first_frame_url="https://example.com/first.png",
            )

        async_call.assert_called_once_with(
            api_key="test-key",
            model="happyhorse-1.1-i2v",
            prompt="animate the image",
            media=[{"type": "first_frame", "url": "https://example.com/first.png"}],
            negative_prompt="blur",
        )

    def test_task_status_logging_uses_prepared_messages(self):
        from models_provider.impl.aliyun_bai_lian_model_provider.model.ttv import GenerationVideoModel

        model = GenerationVideoModel(
            api_key="[API_KEY]",
            api_base="https://dashscope.aliyuncs.com/api/v1",
            model_name="happyhorse-1.1-i2v",
            params={},
        )
        submitted = SimpleNamespace(
            status_code=200,
            output=SimpleNamespace(task_id="task-1", task_status="PENDING"),
        )
        fetched = SimpleNamespace(status_code=200, output=SimpleNamespace(task_status="PENDING"))
        completed = SimpleNamespace(
            status_code=200,
            output=SimpleNamespace(task_status="SUCCEEDED", video_url="https://example.com/video.mp4"),
        )

        with (
            patch(
                "models_provider.impl.aliyun_bai_lian_model_provider.model.ttv.VideoSynthesis.async_call",
                return_value=submitted,
            ),
            patch(
                "models_provider.impl.aliyun_bai_lian_model_provider.model.ttv.VideoSynthesis.fetch",
                return_value=fetched,
            ),
            patch(
                "models_provider.impl.aliyun_bai_lian_model_provider.model.ttv.VideoSynthesis.wait",
                return_value=completed,
            ),
            patch("models_provider.impl.aliyun_bai_lian_model_provider.model.ttv.maxkb_logger.info") as logger_info,
        ):
            model.generate_video("animate the image")

        self.assertEqual(
            logger_info.call_args_list,
            [
                call("task_id: task-1"),
                call("当前任务状态: PENDING"),
                call("视频生成完成！视频 URL: https://example.com/video.mp4"),
            ],
        )
