import threading
import time
from unittest.mock import patch
from uuid import uuid4

from django.db import connection
from django.test import TestCase, TransactionTestCase
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from application.models import Application, ApplicationAccessToken, ApplicationFolder
from chat.serializers.portal import PortalApplicationSerializer
from common.exception.app_exception import AppApiException
from portal.models import PortalCategory, PortalCategoryApplication
from portal.serializers.category import (
    PortalCategoryApplicationQuerySerializer,
    PortalCategoryApplicationsSerializer,
    PortalCategoryCreateSerializer,
    PortalCategoryDeleteSerializer,
    PortalCategoryListSerializer,
    get_portal_category_tabs,
)


class PortalCategoryTestMixin:
    def setUp(self):
        self.folder = ApplicationFolder.objects.create(id=str(uuid4()), name="Portal category tests")

    def create_application(self, name, *, is_publish=True, is_portal=True, public=False):
        application = Application.objects.create(
            name=name,
            folder=self.folder,
            is_publish=is_publish,
            is_portal=is_portal,
        )
        if public:
            ApplicationAccessToken.objects.create(
                application=application,
                access_token=str(uuid4()),
                authentication=False,
            )
        return application


class PortalCategoryAssociationTests(PortalCategoryTestMixin, TestCase):
    def test_list_and_linked_drawer_share_the_same_associated_count(self):
        category = PortalCategory.objects.create(name="Category A", sort_order=0)
        published_a = self.create_application("Published A")
        published_b = self.create_application("Published B")
        draft = self.create_application("Draft", is_publish=False, is_portal=False)
        off_portal = self.create_application("Off portal", is_portal=False)
        PortalCategoryApplication.objects.bulk_create(
            [
                PortalCategoryApplication(category=category, application=application)
                for application in (published_a, published_b, draft, off_portal)
            ]
        )

        list_row = PortalCategoryListSerializer(data={}).list()[0]
        drawer_page = PortalCategoryApplicationQuerySerializer(data={"category_id": str(category.id)}).page(1, 20)

        self.assertEqual(list_row["associated_count"], 2)
        self.assertEqual(drawer_page["total"], list_row["associated_count"])
        self.assertEqual(
            {record["id"] for record in drawer_page["records"]},
            {str(published_a.id), str(published_b.id)},
        )

        PortalCategoryApplicationsSerializer(
            data={"category_id": str(category.id), "application_ids": [str(published_a.id)]}
        ).unlink()
        list_row = PortalCategoryListSerializer(data={}).list()[0]
        drawer_page = PortalCategoryApplicationQuerySerializer(data={"category_id": str(category.id)}).page(1, 20)

        self.assertEqual(list_row["associated_count"], 1)
        self.assertEqual(drawer_page["total"], list_row["associated_count"])

        unlinked_page = PortalCategoryApplicationQuerySerializer(data={"category_id": str(category.id)}).page(
            1, 20, is_linked=False
        )
        self.assertEqual(
            {record["id"] for record in unlinked_page["records"]},
            {str(published_a.id)},
        )


class PortalCategoryCreateTests(PortalCategoryTestMixin, TestCase):
    def test_create_skips_duplicates_trims_names_and_appends_in_submission_order(self):
        PortalCategory.objects.create(name="existing", sort_order=0)

        result = PortalCategoryCreateSerializer(data={"names": [" first ", "existing", "first", " second"]}).insert()

        self.assertEqual(result, {"created_count": 2, "skipped_count": 2})
        self.assertEqual(
            list(PortalCategory.objects.order_by("sort_order").values_list("name", "sort_order")),
            [("existing", 0), ("first", 1), ("second", 2)],
        )

    def test_create_rejects_empty_names_list(self):
        with self.assertRaises(serializers.ValidationError):
            PortalCategoryCreateSerializer(data={"names": []}).insert()

        self.assertFalse(PortalCategory.objects.exists())

    def test_create_validates_blank_names_length_and_batch_size(self):
        invalid_inputs = [
            [""],
            ["   "],
            ["a" * 65],
            [f"category-{index}" for index in range(21)],
        ]
        for names in invalid_inputs:
            with self.subTest(names=names):
                with self.assertRaises(serializers.ValidationError):
                    PortalCategoryCreateSerializer(data={"names": names}).insert()

        name_64 = "a" * 64
        PortalCategoryCreateSerializer(data={"names": [f" {name_64} "]}).insert()
        self.assertEqual(PortalCategory.objects.get().name, name_64)

    def test_create_stops_at_limit_and_warns_without_rolling_back(self):
        PortalCategory.objects.bulk_create(
            [PortalCategory(name=f"existing-{index}", sort_order=index) for index in range(19)]
        )

        with self.assertRaises(AppApiException) as context:
            PortalCategoryCreateSerializer(data={"names": ["last category", "over limit"]}).insert()

        self.assertEqual(context.exception.code, 500)
        self.assertEqual(
            str(context.exception.message),
            _("A maximum of {} portal categories is allowed").format(20),
        )
        self.assertEqual(PortalCategory.objects.count(), 20)
        self.assertTrue(PortalCategory.objects.filter(name="last category").exists())
        self.assertFalse(PortalCategory.objects.filter(name="over limit").exists())

        with self.assertRaises(AppApiException):
            PortalCategoryCreateSerializer(data={"names": ["another over limit"]}).insert()
        self.assertEqual(PortalCategory.objects.count(), 20)

    def test_create_existing_category_is_skipped_when_at_limit(self):
        PortalCategory.objects.bulk_create(
            [PortalCategory(name=f"existing-{index}", sort_order=index) for index in range(20)]
        )

        result = PortalCategoryCreateSerializer(data={"names": ["existing-0"]}).insert()

        self.assertEqual(result, {"created_count": 0, "skipped_count": 1})
        self.assertEqual(PortalCategory.objects.count(), 20)


