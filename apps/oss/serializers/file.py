# coding=utf-8
import re
import urllib
from types import SimpleNamespace

import uuid_utils.compat as uuid
from django.db.models.functions import Cast

from application.models import Application, ApplicationAccessToken, Chat
from application.serializers.application_chat_link import is_public_chat_attachment
from common.auth.authentication import get_is_permissions
from common.auth.common import parse_token, SystemToken, ChatToken
from common.auth.constants.chat_permission_constants import ChatPermissionConstants
from common.auth.constants.operate_constants import Operate
from common.auth.constants.permission_constants import PermissionConstants
from common.auth.constants.role_constants import RoleConstants
from common.auth.handle.impl.user_token import get_auth
from common.auth.handle.impl.chat_user_token import (
    get_auth as get_chat_auth,
    is_login_session,
    validate_chat_user_session,
)
from common.auth.struct.permission import Permission
from common.constants.authentication_type import AuthenticationType
from common.database_model_manage.database_model_manage import DatabaseModelManage
from common.exception.app_exception import AppApiException, AppAuthenticationFailed, AppUnauthorizedFailed, NotFound404
from django.db.models import QuerySet, CharField
from django.http import HttpResponse, StreamingHttpResponse
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from homepage.serializers.homepage import (
    has_extends_workspace_manage_permission,
    has_user_permission,
    hasPermission,
    is_extends_workspace_manage,
    is_workspace_manage,
)
from knowledge.models import (
    Document,
    DocumentResourceType,
    File,
    FileSourceType,
    Knowledge,
    KnowledgeScope,
    Paragraph,
    PublicFileAccess,
)
from knowledge.services import validate_knowledge_file_size
from knowledge.services.image_documents import get_image_document_thumbnail
from knowledge.services.paragraph_assets import IMAGE_PATTERN
from maxkb.const import CONFIG
from rest_framework import serializers
from system_manage.models import (
    ChatUser,
    ChatUserApiKey,
    WorkspaceUserGroupResourcePermission,
    WorkspaceUserResourcePermission,
)
from system_manage.models.resource_mapping import ResourceMapping, ResourceType
from tools.models import Tool, ToolScope, ToolType
from tools.serializers.tool import UploadedFileField
from users.models import User

