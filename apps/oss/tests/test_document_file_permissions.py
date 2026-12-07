from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIRequestFactory

from common.auth.constants.permission_constants import PermissionConstants
from common.constants.authentication_type import AuthenticationType
from common.exception.app_exception import AppUnauthorizedFailed
from knowledge.models import (
    Document,
    DocumentResourceType,
    File,
    FileSourceType,
    Knowledge,
    KnowledgeFolder,
    KnowledgeScope,
    Paragraph,
    ParagraphAsset,
)
from oss.serializers.file import _auth_system
from oss.views.file import FileRetrievalView
from system_manage.models import WorkspaceUserResourcePermission
from users.models import User


class DocumentFilePermissionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(username="document-file-reader", password="!", role="USER")
        self.knowledge = Knowledge.objects.create(name="Document permissions", workspace_id="document-workspace")
        self.document = Document.objects.create(knowledge=self.knowledge, name="with-images.docx", char_length=0)
        self.paragraph = Paragraph.objects.create(knowledge=self.knowledge, document=self.document, content="image")
        self.auth = SimpleNamespace(
            roles={"EXTENDS_WORKSPACE_MANAGE:w:document-workspace"},
            permissions={
                "KNOWLEDGE_WORKSPACE_MANAGE:w:document-workspace": PermissionConstants.KNOWLEDGE_DOCUMENT_READ.value.bit(),
            },
        )
        self.enterContext(patch("oss.serializers.file.get_auth", return_value=self.auth))

    def files(self):
        return [
            File(source_type=source_type, source_id=str(source_id))
            for source_type, source_id in (
                (FileSourceType.KNOWLEDGE, self.knowledge.id),
                (FileSourceType.DOCUMENT, self.document.id),
                (FileSourceType.PARAGRAPH, self.paragraph.id),
            )
        ]

    def test_inherited_manager_can_read_preview_source_and_inline_images(self):
        for file in self.files():
            with self.subTest(source_type=file.source_type):
                _auth_system(file, str(self.user.id))

    def test_document_read_in_another_workspace_does_not_grant_access(self):
        self.auth.roles = {"EXTENDS_WORKSPACE_MANAGE:w:another-workspace"}
        for file in self.files():
            with self.subTest(source_type=file.source_type), self.assertRaises(AppUnauthorizedFailed):
                _auth_system(file, str(self.user.id))

    def test_document_reader_does_not_gain_standalone_image_access(self):
        self.document.resource_type = DocumentResourceType.IMAGE
        self.document.save(update_fields=["resource_type"])
        for file in self.files()[1:]:
            with self.subTest(source_type=file.source_type), self.assertRaises(AppUnauthorizedFailed):
                _auth_system(file, str(self.user.id))

    def test_content_read_permission_does_not_expand_file_delete_permission(self):
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.files()[1], str(self.user.id), allow_content_read=False)

    def test_custom_user_needs_role_grant_for_the_target_knowledge(self):
        self.auth.roles = {"EXTENDS_USER:w:document-workspace"}
        self.auth.permissions = {
            "KNOWLEDGE:w:document-workspace": PermissionConstants.KNOWLEDGE_DOCUMENT_READ.value.bit()
        }
        file = self.files()[-1]
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(file, str(self.user.id))
        WorkspaceUserResourcePermission.objects.create(
            workspace_id=self.knowledge.workspace_id,
            user_id=self.user.id,
            target=self.knowledge.id,
            auth_target_type="KNOWLEDGE",
            permission_list=["ROLE"],
        )
        _auth_system(file, str(self.user.id))

    def test_document_create_permission_alone_does_not_allow_read(self):
        self.auth.permissions = {
            "KNOWLEDGE_WORKSPACE_MANAGE:w:document-workspace": PermissionConstants.KNOWLEDGE_DOCUMENT_CREATE.value.bit()
        }
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.files()[1], str(self.user.id))


class SharedDocumentImagePermissionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(username="shared-document-reader", password="!", role="USER")
        folder = KnowledgeFolder.objects.create(id="shared-files", name="Shared", workspace_id="None")
        self.knowledge = Knowledge.objects.create(
            name="Shared", scope=KnowledgeScope.SHARED, workspace_id="None", folder=folder
        )
        self.document = Document.objects.create(knowledge=self.knowledge, name="cats.docx", char_length=0)
        self.image = File(file_name="cat.png", source_type=FileSourceType.KNOWLEDGE, source_id=str(self.knowledge.id))
        self.paragraph = Paragraph.objects.create(
            knowledge=self.knowledge, document=self.document, content=f"![cat](./oss/file/{self.image.id})"
        )
        File.objects.bulk_create([self.image])
        self.auth = SimpleNamespace(
            roles={"EXTENDS_ADMIN"},
            permissions={"SYSTEM_SHARED_KNOWLEDGE": PermissionConstants.SHARED_KNOWLEDGE_DOCUMENT_READ.value.bit()},
        )
        self.enterContext(patch("oss.serializers.file.get_auth", return_value=self.auth))

    def test_image_request_returns_embedded_image_for_each_stored_owner(self):
        request = APIRequestFactory().get(f"/oss/file/{self.image.id}")
        request.COOKIES["mk_file_auth"] = "file-session"
        self.enterContext(patch("oss.serializers.file.CONFIG.get", return_value="1"))
        self.enterContext(
            patch(
                "oss.serializers.file.parse_file_token",
                return_value=SimpleNamespace(type=AuthenticationType.SYSTEM_USER, id=str(self.user.id)),
            )
        )
        self.enterContext(patch.object(File, "get_bytes", return_value=b"image bytes"))
        for source_type, owner in (
            (FileSourceType.KNOWLEDGE, self.knowledge),
            (FileSourceType.DOCUMENT, self.document),
            (FileSourceType.PARAGRAPH, self.paragraph),
        ):
            with self.subTest(source_type=source_type):
                File.objects.filter(pk=self.image.id).update(source_type=source_type, source_id=str(owner.id))
                response = FileRetrievalView.as_view()(request, file_id=str(self.image.id))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response["Content-Type"], "image/png")
                self.assertEqual(response.content, b"image bytes")

    def test_list_permission_does_not_grant_document_images(self):
        self.auth.permissions = {"SYSTEM_SHARED_KNOWLEDGE": PermissionConstants.SHARED_KNOWLEDGE_READ.value.bit()}
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.image, self.user.id)

    def test_registered_image_can_be_read_without_markdown_or_a_recognized_extension(self):
        self.image.file_name = "cat.ipg"
        self.paragraph.content = "A cat"
        self.paragraph.save(update_fields=["content"])
        ParagraphAsset.objects.create(
            knowledge=self.knowledge, document=self.document, paragraph=self.paragraph, file=self.image
        )
        _auth_system(self.image, self.user.id)

    def test_image_used_as_document_source_still_requires_download_permission(self):
        self.image.source_type = FileSourceType.DOCUMENT
        self.image.source_id = str(self.document.id)
        self.document.meta = {"source_file_id": str(self.image.id)}
        self.document.save(update_fields=["meta"])
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.image, self.user.id)

    def test_shared_document_permission_does_not_grant_workspace_images(self):
        self.knowledge.scope = KnowledgeScope.WORKSPACE
        self.knowledge.save(update_fields=["scope"])
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.image, self.user.id)

    def test_standalone_image_is_outside_document_read_permission(self):
        self.document.resource_type = DocumentResourceType.IMAGE
        self.document.save(update_fields=["resource_type"])
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.image, self.user.id)

    def test_document_read_does_not_grant_unreferenced_files_or_deletion(self):
        for file_name in ("cats.docx", "unused.png"):
            file = File(file_name=file_name, source_type=FileSourceType.DOCUMENT, source_id=str(self.document.id))
            with self.subTest(file_name=file_name), self.assertRaises(AppUnauthorizedFailed):
                _auth_system(file, self.user.id)
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.image, self.user.id, allow_content_read=False)
