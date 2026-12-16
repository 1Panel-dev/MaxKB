from unittest.mock import MagicMock, patch

import uuid_utils.compat as uuid
from django.http import HttpResponse, StreamingHttpResponse
from django.test import RequestFactory, SimpleTestCase

from common.middleware.gzip import GZipMiddleware
from knowledge.models import File
from oss.serializers.file import RANGE_NOT_SATISFIABLE, FileSerializer, parse_byte_range

CONTENT = bytes(range(256)) * 4


class SeaweedFile:
    """SeaweedFS 文件：按范围读取存储，不应读出完整内容。"""

    storage_type = "seaweedfs"

    def __init__(self, file_name, content=CONTENT):
        self.file_name = file_name
        self.content = content
        self.stream_calls = []

    def get_stored_size(self):
        return len(self.content)

    def get_bytes(self):
        raise AssertionError("SeaweedFS 文件不应整体读取")

    def get_bytes_stream(self, start=0, end=None):
        self.stream_calls.append((start, end))
        yield self.content[start:end]


class PgFile:
    """旧的 pg 大对象可能被压缩，只能读出完整内容后切片。"""

    storage_type = "pg"

    def __init__(self, file_name, content=CONTENT):
        self.file_name = file_name
        self.content = content

    def get_stored_size(self):
        return None

    def get_bytes(self):
        return self.content

    def get_bytes_stream(self, start=0, end=None):
        raise AssertionError("pg 文件不应按偏移读取")


def fetch(file, http_range=""):
    with patch("oss.serializers.file.QuerySet") as query_set:
        query_set.return_value.filter.return_value.first.return_value = file
        return FileSerializer.Operate(data={"id": str(uuid.uuid7()), "http_range": http_range}).get(
            with_file_auth=False
        )


def body(response):
    if isinstance(response, StreamingHttpResponse):
        return b"".join(response.streaming_content)
    return response.content


class ParseByteRangeTestCase(SimpleTestCase):
    def test_single_ranges(self):
        cases = {
            "bytes=0-99": (0, 99),
            "bytes=100-": (100, 999),
            "bytes=900-5000": (900, 999),
            "bytes=-100": (900, 999),
            "bytes=-5000": (0, 999),
        }
        for http_range, expected in cases.items():
            with self.subTest(http_range=http_range):
                self.assertEqual(parse_byte_range(http_range, 1000), expected)

    def test_unsupported_ranges_fall_back_to_full_content(self):
        for http_range in ("", None, "bytes=", "bytes=-", "bytes=0-1,5-6", "items=0-1", "bytes=10-5"):
            with self.subTest(http_range=http_range):
                self.assertIsNone(parse_byte_range(http_range, 1000))

    def test_unsatisfiable_ranges(self):
        for http_range, file_size in (("bytes=1000-", 1000), ("bytes=-0", 1000), ("bytes=0-", 0)):
            with self.subTest(http_range=http_range, file_size=file_size):
                self.assertEqual(parse_byte_range(http_range, file_size), RANGE_NOT_SATISFIABLE)


class FileRangeResponseTestCase(SimpleTestCase):
    def test_video_range_reads_only_requested_bytes_from_storage(self):
        file = SeaweedFile("demo.mp4")

        response = fetch(file, "bytes=100-199")

        self.assertEqual(response.status_code, 206)
        self.assertEqual(response["Content-Type"], "video/mp4")
        self.assertEqual(response["Content-Range"], "bytes 100-199/1024")
        self.assertEqual(response["Content-Length"], "100")
        self.assertEqual(response["Accept-Ranges"], "bytes")
        self.assertEqual(body(response), CONTENT[100:200])
        self.assertEqual(file.stream_calls, [(100, 200)])

    def test_open_ended_range_streams_to_end_of_file(self):
        file = SeaweedFile("demo.webm")

        response = fetch(file, "bytes=1000-")

        self.assertEqual(response.status_code, 206)
        self.assertEqual(response["Content-Range"], "bytes 1000-1023/1024")
        self.assertEqual(body(response), CONTENT[1000:])

    def test_video_without_range_returns_full_content_and_advertises_ranges(self):
        file = SeaweedFile("demo.mp4")

        response = fetch(file)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Accept-Ranges"], "bytes")
        self.assertEqual(response["Content-Length"], "1024")
        self.assertTrue(response["Content-Disposition"].startswith("attachment;"))
        self.assertEqual(body(response), CONTENT)

    def test_out_of_bounds_range_returns_416(self):
        response = fetch(SeaweedFile("demo.mp4"), "bytes=5000-")

        self.assertEqual(response.status_code, 416)
        self.assertEqual(response["Content-Range"], "bytes */1024")

    def test_audio_range_still_supported(self):
        response = fetch(SeaweedFile("voice.mp3"), "bytes=0-9")

        self.assertEqual(response.status_code, 206)
        self.assertEqual(response["Content-Type"], "audio/mp3")
        self.assertEqual(body(response), CONTENT[:10])

    def test_legacy_pg_video_is_sliced_from_full_content(self):
        response = fetch(PgFile("demo.mp4"), "bytes=10-19")

        self.assertEqual(response.status_code, 206)
        self.assertEqual(response["Content-Range"], "bytes 10-19/1024")
        self.assertEqual(body(response), CONTENT[10:20])

    def test_other_files_ignore_range(self):
        response = fetch(PgFile("report.pdf"), "bytes=0-9")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Accept-Ranges", response)
        self.assertEqual(body(response), CONTENT)


class FileStoredSizeTestCase(SimpleTestCase):
    def test_seaweedfs_size_comes_from_object_storage(self):
        file = File(storage_type="seaweedfs", meta={"seaweedfs_key": "files/hash/key"})
        client = MagicMock()
        client.head_object.return_value = {"ContentLength": 4096}

        with (
            patch("knowledge.models.knowledge.get_s3_client", return_value=client),
            patch("knowledge.models.knowledge.get_bucket", return_value="bucket"),
        ):
            self.assertEqual(file.get_stored_size(), 4096)
        client.head_object.assert_called_once_with(Bucket="bucket", Key="files/hash/key")

    def test_pg_size_is_unknown(self):
        self.assertIsNone(File(storage_type="pg").get_stored_size())


class GZipRangeTestCase(SimpleTestCase):
    def test_range_responses_are_not_compressed(self):
        request = RequestFactory().get("/admin/oss/file/id", HTTP_ACCEPT_ENCODING="gzip")
        response = StreamingHttpResponse([b"a" * 1000], status=206, content_type="video/mp4")
        response["Accept-Ranges"] = "bytes"
        response["Content-Length"] = "1000"

        result = GZipMiddleware(lambda _: response).process_response(request, response)

        self.assertNotIn("Content-Encoding", result)
        self.assertEqual(result["Content-Length"], "1000")

    def test_other_responses_are_still_compressed(self):
        request = RequestFactory().get("/admin/oss/file/id", HTTP_ACCEPT_ENCODING="gzip")
        response = HttpResponse(b"a" * 1000, content_type="text/plain")

        result = GZipMiddleware(lambda _: response).process_response(request, response)

        self.assertEqual(result["Content-Encoding"], "gzip")
