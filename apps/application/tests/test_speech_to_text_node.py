from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from application.workflow.common import AsyncRunner
from application.workflow.nodes.speech_to_text_node.speech_to_text_node import SpeechToTextNode

AUDIO_URL = "https://cdn.example.com/audio.mp3"


class _UrlSpeechToText:
    def speech_to_text(self, audio_file):
        return "online audio transcript" if audio_file == AUDIO_URL else "unexpected audio input"


class SpeechToTextNodeTests(SimpleTestCase):
    @patch(
        "application.workflow.nodes.speech_to_text_node.speech_to_text_node.get_model_instance_by_model_workspace_id"
    )
    def test_online_audio_url_is_passed_to_model(self, get_model):
        get_model.return_value = _UrlSpeechToText()
        node = SpeechToTextNode.__new__(SpeechToTextNode)
        node.node = SimpleNamespace(id="stt", properties={"stepName": "Speech to text"})
        node.parameters = {
            "stt_model_id": "model-id",
            "stt_model_id_type": "custom",
            "audio_list": ["start-node", "question"],
        }
        node.workflow_manage = MagicMock()
        node.workflow_manage.get_reference_field.return_value = AUDIO_URL
        node.workflow_manage.get_parameters.return_value = {"workspace_id": "workspace-id"}
        node.async_runner = AsyncRunner()
        node.data = {}
        node._check_cancelled = MagicMock()
        node.write = MagicMock()

        node.execute()

        self.assertEqual(node.data["audio_list"], [AUDIO_URL])
        self.assertEqual(node.data["answer"], "online audio transcript")
