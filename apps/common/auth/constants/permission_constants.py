# coding=utf-8
"""
@project: MaxKB
@Author：虎虎虎
@file： permission_constants.py
@date：2026/8/3 17:28
@desc: 权限枚举常量（新格式）
"""

from maxkb import settings

from enum import Enum
from typing import List, Dict

from common.auth.constants.category_constants import Category
from common.auth.constants.group_constants import Group
from common.auth.constants.operate_constants import Operate
from common.auth.constants.permission_scope_constants import PermissionScopeConstants
from common.auth.constants.role_constants import RoleConstants
from common.auth.struct.permission import Permission, PermissionMeta


class ResourcePermissionGroup:
    """资源权限组"""

    def __init__(self, resource: Group, permission: str):
        self.resource = resource
        self.permission = permission

    def __eq__(self, other):
        return str(self.permission) == str(other.permission) and str(self.resource) == str(other.resource)

    def __str__(self):
        return f"{self.resource}_{self.permission}"

    def __hash__(self):
        return hash((self.resource, self.permission))


class ResourcePermissionConst:
    """资源权限常量"""

    # 知识库
    KNOWLEDGE_VIEW = ResourcePermissionGroup(Group.KNOWLEDGE, "VIEW")
    KNOWLEDGE_MANAGE = ResourcePermissionGroup(Group.KNOWLEDGE, "MANAGE")
    KNOWLEDGE_FOLDER_VIEW = ResourcePermissionGroup(Group.KNOWLEDGE, "FOLDER_VIEW")
    KNOWLEDGE_FOLDER_MANAGE = ResourcePermissionGroup(Group.KNOWLEDGE, "FOLDER_MANAGE")

    # 应用
    APPLICATION_VIEW = ResourcePermissionGroup(Group.APPLICATION, "VIEW")
    APPLICATION_MANAGE = ResourcePermissionGroup(Group.APPLICATION, "MANAGE")
    APPLICATION_FOLDER_VIEW = ResourcePermissionGroup(Group.APPLICATION, "FOLDER_VIEW")
    APPLICATION_FOLDER_MANAGE = ResourcePermissionGroup(Group.APPLICATION, "FOLDER_MANAGE")

    # 工具
    TOOL_VIEW = ResourcePermissionGroup(Group.TOOL, "VIEW")
    TOOL_MANAGE = ResourcePermissionGroup(Group.TOOL, "MANAGE")
    TOOL_FOLDER_VIEW = ResourcePermissionGroup(Group.TOOL, "FOLDER_VIEW")
    TOOL_FOLDER_MANAGE = ResourcePermissionGroup(Group.TOOL, "FOLDER_MANAGE")

    # 模型
    MODEL_VIEW = ResourcePermissionGroup(Group.MODEL, "VIEW")
    MODEL_MANAGE = ResourcePermissionGroup(Group.MODEL, "MANAGE")


is_ee: bool = settings.edition == "EE"