class PortalCategoryDeleteTests(PortalCategoryTestMixin, TestCase):
    def test_delete_cascades_relations_without_changing_application_publication(self):
        category = PortalCategory.objects.create(name="Delete me", sort_order=0)
        other_category = PortalCategory.objects.create(name="Keep me", sort_order=1)
        application = self.create_application("Published portal application")
        PortalCategoryApplication.objects.create(category=category, application=application)
        PortalCategoryApplication.objects.create(category=other_category, application=application)

        PortalCategoryDeleteSerializer(data={"category_id": str(category.id)}).delete()

        self.assertFalse(PortalCategory.objects.filter(id=category.id).exists())
        self.assertFalse(PortalCategoryApplication.objects.filter(category_id=category.id).exists())
        self.assertTrue(
            PortalCategoryApplication.objects.filter(
                category=other_category,
                application=application,
            ).exists()
        )
        application.refresh_from_db()
        self.assertTrue(application.is_publish)
        self.assertTrue(application.is_portal)


class PortalCategoryApplicationTests(PortalCategoryTestMixin, TestCase):
    def test_link_skips_existing_applications_and_adds_new_ones(self):
        category = PortalCategory.objects.create(name="Category A", sort_order=0)
        existing_application = self.create_application("Existing")
        new_application = self.create_application("New")
        PortalCategoryApplication.objects.create(category=category, application=existing_application)

        result = PortalCategoryApplicationsSerializer(
            data={
                "category_id": str(category.id),
                "application_ids": [
                    str(existing_application.id),
                    str(new_application.id),
                    str(existing_application.id),
                ],
            }
        ).link()

        self.assertTrue(result)
        self.assertCountEqual(
            PortalCategoryApplication.objects.filter(category=category).values_list("application_id", flat=True),
            [existing_application.id, new_application.id],
        )

    def test_link_rejects_applications_that_are_not_published_or_not_on_portal(self):
        category = PortalCategory.objects.create(name="Category A", sort_order=0)
        valid_application = self.create_application("Valid")
        unpublished_application = self.create_application("Unpublished", is_publish=False, is_portal=False)
        off_portal_application = self.create_application("Off portal", is_portal=False)

        for invalid_application in (unpublished_application, off_portal_application):
            with self.subTest(application=invalid_application.name):
                with self.assertRaises(AppApiException):
                    PortalCategoryApplicationsSerializer(
                        data={
                            "category_id": str(category.id),
                            "application_ids": [str(valid_application.id), str(invalid_application.id)],
                        }
                    ).link()
                self.assertFalse(PortalCategoryApplication.objects.filter(category=category).exists())

        PortalCategoryApplicationsSerializer(
            data={"category_id": str(category.id), "application_ids": [str(valid_application.id)]}
        ).link()
        self.assertTrue(
            PortalCategoryApplication.objects.filter(
                category=category,
                application=valid_application,
            ).exists()
        )