mime_types = {
    "html": "text/html",
    "htm": "text/html",
    "shtml": "text/html",
    "css": "text/css",
    "xml": "text/xml",
    "gif": "image/gif",
    "jpeg": "image/jpeg",
    "jpg": "image/jpeg",
    "js": "application/javascript",
    "atom": "application/atom+xml",
    "rss": "application/rss+xml",
    "mml": "text/mathml",
    "txt": "text/plain",
    "jad": "text/vnd.sun.j2me.app-descriptor",
    "wml": "text/vnd.wap.wml",
    "htc": "text/x-component",
    "avif": "image/avif",
    "png": "image/png",
    "svg": "image/svg+xml",
    "svgz": "image/svg+xml",
    "tif": "image/tiff",
    "tiff": "image/tiff",
    "wbmp": "image/vnd.wap.wbmp",
    "webp": "image/webp",
    "ico": "image/x-icon",
    "jng": "image/x-jng",
    "bmp": "image/x-ms-bmp",
    "woff": "font/woff",
    "woff2": "font/woff2",
    "jar": "application/java-archive",
    "war": "application/java-archive",
    "ear": "application/java-archive",
    "json": "application/json",
    "hqx": "application/mac-binhex40",
    "doc": "application/msword",
    "pdf": "application/pdf",
    "ps": "application/postscript",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "eps": "application/postscript",
    "ai": "application/postscript",
    "rtf": "application/rtf",
    "m3u8": "application/vnd.apple.mpegurl",
    "kml": "application/vnd.google-earth.kml+xml",
    "kmz": "application/vnd.google-earth.kmz",
    "xls": "application/vnd.ms-excel",
    "eot": "application/vnd.ms-fontobject",
    "ppt": "application/vnd.ms-powerpoint",
    "odg": "application/vnd.oasis.opendocument.graphics",
    "odp": "application/vnd.oasis.opendocument.presentation",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
    "odt": "application/vnd.oasis.opendocument.text",
    "wmlc": "application/vnd.wap.wmlc",
    "wasm": "application/wasm",
    "7z": "application/x-7z-compressed",
    "cco": "application/x-cocoa",
    "jardiff": "application/x-java-archive-diff",
    "jnlp": "application/x-java-jnlp-file",
    "run": "application/x-makeself",
    "pl": "application/x-perl",
    "pm": "application/x-perl",
    "prc": "application/x-pilot",
    "pdb": "application/x-pilot",
    "rar": "application/x-rar-compressed",
    "rpm": "application/x-redhat-package-manager",
    "sea": "application/x-sea",
    "swf": "application/x-shockwave-flash",
    "sit": "application/x-stuffit",
    "tcl": "application/x-tcl",
    "tk": "application/x-tcl",
    "der": "application/x-x509-ca-cert",
    "pem": "application/x-x509-ca-cert",
    "crt": "application/x-x509-ca-cert",
    "xpi": "application/x-xpinstall",
    "xhtml": "application/xhtml+xml",
    "xspf": "application/xspf+xml",
    "zip": "application/zip",
    "bin": "application/octet-stream",
    "exe": "application/octet-stream",
    "dll": "application/octet-stream",
    "deb": "application/octet-stream",
    "dmg": "application/octet-stream",
    "iso": "application/octet-stream",
    "img": "application/octet-stream",
    "msi": "application/octet-stream",
    "msp": "application/octet-stream",
    "msm": "application/octet-stream",
    "mid": "audio/midi",
    "midi": "audio/midi",
    "kar": "audio/midi",
    "mp3": "audio/mp3",
    "ogg": "audio/ogg",
    "m4a": "audio/x-m4a",
    "ra": "audio/x-realaudio",
    "3gpp": "video/3gpp",
    "3gp": "video/3gpp",
    "ts": "video/mp2t",
    "mp4": "video/mp4",
    "mpeg": "video/mpeg",
    "mpg": "video/mpeg",
    "mov": "video/quicktime",
    "webm": "video/webm",
    "flv": "video/x-flv",
    "m4v": "video/x-m4v",
    "mng": "video/x-mng",
    "asx": "video/x-ms-asf",
    "asf": "video/x-ms-asf",
    "wmv": "video/x-ms-wmv",
    "avi": "video/x-msvideo",
    "wav": "audio/wav",
    "flac": "audio/flac",
    "aac": "audio/aac",
    "opus": "audio/opus",
    "csv": "text/csv",
    "tsv": "text/tab-separated-values",
    "ics": "text/calendar",
}

audio_types = ["mp3", "wav", "ogg", "flac", "aac", "opus", "m4a"]
video_types = ["mp4", "m4v", "mov", "webm", "ogv", "3gp", "3gpp", "mpeg", "mpg", "ts", "flv", "avi", "wmv"]
# 音视频需要支持 Range，浏览器才能只取文件头读元数据、拖动进度条
range_types = {*audio_types, *video_types}
RANGE_NOT_SATISFIABLE = "not_satisfiable"


def parse_byte_range(http_range, file_size):
    """
    解析单段 Range 请求头，返回闭区间 (start, end)。
    无 Range、多段或格式不合法时返回 None，按完整内容响应；起始位置越界时返回 RANGE_NOT_SATISFIABLE。
    """
    match = re.fullmatch(r"\s*bytes=(\d*)-(\d*)\s*", http_range or "")
    if not match or not any(match.groups()):
        return None
    first, last = match.groups()
    if file_size == 0:
        return RANGE_NOT_SATISFIABLE
    if not first:
        # 后缀范围 bytes=-N：取最后 N 个字节
        suffix_length = int(last)
        if suffix_length == 0:
            return RANGE_NOT_SATISFIABLE
        return max(file_size - suffix_length, 0), file_size - 1
    start = int(first)
    end = min(int(last), file_size - 1) if last else file_size - 1
    if last and int(last) < start:
        return None
    if start >= file_size:
        return RANGE_NOT_SATISFIABLE
    return start, end


