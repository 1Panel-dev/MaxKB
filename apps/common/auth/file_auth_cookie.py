# coding=utf-8
"""
文件凭证 cookie。

浏览器直接加载 ./oss/file/{id}（回答、知识库内容中的图片与链接）时无法携带请求头，靠该 cookie 鉴权，值与登录令牌相同。
令牌在服务端会话中随使用续期，cookie 只在登录时写入、有效期固定，令牌仍有效时 cookie 可能已过期或不存在；
因此每次加载页面都会调用的 profile 接口会按当前令牌重新写入，与登录写入使用相同的路径和属性。
"""

from django.http import HttpResponse

from maxkb.const import CONFIG

FILE_AUTH_COOKIE = "mk_file_auth"
FILE_AUTH_COOKIE_MAX_AGE = 7 * 24 * 3600


def get_admin_file_auth_cookie_path():
    """Admin 写入文件凭证 cookie 的路径。"""
    return CONFIG.get_admin_path()


def get_chat_file_auth_cookie_path(access_token=None):
    """对话用户写入文件凭证 cookie 的路径：单应用按其 accessToken，门户为 portal；登录、匿名认证、退出登录共用。"""
    return f"{CONFIG.get_chat_path().rstrip('/')}/{access_token or 'portal'}"


def get_request_token(request):
    """读取 Authorization 请求头中的 Bearer token，没有时返回 None。"""
    auth = request.META.get("HTTP_AUTHORIZATION") or ""
    return auth[7:] if auth.startswith("Bearer ") and auth[7:] else None


def _samesite(request):
    # HTTPS 下对话页可能以 iframe 嵌入第三方页面，需要允许跨站携带
    return "None" if request.is_secure() else "Lax"


def set_file_auth_cookie(request, response: HttpResponse, token: str, path: str):
    """写入文件凭证 cookie；每次写入都重新计算有效期。"""
    response.set_cookie(
        FILE_AUTH_COOKIE,
        value=token,
        max_age=FILE_AUTH_COOKIE_MAX_AGE,
        path=path,
        secure=request.is_secure(),
        httponly=True,
        samesite=_samesite(request),
    )
    return response


def delete_file_auth_cookie(request, response: HttpResponse, path: str):
    """删除文件凭证 cookie；该 cookie 为 HttpOnly，前端无法自行清除。"""
    response.delete_cookie(FILE_AUTH_COOKIE, path=path, samesite=_samesite(request))
    return response
