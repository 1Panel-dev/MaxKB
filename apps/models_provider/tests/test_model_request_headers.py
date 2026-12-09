import httpx
from django.test import SimpleTestCase

from models_provider.impl.base_chat_open_ai import BaseChatOpenAI


class ModelRequestHeadersTests(SimpleTestCase):
    def test_openai_compatible_request_sends_maxkb_user_agent(self):
        seen_user_agent = None

        def handle_request(request):
            nonlocal seen_user_agent
            seen_user_agent = request.headers.get("User-Agent")
            return httpx.Response(
                200,
                json={
                    "id": "chatcmpl-test",
                    "object": "chat.completion",
                    "created": 0,
                    "model": "test-model",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": "ok"},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                },
            )

        with httpx.Client(transport=httpx.MockTransport(handle_request)) as http_client:
            model = BaseChatOpenAI(
                model="test-model",
                api_key="test-key",
                base_url="https://model.example/v1",
                http_client=http_client,
                max_retries=0,
            )
            model.invoke("hello")

        self.assertEqual("MaxKB/2.0.0", seen_user_agent)
