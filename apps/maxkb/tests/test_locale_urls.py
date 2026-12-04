from django.test import SimpleTestCase

from maxkb.urls import pro


class LocaleUrlTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pro()

    def test_admin_locale_index_is_served_from_static_path(self):
        response = self.client.get("/static/admin/locales/index.json")

        self.assertEqual(response.status_code, 200)

    def test_chat_locale_index_is_served_from_static_path(self):
        response = self.client.get("/static/chat/locales/index.json")

        self.assertEqual(response.status_code, 200)