_PUBLIC_SOURCE_TYPES = (
    FileSourceType.TEMPORARY_120_MINUTE,
    FileSourceType.TEMPORARY_30_MINUTE,
    FileSourceType.TEMPORARY_1_DAY,
    FileSourceType.SYSTEM,
    FileSourceType.TOOL,
)


def _deny():
    raise AppUnauthorizedFailed(403, gettext("No permission to access"))


def _is_public_file(file):
    """工具图标等 TOOL 文件公开;工作流运行中生成的 TOOL 文件(如工具触发器产物)需按工具读权限鉴权"""
    from application.workflow.file_access import WORKFLOW_GENERATED

    if file.source_type == FileSourceType.TOOL and (file.meta or {}).get(WORKFLOW_GENERATED):
        return False
    return file.source_type in _PUBLIC_SOURCE_TYPES


def _knowledge_id_for_file_source(source_type, source_id):
    if source_type == FileSourceType.DOCUMENT:
        return QuerySet(Document).filter(id=source_id).values_list("knowledge_id", flat=True).first()
    if source_type == FileSourceType.PARAGRAPH:
        return QuerySet(Paragraph).filter(id=source_id).values_list("knowledge_id", flat=True).first()
    if source_type == FileSourceType.KNOWLEDGE:
        return source_id
    return None


def authorize_file_delete(file, request):
    if file.source_type == FileSourceType.TOOL:
        resource = Tool.objects.filter(id=file.source_id).first()
        kind, permission = "tool", PermissionConstants.TOOL_EDIT
    elif file.source_type in (FileSourceType.APPLICATION, FileSourceType.CHAT):
        if file.source_type == FileSourceType.CHAT:
            if str((file.meta or {}).get("user_id")) == str(request.user.id):
                return
            resource = Application.objects.filter(chat__id=file.source_id).first()
        else:
            resource = Application.objects.filter(id=file.source_id).first()
        kind, permission = "application", PermissionConstants.APPLICATION_EDIT
    elif file.source_type in (FileSourceType.DOCUMENT, FileSourceType.PARAGRAPH, FileSourceType.KNOWLEDGE):
        knowledge_id = _knowledge_id_for_file_source(file.source_type, file.source_id)
        resource = Knowledge.objects.filter(id=knowledge_id).first()
        kind = "knowledge"
        permission = PermissionConstants.KNOWLEDGE_EDIT
        if file.source_type != FileSourceType.KNOWLEDGE:
            (content_read,) = _knowledge_content_read_permissions(file) or (None,)
            if content_read is None:
                _deny()
            permission = (
                PermissionConstants.KNOWLEDGE_IMAGE_DELETE
                if content_read == PermissionConstants.KNOWLEDGE_IMAGE_READ.value
                else PermissionConstants.KNOWLEDGE_DOCUMENT_DELETE
            )
    else:
        if not get_is_permissions(request)(RoleConstants.ADMIN):
            _deny()
        return
    if resource is None:
        _deny()
    check = get_is_permissions(request, workspace_id=resource.workspace_id, **{f"{kind}_id": str(resource.id)})
    if getattr(resource, "scope", None) == "SHARED":
        allowed = check(RoleConstants.ADMIN, PermissionConstants[f"SHARED_{permission.name}"])
    else:
        allowed = check(
            RoleConstants.ADMIN,
            RoleConstants.WORKSPACE_MANAGE.get_workspace_role(),
            getattr(permission, f"get_workspace_{kind}_permission")(),
            permission.get_workspace_permission_workspace_manage_role(),
        )
    if not allowed:
        _deny()


