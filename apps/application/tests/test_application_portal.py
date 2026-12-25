import json
from unittest.mock import Mock, patch
from uuid import uuid4

from django.test import TestCase
from django.urls import resolve
from rest_framework import serializers
from rest_framework.test import APIRequestFactory, force_authenticate

from application.models import Application, ApplicationFolder
from application.serializers.application import ApplicationBatchOperateSerializer, ApplicationOperateSerializer, Query
from application.views.application import ApplicationAPI
from common.exception.app_exception import AppApiException
from portal.models import PortalCategory, PortalCategoryApplication
from portal.serializers import application as portal_application


class ApplicationPortalTests(TestCase):
    def setUp(self):
        self.folder = ApplicationFolder.objects.create(id=str(uuid4()), name="Portal tests")
        self.category_a = PortalCategory.objects.create(name="A", sort_order=0)
        self.category_b = PortalCategory.objects.create(name="B", sort_order=1)

    def create_application(self, *, is_publish=True, is_portal=False, categories=(), workspace_id="default"):
        application = Application.objects.create(
            name="app", folder=self.folder, is_publish=is_publish, is_portal=is_portal, workspace_id=workspace_id
        )
        for category in categories:
            PortalCategoryApplication.objects.create(application=application, category=category)
        return application

    def category_ids(self, application):
        return portal_application.get_application_category_ids([application.id])[str(application.id)]

    def batch(self, method, applications, categories=None, permitted=None):
        payload = {"id_list": [str(application.id) for application in applications]}
        if categories is not None:
            payload["category_ids"] = [str(category.id) for category in categories]
        serializer = ApplicationBatchOperateSerializer(data={"workspace_id": "default"})
        return getattr(serializer, method)(payload, permitted or (lambda ids: ids))

    def operate(self, application):
        return ApplicationOperateSerializer(
            data={"application_id": str(application.id), "user_id": str(uuid4()), "workspace_id": "default"}
        )

    def test_batch_routes_are_not_captured_as_application_id(self):
        for path, view in (
            ("batch_portal_up", ApplicationAPI.BatchPortalUp),
            ("batch_portal_down", ApplicationAPI.BatchPortalDown),
            ("batch_portal_category", ApplicationAPI.BatchPortalCategory),
            ("portal_category/options", ApplicationAPI.PortalCategoryOptions),
            (f"{uuid4()}/portal_category", ApplicationAPI.PortalCategory),
        ):
            match = resolve(f"/workspace/default/application/{path}", urlconf="application.urls")
            self.assertIs(match.func.view_class, view)

    def test_batch_up_isolates_failures_and_appends_for_listed_applications(self):
        fresh = self.create_application(categories=[self.category_a])  # 历史下架遗留的关联
        listed = self.create_application(is_portal=True, categories=[self.category_a])
        draft = self.create_application(is_publish=False)
        foreign = self.create_application(workspace_id="other")

        result = self.batch("batch_portal_up", [draft, fresh, foreign, listed], [self.category_b])

        self.assertEqual(result, {"success_count": 2, "failed_count": 2})
        for application, is_portal in ((fresh, True), (listed, True), (draft, False), (foreign, False)):
            application.refresh_from_db()
            self.assertEqual(application.is_portal, is_portal)
        self.assertEqual(self.category_ids(fresh), [str(self.category_b.id)])
        self.assertEqual(self.category_ids(listed), [str(self.category_a.id), str(self.category_b.id)])

    def test_batch_counts_unpermitted_applications_as_failed(self):
        allowed, denied = self.create_application(), self.create_application()
        result = self.batch("batch_portal_up", [allowed, denied], [], lambda ids: [str(allowed.id)])
        self.assertEqual(result, {"success_count": 1, "failed_count": 1})
        denied.refresh_from_db()
        self.assertFalse(denied.is_portal)

    def test_batch_rejects_missing_category_and_invalid_payload_without_changes(self):
        application = self.create_application()
        with self.assertRaises(AppApiException):
            self.batch("batch_portal_up", [application], [PortalCategory(id=uuid4())])
        with self.assertRaises(serializers.ValidationError):
            self.batch("batch_portal_up", [application])
        with self.assertRaises(serializers.ValidationError):
            self.batch("batch_portal_down", [])
        application.refresh_from_db()
        self.assertFalse(application.is_portal)

    def test_batch_down_clears_categories_and_skips_unlisted(self):
        listed = self.create_application(is_portal=True, categories=[self.category_a])
        result = self.batch("batch_portal_down", [listed, self.create_application()])
        self.assertEqual(result, {"success_count": 1, "failed_count": 0})
        listed.refresh_from_db()
        self.assertFalse(listed.is_portal)
        self.assertTrue(listed.is_publish)
        self.assertEqual(self.category_ids(listed), [])

    def test_batch_category_replaces_and_fails_unlisted(self):
        listed = self.create_application(is_portal=True, categories=[self.category_a])
        result = self.batch("batch_portal_category", [listed, self.create_application()], [self.category_b])
        self.assertEqual(result, {"success_count": 1, "failed_count": 1})
        self.assertEqual(self.category_ids(listed), [str(self.category_b.id)])
        self.batch("batch_portal_category", [listed], [])
        self.assertEqual(self.category_ids(listed), [])

    def test_single_operations_persist_categories(self):
        application = self.create_application()
        with patch.object(ApplicationOperateSerializer, "list_knowledge", return_value=[]):
            detail = self.operate(application).portal_up({"category_ids": [str(self.category_a.id)]})
            self.assertTrue(detail["is_portal"])
            self.assertEqual(detail["category_ids"], [str(self.category_a.id)])
            saved = self.operate(application).edit_portal_category({"category_ids": [str(self.category_b.id)]})
            self.assertEqual(saved, [{"id": str(self.category_b.id), "name": "B"}])
            # 企业版入口暂不传分类，调用方式保持兼容。
            detail = self.operate(application).portal_up(with_valid=True)
            self.assertEqual(detail["category_ids"], [str(self.category_b.id)])
            detail = self.operate(application).portal_down()
        self.assertFalse(detail["is_portal"])
        self.assertEqual(detail["category_ids"], [])

    def test_list_rows_include_category_ids(self):
        application = self.create_application(is_portal=True, categories=[self.category_b, self.category_a])
        rows = portal_application.append_category_ids([{"id": str(application.id)}])
        self.assertEqual(rows[0]["category_ids"], [str(self.category_a.id), str(self.category_b.id)])

    def test_batch_view_checks_each_application_permission(self):
        allowed, denied = self.create_application(), self.create_application()

        def has_permission(request, **kwargs):
            return kwargs.get("application_id") in (None, str(allowed.id))

        request = APIRequestFactory().put(
            "/",
            {"id_list": [str(allowed.id), str(denied.id)], "category_ids": [str(self.category_a.id)]},
            format="json",
        )
        force_authenticate(request, user=Mock(id=uuid4()))
        with patch("common.auth.authentication._build", return_value=Mock(hasPermission=has_permission)):
            response = ApplicationAPI.BatchPortalUp.as_view()(request, workspace_id="default")

        self.assertEqual(json.loads(response.content)["data"], {"success_count": 1, "failed_count": 1})
        self.assertEqual(self.category_ids(allowed), [str(self.category_a.id)])
        self.assertEqual(self.category_ids(denied), [])

    def test_application_list_and_page_return_category_ids(self):
        application = self.create_application(is_portal=True, categories=[self.category_a])
        query = {"workspace_id": "default", "user_id": str(uuid4())}
        with patch("application.serializers.application.is_workspace_manage_permission_read", return_value=True):
            rows = Query(data=query).list({})
            page = Query(data=query).page(1, 20, {})
        for records in (rows, page["records"]):
            row = next(row for row in records if row["id"] == str(application.id))
            self.assertEqual(row["category_ids"], [str(self.category_a.id)])
