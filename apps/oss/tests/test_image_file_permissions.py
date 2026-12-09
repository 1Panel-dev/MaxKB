from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings
from PIL import Image
from rest_framework.test import APIRequestFactory

from common.auth.constants.permission_constants import PermissionConstants
from common.constants.authentication_type import AuthenticationType
from common.exception.app_exception import AppUnauthorizedFailed, NotFound404
from knowledge.models import (
    Document,
    DocumentResourceType,
    File,
    FileSourceType,
    Knowledge,
    KnowledgeFolder,
    KnowledgeScope,
    Paragraph,
)
from oss.serializers.file import FileSerializer, _auth_system
from oss.views.file import FileRetrievalView
from system_manage.models import WorkspaceUserResourcePermission
from users.models import User


class ImageFilePermissionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(username="image-file-reader", password="!", role="USER")
        folder = KnowledgeFolder.objects.create(id="image-workspace", name="Images", workspace_id="image-workspace")
        self.knowledge = Knowledge.objects.create(
            name="Image permissions", workspace_id=folder.workspace_id, folder=folder
        )
        self.document = Document.objects.create(
            knowledge=self.knowledge, name="image.png", char_length=0, resource_type=DocumentResourceType.IMAGE
        )
        self.paragraph = Paragraph.objects.create(knowledge=self.knowledge, document=self.document, content="image")
        self.auth = SimpleNamespace(
            roles={"EXTENDS_WORKSPACE_MANAGE:w:image-workspace"},
            permissions={
                "KNOWLEDGE_WORKSPACE_MANAGE:w:image-workspace": PermissionConstants.KNOWLEDGE_IMAGE_READ.value.bit(),
            },
        )
        self.enterContext(patch("oss.serializers.file.get_auth", return_value=self.auth))
        self.file = File(source_type=FileSourceType.DOCUMENT, source_id=str(self.document.id), file_name="image.png")

    def test_image_reader_can_read_thumbnail_and_image_paragraph_files(self):
        for file in (self.file, File(source_type=FileSourceType.PARAGRAPH, source_id=str(self.paragraph.id))):
            with self.subTest(source_type=file.source_type):
                _auth_system(file, str(self.user.id))

    def test_original_http_response_returns_image_content(self):
        # Store only metadata; isolate object storage while keeping HTTP and permission evaluation real.
        File.objects.bulk_create([self.file])
        request = APIRequestFactory().get(f"/oss/file/{self.file.id}")
        request.COOKIES["mk_file_auth"] = "test-file-session"
        with (
            patch("oss.serializers.file.CONFIG.get", return_value="1"),
            patch(
                "oss.serializers.file.parse_file_token",
                return_value=SimpleNamespace(type=AuthenticationType.SYSTEM_USER, id=str(self.user.id)),
            ),
            patch.object(File, "get_bytes", return_value=b"\x89PNG\r\n\x1a\n") as read_bytes,
        ):
            response = FileRetrievalView.as_view()(request, file_id=str(self.file.id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertEqual(response.content, b"\x89PNG\r\n\x1a\n")
        read_bytes.assert_called_once()

    def test_image_permission_from_another_workspace_is_denied(self):
        self.auth.roles = {"EXTENDS_WORKSPACE_MANAGE:w:other-workspace"}
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.file, str(self.user.id))

    def test_image_permission_does_not_grant_document_file_reads(self):
        self.document.resource_type = DocumentResourceType.DOCUMENT
        self.document.save(update_fields=["resource_type"])
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.file, str(self.user.id))

    def test_image_permission_does_not_grant_file_deletion(self):
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.file, str(self.user.id), allow_content_read=False)

    @override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
    def test_shared_image_reader_can_view_thumbnail_and_original(self):
        self.knowledge.scope = KnowledgeScope.SHARED
        self.knowledge.workspace_id = "None"
        self.knowledge.save(update_fields=["scope", "workspace_id"])
        self.document.meta = {"source_file_id": str(self.file.id)}
        self.document.save(update_fields=["meta"])
        File.objects.bulk_create([self.file])
        self.auth.roles = {"EXTENDS_ADMIN"}
        self.auth.permissions = {"SYSTEM_SHARED_KNOWLEDGE": PermissionConstants.SHARED_KNOWLEDGE_IMAGE_READ.value.bit()}
        self.enterContext(patch("oss.serializers.file.CONFIG.get", return_value="1"))
        self.enterContext(
            patch(
                "oss.serializers.file.parse_file_token",
                return_value=SimpleNamespace(type=AuthenticationType.SYSTEM_USER, id=str(self.user.id)),
            )
        )
        source = BytesIO()
        Image.new("RGB", (128, 64)).save(source, "PNG")
        self.enterContext(patch.object(File, "get_bytes", return_value=source.getvalue()))
        for params, expected_size in (({"variant": "thumbnail", "v": "0"}, (64, 32)), ({}, (128, 64))):
            with self.subTest(params=params):
                request = APIRequestFactory().get(f"/oss/file/{self.file.id}", params)
                request.COOKIES["mk_file_auth"] = "file-session"
                response = FileRetrievalView.as_view()(request, file_id=str(self.file.id))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response["Content-Type"], "image/png")
                with Image.open(BytesIO(response.content)) as image:
                    self.assertEqual(image.size, expected_size)

    def test_shared_image_read_requires_the_shared_image_source(self):
        self.auth.roles = {"EXTENDS_ADMIN"}
        self.auth.permissions = {"SYSTEM_SHARED_KNOWLEDGE": PermissionConstants.SHARED_KNOWLEDGE_IMAGE_READ.value.bit()}
        self.document.meta = {"source_file_id": str(self.file.id)}
        self.document.save(update_fields=["meta"])
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.file, self.user.id)

        self.knowledge.scope = KnowledgeScope.SHARED
        self.knowledge.save(update_fields=["scope"])
        for permission in (
            PermissionConstants.SHARED_KNOWLEDGE_DOCUMENT_READ,
            PermissionConstants.RESOURCE_KNOWLEDGE_IMAGE_READ,
        ):
            with self.subTest(permission=permission.name), self.assertRaises(AppUnauthorizedFailed):
                self.auth.permissions = {permission.value.get_resource_permission_key(None): permission.value.bit()}
                _auth_system(self.file, self.user.id)
        self.auth.permissions = {"SYSTEM_SHARED_KNOWLEDGE": PermissionConstants.SHARED_KNOWLEDGE_IMAGE_READ.value.bit()}
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.file, self.user.id, allow_content_read=False)
        other = File(file_name="other.png", source_type=FileSourceType.DOCUMENT, source_id=str(self.document.id))
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(other, self.user.id)
        self.document.resource_type = DocumentResourceType.DOCUMENT
        self.document.save(update_fields=["resource_type"])
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.file, self.user.id)

    def test_custom_user_requires_matching_knowledge_role_grant(self):
        self.auth.roles = {"EXTENDS_USER:w:image-workspace"}
        self.auth.permissions = {"KNOWLEDGE:w:image-workspace": PermissionConstants.KNOWLEDGE_IMAGE_READ.value.bit()}
        with self.assertRaises(AppUnauthorizedFailed):
            _auth_system(self.file, str(self.user.id))
        WorkspaceUserResourcePermission.objects.create(
            workspace_id=self.knowledge.workspace_id,
            user_id=self.user.id,
            target=self.knowledge.id,
            auth_target_type="KNOWLEDGE",
            permission_list=["ROLE"],
        )
        _auth_system(self.file, str(self.user.id))


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class ImageThumbnailTests(SimpleTestCase):
    def setUp(self):
        self.file = File(file_name="image.png", source_type=FileSourceType.DOCUMENT, sha256_hash="first")
        query = self.enterContext(patch("oss.serializers.file.QuerySet"))
        query.return_value.filter.return_value.first.return_value = self.file
        self.authorize = self.enterContext(patch("oss.serializers.file.auth"))
        self.read_bytes = self.enterContext(patch.object(File, "get_bytes"))

    def get_thumbnail(self):
        request = APIRequestFactory().get(f"/oss/file/{self.file.id}", {"variant": "thumbnail"})
        request.COOKIES["mk_file_auth"] = "test-file-session"
        return FileRetrievalView.as_view()(request, file_id=str(self.file.id))

    def test_large_transparent_image_is_resized_and_reused_until_source_changes(self):
        source = BytesIO()
        Image.new("RGBA", (4096, 2048), (1, 2, 3, 80)).save(source, "PNG")
        self.read_bytes.return_value = source.getvalue()
        response = self.get_thumbnail()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertLess(len(response.content), len(source.getvalue()))
        with Image.open(BytesIO(response.content)) as image:
            self.assertEqual(image.size, (64, 32))
            self.assertEqual(image.getpixel((0, 0))[3], 80)
        self.assertEqual(self.get_thumbnail().content, response.content)
        self.read_bytes.assert_called_once()
        self.assertEqual(self.authorize.call_count, 2)
        self.authorize.assert_called_with(self.file, "test-file-session")

        replacement = BytesIO()
        Image.new("RGB", (80, 160)).save(replacement, "JPEG")
        self.file.sha256_hash = "second"
        self.read_bytes.return_value = replacement.getvalue()
        with Image.open(BytesIO(self.get_thumbnail().content)) as image:
            self.assertEqual(image.size, (32, 64))

        self.authorize.side_effect = AppUnauthorizedFailed(403, "denied")
        with self.assertRaises(AppUnauthorizedFailed):
            FileSerializer.Operate(data={"id": self.file.id}).get(thumbnail=True)
        self.assertEqual(self.read_bytes.call_count, 2)

    def test_invalid_image_does_not_return_original_bytes_as_a_thumbnail(self):
        self.read_bytes.return_value = b"invalid image"
        with self.assertRaises(NotFound404):
            FileSerializer.Operate(data={"id": self.file.id}).get(thumbnail=True)

    def test_stored_jpeg_with_misspelled_extension_has_a_thumbnail(self):
        self.file.file_name = "photo.ipg"
        source = BytesIO()
        Image.new("RGB", (160, 80)).save(source, "JPEG")
        self.read_bytes.return_value = source.getvalue()

        response = self.get_thumbnail()

        self.assertEqual(response.status_code, 200)
        with Image.open(BytesIO(response.content)) as image:
            self.assertEqual((image.format, image.size), ("PNG", (64, 32)))