def parse_file_token(mk_file_auth):
    if str(mk_file_auth).startswith("application-") or str(mk_file_auth).startswith("agent-"):
        # 如果是应用的key访问的话 那么就是能访问整个应用的文件 暂定
        _deny()
        pass
    if mk_file_auth.startswith("user-"):
        system_api_key_model = DatabaseModelManage.get_model("system_api_key")
        if not system_api_key_model:
            _deny()
        system_api_key = QuerySet(system_api_key_model).filter(secret_key=mk_file_auth).first()
        if system_api_key:
            return SystemToken(str(system_api_key.user_id), AuthenticationType.SYSTEM_USER)
        else:
            _deny()
    elif mk_file_auth.startswith("chat-"):
        # 对话用户 API Key（如导出的 Skills 下载对话文件），按该对话用户鉴权
        chat_user_api_key = QuerySet(ChatUserApiKey).filter(secret_key=mk_file_auth, is_active=True).first()
        chat_user = chat_user_api_key.user if chat_user_api_key else None
        if chat_user is None or not chat_user.is_active:
            _deny()
        # API Key 不区分登录方式，按用户/用户组授权鉴权（与 ChatUserKey 保持一致）
        return ChatToken(str(chat_user.id), AuthenticationType.CHAT_USER, chat_user.source, check_login_type=False)
    else:
        try:
            token = parse_token(token=mk_file_auth)
        except Exception:
            _deny()
        # 文件凭证 cookie 与登录令牌相同，同样受服务端会话约束，退出登录或改密后不能再下载文件
        if AuthenticationType(token.type) == AuthenticationType.CHAT_USER and is_login_session(token.login_type):
            try:
                validate_chat_user_session(mk_file_auth, ChatUser.objects.filter(id=token.id).first())
            except AppAuthenticationFailed:
                _deny()
        return token


def auth(file, mk_file_auth, *, allow_content_read=True):
    if file.source_type == FileSourceType.TOOL or (file.meta or {}).get("skill_file"):
        skill = Tool.objects.filter(tool_type=ToolType.SKILL, code=str(file.id)).first()
        if skill is not None or (file.meta or {}).get("skill_file"):
            if not mk_file_auth:
                _deny()
            token = parse_file_token(mk_file_auth)
            if AuthenticationType(token.type) != AuthenticationType.SYSTEM_USER:
                _deny()
            user = User.objects.filter(id=token.id, is_active=True).first()
            if user is None:
                _deny()
            if skill is None:
                if file.source_type == FileSourceType.TOOL or str((file.meta or {}).get("user_id")) != str(user.id):
                    _deny()
            else:
                request = SimpleNamespace(user=user, auth=get_auth(user))
                check = get_is_permissions(request, tool_id=str(skill.id), workspace_id=skill.workspace_id)
                if skill.scope == ToolScope.SHARED:
                    allowed = check(
                        RoleConstants.ADMIN,
                        PermissionConstants.SHARED_TOOL_EDIT,
                        PermissionConstants.SHARED_TOOL_EXPORT,
                    )
                else:
                    allowed = check(
                        RoleConstants.ADMIN,
                        RoleConstants.WORKSPACE_MANAGE.get_workspace_role(),
                        PermissionConstants.TOOL_EDIT.get_workspace_tool_permission(),
                        PermissionConstants.TOOL_EDIT.get_workspace_permission_workspace_manage_role(),
                        PermissionConstants.TOOL_EXPORT.get_workspace_tool_permission(),
                        PermissionConstants.TOOL_EXPORT.get_workspace_permission_workspace_manage_role(),
                    )
                if not allowed:
                    _deny()
            return
    if CONFIG.get("FILE_AUTH", "1") != "1":
        return
    # 公共/临时文件无需鉴权
    if _is_public_file(file):
        return
    # PublicFileAccess 中记录的文件允许公开访问
    if QuerySet(PublicFileAccess).filter(
        source_type="DINGTALK", source_id=str(file.id)
    ).exists() or is_public_chat_attachment(file):
        return
    if file.source_type == FileSourceType.APPLICATION_SETTINGS:
        return

    # 非公共文件,直接拒绝
    if mk_file_auth is None:
        _deny()
    token = parse_file_token(mk_file_auth)
    user_type = AuthenticationType(token.type)

    if user_type == AuthenticationType.CHAT_USER:
        _auth_chat(file, token)
    elif user_type == AuthenticationType.SYSTEM_USER:
        _auth_system(file, token.id, allow_content_read=allow_content_read)
    else:
        # 默认拒绝,避免枚举扩展后静默放行
        _deny()


