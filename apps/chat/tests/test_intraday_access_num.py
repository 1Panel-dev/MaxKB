# coding=utf-8
import concurrent.futures
import threading
from uuid import uuid4

from django.db import connection
from django.test import TestCase, TransactionTestCase

from application.models import Application, ApplicationAccessToken, ApplicationChatUserStats, ApplicationFolder
from chat.serializers.chat import ChatSerializers
from common.exception.app_exception import AppChatNumOutOfBoundsFailed


def create_application(access_num):
    folder = ApplicationFolder.objects.create(id=str(uuid4()), name="Access num tests")
    app = Application.objects.create(name="Access num", folder=folder, type="WORK_FLOW", work_flow={})
    ApplicationAccessToken.objects.create(application=app, access_token=str(uuid4())[:16], access_num=access_num)
    return app


def serializer(app, chat_user_id, chat_user_type="CHAT_USER", debug=False):
    s = ChatSerializers(
        data={
            "chat_id": str(uuid4()),
            "chat_user_id": chat_user_id,
            "chat_user_type": chat_user_type,
            "application_id": str(app.id),
            "debug": debug,
        }
    )
    s.is_valid(raise_exception=True)
    return s


class IntradayAccessNumTests(TestCase):
    def setUp(self):
        self.app = create_application(access_num=2)
        self.user_id = str(uuid4())

    def stats(self):
        return ApplicationChatUserStats.objects.get(chat_user_id=self.user_id, application_id=self.app.id)

    def test_each_access_is_counted_and_limit_is_enforced(self):
        """每次通过校验都 +1，达到当日上限后拒绝，且拒绝时不再累加。"""
        serializer(self.app, self.user_id).is_valid_intraday_access_num()
        serializer(self.app, self.user_id).is_valid_intraday_access_num()
        self.assertEqual(self.stats().intraday_access_num, 2)
        self.assertEqual(self.stats().access_num, 2)

        with self.assertRaises(AppChatNumOutOfBoundsFailed):
            serializer(self.app, self.user_id).is_valid_intraday_access_num()
        self.assertEqual(self.stats().intraday_access_num, 2)

    def test_daily_reset_allows_access_again(self):
        """零点重置当日次数后可继续访问，总次数保持累计。"""
        ApplicationChatUserStats.objects.create(
            chat_user_id=self.user_id,
            chat_user_type="CHAT_USER",
            application=self.app,
            access_num=5,
            intraday_access_num=0,
        )
        serializer(self.app, self.user_id).is_valid_intraday_access_num()
        self.assertEqual(self.stats().intraday_access_num, 1)
        self.assertEqual(self.stats().access_num, 6)

    def test_debug_and_system_user_are_not_counted(self):
        """debug 与系统用户不受访问次数限制，也不计数。"""
        serializer(self.app, self.user_id, debug=True).is_valid_intraday_access_num()
        serializer(self.app, self.user_id, chat_user_type="SYSTEM_API_KEY").is_valid_intraday_access_num()
        self.assertFalse(ApplicationChatUserStats.objects.filter(chat_user_id=self.user_id).exists())

    def test_missing_access_token_is_not_limited(self):
        """应用没有访问令牌时不做限制，也不报错。"""
        ApplicationAccessToken.objects.filter(application=self.app).delete()
        serializer(self.app, self.user_id).is_valid_intraday_access_num()


class IntradayAccessNumConcurrencyTests(TransactionTestCase):
    def test_concurrent_requests_cannot_exceed_limit(self):
        """并发请求下放行数不超过当日上限。"""
        app = create_application(access_num=3)
        user_id = str(uuid4())
        ApplicationChatUserStats.objects.create(
            chat_user_id=user_id, chat_user_type="CHAT_USER", application=app, access_num=0, intraday_access_num=0
        )
        workers = 8
        barrier = threading.Barrier(workers)

        def access():
            try:
                barrier.wait(timeout=5)
                serializer(app, user_id).is_valid_intraday_access_num()
                return True
            except AppChatNumOutOfBoundsFailed:
                return False
            finally:
                connection.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            results = list(executor.map(lambda _: access(), range(workers)))

        self.assertEqual(results.count(True), 3)
        stats = ApplicationChatUserStats.objects.get(chat_user_id=user_id, application_id=app.id)
        self.assertEqual(stats.intraday_access_num, 3)