class PortalCategoryPortalTests(PortalCategoryTestMixin, TestCase):
    def test_tabs_hide_empty_categories_and_deduplicate_all_count(self):
        category_b = PortalCategory.objects.create(name="Category B", sort_order=1)
        category_a = PortalCategory.objects.create(name="Category A", sort_order=0)
        PortalCategory.objects.create(name="Empty", sort_order=2)
        unavailable_category = PortalCategory.objects.create(name="Unavailable", sort_order=3)
        shared_application = self.create_application("Shared")
        second_application = self.create_application("Second")
        draft_application = self.create_application("Draft", is_publish=False, is_portal=False)
        off_portal_application = self.create_application("Off portal", is_portal=False)
        unauthorized_application = self.create_application("Unauthorized")
        PortalCategoryApplication.objects.bulk_create(
            [
                PortalCategoryApplication(category=category_a, application=shared_application),
                PortalCategoryApplication(category=category_b, application=shared_application),
                PortalCategoryApplication(category=category_a, application=second_application),
                PortalCategoryApplication(category=unavailable_category, application=draft_application),
                PortalCategoryApplication(category=unavailable_category, application=off_portal_application),
                PortalCategoryApplication(category=category_b, application=unauthorized_application),
            ]
        )

        tabs = get_portal_category_tabs(
            [
                shared_application.id,
                second_application.id,
                draft_application.id,
                off_portal_application.id,
            ]
        )

        self.assertEqual(tabs["all_count"], 2)
        self.assertEqual(
            tabs["categories"],
            [
                {"id": str(category_a.id), "name": category_a.name, "count": 2},
                {"id": str(category_b.id), "name": category_b.name, "count": 1},
            ],
        )

    def test_category_filter_and_name_search_combine(self):
        category_a = PortalCategory.objects.create(name="Category A", sort_order=0)
        category_b = PortalCategory.objects.create(name="Category B", sort_order=1)
        shared_application = self.create_application("Alpha Agent", public=True)
        second_application = self.create_application("Beta Agent", public=True)
        third_application = self.create_application("Other Agent", public=True)
        PortalCategoryApplication.objects.bulk_create(
            [
                PortalCategoryApplication(category=category_a, application=shared_application),
                PortalCategoryApplication(category=category_b, application=shared_application),
                PortalCategoryApplication(category=category_a, application=second_application),
            ]
        )
        anonymous_user_id = str(uuid4())

        all_result = PortalApplicationSerializer.Query(data={}).page(1, 20, anonymous_user_id, None)
        category_result = PortalApplicationSerializer.Query(
            data={"category_id": str(category_a.id), "name": "Agent"}
        ).page(1, 20, anonymous_user_id, None)
        search_result = PortalApplicationSerializer.Query(
            data={"category_id": str(category_a.id), "name": "Alpha"}
        ).page(1, 20, anonymous_user_id, None)
        empty_result = PortalApplicationSerializer.Query(data={"category_id": str(category_b.id), "name": "Beta"}).page(
            1, 20, anonymous_user_id, None
        )

        self.assertEqual(all_result["total"], 3)
        self.assertEqual(
            {record["id"] for record in all_result["records"]},
            {str(shared_application.id), str(second_application.id), str(third_application.id)},
        )
        self.assertEqual(category_result["total"], 2)
        self.assertEqual(
            {record["id"] for record in category_result["records"]},
            {str(shared_application.id), str(second_application.id)},
        )
        self.assertEqual(
            [record["id"] for record in search_result["records"]],
            [str(shared_application.id)],
        )
        self.assertEqual(empty_result["total"], 0)


class PortalCategoryConcurrencyTests(TransactionTestCase):
    def test_concurrent_creation_assigns_unique_sort_orders(self):
        PortalCategory.objects.create(name="existing", sort_order=0)
        original_bulk_create = PortalCategory.objects.bulk_create
        first_inserted = threading.Event()
        release_first = threading.Event()
        second_started = threading.Event()
        second_pid = []
        results = {}
        errors = []

        def bulk_create_with_pause(*args, **kwargs):
            categories = original_bulk_create(*args, **kwargs)
            if threading.current_thread().name == "first-creator":
                first_inserted.set()
                if not release_first.wait(timeout=10):
                    raise TimeoutError("Timed out waiting to release the first creator")
            return categories

        def create_category(name, is_second=False):
            try:
                if is_second:
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT pg_backend_pid()")
                        second_pid.append(cursor.fetchone()[0])
                    second_started.set()
                results[name] = PortalCategoryCreateSerializer(data={"names": [name]}).insert()
            except Exception as exc:
                errors.append(exc)
            finally:
                connection.close()

        with patch.object(PortalCategory.objects, "bulk_create", new=bulk_create_with_pause):
            first = threading.Thread(target=create_category, args=("first",), name="first-creator")
            second = None
            try:
                first.start()
                self.assertTrue(first_inserted.wait(timeout=5))
                second = threading.Thread(
                    target=create_category,
                    args=("second", True),
                    name="second-creator",
                )
                second.start()
                self.assertTrue(second_started.wait(timeout=5))
                self.assertTrue(
                    self._wait_for_lock_wait(second_pid[0]),
                    "Second creator did not block on the category ordering lock",
                )
            finally:
                release_first.set()
                first.join(timeout=10)
                if second is not None:
                    second.join(timeout=10)

        self.assertFalse(first.is_alive())
        self.assertFalse(second is not None and second.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(results["first"]["created_count"], 1)
        self.assertEqual(results["second"]["created_count"], 1)
        self.assertEqual(
            list(PortalCategory.objects.order_by("sort_order").values_list("name", "sort_order")),
            [("existing", 0), ("first", 1), ("second", 2)],
        )

    @staticmethod
    def _wait_for_lock_wait(pid, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with connection.cursor() as cursor:
                cursor.execute("SELECT wait_event_type FROM pg_stat_activity WHERE pid = %s", [pid])
                row = cursor.fetchone()
            if row is not None and row[0] == "Lock":
                return True
            time.sleep(0.01)
        return False
