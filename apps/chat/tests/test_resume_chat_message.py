from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from django.utils.translation import gettext as _
from rest_framework.test import APIClient

from application.models import Application, ApplicationFolder, Chat, ChatRecord, ChatUserType, ExecuteType
from application.workflow.message_queue import InMemoryMessageQueue
from common.auth.constants.chat_permission_constants import ChatPermissionConstants
from common.auth.constants.permission_constants import PermissionConstants
from common.auth.struct.auth import Auth, Principal
from maxkb.const import CONFIG


class ResumeChatMessageTests(TestCase):
    client_class = APIClient

    @classmethod
    def setUpTestData(cls):
        folder = ApplicationFolder.objects.create(id="resume", name="Resume")
        cls.app = Application.objects.create(name="App", folder=folder)
        cls.other_app = Application.objects.create(name="Other", folder=folder)
        cls.user_id = str(uuid4())
        cls.chat = Chat.objects.create(
            application=cls.app,
            chat_user_id=cls.user_id,
            chat_user_type=ChatUserType.SYSTEM_USER,
            execute_type=ExecuteType.DEBUG,
        )
        cls.record = ChatRecord.objects.create(
            chat=cls.chat,
            index=1,
            messages=[{"id": "1", "content": "first"}, {"id": "2", "content": "second"}],
        )

    def setUp(self):
        self.queue = InMemoryMessageQueue()
        self.get_queue = self.enterContext(patch("chat.serializers.chat.get_message_queue", return_value=self.queue))
        self.workspace = f"{CONFIG.get_admin_path()}/api/workspace/default/application"
        self.path = f"/chat/{self.chat.id}/chat_record/{self.record.id}/resume_chat_message"
        self.url = f"{self.workspace}/{self.app.id}{self.path}"
        self.grant_read(self.app)

    def grant_read(self, app, user_id=None):
        permission = PermissionConstants.APPLICATION_READ.get_workspace_application_permission()(
            None, {"workspace_id": "default", "application_id": str(app.id)}
        )
        auth = Auth(set(), {permission.get_resource_permission_key(permission.resource_id): permission.bit()})
        self.client.force_authenticate(Principal(user_id or self.user_id, ChatUserType.SYSTEM_USER), auth)

    def assert_not_found(self, response):
        self.assertFalse(response.streaming)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"code": 500, "message": _("Chat record not found"), "data": None})
        self.get_queue.assert_not_called()

    def test_read_permission_on_another_app_cannot_resume_record(self):
        self.grant_read(self.other_app)
        self.assertEqual(self.client.post(self.url).status_code, 403)
        url = f"{self.workspace}/{self.other_app.id}{self.path}"
        self.assert_not_found(self.client.post(url, HTTP_LAST_EVENT_ID="0"))

    def test_viewer_cannot_replay_another_users_record_with_an_unrelated_chat_id(self):
        self.grant_read(self.other_app, user_id=str(uuid4()))
        url = f"{self.workspace}/{self.other_app.id}/chat/{uuid4()}/chat_record/{self.record.id}/resume_chat_message"
        self.assert_not_found(self.client.post(url))

    def test_wrong_chat_or_missing_record_is_rejected_before_queue_access(self):
        for wrong_id in (self.chat.id, self.record.id):
            with self.subTest(wrong_id=wrong_id):
                self.assert_not_found(self.client.post(self.url.replace(str(wrong_id), str(uuid4()))))

    def test_workspace_must_match_application(self):
        Application.objects.filter(pk=self.app.pk).update(workspace_id="other")
        self.assert_not_found(self.client.post(self.url))

    def test_another_users_running_record_is_rejected_before_queue_access(self):
        self.queue.produce(str(self.record.id), "running")
        self.grant_read(self.app, user_id=str(uuid4()))
        self.assert_not_found(self.client.post(self.url))

    def test_same_user_id_of_a_different_type_is_not_the_owner(self):
        Chat.objects.filter(pk=self.chat.pk).update(chat_user_type=ChatUserType.CHAT_USER)
        self.assert_not_found(self.client.post(self.url))

    def test_owner_resumes_saved_messages_after_last_event(self):
        response = self.client.post(self.url, HTTP_LAST_EVENT_ID="1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/event-stream;charset=utf-8")
        frames = list(response.streaming_content)
        self.assertEqual(len(frames), 2)
        self.assertTrue(frames[0].startswith(b"id: 2\n"))
        self.assertIn(b"second", frames[0])
        self.assertEqual(frames[1], b"data: [DONE]\n\n")

    def test_messages_saved_while_checking_queue_status_are_included(self):
        def finish(record_id):
            ChatRecord.objects.filter(pk=record_id).update(messages=[{"id": "3", "content": "finished"}])
            return True

        self.queue.produce(str(self.record.id), "running")
        with patch.object(self.queue, "is_done", side_effect=finish):
            response = self.client.post(self.url)
        self.assertIn(b"finished", b"".join(response.streaming_content))

    def test_owner_resumes_running_queue_after_last_event(self):
        record_id = str(self.record.id)
        self.queue.produce(record_id, "first")
        self.queue.produce(record_id, "second")
        first, second = self.queue.get_messages(record_id)
        response = self.client.post(self.url, HTTP_LAST_EVENT_ID=first["id"])
        self.queue.produce_done(record_id)
        self.assertEqual(
            list(response.streaming_content),
            [f"id: {second['id']}\ndata: second\n\n".encode(), b"data: [DONE]\n\n"],
        )

    def test_chat_endpoint_keeps_current_user_scope(self):
        self.chat.chat_user_type = ChatUserType.CHAT_USER
        self.chat.execute_type = ExecuteType.CHAT
        self.chat.save()
        url = f"{CONFIG.get_chat_path()}/api/v3/application/{self.app.id}{self.path}"
        permission = ChatPermissionConstants.CHAT_USER_LOCAL.get_permission()(
            None, {"application_id": str(self.app.id)}
        )
        auth = Auth(set(), {permission.get_resource_permission_key(permission.resource_id): permission.bit()})
        self.client.force_authenticate(Principal(str(uuid4()), ChatUserType.CHAT_USER), auth)
        response = self.client.post(url)
        self.assertFalse(response.streaming)
        self.assertEqual(response.json()["message"], _("Conversation does not exist"))
        self.get_queue.assert_not_called()

        self.client.force_authenticate(Principal(self.user_id, ChatUserType.CHAT_USER), auth)
        frames = list(self.client.post(url).streaming_content)
        self.assertEqual(len(frames), 3)
        self.assertEqual(frames[-1], b"data: [DONE]\n\n")