def _auth_chat(file, token):
    user_id = token.id
    application_id = token.kwargs.get("application_id")
    if file.source_type == FileSourceType.APPLICATION:
        if application_id:
            if not token.application_id == file.source_id:
                _deny()
        else:
            user_auth = get_chat_auth(
                token.login_type,
                token.id,
                application_id,
                check_login_type=token.kwargs.get("check_login_type", True),
            )
            if not any(
                [
                    hasPermission(
                        user_auth,
                        _permission._build_workspace_permission("application_id")({"application_id": file.source_id}),
                    )
                    for _permission in ChatPermissionConstants
                ]
            ):
                _deny()
    if file.source_type == FileSourceType.CHAT:
        # 如果是当前用户的资源就有权限
        if file.meta.get("user_id") == user_id:
            return
        # 匿名用户还需满足应用的登录要求
        if token.login_type.upper() == str(Operate.ANNOTATION_AUTH):
            _check_anonymous_login(file.source_id)
        ## 如果当前用户能访问到这个对话,那么就有资源的访问权限
        if QuerySet(Chat).filter(chat_user_id=user_id, id=file.source_id, is_deleted=False).exists():
            return
        _deny()

    knowledge_id = _knowledge_id_for_file_source(file.source_type, file.source_id)
    if knowledge_id is None:
        _deny()
        return
    knowledge_id = str(knowledge_id)
    authentication = _knowledge_requires_authentication(knowledge_id)
    if authentication is None:
        _deny()
        return
    # 匿名用户没有对话用户授权：只能访问未开启授权、且关联到免登录应用的知识库文件
    if token.login_type.upper() == str(Operate.ANNOTATION_AUTH):
        if authentication:
            _deny()
        _check_knowledge_mapped_to_application(knowledge_id)
        return
    # 与检索一致：未开启对话用户授权时所有对话用户均可访问
    if not authentication:
        return

    get_authorized = DatabaseModelManage.get_model("get_knowledge_list_of_authorized")
    if get_authorized is None or knowledge_id not in set(map(str, get_authorized(user_id, [knowledge_id]))):
        _deny()


def _knowledge_requires_authentication(knowledge_id):
    """返回知识库 meta.authentication；知识库不存在时返回 None"""
    row = QuerySet(Knowledge).filter(id=knowledge_id).values("meta").first()
    if row is None:
        return None
    return bool((row.get("meta") or {}).get("authentication", False))


def _check_anonymous_login(chat_id):
    access_token = ApplicationAccessToken.objects.filter(
        application__chat__id=chat_id,
        application__chat__is_deleted=False,
    ).first()
    if access_token and access_token.authentication and access_token.authentication_value.get("type") == "login":
        _deny()


def _check_knowledge_mapped_to_application(knowledge_id):
    if knowledge_id is None:
        _deny()
    exists = (
        QuerySet(ResourceMapping)
        .filter(
            source_type=ResourceType.APPLICATION,
            source_id__in=QuerySet(ApplicationAccessToken)
            .filter(is_active=True, authentication=False)
            .values_list(Cast("application_id", output_field=CharField()), flat=True),
            target_type=ResourceType.KNOWLEDGE,
            target_id=str(knowledge_id),
        )
        .exists()
    )
    if not exists:
        _deny()


def _knowledge_content_read_permissions(file):
    # 导入预览文件先归属于知识库，保存后按文档或分段归属判断。
    resource_type = DocumentResourceType.DOCUMENT if file.source_type == FileSourceType.KNOWLEDGE else None
    if file.source_type == FileSourceType.DOCUMENT:
        resource_type = QuerySet(Document).filter(id=file.source_id).values_list("resource_type", flat=True).first()
    elif file.source_type == FileSourceType.PARAGRAPH:
        resource_type = (
            QuerySet(Paragraph).filter(id=file.source_id).values_list("document__resource_type", flat=True).first()
        )
    if resource_type == DocumentResourceType.DOCUMENT:
        return (PermissionConstants.KNOWLEDGE_DOCUMENT_READ.value,)
    if resource_type == DocumentResourceType.IMAGE:
        return (PermissionConstants.KNOWLEDGE_IMAGE_READ.value,)
    return ()


