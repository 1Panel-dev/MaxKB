# coding=utf-8

from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from application.views.application import ApplicationAPI

from common.auth.constants.category_constants import Category
from common.auth.constants.operate_constants import Operate
from common.auth.constants.permission_constants import PermissionConstants
from common.auth.constants.role_constants import RoleConstants
from common.auth.struct.auth import Auth
from common.exception.app_exception import AppUnauthorizedFailed


class ApplicationPortalPermissionTests(SimpleTestCase):
    """智能体门户上下架权限已注册且分组/操作位与前端一致。"""

    def test_application_portal_up_permission(self):
        perm = PermissionConstants.APPLICATION_PORTAL_UP.value
        meta = PermissionConstants.APPLICATION_PORTAL_UP.meta
        self.assertEqual(perm.group.value, "APPLICATION")
        self.assertEqual(perm.operate, Operate.PORTAL_UP)
        self.assertEqual(perm.bit_index, 17)
        self.assertIn(RoleConstants.WORKSPACE_MANAGE, meta.role_list)
        self.assertIn(RoleConstants.USER, meta.role_list)
        self.assertEqual(meta.category, Category.WORKSPACE)

    def test_application_portal_down_permission(self):
        perm = PermissionConstants.APPLICATION_PORTAL_DOWN.value
        meta = PermissionConstants.APPLICATION_PORTAL_DOWN.meta
        self.assertEqual(perm.group.value, "APPLICATION")
        self.assertEqual(perm.operate, Operate.PORTAL_DOWN)
        self.assertEqual(perm.bit_index, 18)
        self.assertEqual(meta.category, Category.WORKSPACE)

    def test_resource_application_portal_up_permission(self):
        perm = PermissionConstants.RESOURCE_APPLICATION_PORTAL_UP.value
        meta = PermissionConstants.RESOURCE_APPLICATION_PORTAL_UP.meta
        self.assertEqual(perm.group.value, "SYSTEM_RESOURCE_APPLICATION")
        self.assertEqual(perm.operate, Operate.PORTAL_UP)
        self.assertEqual(perm.bit_index, 12)
        self.assertIn(RoleConstants.ADMIN, meta.role_list)
        self.assertEqual(meta.category, Category.RESOURCE)

    def test_resource_application_portal_down_permission(self):
        perm = PermissionConstants.RESOURCE_APPLICATION_PORTAL_DOWN.value
        meta = PermissionConstants.RESOURCE_APPLICATION_PORTAL_DOWN.meta
        self.assertEqual(perm.group.value, "SYSTEM_RESOURCE_APPLICATION")
        self.assertEqual(perm.operate, Operate.PORTAL_DOWN)
        self.assertEqual(perm.bit_index, 13)
        self.assertEqual(meta.category, Category.RESOURCE)

    def test_application_portal_category_permission(self):
        perm = PermissionConstants.APPLICATION_PORTAL_CATEGORY.value
        meta = PermissionConstants.APPLICATION_PORTAL_CATEGORY.meta
        self.assertEqual(perm.group.value, "APPLICATION")
        self.assertEqual(perm.operate, Operate.PORTAL_CATEGORY)
        self.assertEqual(perm.bit_index, 44)
        self.assertEqual(meta.role_list, [RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER])
        self.assertEqual(meta.category, Category.WORKSPACE)

    def test_resource_application_portal_category_permission(self):
        perm = PermissionConstants.RESOURCE_APPLICATION_PORTAL_CATEGORY.value
        meta = PermissionConstants.RESOURCE_APPLICATION_PORTAL_CATEGORY.meta
        self.assertEqual(perm.group.value, "SYSTEM_RESOURCE_APPLICATION")
        self.assertEqual(perm.operate, Operate.PORTAL_CATEGORY)
        self.assertEqual(perm.bit_index, 33)
        self.assertEqual(meta.role_list, [RoleConstants.ADMIN])
        self.assertEqual(meta.category, Category.RESOURCE)

    def test_operate_values_match_frontend(self):
        self.assertEqual(Operate.PORTAL_UP.value, "READ+PORTAL_UP")
        self.assertEqual(Operate.PORTAL_DOWN.value, "READ+PORTAL_DOWN")
        self.assertEqual(Operate.PORTAL_CATEGORY.value, "READ+PORTAL_CATEGORY")


class PortalCategoryOptionsPermissionTests(SimpleTestCase):
    """拥有上架、下架或编辑上架分类任一权限即可读取当前工作空间的分类选项。"""

    def can_read(self, permissions=None, roles=()):
        request = Mock(auth=Auth(set(roles), permissions or {}))
        with patch("application.views.application.PortalCategoryOptionSerializer") as serializer:
            serializer.return_value.list.return_value = []
            try:
                ApplicationAPI.PortalCategoryOptions().get(request, workspace_id="ws")
            except AppUnauthorizedFailed:
                return False
        return True

    def test_portal_permissions_grant_access(self):
        for permission in (
            PermissionConstants.APPLICATION_PORTAL_UP,
            PermissionConstants.APPLICATION_PORTAL_DOWN,
            PermissionConstants.APPLICATION_PORTAL_CATEGORY,
        ):
            with self.subTest(permission=permission.name):
                self.assertTrue(self.can_read({"APPLICATION:w:ws": permission.value.bit()}))

    def test_workspace_roles_grant_access(self):
        self.assertTrue(self.can_read(roles={"USER:w:ws"}))
        self.assertTrue(self.can_read(roles={"WORKSPACE_MANAGE:w:ws"}))

    def test_other_permission_or_workspace_is_denied(self):
        bit = PermissionConstants.APPLICATION_PORTAL_CATEGORY.value.bit()
        self.assertFalse(self.can_read())
        self.assertFalse(self.can_read({"APPLICATION:w:ws": PermissionConstants.APPLICATION_READ.value.bit()}))
        self.assertFalse(self.can_read({"APPLICATION:w:other": bit}))
        self.assertFalse(self.can_read(roles={"USER:w:other", "EXTENDS_USER:w:ws"}))
