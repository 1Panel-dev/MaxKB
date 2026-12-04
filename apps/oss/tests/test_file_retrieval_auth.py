from unittest.mock import patch

from django.http import HttpResponse
from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory

from oss.views import FileRetrievalView
from oss.views.file import FILE_AUTH_COOKIE


class FileRetrievalAuthTestCase(SimpleTestCase):
    """文件读取接口的凭证来源：请求头优先，cookie 兜底。"""

    def setUp(self):
        self.factory = APIRequestFactory()

    def retrieve(self, request):
        with patch("oss.views.file.FileSerializer.Operate") as operate:
            operate.return_value.get.return_value = HttpResponse()
            FileRetrievalView.as_view()(request, file_id="file-id")
        return operate.return_value.get.call_args.kwargs["mk_file_auth"]

    def test_bearer_header_is_used_when_cookie_is_missing(self):
        request = self.factory.get("/chat/oss/file/file-id", HTTP_AUTHORIZATION="Bearer header-token")

        self.assertEqual(self.retrieve(request), "header-token")

    def test_bearer_header_takes_precedence_over_cookie(self):
        self.factory.cookies[FILE_AUTH_COOKIE] = "cookie-token"
        request = self.factory.get("/chat/oss/file/file-id", HTTP_AUTHORIZATION="bearer header-token")

        self.assertEqual(self.retrieve(request), "header-token")

    def test_cookie_is_used_without_bearer_header(self):
        self.factory.cookies[FILE_AUTH_COOKIE] = "cookie-token"
        request = self.factory.get("/chat/oss/file/file-id")

        self.assertEqual(self.retrieve(request), "cookie-token")

    def test_other_authorization_schemes_fall_back_to_cookie(self):
        self.factory.cookies[FILE_AUTH_COOKIE] = "cookie-token"
        for authorization in ("Basic dXNlcjpwYXNz", "Bearer ", "Bearer"):
            with self.subTest(authorization=authorization):
                request = self.factory.get("/chat/oss/file/file-id", HTTP_AUTHORIZATION=authorization)

                self.assertEqual(self.retrieve(request), "cookie-token")

    def test_missing_credentials_pass_none(self):
        request = self.factory.get("/chat/oss/file/file-id")

        self.assertIsNone(self.retrieve(request))