def _is_embedded_document_image(file, knowledge_id):
    paragraphs = Paragraph.objects.filter(
        knowledge_id=knowledge_id,
        document__knowledge_id=knowledge_id,
        document__resource_type=DocumentResourceType.DOCUMENT,
    )
    if file.source_type == FileSourceType.PARAGRAPH:
        paragraphs = paragraphs.filter(id=file.source_id)
    elif file.source_type == FileSourceType.DOCUMENT:
        if Document.objects.filter(id=file.source_id, meta__source_file_id=str(file.id)).exists():
            return False
        paragraphs = paragraphs.filter(document_id=file.source_id)
    if paragraphs.filter(assets__file_id=file.id, assets__asset_type="image").exists():
        return True
    # Older imports kept images under the document or knowledge base with only a Markdown reference.
    if not mime_types.get(file.file_name.rsplit(".", 1)[-1].lower(), "").startswith("image/"):
        return False
    file_id = str(file.id)
    contents = paragraphs.filter(content__contains=f"/oss/file/{file_id}").values_list("content", flat=True)
    return any(
        match["file_id"] == file_id for content in contents.iterator() for match in IMAGE_PATTERN.finditer(content)
    )


def _auth_system(file, user_id, *, allow_content_read=True):
    user = QuerySet(User).filter(id=user_id).first()
    if not user:
        _deny()
    user_auth = get_auth(user)

    if file.source_type == FileSourceType.CHAT:
        # 调试等场景可能使用前端生成的会话 ID,首条消息发送前 Chat 记录尚未创建;
        # 文件归属者为当前用户时直接放行。
        if file.meta.get("user_id") == user_id:
            return
        application = QuerySet(Application).filter(chat__id=file.source_id).first()
        if application is None:
            _deny()
        _check_workspace_resource_permission(
            user_auth,
            user_id,
            workspace_id=application.workspace_id,
            target_id=application.id,
            auth_target_type="APPLICATION",
            read_permission=PermissionConstants.APPLICATION_READ.value,
        )
    elif file.source_type == FileSourceType.APPLICATION:
        application = QuerySet(Application).filter(id=file.source_id).first()
        if application is None:
            _deny()
        _check_workspace_resource_permission(
            user_auth,
            user_id,
            workspace_id=application.workspace_id,
            target_id=application.id,
            auth_target_type="APPLICATION",
            read_permission=PermissionConstants.APPLICATION_READ.value,
        )
    elif file.source_type in (FileSourceType.DOCUMENT, FileSourceType.PARAGRAPH, FileSourceType.KNOWLEDGE):
        knowledge_id = _knowledge_id_for_file_source(file.source_type, file.source_id)
        knowledge = QuerySet(Knowledge).filter(id=knowledge_id).first() if knowledge_id else None
        if knowledge is None:
            _deny()
        # 系统管理员通过资源管理查看知识库文件，不依赖工作空间成员或资源授权。
        if str(RoleConstants.ADMIN) in user_auth.roles:
            return
        if allow_content_read and knowledge.scope == KnowledgeScope.SHARED:
            check = get_is_permissions(SimpleNamespace(user=user, auth=user_auth))
            if (
                file.source_type == FileSourceType.DOCUMENT
                and check(PermissionConstants.SHARED_KNOWLEDGE_IMAGE_READ)
                and Document.objects.filter(
                    id=file.source_id,
                    knowledge_id=knowledge.id,
                    resource_type=DocumentResourceType.IMAGE,
                    meta__source_file_id=str(file.id),
                ).exists()
            ):
                return
            if check(PermissionConstants.SHARED_KNOWLEDGE_DOCUMENT_READ) and _is_embedded_document_image(
                file, knowledge.id
            ):
                return
        _check_workspace_resource_permission(
            user_auth,
            user_id,
            workspace_id=knowledge.workspace_id,
            target_id=knowledge.id,
            auth_target_type="KNOWLEDGE",
            read_permission=PermissionConstants.KNOWLEDGE_READ.value,
            additional_read_permissions=_knowledge_content_read_permissions(file) if allow_content_read else (),
        )
    elif file.source_type == FileSourceType.TOOL:
        # 仅工作流生成的 TOOL 文件会走到这里(其余 TOOL 文件公开)
        tool = QuerySet(Tool).filter(id=file.source_id).first()
        if tool is None:
            _deny()
        if str(RoleConstants.ADMIN) in user_auth.roles:
            return
        _check_workspace_resource_permission(
            user_auth,
            user_id,
            workspace_id=tool.workspace_id,
            target_id=tool.id,
            auth_target_type="TOOL",
            read_permission=PermissionConstants.TOOL_READ.value,
        )
    else:
        _deny()