class PermissionConstants(Enum):
    """
    权限枚举
    """

    # ==================== 首页 ====================
    HOMEPAGE_READ = (
        Permission(group=Group.HOMEPAGE, sub_group=Group.HOMEPAGE, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE],
        ),
    )

    HOMEPAGE_EXPORT = (
        Permission(group=Group.HOMEPAGE, sub_group=Group.HOMEPAGE, operate=Operate.EXPORT, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE],
        ),
    )

    SYSTEM_HOMEPAGE_READ = (
        Permission(group=Group.SYSTEM_HOMEPAGE, sub_group=Group.SYSTEM_HOMEPAGE, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.HOME, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    SYSTEM_HOMEPAGE_EXPORT = (
        Permission(group=Group.SYSTEM_HOMEPAGE, sub_group=Group.SYSTEM_HOMEPAGE, operate=Operate.EXPORT, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.HOME, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    # ==================== 用户管理 ====================
    USER_READ = (
        Permission(group=Group.USER, sub_group=Group.USER, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    USER_CREATE = (
        Permission(group=Group.USER, sub_group=Group.USER, operate=Operate.CREATE, bit_index=1),
        PermissionMeta(role_list=[RoleConstants.ADMIN], category=Category.IAM, scope=[PermissionScopeConstants.SYSTEM]),
    )

    USER_EDIT = (
        Permission(group=Group.USER, sub_group=Group.USER, operate=Operate.EDIT, bit_index=2),
        PermissionMeta(role_list=[RoleConstants.ADMIN], category=Category.IAM, scope=[PermissionScopeConstants.SYSTEM]),
    )

    USER_DELETE = (
        Permission(group=Group.USER, sub_group=Group.USER, operate=Operate.DELETE, bit_index=3),
        PermissionMeta(role_list=[RoleConstants.ADMIN], category=Category.IAM, scope=[PermissionScopeConstants.SYSTEM]),
    )

    USER_SET_ROLE = (
        Permission(group=Group.USER, sub_group=Group.USER, operate=Operate.SET_ROLE, bit_index=4),
        PermissionMeta(role_list=[RoleConstants.ADMIN], category=Category.IAM, scope=[PermissionScopeConstants.SYSTEM]),
    )

    USER_IMPORT = (
        Permission(group=Group.USER, sub_group=Group.USER, operate=Operate.IMPORT, bit_index=5),
        PermissionMeta(role_list=[RoleConstants.ADMIN], category=Category.IAM, scope=[PermissionScopeConstants.SYSTEM]),
    )

    # ==================== 系统用户组 ====================
    SYSTEM_USER_GROUP_READ = (
        Permission(group=Group.USER_GROUP, sub_group=Group.USER_GROUP, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SYSTEM_USER_GROUP_CREATE = (
        Permission(group=Group.USER_GROUP, sub_group=Group.USER_GROUP, operate=Operate.CREATE, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SYSTEM_USER_GROUP_EDIT = (
        Permission(group=Group.USER_GROUP, sub_group=Group.USER_GROUP, operate=Operate.EDIT, bit_index=2),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SYSTEM_USER_GROUP_DELETE = (
        Permission(group=Group.USER_GROUP, sub_group=Group.USER_GROUP, operate=Operate.DELETE, bit_index=3),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SYSTEM_USER_GROUP_ADD_MEMBER = (
        Permission(group=Group.USER_GROUP, sub_group=Group.USER_GROUP, operate=Operate.ADD_MEMBER, bit_index=4),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SYSTEM_USER_GROUP_REMOVE_MEMBER = (
        Permission(group=Group.USER_GROUP, sub_group=Group.USER_GROUP, operate=Operate.REMOVE_MEMBER, bit_index=5),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # ==================== 模型 ====================
    MODEL_READ = (
        Permission(group=Group.MODEL, sub_group=Group.MODEL, operate=Operate.READ, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.MODEL_VIEW],
        ),
    )

    MODEL_CREATE = (
        Permission(group=Group.MODEL, sub_group=Group.MODEL, operate=Operate.CREATE, bit_index=2),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.MODEL_MANAGE],
        ),
    )

    MODEL_EDIT = (
        Permission(group=Group.MODEL, sub_group=Group.MODEL, operate=Operate.EDIT, bit_index=3),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.MODEL_MANAGE],
        ),
    )

    MODEL_DELETE = (
        Permission(group=Group.MODEL, sub_group=Group.MODEL, operate=Operate.DELETE, bit_index=4),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.MODEL_MANAGE],
        ),
    )

    MODEL_RESOURCE_AUTHORIZATION = (
        Permission(group=Group.MODEL, sub_group=Group.MODEL, operate=Operate.AUTH, bit_index=5),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.MODEL_MANAGE],
        ),
    )

    MODEL_RELATE_RESOURCE_VIEW = (
        Permission(group=Group.MODEL, sub_group=Group.MODEL, operate=Operate.RELATE_VIEW, bit_index=6),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.MODEL_MANAGE],
        ),
    )

    # ==================== 触发器 ====================
    TRIGGER_READ = (
        Permission(group=Group.TRIGGER, sub_group=Group.TRIGGER, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE],
        ),
    )

    TRIGGER_CREATE = (
        Permission(group=Group.TRIGGER, sub_group=Group.TRIGGER, operate=Operate.CREATE, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE],
        ),
    )

    TRIGGER_EDIT = (
        Permission(group=Group.TRIGGER, sub_group=Group.TRIGGER, operate=Operate.EDIT, bit_index=2),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE],
        ),
    )

    TRIGGER_DELETE = (
        Permission(group=Group.TRIGGER, sub_group=Group.TRIGGER, operate=Operate.DELETE, bit_index=3),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE],
        ),
    )

    TRIGGER_RECORD = (
        Permission(group=Group.TRIGGER, sub_group=Group.TRIGGER, operate=Operate.RECORD, bit_index=4),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE],
        ),
    )

    # ==================== 工具 ====================
    TOOL_READ = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.READ, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_VIEW],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_CREATE = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.CREATE, bit_index=2),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE],
        ),
    )

    TOOL_BATCH_MOVE = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.BATCH_MOVE, bit_index=3),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE],
        ),
    )

    TOOL_BATCH_DELETE = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.BATCH_DELETE, bit_index=4),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE],
        ),
    )

    TOOL_EDIT = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.EDIT, bit_index=5),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_MOVE = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.MOVE, bit_index=22),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_DELETE = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.DELETE, bit_index=6),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_IMPORT = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.IMPORT, bit_index=7),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_EXPORT = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.EXPORT, bit_index=8),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_RESOURCE_AUTHORIZATION = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.AUTH, bit_index=9),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_RELATE_RESOURCE_VIEW = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.RELATE_VIEW, bit_index=10),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_PUBLISH = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.PUBLISH, bit_index=11),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_EXECUTE_RECORD = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.RECORD, bit_index=12),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    # 工具触发器
    TOOL_TRIGGER_READ = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.TRIGGER_READ, bit_index=13),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_TRIGGER_CREATE = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.TRIGGER_CREATE, bit_index=14),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_VIEW],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_TRIGGER_EDIT = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.TRIGGER_EDIT, bit_index=15),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_VIEW],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_TRIGGER_DELETE = (
        Permission(group=Group.TOOL, sub_group=Group.TOOL, operate=Operate.TRIGGER_DELETE, bit_index=16),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_VIEW],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    # ==================== 工具文件夹 ====================
    TOOL_FOLDER_READ = (
        Permission(group=Group.TOOL, sub_group=Group.FOLDER, operate=Operate.READ, bit_index=17),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_VIEW],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_FOLDER_CREATE = (
        Permission(group=Group.TOOL, sub_group=Group.FOLDER, operate=Operate.CREATE, bit_index=18),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_FOLDER_EDIT = (
        Permission(group=Group.TOOL, sub_group=Group.FOLDER, operate=Operate.EDIT, bit_index=19),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_FOLDER_DELETE = (
        Permission(group=Group.TOOL, sub_group=Group.FOLDER, operate=Operate.DELETE, bit_index=20),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    TOOL_FOLDER_AUTH = (
        Permission(group=Group.TOOL, sub_group=Group.FOLDER, operate=Operate.AUTH, bit_index=21),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.TOOL_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    # ==================== 知识库 ====================
    KNOWLEDGE_READ = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
        ),
    )

    KNOWLEDGE_CREATE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.CREATE, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
        ),
    )

    KNOWLEDGE_EDIT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.EDIT, bit_index=2),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_MOVE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.MOVE, bit_index=72),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_DELETE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.DELETE, bit_index=3),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_SYNC = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.SYNC, bit_index=4),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_EXPORT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.EXPORT, bit_index=5),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_VECTOR = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.VECTOR, bit_index=6),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_GENERATE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.GENERATE, bit_index=7),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_TOKEN = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.TOKEN, bit_index=73),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_BATCH_DELETE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.BATCH_DELETE, bit_index=8),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_BATCH_MOVE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.BATCH_MOVE, bit_index=9),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_RESOURCE_AUTHORIZATION = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.AUTH, bit_index=10),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_RELATE_RESOURCE_VIEW = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.KNOWLEDGE, operate=Operate.RELATE_VIEW, bit_index=11),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    # ==================== 知识库图片与独立配置 ====================
    KNOWLEDGE_MCP_CONFIG = (
        Permission(
            group=Group.KNOWLEDGE,
            sub_group=Group.KNOWLEDGE,
            operate=Operate.MCP_CONFIG,
            bit_index=12,
        ),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
        ),
    )

    KNOWLEDGE_IMAGE_READ = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.IMAGE, operate=Operate.READ, bit_index=14),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
        ),
    )

    KNOWLEDGE_IMAGE_CREATE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.IMAGE, operate=Operate.CREATE, bit_index=15),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_IMAGE_EDIT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.IMAGE, operate=Operate.EDIT, bit_index=16),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_IMAGE_DELETE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.IMAGE, operate=Operate.DELETE, bit_index=17),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_IMAGE_DOWNLOAD_SOURCE_FILE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.IMAGE, operate=Operate.DOWNLOAD, bit_index=18),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_IMAGE_GENERATE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.IMAGE, operate=Operate.GENERATE, bit_index=19),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_IMAGE_VECTOR = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.IMAGE, operate=Operate.VECTOR, bit_index=20),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_IMAGE_MIGRATE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.IMAGE, operate=Operate.MIGRATE, bit_index=21),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_IMAGE_TAG = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.IMAGE, operate=Operate.TAG, bit_index=22),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_IMAGE_REPLACE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.IMAGE, operate=Operate.REPLACE, bit_index=23),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_IMAGE_TOKEN = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.IMAGE, operate=Operate.TOKEN, bit_index=24),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_SCHEDULED_SYNC_READ = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.SCHEDULED_SYNC, operate=Operate.READ, bit_index=25),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
        ),
    )

    KNOWLEDGE_SCHEDULED_SYNC_EDIT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.SCHEDULED_SYNC, operate=Operate.EDIT, bit_index=26),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_DOCUMENT_STRATEGY_READ = (
        Permission(
            group=Group.KNOWLEDGE,
            sub_group=Group.DOCUMENT_STRATEGY,
            operate=Operate.READ,
            bit_index=27,
        ),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
        ),
    )

    KNOWLEDGE_DOCUMENT_STRATEGY_EDIT = (
        Permission(
            group=Group.KNOWLEDGE,
            sub_group=Group.DOCUMENT_STRATEGY,
            operate=Operate.EDIT,
            bit_index=28,
        ),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_EXTERNAL_SERVICE_READ = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.EXTERNAL_SERVICE, operate=Operate.READ, bit_index=29),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
        ),
    )

    KNOWLEDGE_EXTERNAL_SERVICE_EDIT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.EXTERNAL_SERVICE, operate=Operate.EDIT, bit_index=30),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_SETTING_READ = (
        Permission(
            group=Group.KNOWLEDGE,
            sub_group=Group.KNOWLEDGE_SETTING,
            operate=Operate.READ,
            bit_index=31,
        ),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
        ),
    )

    KNOWLEDGE_SETTING_EDIT = (
        Permission(
            group=Group.KNOWLEDGE,
            sub_group=Group.KNOWLEDGE_SETTING,
            operate=Operate.EDIT,
            bit_index=32,
        ),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    # ==================== 知识库文件夹 ====================
    KNOWLEDGE_FOLDER_READ = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.FOLDER, operate=Operate.READ, bit_index=33),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
        ),
    )

    KNOWLEDGE_FOLDER_CREATE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.FOLDER, operate=Operate.CREATE, bit_index=34),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_FOLDER_EDIT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.FOLDER, operate=Operate.EDIT, bit_index=35),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_FOLDER_DELETE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.FOLDER, operate=Operate.DELETE, bit_index=36),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_FOLDER_AUTH = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.FOLDER, operate=Operate.AUTH, bit_index=37),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    # ==================== 知识库工作流 ====================
    KNOWLEDGE_WORKFLOW_READ = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.WORKFLOW, operate=Operate.READ, bit_index=38),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
        ),
    )

    KNOWLEDGE_WORKFLOW_EDIT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.WORKFLOW, operate=Operate.EDIT, bit_index=39),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_WORKFLOW_EXPORT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.WORKFLOW, operate=Operate.EXPORT, bit_index=40),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    KNOWLEDGE_WORKFLOW_PUBLISH = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.WORKFLOW, operate=Operate.PUBLISH, bit_index=41),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
        ),
    )

    # ==================== 知识库文档 ====================
    KNOWLEDGE_DOCUMENT_READ = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.DOCUMENT, operate=Operate.READ, bit_index=42),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_DOCUMENT_CREATE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.DOCUMENT, operate=Operate.CREATE, bit_index=43),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_DOCUMENT_EDIT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.DOCUMENT, operate=Operate.EDIT, bit_index=44),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_DOCUMENT_DELETE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.DOCUMENT, operate=Operate.DELETE, bit_index=45),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_DOCUMENT_SYNC = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.DOCUMENT, operate=Operate.SYNC, bit_index=46),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_DOCUMENT_EXPORT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.DOCUMENT, operate=Operate.EXPORT, bit_index=47),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_DOCUMENT_DOWNLOAD_SOURCE_FILE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.DOCUMENT, operate=Operate.DOWNLOAD, bit_index=48),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_DOCUMENT_GENERATE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.DOCUMENT, operate=Operate.GENERATE, bit_index=49),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_DOCUMENT_VECTOR = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.DOCUMENT, operate=Operate.VECTOR, bit_index=50),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_DOCUMENT_MIGRATE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.DOCUMENT, operate=Operate.MIGRATE, bit_index=51),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_DOCUMENT_TAG = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.DOCUMENT, operate=Operate.TAG, bit_index=52),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_DOCUMENT_REPLACE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.DOCUMENT, operate=Operate.REPLACE, bit_index=53),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_DOCUMENT_TOKEN = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.DOCUMENT, operate=Operate.TOKEN, bit_index=54),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    # ==================== 知识库命中测试 ====================
    KNOWLEDGE_HIT_TEST = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.HIT_TEST, operate=Operate.READ, bit_index=55),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    # ==================== 知识库问题 ====================
    KNOWLEDGE_PROBLEM_READ = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.PROBLEM, operate=Operate.READ, bit_index=56),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_PROBLEM_CREATE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.PROBLEM, operate=Operate.CREATE, bit_index=57),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_PROBLEM_EDIT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.PROBLEM, operate=Operate.EDIT, bit_index=58),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_PROBLEM_DELETE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.PROBLEM, operate=Operate.DELETE, bit_index=59),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_PROBLEM_RELATE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.PROBLEM, operate=Operate.RELATE, bit_index=60),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    # ==================== 知识库术语库 ====================
    KNOWLEDGE_TERMBASE_READ = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.TERMBASE, operate=Operate.READ, bit_index=61),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_TERMBASE_CREATE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.TERMBASE, operate=Operate.CREATE, bit_index=62),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_TERMBASE_EDIT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.TERMBASE, operate=Operate.EDIT, bit_index=63),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_TERMBASE_DELETE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.TERMBASE, operate=Operate.DELETE, bit_index=64),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )
    KNOWLEDGE_TERMBASE_EXPORT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.TERMBASE, operate=Operate.EXPORT, bit_index=65),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    # ==================== 知识库标签 ====================
    KNOWLEDGE_TAG_READ = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.TAG, operate=Operate.READ, bit_index=66),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_TAG_CREATE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.TAG, operate=Operate.CREATE, bit_index=67),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_TAG_EDIT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.TAG, operate=Operate.EDIT, bit_index=68),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_TAG_DELETE = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.TAG, operate=Operate.DELETE, bit_index=69),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    # ==================== 知识库对话用户 ====================
    KNOWLEDGE_CHAT_USER_READ = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.CHAT_USER, operate=Operate.READ, bit_index=70),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_VIEW],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    KNOWLEDGE_CHAT_USER_EDIT = (
        Permission(group=Group.KNOWLEDGE, sub_group=Group.CHAT_USER, operate=Operate.EDIT, bit_index=71),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            resource_permission_group_list=[ResourcePermissionConst.KNOWLEDGE_MANAGE],
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
        ),
    )

    # ==================== 资源授权 ====================
    APPLICATION_RESOURCE_PERMISSION_READ = (
        Permission(
            group=Group.RESOURCE_PERMISSION,
            sub_group=Group.APPLICATION_RESOURCE_PERMISSION,
            operate=Operate.READ,
            bit_index=0,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    APPLICATION_RESOURCE_PERMISSION_EDIT = (
        Permission(
            group=Group.RESOURCE_PERMISSION,
            sub_group=Group.APPLICATION_RESOURCE_PERMISSION,
            operate=Operate.EDIT,
            bit_index=1,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    KNOWLEDGE_RESOURCE_PERMISSION_READ = (
        Permission(
            group=Group.RESOURCE_PERMISSION,
            sub_group=Group.KNOWLEDGE_RESOURCE_PERMISSION,
            operate=Operate.READ,
            bit_index=2,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    KNOWLEDGE_RESOURCE_PERMISSION_EDIT = (
        Permission(
            group=Group.RESOURCE_PERMISSION,
            sub_group=Group.KNOWLEDGE_RESOURCE_PERMISSION,
            operate=Operate.EDIT,
            bit_index=3,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    TOOL_RESOURCE_PERMISSION_READ = (
        Permission(
            group=Group.RESOURCE_PERMISSION, sub_group=Group.TOOL_RESOURCE_PERMISSION, operate=Operate.READ, bit_index=4
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    TOOL_RESOURCE_PERMISSION_EDIT = (
        Permission(
            group=Group.RESOURCE_PERMISSION,
            sub_group=Group.TOOL_RESOURCE_PERMISSION,
            operate=Operate.EDIT,
            bit_index=5,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    MODEL_RESOURCE_PERMISSION_READ = (
        Permission(
            group=Group.RESOURCE_PERMISSION,
            sub_group=Group.MODEL_RESOURCE_PERMISSION,
            operate=Operate.READ,
            bit_index=6,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    MODEL_RESOURCE_PERMISSION_EDIT = (
        Permission(
            group=Group.RESOURCE_PERMISSION,
            sub_group=Group.MODEL_RESOURCE_PERMISSION,
            operate=Operate.EDIT,
            bit_index=7,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # ==================== 邮件设置 ====================
    EMAIL_SETTING_READ = (
        Permission(group=Group.EMAIL_SETTING, sub_group=Group.EMAIL_SETTING, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.SYSTEM_SETTING, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    EMAIL_SETTING_EDIT = (
        Permission(group=Group.EMAIL_SETTING, sub_group=Group.EMAIL_SETTING, operate=Operate.EDIT, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.SYSTEM_SETTING, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    # ==================== 角色管理 ====================
    ROLE_READ = (
        Permission(group=Group.ROLE, sub_group=Group.ROLE, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    ROLE_CREATE = (
        Permission(group=Group.ROLE, sub_group=Group.ROLE, operate=Operate.CREATE, bit_index=1),
        PermissionMeta(role_list=[RoleConstants.ADMIN], category=Category.IAM, scope=[PermissionScopeConstants.SYSTEM]),
    )

    ROLE_EDIT = (
        Permission(group=Group.ROLE, sub_group=Group.ROLE, operate=Operate.EDIT, bit_index=2),
        PermissionMeta(role_list=[RoleConstants.ADMIN], category=Category.IAM, scope=[PermissionScopeConstants.SYSTEM]),
    )

    ROLE_DELETE = (
        Permission(group=Group.ROLE, sub_group=Group.ROLE, operate=Operate.DELETE, bit_index=3),
        PermissionMeta(role_list=[RoleConstants.ADMIN], category=Category.IAM, scope=[PermissionScopeConstants.SYSTEM]),
    )

    ROLE_ADD_MEMBER = (
        Permission(group=Group.ROLE, sub_group=Group.ROLE, operate=Operate.ADD_MEMBER, bit_index=4),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    ROLE_REMOVE_MEMBER = (
        Permission(group=Group.ROLE, sub_group=Group.ROLE, operate=Operate.REMOVE_MEMBER, bit_index=5),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # ==================== 工作空间管理 ====================
    WORKSPACE_READ = (
        Permission(group=Group.WORKSPACE, sub_group=Group.WORKSPACE, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    WORKSPACE_CREATE = (
        Permission(group=Group.WORKSPACE, sub_group=Group.WORKSPACE, operate=Operate.CREATE, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.IAM, is_ee=is_ee, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    WORKSPACE_EDIT = (
        Permission(group=Group.WORKSPACE, sub_group=Group.WORKSPACE, operate=Operate.EDIT, bit_index=2),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.IAM, is_ee=is_ee, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    WORKSPACE_DELETE = (
        Permission(group=Group.WORKSPACE, sub_group=Group.WORKSPACE, operate=Operate.DELETE, bit_index=3),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.IAM, is_ee=is_ee, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    WORKSPACE_ADD_MEMBER = (
        Permission(group=Group.WORKSPACE, sub_group=Group.WORKSPACE, operate=Operate.ADD_MEMBER, bit_index=4),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    WORKSPACE_REMOVE_MEMBER = (
        Permission(group=Group.WORKSPACE, sub_group=Group.WORKSPACE, operate=Operate.REMOVE_MEMBER, bit_index=5),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.IAM,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # ==================== 登录认证 ====================
    LOGIN_AUTH_READ = (
        Permission(group=Group.LOGIN_AUTH, sub_group=Group.LOGIN_AUTH, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.SYSTEM_SETTING, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    LOGIN_AUTH_EDIT = (
        Permission(group=Group.LOGIN_AUTH, sub_group=Group.LOGIN_AUTH, operate=Operate.EDIT, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.SYSTEM_SETTING, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    # ==================== 应用 ====================
    APPLICATION_READ = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_VIEW],
        ),
    )

    APPLICATION_CREATE = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.CREATE, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_COPY = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.COPY, bit_index=2),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_EDIT = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.EDIT, bit_index=3),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_MOVE = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.MOVE, bit_index=41),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_DELETE = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.DELETE, bit_index=4),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_IMPORT = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.IMPORT, bit_index=5),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_EXPORT = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.EXPORT, bit_index=6),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_MCP_CONFIG = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.MCP_CONFIG, bit_index=39),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_EXPORT_SKILLS = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.EXPORT_SKILLS, bit_index=40),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_PUBLISH = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.PUBLISH, bit_index=7),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_BATCH_DELETE = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.BATCH_DELETE, bit_index=8),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_BATCH_MOVE = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.BATCH_MOVE, bit_index=9),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_CLEAR_POLICY = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.CLEAR_POLICY, bit_index=42),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_RESOURCE_AUTHORIZATION = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.AUTH, bit_index=10),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_RELATE_RESOURCE_VIEW = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.RELATE_VIEW, bit_index=11),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    # 应用触发器
    APPLICATION_TRIGGER_READ = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.TRIGGER_READ, bit_index=12),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_TRIGGER_CREATE = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.TRIGGER_CREATE, bit_index=13),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_TRIGGER_EDIT = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.TRIGGER_EDIT, bit_index=14),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_TRIGGER_DELETE = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.TRIGGER_DELETE, bit_index=15),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_PORTAL_UP = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.PORTAL_UP, bit_index=16),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_PORTAL_DOWN = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.PORTAL_DOWN, bit_index=17),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_PORTAL_CATEGORY = (
        Permission(group=Group.APPLICATION, sub_group=Group.APPLICATION, operate=Operate.PORTAL_CATEGORY, bit_index=44),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    # ==================== 应用文件夹 ====================
    APPLICATION_FOLDER_READ = (
        Permission(group=Group.APPLICATION, sub_group=Group.FOLDER, operate=Operate.READ, bit_index=18),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_VIEW],
        ),
    )

    APPLICATION_FOLDER_CREATE = (
        Permission(group=Group.APPLICATION, sub_group=Group.FOLDER, operate=Operate.CREATE, bit_index=19),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE, PermissionScopeConstants.WORKSPACE_RESOURCE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_FOLDER_EDIT = (
        Permission(group=Group.APPLICATION, sub_group=Group.FOLDER, operate=Operate.EDIT, bit_index=20),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_FOLDER_DELETE = (
        Permission(group=Group.APPLICATION, sub_group=Group.FOLDER, operate=Operate.DELETE, bit_index=21),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_FOLDER_AUTH = (
        Permission(group=Group.APPLICATION, sub_group=Group.FOLDER, operate=Operate.AUTH, bit_index=22),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    # ==================== 应用概览 ====================
    APPLICATION_OVERVIEW_READ = (
        Permission(group=Group.APPLICATION, sub_group=Group.OVERVIEW, operate=Operate.READ, bit_index=23),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_VIEW],
        ),
    )

    APPLICATION_OVERVIEW_EMBED = (
        Permission(group=Group.APPLICATION, sub_group=Group.OVERVIEW, operate=Operate.EMBED, bit_index=24),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_OVERVIEW_ACCESS = (
        Permission(group=Group.APPLICATION, sub_group=Group.OVERVIEW, operate=Operate.ACCESS, bit_index=25),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_OVERVIEW_DISPLAY = (
        Permission(group=Group.APPLICATION, sub_group=Group.OVERVIEW, operate=Operate.DISPLAY, bit_index=26),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_OVERVIEW_API_KEY = (
        Permission(group=Group.APPLICATION, sub_group=Group.OVERVIEW, operate=Operate.API_KEY, bit_index=27),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_OVERVIEW_PUBLIC = (
        Permission(group=Group.APPLICATION, sub_group=Group.OVERVIEW, operate=Operate.PUBLIC_ACCESS, bit_index=28),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_OVERVIEW_EXPORT = (
        Permission(group=Group.APPLICATION, sub_group=Group.OVERVIEW, operate=Operate.EXPORT, bit_index=43),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_OVERVIEW_BACKEND_API_ACCESS = (
        Permission(
            group=Group.APPLICATION,
            sub_group=Group.OVERVIEW,
            operate=Operate.BACKEND_API_ACCESS,
            bit_index=38,
        ),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    # ==================== 应用接入 ====================
    APPLICATION_ACCESS_READ = (
        Permission(group=Group.APPLICATION, sub_group=Group.ACCESS, operate=Operate.READ, bit_index=29),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_VIEW],
        ),
    )

    APPLICATION_ACCESS_EDIT = (
        Permission(group=Group.APPLICATION, sub_group=Group.ACCESS, operate=Operate.EDIT, bit_index=30),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    # ==================== 应用对话用户 ====================
    APPLICATION_CHAT_USER_READ = (
        Permission(group=Group.APPLICATION, sub_group=Group.CHAT_USER, operate=Operate.READ, bit_index=31),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_VIEW],
        ),
    )

    APPLICATION_CHAT_USER_EDIT = (
        Permission(group=Group.APPLICATION, sub_group=Group.CHAT_USER, operate=Operate.EDIT, bit_index=32),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    # ==================== 应用对话日志 ====================
    APPLICATION_CHAT_LOG_READ = (
        Permission(group=Group.APPLICATION, sub_group=Group.CHAT_LOG, operate=Operate.READ, bit_index=33),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_VIEW],
        ),
    )

    APPLICATION_CHAT_LOG_ANNOTATION = (
        Permission(group=Group.APPLICATION, sub_group=Group.CHAT_LOG, operate=Operate.ANNOTATION, bit_index=34),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_CHAT_LOG_EXPORT = (
        Permission(group=Group.APPLICATION, sub_group=Group.CHAT_LOG, operate=Operate.EXPORT, bit_index=35),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_CHAT_LOG_CLEAR_POLICY = (
        Permission(group=Group.APPLICATION, sub_group=Group.CHAT_LOG, operate=Operate.CLEAR_POLICY, bit_index=36),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    APPLICATION_CHAT_LOG_ADD_KNOWLEDGE = (
        Permission(group=Group.APPLICATION, sub_group=Group.CHAT_LOG, operate=Operate.ADD_KNOWLEDGE, bit_index=37),
        PermissionMeta(
            role_list=[RoleConstants.WORKSPACE_MANAGE, RoleConstants.USER],
            category=Category.WORKSPACE,
            scope=[PermissionScopeConstants.WORKSPACE_RESOURCE, PermissionScopeConstants.WORKSPACE],
            resource_permission_group_list=[ResourcePermissionConst.APPLICATION_MANAGE],
        ),
    )

    # ==================== 其他 ====================
    ABOUT_READ = (
        Permission(group=Group.OTHER, sub_group=Group.OTHER, operate=Operate.ABOUT, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.USER, RoleConstants.WORKSPACE_MANAGE],
            category=Category.SYSTEM_SETTING,
            scope=[PermissionScopeConstants.SYSTEM],
            role_category_map={
                RoleConstants.ADMIN.name: Category.OTHER,
                RoleConstants.USER.name: Category.OTHER,
                RoleConstants.WORKSPACE_MANAGE.name: Category.OTHER,
            },
        ),
    )

    LICENSE_UPDATE = (
        Permission(group=Group.OTHER, sub_group=Group.OTHER, operate=Operate.LICENSE, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.OTHER,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SWITCH_LANGUAGE = (
        Permission(group=Group.OTHER, sub_group=Group.OTHER, operate=Operate.SWITCH_LANGUAGE, bit_index=2),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.USER, RoleConstants.WORKSPACE_MANAGE],
            category=Category.SYSTEM_SETTING,
            scope=[PermissionScopeConstants.SYSTEM],
            role_category_map={
                RoleConstants.ADMIN.name: Category.OTHER,
                RoleConstants.USER.name: Category.OTHER,
                RoleConstants.WORKSPACE_MANAGE.name: Category.OTHER,
            },
        ),
    )

    CHANGE_PASSWORD = (
        Permission(group=Group.OTHER, sub_group=Group.OTHER, operate=Operate.CHANGE_PASSWORD, bit_index=3),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.USER, RoleConstants.WORKSPACE_MANAGE],
            category=Category.SYSTEM_SETTING,
            scope=[PermissionScopeConstants.SYSTEM],
            role_category_map={
                RoleConstants.ADMIN.name: Category.OTHER,
                RoleConstants.USER.name: Category.OTHER,
                RoleConstants.WORKSPACE_MANAGE.name: Category.OTHER,
            },
        ),
    )

    SYSTEM_API_KEY_EDIT = (
        Permission(group=Group.OTHER, sub_group=Group.OTHER, operate=Operate.SYSTEM_API_KEY, bit_index=4),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.USER, RoleConstants.WORKSPACE_MANAGE],
            category=Category.SYSTEM_SETTING,
            scope=[PermissionScopeConstants.SYSTEM],
            role_category_map={
                RoleConstants.ADMIN.name: Category.OTHER,
                RoleConstants.USER.name: Category.OTHER,
                RoleConstants.WORKSPACE_MANAGE.name: Category.OTHER,
            },
        ),
    )

    PORTAL = (
        Permission(group=Group.OTHER, sub_group=Group.OTHER, operate=Operate.PORTAL, bit_index=5),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.USER, RoleConstants.WORKSPACE_MANAGE],
            category=Category.SYSTEM_SETTING,
            scope=[PermissionScopeConstants.SYSTEM],
            role_category_map={
                RoleConstants.ADMIN.name: Category.OTHER,
                RoleConstants.USER.name: Category.OTHER,
                RoleConstants.WORKSPACE_MANAGE.name: Category.OTHER,
            },
        ),
    )

    # ==================== 外观设置 ====================
    APPEARANCE_SETTINGS_READ = (
        Permission(
            group=Group.APPEARANCE_SETTINGS, sub_group=Group.APPEARANCE_SETTINGS, operate=Operate.READ, bit_index=0
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.SYSTEM_SETTING, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    APPEARANCE_SETTINGS_EDIT = (
        Permission(
            group=Group.APPEARANCE_SETTINGS, sub_group=Group.APPEARANCE_SETTINGS, operate=Operate.EDIT, bit_index=1
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.SYSTEM_SETTING, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    # ==================== 对话用户 ====================
    CHAT_USER_READ = (
        Permission(group=Group.CHAT_USER, sub_group=Group.CHAT_USER, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.CHAT_CLIENT,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    CHAT_USER_CREATE = (
        Permission(group=Group.CHAT_USER, sub_group=Group.CHAT_USER, operate=Operate.CREATE, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.CHAT_CLIENT,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    CHAT_USER_SYNC = (
        Permission(group=Group.CHAT_USER, sub_group=Group.CHAT_USER, operate=Operate.SYNC, bit_index=2),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.CHAT_CLIENT,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    CHAT_USER_EDIT = (
        Permission(group=Group.CHAT_USER, sub_group=Group.CHAT_USER, operate=Operate.EDIT, bit_index=3),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.CHAT_CLIENT,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    CHAT_USER_DELETE = (
        Permission(group=Group.CHAT_USER, sub_group=Group.CHAT_USER, operate=Operate.DELETE, bit_index=4),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.CHAT_CLIENT,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    CHAT_USER_GROUP = (
        Permission(group=Group.CHAT_USER, sub_group=Group.CHAT_USER, operate=Operate.USER_GROUP, bit_index=5),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.CHAT_CLIENT,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    CHAT_USER_QUOTA_SETTING = (
        Permission(group=Group.CHAT_USER, sub_group=Group.CHAT_USER, operate=Operate.QUOTA_SETTING, bit_index=6),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.CHAT_CLIENT,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # ==================== 对话用户组 ====================
    USER_GROUP_READ = (
        Permission(group=Group.CHAT_USER_GROUP, sub_group=Group.CHAT_USER_GROUP, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.CHAT_CLIENT,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    USER_GROUP_CREATE = (
        Permission(group=Group.CHAT_USER_GROUP, sub_group=Group.CHAT_USER_GROUP, operate=Operate.CREATE, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.CHAT_CLIENT,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    USER_GROUP_EDIT = (
        Permission(group=Group.CHAT_USER_GROUP, sub_group=Group.CHAT_USER_GROUP, operate=Operate.EDIT, bit_index=2),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.CHAT_CLIENT,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    USER_GROUP_DELETE = (
        Permission(group=Group.CHAT_USER_GROUP, sub_group=Group.CHAT_USER_GROUP, operate=Operate.DELETE, bit_index=3),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.CHAT_CLIENT,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    USER_GROUP_ADD_MEMBER = (
        Permission(
            group=Group.CHAT_USER_GROUP, sub_group=Group.CHAT_USER_GROUP, operate=Operate.ADD_MEMBER, bit_index=4
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.CHAT_CLIENT,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    USER_GROUP_REMOVE_MEMBER = (
        Permission(
            group=Group.CHAT_USER_GROUP, sub_group=Group.CHAT_USER_GROUP, operate=Operate.REMOVE_MEMBER, bit_index=5
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN, RoleConstants.WORKSPACE_MANAGE],
            category=Category.CHAT_CLIENT,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # ==================== 对话用户认证 ====================
    CHAT_USER_AUTH_READ = (
        Permission(group=Group.CHAT_USER_AUTH, sub_group=Group.CHAT_USER_AUTH, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.CHAT_CLIENT, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    CHAT_USER_AUTH_EDIT = (
        Permission(group=Group.CHAT_USER_AUTH, sub_group=Group.CHAT_USER_AUTH, operate=Operate.EDIT, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.CHAT_CLIENT, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    PORTAL_READ = (
        Permission(group=Group.PORTAL, sub_group=Group.PORTAL, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.CHAT_CLIENT, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    PORTAL_EDIT = (
        Permission(group=Group.PORTAL, sub_group=Group.PORTAL, operate=Operate.EDIT, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.CHAT_CLIENT, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    # ==================== 智能体分类 ====================
    APPLICATION_CATEGORY_READ = (
        Permission(
            group=Group.PORTAL,
            sub_group=Group.APPLICATION_CATEGORY,
            operate=Operate.READ,
            bit_index=2,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.CHAT_CLIENT, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    APPLICATION_CATEGORY_CREATE = (
        Permission(
            group=Group.PORTAL,
            sub_group=Group.APPLICATION_CATEGORY,
            operate=Operate.CREATE,
            bit_index=3,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.CHAT_CLIENT, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    APPLICATION_CATEGORY_EDIT = (
        Permission(
            group=Group.PORTAL,
            sub_group=Group.APPLICATION_CATEGORY,
            operate=Operate.EDIT,
            bit_index=4,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.CHAT_CLIENT, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    APPLICATION_CATEGORY_DELETE = (
        Permission(
            group=Group.PORTAL,
            sub_group=Group.APPLICATION_CATEGORY,
            operate=Operate.DELETE,
            bit_index=5,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.CHAT_CLIENT, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    # ==================== 共享工具 ====================
    SHARED_TOOL_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_TOOL, sub_group=Group.SYSTEM_SHARED_TOOL, operate=Operate.READ, bit_index=0
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_TOOL_CREATE = (
        Permission(
            group=Group.SYSTEM_SHARED_TOOL, sub_group=Group.SYSTEM_SHARED_TOOL, operate=Operate.CREATE, bit_index=1
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_TOOL_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_TOOL, sub_group=Group.SYSTEM_SHARED_TOOL, operate=Operate.EDIT, bit_index=2
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_TOOL_DELETE = (
        Permission(
            group=Group.SYSTEM_SHARED_TOOL, sub_group=Group.SYSTEM_SHARED_TOOL, operate=Operate.DELETE, bit_index=3
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_TOOL_IMPORT = (
        Permission(
            group=Group.SYSTEM_SHARED_TOOL, sub_group=Group.SYSTEM_SHARED_TOOL, operate=Operate.IMPORT, bit_index=4
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_TOOL_EXPORT = (
        Permission(
            group=Group.SYSTEM_SHARED_TOOL, sub_group=Group.SYSTEM_SHARED_TOOL, operate=Operate.EXPORT, bit_index=5
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_TOOL_PUBLISH = (
        Permission(
            group=Group.SYSTEM_SHARED_TOOL, sub_group=Group.SYSTEM_SHARED_TOOL, operate=Operate.PUBLISH, bit_index=6
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_TOOL_RELATE_RESOURCE_VIEW = (
        Permission(
            group=Group.SYSTEM_SHARED_TOOL, sub_group=Group.SYSTEM_SHARED_TOOL, operate=Operate.RELATE_VIEW, bit_index=7
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_TOOL_EXECUTE_RECORD = (
        Permission(
            group=Group.SYSTEM_SHARED_TOOL, sub_group=Group.SYSTEM_SHARED_TOOL, operate=Operate.RECORD, bit_index=8
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_TOOL_TO_WORKSPACE = (
        Permission(
            group=Group.SYSTEM_SHARED_TOOL,
            sub_group=Group.SYSTEM_SHARED_TOOL,
            operate=Operate.TO_WORKSPACE,
            bit_index=9,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # ==================== 共享知识库 ====================
    SHARED_KNOWLEDGE_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE,
            operate=Operate.READ,
            bit_index=0,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_CREATE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE,
            operate=Operate.CREATE,
            bit_index=1,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE,
            operate=Operate.EDIT,
            bit_index=2,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_SYNC = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE,
            operate=Operate.SYNC,
            bit_index=3,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_VECTOR = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE,
            operate=Operate.VECTOR,
            bit_index=4,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_EXPORT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE,
            operate=Operate.EXPORT,
            bit_index=5,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_GENERATE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE,
            operate=Operate.GENERATE,
            bit_index=6,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DELETE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE,
            operate=Operate.DELETE,
            bit_index=7,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_RELATE_RESOURCE_VIEW = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE,
            operate=Operate.RELATE_VIEW,
            bit_index=8,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_TO_WORKSPACE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE,
            operate=Operate.TO_WORKSPACE,
            bit_index=9,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_MCP_CONFIG = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE,
            operate=Operate.MCP_CONFIG,
            bit_index=63,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_TOKEN = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE,
            operate=Operate.TOKEN,
            bit_index=65,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 共享知识库工作流
    SHARED_KNOWLEDGE_WORKFLOW_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_WORKFLOW,
            operate=Operate.READ,
            bit_index=10,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_WORKFLOW_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_WORKFLOW,
            operate=Operate.EDIT,
            bit_index=11,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_WORKFLOW_EXPORT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_WORKFLOW,
            operate=Operate.EXPORT,
            bit_index=12,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_WORKFLOW_PUBLISH = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_WORKFLOW,
            operate=Operate.PUBLISH,
            bit_index=13,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 共享知识库文档
    SHARED_KNOWLEDGE_DOCUMENT_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT,
            operate=Operate.READ,
            bit_index=14,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DOCUMENT_CREATE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT,
            operate=Operate.CREATE,
            bit_index=15,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DOCUMENT_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT,
            operate=Operate.EDIT,
            bit_index=16,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DOCUMENT_DELETE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT,
            operate=Operate.DELETE,
            bit_index=17,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DOCUMENT_SYNC = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT,
            operate=Operate.SYNC,
            bit_index=18,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DOCUMENT_EXPORT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT,
            operate=Operate.EXPORT,
            bit_index=19,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DOCUMENT_DOWNLOAD_SOURCE_FILE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT,
            operate=Operate.DOWNLOAD,
            bit_index=20,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DOCUMENT_GENERATE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT,
            operate=Operate.GENERATE,
            bit_index=21,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DOCUMENT_VECTOR = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT,
            operate=Operate.VECTOR,
            bit_index=22,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DOCUMENT_MIGRATE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT,
            operate=Operate.MIGRATE,
            bit_index=23,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DOCUMENT_TAG = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT,
            operate=Operate.TAG,
            bit_index=24,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DOCUMENT_REPLACE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT,
            operate=Operate.REPLACE,
            bit_index=25,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DOCUMENT_TOKEN = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT,
            operate=Operate.TOKEN,
            bit_index=26,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 共享知识库标签
    SHARED_KNOWLEDGE_TAG_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE, sub_group=Group.SYSTEM_SHARED_TAG, operate=Operate.READ, bit_index=27
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_TAG_CREATE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE, sub_group=Group.SYSTEM_SHARED_TAG, operate=Operate.CREATE, bit_index=28
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_TAG_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE, sub_group=Group.SYSTEM_SHARED_TAG, operate=Operate.EDIT, bit_index=29
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_TAG_DELETE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE, sub_group=Group.SYSTEM_SHARED_TAG, operate=Operate.DELETE, bit_index=30
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 共享知识库问题
    SHARED_KNOWLEDGE_PROBLEM_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_PROBLEM,
            operate=Operate.READ,
            bit_index=31,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_PROBLEM_CREATE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_PROBLEM,
            operate=Operate.CREATE,
            bit_index=32,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_PROBLEM_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_PROBLEM,
            operate=Operate.EDIT,
            bit_index=33,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_PROBLEM_DELETE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_PROBLEM,
            operate=Operate.DELETE,
            bit_index=34,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_PROBLEM_RELATE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_PROBLEM,
            operate=Operate.RELATE,
            bit_index=35,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 共享知识库术语库
    SHARED_KNOWLEDGE_TERMBASE_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_TERMBASE,
            operate=Operate.READ,
            bit_index=36,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_TERMBASE_CREATE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_TERMBASE,
            operate=Operate.CREATE,
            bit_index=37,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_TERMBASE_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_TERMBASE,
            operate=Operate.EDIT,
            bit_index=38,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_TERMBASE_DELETE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_TERMBASE,
            operate=Operate.DELETE,
            bit_index=39,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_TERMBASE_EXPORT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_TERMBASE,
            operate=Operate.EXPORT,
            bit_index=40,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 共享知识库命中测试
    SHARED_KNOWLEDGE_HIT_TEST = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_HIT_TEST,
            operate=Operate.READ,
            bit_index=41,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 共享知识库对话用户
    SHARED_KNOWLEDGE_CHAT_USER_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_CHAT_USER,
            operate=Operate.READ,
            bit_index=42,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_CHAT_USER_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_CHAT_USER,
            operate=Operate.EDIT,
            bit_index=43,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_IMAGE_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE, sub_group=Group.SYSTEM_SHARED_IMAGE, operate=Operate.READ, bit_index=44
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_IMAGE_CREATE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_IMAGE,
            operate=Operate.CREATE,
            bit_index=45,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_IMAGE_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE, sub_group=Group.SYSTEM_SHARED_IMAGE, operate=Operate.EDIT, bit_index=46
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_IMAGE_DELETE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_IMAGE,
            operate=Operate.DELETE,
            bit_index=47,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_IMAGE_DOWNLOAD_SOURCE_FILE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_IMAGE,
            operate=Operate.DOWNLOAD,
            bit_index=48,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_IMAGE_GENERATE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_IMAGE,
            operate=Operate.GENERATE,
            bit_index=49,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_IMAGE_VECTOR = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_IMAGE,
            operate=Operate.VECTOR,
            bit_index=50,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_IMAGE_MIGRATE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_IMAGE,
            operate=Operate.MIGRATE,
            bit_index=51,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_IMAGE_TAG = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE, sub_group=Group.SYSTEM_SHARED_IMAGE, operate=Operate.TAG, bit_index=52
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_IMAGE_REPLACE = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_IMAGE,
            operate=Operate.REPLACE,
            bit_index=53,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_IMAGE_TOKEN = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_IMAGE,
            operate=Operate.TOKEN,
            bit_index=54,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 共享知识库外部检索服务
    SHARED_KNOWLEDGE_EXTERNAL_SERVICE_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_EXTERNAL_SERVICE,
            operate=Operate.READ,
            bit_index=55,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_EXTERNAL_SERVICE_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_EXTERNAL_SERVICE,
            operate=Operate.EDIT,
            bit_index=56,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 共享知识库设置
    SHARED_KNOWLEDGE_SETTING_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE_SETTING,
            operate=Operate.READ,
            bit_index=57,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )
    SHARED_KNOWLEDGE_SETTING_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_KNOWLEDGE_SETTING,
            operate=Operate.EDIT,
            bit_index=58,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 共享知识库文档处理策略
    SHARED_KNOWLEDGE_DOCUMENT_STRATEGY_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT_STRATEGY,
            operate=Operate.READ,
            bit_index=59,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_DOCUMENT_STRATEGY_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_DOCUMENT_STRATEGY,
            operate=Operate.EDIT,
            bit_index=60,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 共享知识库定时同步
    SHARED_KNOWLEDGE_SCHEDULED_SYNC_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_SCHEDULED_SYNC,
            operate=Operate.READ,
            bit_index=61,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_KNOWLEDGE_SCHEDULED_SYNC_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_KNOWLEDGE,
            sub_group=Group.SYSTEM_SHARED_SCHEDULED_SYNC,
            operate=Operate.EDIT,
            bit_index=62,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # ==================== 共享模型 ====================
    SHARED_MODEL_READ = (
        Permission(
            group=Group.SYSTEM_SHARED_MODEL, sub_group=Group.SYSTEM_SHARED_MODEL, operate=Operate.READ, bit_index=0
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_MODEL_CREATE = (
        Permission(
            group=Group.SYSTEM_SHARED_MODEL, sub_group=Group.SYSTEM_SHARED_MODEL, operate=Operate.CREATE, bit_index=1
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_MODEL_EDIT = (
        Permission(
            group=Group.SYSTEM_SHARED_MODEL, sub_group=Group.SYSTEM_SHARED_MODEL, operate=Operate.EDIT, bit_index=2
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_MODEL_DELETE = (
        Permission(
            group=Group.SYSTEM_SHARED_MODEL, sub_group=Group.SYSTEM_SHARED_MODEL, operate=Operate.DELETE, bit_index=3
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_MODEL_RELATE_RESOURCE_VIEW = (
        Permission(
            group=Group.SYSTEM_SHARED_MODEL,
            sub_group=Group.SYSTEM_SHARED_MODEL,
            operate=Operate.RELATE_VIEW,
            bit_index=4,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    SHARED_MODEL_TO_WORKSPACE = (
        Permission(
            group=Group.SYSTEM_SHARED_MODEL,
            sub_group=Group.SYSTEM_SHARED_MODEL,
            operate=Operate.TO_WORKSPACE,
            bit_index=5,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.SHARED,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # ==================== 资源管理 - 应用 ====================
    RESOURCE_APPLICATION_READ = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.READ,
            bit_index=0,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.EDIT,
            bit_index=1,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_DELETE = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.DELETE,
            bit_index=2,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_EXPORT = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.EXPORT,
            bit_index=3,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_MCP_CONFIG = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.MCP_CONFIG,
            bit_index=30,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_EXPORT_SKILLS = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.EXPORT_SKILLS,
            bit_index=31,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_COPY = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.COPY,
            bit_index=4,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_AUTH = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.AUTH,
            bit_index=5,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_PUBLISH = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.PUBLISH,
            bit_index=6,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_TRIGGER_READ = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.TRIGGER_READ,
            bit_index=7,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_TRIGGER_CREATE = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.TRIGGER_CREATE,
            bit_index=8,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_TRIGGER_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.TRIGGER_EDIT,
            bit_index=9,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_TRIGGER_DELETE = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.TRIGGER_DELETE,
            bit_index=10,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_RELATE_RESOURCE_VIEW = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.RELATE_VIEW,
            bit_index=11,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_PORTAL_UP = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.PORTAL_UP,
            bit_index=12,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_PORTAL_DOWN = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.PORTAL_DOWN,
            bit_index=13,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_PORTAL_CATEGORY = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_RES_APPLICATION,
            operate=Operate.PORTAL_CATEGORY,
            bit_index=33,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 资源管理 - 应用概览
    RESOURCE_APPLICATION_OVERVIEW_READ = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION, sub_group=Group.SYSTEM_OVERVIEW, operate=Operate.READ, bit_index=14
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_OVERVIEW_EMBED = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION, sub_group=Group.SYSTEM_OVERVIEW, operate=Operate.EMBED, bit_index=15
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_OVERVIEW_ACCESS = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION, sub_group=Group.SYSTEM_OVERVIEW, operate=Operate.ACCESS, bit_index=16
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_OVERVIEW_DISPLAY = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION, sub_group=Group.SYSTEM_OVERVIEW, operate=Operate.DISPLAY, bit_index=17
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_OVERVIEW_API_KEY = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION, sub_group=Group.SYSTEM_OVERVIEW, operate=Operate.API_KEY, bit_index=18
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_OVERVIEW_PUBLIC = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_OVERVIEW,
            operate=Operate.PUBLIC_ACCESS,
            bit_index=19,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_OVERVIEW_EXPORT = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_OVERVIEW,
            operate=Operate.EXPORT,
            bit_index=32,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_OVERVIEW_BACKEND_API_ACCESS = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_OVERVIEW,
            operate=Operate.BACKEND_API_ACCESS,
            bit_index=29,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 资源管理 - 应用接入
    RESOURCE_APPLICATION_ACCESS_READ = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION, sub_group=Group.SYSTEM_ACCESS, operate=Operate.READ, bit_index=20
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_ACCESS_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION, sub_group=Group.SYSTEM_ACCESS, operate=Operate.EDIT, bit_index=21
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 资源管理 - 应用对话用户
    RESOURCE_APPLICATION_CHAT_USER_READ = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION, sub_group=Group.SYSTEM_CHAT_USER, operate=Operate.READ, bit_index=22
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_CHAT_USER_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION, sub_group=Group.SYSTEM_CHAT_USER, operate=Operate.EDIT, bit_index=23
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 资源管理 - 应用对话日志
    RESOURCE_APPLICATION_CHAT_LOG_READ = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION, sub_group=Group.SYSTEM_CHAT_LOG, operate=Operate.READ, bit_index=24
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_CHAT_LOG_ADD_KNOWLEDGE = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_CHAT_LOG,
            operate=Operate.ADD_KNOWLEDGE,
            bit_index=25,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_CHAT_LOG_ANNOTATION = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_CHAT_LOG,
            operate=Operate.ANNOTATION,
            bit_index=26,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_CHAT_LOG_EXPORT = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION, sub_group=Group.SYSTEM_CHAT_LOG, operate=Operate.EXPORT, bit_index=27
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_APPLICATION_CHAT_LOG_CLEAR_POLICY = (
        Permission(
            group=Group.SYSTEM_RES_APPLICATION,
            sub_group=Group.SYSTEM_CHAT_LOG,
            operate=Operate.CLEAR_POLICY,
            bit_index=28,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # ==================== 资源管理 - 知识库 ====================
    RESOURCE_KNOWLEDGE_READ = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_RES_KNOWLEDGE, operate=Operate.READ, bit_index=0
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_RES_KNOWLEDGE, operate=Operate.EDIT, bit_index=1
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DELETE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_RES_KNOWLEDGE, operate=Operate.DELETE, bit_index=2
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_SYNC = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_RES_KNOWLEDGE, operate=Operate.SYNC, bit_index=3
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_EXPORT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_RES_KNOWLEDGE, operate=Operate.EXPORT, bit_index=4
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_PUBLISH = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_RES_KNOWLEDGE, operate=Operate.PUBLISH, bit_index=5
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_VECTOR = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_RES_KNOWLEDGE, operate=Operate.VECTOR, bit_index=6
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_GENERATE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE,
            sub_group=Group.SYSTEM_RES_KNOWLEDGE,
            operate=Operate.GENERATE,
            bit_index=7,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_AUTH = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_RES_KNOWLEDGE, operate=Operate.AUTH, bit_index=8
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_RELATE_RESOURCE_VIEW = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE,
            sub_group=Group.SYSTEM_RES_KNOWLEDGE,
            operate=Operate.RELATE_VIEW,
            bit_index=9,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 资源管理 - 知识库工作流
    RESOURCE_KNOWLEDGE_WORKFLOW_READ = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_WORKFLOW, operate=Operate.READ, bit_index=10
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_WORKFLOW_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_WORKFLOW, operate=Operate.EDIT, bit_index=11
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_WORKFLOW_EXPORT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_WORKFLOW, operate=Operate.EXPORT, bit_index=12
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_WORKFLOW_PUBLISH = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_WORKFLOW, operate=Operate.PUBLISH, bit_index=13
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 资源管理 - 知识库文档
    RESOURCE_KNOWLEDGE_DOCUMENT_READ = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_DOCUMENT, operate=Operate.READ, bit_index=14
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_CREATE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_DOCUMENT, operate=Operate.CREATE, bit_index=15
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_DOCUMENT, operate=Operate.EDIT, bit_index=16
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_DELETE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_DOCUMENT, operate=Operate.DELETE, bit_index=17
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_SYNC = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_DOCUMENT, operate=Operate.SYNC, bit_index=18
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_EXPORT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_DOCUMENT, operate=Operate.EXPORT, bit_index=19
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_DOWNLOAD_SOURCE_FILE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_DOCUMENT, operate=Operate.DOWNLOAD, bit_index=20
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_GENERATE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_DOCUMENT, operate=Operate.GENERATE, bit_index=21
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_VECTOR = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_DOCUMENT, operate=Operate.VECTOR, bit_index=22
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_MIGRATE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_DOCUMENT, operate=Operate.MIGRATE, bit_index=23
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_TAG = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_DOCUMENT, operate=Operate.TAG, bit_index=24
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_REPLACE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_DOCUMENT, operate=Operate.REPLACE, bit_index=25
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_TOKEN = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_DOCUMENT, operate=Operate.TOKEN, bit_index=26
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 资源管理 - 知识库命中测试
    RESOURCE_KNOWLEDGE_HIT_TEST = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_HIT_TEST, operate=Operate.READ, bit_index=27
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 资源管理 - 知识库问题
    RESOURCE_KNOWLEDGE_PROBLEM_READ = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_PROBLEM, operate=Operate.READ, bit_index=28
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_PROBLEM_CREATE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_PROBLEM, operate=Operate.CREATE, bit_index=29
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_PROBLEM_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_PROBLEM, operate=Operate.EDIT, bit_index=30
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_PROBLEM_DELETE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_PROBLEM, operate=Operate.DELETE, bit_index=31
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_PROBLEM_RELATE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_PROBLEM, operate=Operate.RELATE, bit_index=32
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 资源管理 - 知识库术语库
    RESOURCE_KNOWLEDGE_TERMBASE_READ = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_TERMBASE, operate=Operate.READ, bit_index=33
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_TERMBASE_CREATE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_TERMBASE, operate=Operate.CREATE, bit_index=34
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_TERMBASE_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_TERMBASE, operate=Operate.EDIT, bit_index=35
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_TERMBASE_DELETE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_TERMBASE, operate=Operate.DELETE, bit_index=36
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_TERMBASE_EXPORT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_TERMBASE, operate=Operate.EXPORT, bit_index=37
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 资源管理 - 知识库标签
    RESOURCE_KNOWLEDGE_TAG_READ = (
        Permission(group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_TAG, operate=Operate.READ, bit_index=38),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_TAG_CREATE = (
        Permission(group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_TAG, operate=Operate.CREATE, bit_index=39),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_TAG_EDIT = (
        Permission(group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_TAG, operate=Operate.EDIT, bit_index=40),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_TAG_DELETE = (
        Permission(group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_TAG, operate=Operate.DELETE, bit_index=41),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 资源管理 - 知识库对话用户
    RESOURCE_KNOWLEDGE_CHAT_USER_READ = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_CHAT_USER, operate=Operate.READ, bit_index=42
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_CHAT_USER_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_CHAT_USER, operate=Operate.EDIT, bit_index=43
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 系统知识库独立功能权限；已有权限 ID 和位序保持不变。
    RESOURCE_KNOWLEDGE_MCP_CONFIG = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE,
            sub_group=Group.SYSTEM_RES_KNOWLEDGE,
            operate=Operate.MCP_CONFIG,
            bit_index=44,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_IMAGE_READ = (
        Permission(group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_IMAGE, operate=Operate.READ, bit_index=46),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_IMAGE_CREATE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_IMAGE, operate=Operate.CREATE, bit_index=47
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_IMAGE_EDIT = (
        Permission(group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_IMAGE, operate=Operate.EDIT, bit_index=48),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_IMAGE_DELETE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_IMAGE, operate=Operate.DELETE, bit_index=49
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_IMAGE_DOWNLOAD_SOURCE_FILE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_IMAGE, operate=Operate.DOWNLOAD, bit_index=50
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_IMAGE_GENERATE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_IMAGE, operate=Operate.GENERATE, bit_index=51
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_IMAGE_VECTOR = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_IMAGE, operate=Operate.VECTOR, bit_index=52
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_IMAGE_MIGRATE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_IMAGE, operate=Operate.MIGRATE, bit_index=53
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_IMAGE_TAG = (
        Permission(group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_IMAGE, operate=Operate.TAG, bit_index=54),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_IMAGE_REPLACE = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_IMAGE, operate=Operate.REPLACE, bit_index=55
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_IMAGE_TOKEN = (
        Permission(group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_IMAGE, operate=Operate.TOKEN, bit_index=56),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_SCHEDULED_SYNC_READ = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_SCHEDULED_SYNC, operate=Operate.READ, bit_index=57
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_SCHEDULED_SYNC_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE, sub_group=Group.SYSTEM_SCHEDULED_SYNC, operate=Operate.EDIT, bit_index=58
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_STRATEGY_READ = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE,
            sub_group=Group.SYSTEM_DOCUMENT_STRATEGY,
            operate=Operate.READ,
            bit_index=59,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_DOCUMENT_STRATEGY_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE,
            sub_group=Group.SYSTEM_DOCUMENT_STRATEGY,
            operate=Operate.EDIT,
            bit_index=60,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_EXTERNAL_SERVICE_READ = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE,
            sub_group=Group.SYSTEM_EXTERNAL_SERVICE,
            operate=Operate.READ,
            bit_index=61,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_EXTERNAL_SERVICE_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE,
            sub_group=Group.SYSTEM_EXTERNAL_SERVICE,
            operate=Operate.EDIT,
            bit_index=62,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_SETTING_READ = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE,
            sub_group=Group.SYSTEM_KNOWLEDGE_SETTING,
            operate=Operate.READ,
            bit_index=63,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_KNOWLEDGE_SETTING_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE,
            sub_group=Group.SYSTEM_KNOWLEDGE_SETTING,
            operate=Operate.EDIT,
            bit_index=64,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # 资源管理 - 知识库分词索引
    RESOURCE_KNOWLEDGE_TOKEN = (
        Permission(
            group=Group.SYSTEM_RES_KNOWLEDGE,
            sub_group=Group.SYSTEM_RES_KNOWLEDGE,
            operate=Operate.TOKEN,
            bit_index=65,
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # ==================== 资源管理 - 工具 ====================
    RESOURCE_TOOL_READ = (
        Permission(group=Group.SYSTEM_RES_TOOL, sub_group=Group.SYSTEM_RES_TOOL, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_TOOL_EDIT = (
        Permission(group=Group.SYSTEM_RES_TOOL, sub_group=Group.SYSTEM_RES_TOOL, operate=Operate.EDIT, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_TOOL_DELETE = (
        Permission(group=Group.SYSTEM_RES_TOOL, sub_group=Group.SYSTEM_RES_TOOL, operate=Operate.DELETE, bit_index=2),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_TOOL_EXPORT = (
        Permission(group=Group.SYSTEM_RES_TOOL, sub_group=Group.SYSTEM_RES_TOOL, operate=Operate.EXPORT, bit_index=3),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_TOOL_PUBLISH = (
        Permission(group=Group.SYSTEM_RES_TOOL, sub_group=Group.SYSTEM_RES_TOOL, operate=Operate.PUBLISH, bit_index=4),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_TOOL_AUTH = (
        Permission(group=Group.SYSTEM_RES_TOOL, sub_group=Group.SYSTEM_RES_TOOL, operate=Operate.AUTH, bit_index=5),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_TOOL_RELATE_RESOURCE_VIEW = (
        Permission(
            group=Group.SYSTEM_RES_TOOL, sub_group=Group.SYSTEM_RES_TOOL, operate=Operate.RELATE_VIEW, bit_index=6
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_TOOL_EXECUTE_RECORD = (
        Permission(group=Group.SYSTEM_RES_TOOL, sub_group=Group.SYSTEM_RES_TOOL, operate=Operate.RECORD, bit_index=7),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_TOOL_TRIGGER_READ = (
        Permission(
            group=Group.SYSTEM_RES_TOOL, sub_group=Group.SYSTEM_RES_TOOL, operate=Operate.TRIGGER_READ, bit_index=8
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_TOOL_TRIGGER_CREATE = (
        Permission(
            group=Group.SYSTEM_RES_TOOL, sub_group=Group.SYSTEM_RES_TOOL, operate=Operate.TRIGGER_CREATE, bit_index=9
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_TOOL_TRIGGER_EDIT = (
        Permission(
            group=Group.SYSTEM_RES_TOOL, sub_group=Group.SYSTEM_RES_TOOL, operate=Operate.TRIGGER_EDIT, bit_index=10
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_TOOL_TRIGGER_DELETE = (
        Permission(
            group=Group.SYSTEM_RES_TOOL, sub_group=Group.SYSTEM_RES_TOOL, operate=Operate.TRIGGER_DELETE, bit_index=11
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # ==================== 资源管理 - 模型 ====================
    RESOURCE_MODEL_READ = (
        Permission(group=Group.SYSTEM_RES_MODEL, sub_group=Group.SYSTEM_RES_MODEL, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_MODEL_EDIT = (
        Permission(group=Group.SYSTEM_RES_MODEL, sub_group=Group.SYSTEM_RES_MODEL, operate=Operate.EDIT, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_MODEL_DELETE = (
        Permission(group=Group.SYSTEM_RES_MODEL, sub_group=Group.SYSTEM_RES_MODEL, operate=Operate.DELETE, bit_index=2),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_MODEL_AUTH = (
        Permission(group=Group.SYSTEM_RES_MODEL, sub_group=Group.SYSTEM_RES_MODEL, operate=Operate.AUTH, bit_index=3),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    RESOURCE_MODEL_RELATE_RESOURCE_VIEW = (
        Permission(
            group=Group.SYSTEM_RES_MODEL, sub_group=Group.SYSTEM_RES_MODEL, operate=Operate.RELATE_VIEW, bit_index=4
        ),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN],
            category=Category.RESOURCE,
            is_ee=is_ee,
            scope=[PermissionScopeConstants.SYSTEM],
        ),
    )

    # ==================== 操作日志 ====================
    OPERATION_LOG_READ = (
        Permission(group=Group.OPERATION_LOG, sub_group=Group.OPERATION_LOG, operate=Operate.READ, bit_index=0),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.OPERATION_LOG, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    OPERATION_LOG_EXPORT = (
        Permission(group=Group.OPERATION_LOG, sub_group=Group.OPERATION_LOG, operate=Operate.EXPORT, bit_index=1),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.OPERATION_LOG, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    OPERATION_LOG_CLEAR_POLICY = (
        Permission(group=Group.OPERATION_LOG, sub_group=Group.OPERATION_LOG, operate=Operate.CLEAR_POLICY, bit_index=2),
        PermissionMeta(
            role_list=[RoleConstants.ADMIN], category=Category.OPERATION_LOG, scope=[PermissionScopeConstants.SYSTEM]
        ),
    )

    def __init__(self, value, meta):
        self._value_ = value
        self.meta = meta

    def _build_workspace_permission(self, resource_id_key=None):
        def permission_factory(_, kwargs):
            return Permission(
                group=self.value.group,
                sub_group=self.value.sub_group,
                operate=self.value.operate,
                bit_index=self.value.bit_index,
                workspace_id=kwargs.get("workspace_id"),
                resource_id=kwargs.get(resource_id_key) if resource_id_key else None,
            )

        return permission_factory

    def get_workspace_application_permission(self):
        return self._build_workspace_permission(resource_id_key="application_id")

    def get_workspace_knowledge_permission(self):
        return self._build_workspace_permission(resource_id_key="knowledge_id")

    def get_workspace_model_permission(self):
        return self._build_workspace_permission(resource_id_key="model_id")

    def get_workspace_tool_permission(self):
        return self._build_workspace_permission(resource_id_key="tool_id")

    def get_workspace_permission(self):
        return self._build_workspace_permission()

    def get_workspace_permission_workspace_manage_role(self):
        """
        工作空间管理员的特权权限
        @return:  工作空间管理员特权权限
        """

        def permission_factory(_, kwargs):
            return Permission(
                group=self.value.group,
                sub_group=self.value.sub_group,
                operate=self.value.operate,
                bit_index=self.value.bit_index,
                workspace_id=kwargs.get("workspace_id"),
                flag=RoleConstants.WORKSPACE_MANAGE.value,
            )

        return permission_factory


def group_by_all_resource_permissions() -> Dict[str, List[Permission]]:
    grouped = {}

    for _permission in PermissionConstants:
        meta = _permission.meta
        if meta.resource_permission_group_list:
            for group in meta.resource_permission_group_list:
                _array = grouped.get(str(group)) or []
                _array.append(_permission)
                grouped[str(group)] = _array
    return dict(grouped)


def group_permissions_by_scope() -> Dict[str, List[Permission]]:
    grouped = {}

    for _permission in PermissionConstants:
        meta = _permission.meta
        if meta.scope:
            for scope_item in meta.scope:
                _array = grouped.get(scope_item) or []
                _array.append(_permission)
                grouped[scope_item] = _array
    return dict(grouped)


def group_permissions_by_role() -> Dict[str, List[Permission]]:
    grouped = {}

    for _permission in PermissionConstants:
        meta = _permission.meta
        if meta.role_list:
            for role_item in meta.role_list:
                role_item = str(role_item)
                _array = grouped.get(role_item) or []
                _array.append(_permission)
                grouped[role_item] = _array
    return dict(grouped)


# 权限字符串与权限对象的Map
PERMISSION_STR_MAP = {_permission.value.__str__(): _permission for _permission in PermissionConstants}

# 资源组Map
RESOURCE_PERMISSION_MAP = group_by_all_resource_permissions()

# 权限 SCOPE Map
SCOPE_PERMISSION_MAP = group_permissions_by_scope()

# 角色 Map
ROLE_PERMISSION_MAP = group_permissions_by_role()