def _check_workspace_resource_permission(
    user_auth,
    user_id,
    *,
    workspace_id,
    target_id,
    auth_target_type,
    read_permission: Permission,
    additional_read_permissions=(),
):
    if is_workspace_manage(user_auth, workspace_id):
        return
    read_permissions = (read_permission, *additional_read_permissions)
    if is_extends_workspace_manage(user_auth, workspace_id) and any(
        has_extends_workspace_manage_permission(user_auth, permission, workspace_id) for permission in read_permissions
    ):
        return

    permission_list = (
        ["VIEW", "MANAGE", "ROLE"]
        if any(has_user_permission(user_auth, permission, workspace_id) for permission in read_permissions)
        else ["VIEW", "MANAGE"]
    )
    if (
        QuerySet(WorkspaceUserResourcePermission)
        .filter(
            target=target_id,
            workspace_id=workspace_id,
            user_id=user_id,
            auth_target_type=auth_target_type,
            permission_list__overlap=permission_list,
        )
        .exists()
    ):
        return
    if (
        QuerySet(WorkspaceUserGroupResourcePermission)
        .filter(
            target=target_id,
            workspace_id=workspace_id,
            user_group__user_relations__user_id=user_id,
            auth_target_type=auth_target_type,
            permission_list__overlap=permission_list,
        )
        .exists()
    ):
        return
    _deny()


class FileSerializer(serializers.Serializer):
    file = UploadedFileField(required=True, label=_("file"))
    meta = serializers.JSONField(required=False, allow_null=True)
    source_id = serializers.CharField(
        required=False, allow_null=True, label=_("source id"), default=FileSourceType.TEMPORARY_120_MINUTE.value
    )
    source_type = serializers.ChoiceField(
        choices=FileSourceType.choices,
        required=False,
        allow_null=True,
        label=_("source type"),
        default=FileSourceType.TEMPORARY_120_MINUTE,
    )

    def upload(self, with_valid=True, user_id=None):
        if with_valid:
            self.is_valid(raise_exception=True)
        source_type = self.data.get("source_type")
        if source_type in (
            FileSourceType.KNOWLEDGE.value,
            FileSourceType.DOCUMENT.value,
            FileSourceType.PARAGRAPH.value,
        ):
            knowledge_id = _knowledge_id_for_file_source(source_type, self.data.get("source_id"))
            if knowledge_id is None and source_type != FileSourceType.KNOWLEDGE.value:
                raise AppApiException(
                    500,
                    _("Paragraph id does not exist")
                    if source_type == FileSourceType.PARAGRAPH.value
                    else _("Document id does not exist"),
                )
            knowledge = QuerySet(Knowledge).filter(id=knowledge_id).first()
            if knowledge is None:
                raise AppApiException(500, _("Knowledge id does not exist"))
            validate_knowledge_file_size(knowledge, [self.data.get("file")])
        meta = self.data.get("meta", None)
        if not meta:
            meta = {"debug": True}
        if user_id:
            meta["user_id"] = user_id
        file_id = meta.get("file_id", uuid.uuid7())
        file = File(
            id=file_id,
            file_name=self.data.get("file").name,
            meta=meta,
            source_id=self.data.get("source_id") or FileSourceType.TEMPORARY_120_MINUTE.value,
            source_type=self.data.get("source_type") or FileSourceType.TEMPORARY_120_MINUTE,
        )
        file.save(self.data.get("file").read())
        return f"./oss/file/{file_id}"

    class Operate(serializers.Serializer):
        id = serializers.UUIDField(required=True)
        http_range = serializers.CharField(
            required=False,
            allow_blank=True,
            allow_null=True,
            label=_("HTTP Range"),
            help_text=_('HTTP Range header for partial content requests, e.g., "bytes=0-1023"'),
        )

        def get(self, mk_file_auth=None, with_valid=True, *, with_file_auth=True, thumbnail=False):
            """File auth is required unless the caller already authorized this download."""
            if with_valid:
                self.is_valid(raise_exception=True)
            file_id = self.data.get("id")
            file = QuerySet(File).filter(id=file_id).first()
            if file is None:
                raise NotFound404(404, _("File not found"))
            if with_file_auth:
                auth(file, mk_file_auth)
            if thumbnail:
                return HttpResponse(
                    get_image_document_thumbnail(file),
                    content_type="image/png",
                    headers={"Cache-Control": "private, no-cache"},
                )
            file_type = file.file_name.split(".")[-1].lower()
            content_type = mime_types.get(file_type, "application/octet-stream")
            encoded_filename = urllib.parse.quote(file.file_name)
            if file_type in range_types:
                return self.handle_media(file, content_type, encoded_filename)

            # 对于其他类型文件，返回完整内容
            headers = {"Content-Type": content_type, "Content-Disposition": f"attachment; filename={encoded_filename}"}
            return HttpResponse(file.get_bytes(), status=200, headers=headers)

        def handle_media(self, file, content_type, encoded_filename):
            """音视频支持 Range：SeaweedFS 文件直接按范围读取存储，旧的 pg 文件读出完整内容后切片。"""
            stored_size = file.get_stored_size()
            file_bytes = file.get_bytes() if stored_size is None else None
            file_size = len(file_bytes) if file_bytes is not None else stored_size

            def read(start, end):
                if file_bytes is not None:
                    return [file_bytes[start : end + 1]]
                return file.get_bytes_stream(start, end + 1)

            byte_range = parse_byte_range(self.data.get("http_range"), file_size)
            if byte_range is None:
                start, end, status = 0, file_size - 1, 200
                disposition = f"attachment; filename={encoded_filename}"
            elif byte_range == RANGE_NOT_SATISFIABLE:
                return HttpResponse(
                    status=416, headers={"Content-Range": f"bytes */{file_size}", "Accept-Ranges": "bytes"}
                )
            else:
                (start, end), status = byte_range, 206
                disposition = f"inline; filename={encoded_filename}"

            response = StreamingHttpResponse(
                read(start, end) if file_size else [], status=status, content_type=content_type
            )
            response["Accept-Ranges"] = "bytes"
            response["Content-Length"] = str(max(end - start + 1, 0))
            response["Content-Disposition"] = disposition
            if status == 206:
                response["Content-Range"] = f"bytes {start}-{end}/{file_size}"
            return response

        def delete(self, request):
            self.is_valid(raise_exception=True)
            file_id = self.data.get("id")
            file = QuerySet(File).filter(id=file_id).first()
            if file is not None:
                if file.source_type in (
                    FileSourceType.TEMPORARY_120_MINUTE,
                    FileSourceType.TEMPORARY_30_MINUTE,
                    FileSourceType.TEMPORARY_1_DAY,
                ):
                    # 上传取消使用已认证用户，公开预览权限不等于删除权限。
                    if str((file.meta or {}).get("user_id")) != str(request.user.id):
                        _deny()
                else:
                    authorize_file_delete(file, request)
                file.delete()
            return True


def get_url_content(url, application_id: str):
    application = Application.objects.filter(id=application_id).first()
    if application is None:
        raise AppApiException(500, _("Application does not exist"))
    if not application.file_upload_enable:
        raise AppApiException(500, _("File upload is not enabled"))
    file_limit = 50 * 1024 * 1024
    if application.file_upload_setting and application.file_upload_setting.get("fileLimit"):
        file_limit = application.file_upload_setting.get("fileLimit") * 1024 * 1024
    from oss.url_fetch import fetch_public_url

    try:
        response = fetch_public_url(url, file_limit)
    except Exception as e:
        raise AppApiException(500, str(e)) from e
    return {key: response[key] for key in ("status_code", "Content-Type", "Content-Length", "content")}
