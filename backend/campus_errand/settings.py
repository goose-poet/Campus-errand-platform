"""[A13] Django settings for the Campus Errand Platform.

Everything the database needs lives here: the SQLite connection options that make
concurrent writes safe (WAL + IMMEDIATE transactions), the custom user model, the
DRF token setup and the CORS allow-list for the Vite dev server.

Values that differ per machine (secret key, debug flag, allowed hosts) are read
from environment variables with development defaults, so a fresh clone runs
without any .env file.

中文：本文件是数据库与接口层的总配置：让并发写安全的 SQLite 连接参数（WAL + IMMEDIATE
事务）、自定义用户模型、DRF 的 Token 方案、以及给 Vite 开发服务器用的 CORS 白名单。
随机器变化的值（密钥、调试开关、允许的主机）走环境变量并给出开发默认值，因此新克隆的
仓库不建 .env 也能直接跑起来。
"""

import os
from pathlib import Path

# backend/ is the directory that contains manage.py
BASE_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# [A13] Core
# ---------------------------------------------------------------------------
def env_bool(name: str, default: bool) -> bool:
    """Read a boolean environment flag such as DEBUG=true."""
    return os.environ.get(name, str(default)).strip().lower() in {'1', 'true', 'yes', 'on'}


SECRET_KEY = os.environ.get(
    'DJANGO_SECRET_KEY',
    'dev-only-insecure-key-change-before-any-real-deployment',
)
DEBUG = env_bool('DJANGO_DEBUG', True)
ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
    if h.strip()
]


# ---------------------------------------------------------------------------
# [A13] Applications
#
# No django.contrib.admin: the operator console is the React page (/admin), so the
# admin site, messages and staticfiles apps are not needed and would only add
# tables and middleware. sessions + auth are kept because AuthenticationMiddleware
# needs the session framework and `createsuperuser` needs auth.
#
# 中文：不装 django.contrib.admin —— 运营后台是 React 的 /admin 页面，装了只会多出表与
# 中间件。保留 sessions 与 auth，因为 AuthenticationMiddleware 依赖会话框架，
# createsuperuser 也依赖 auth。
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    'django.contrib.contenttypes',
    'django.contrib.auth',
    'django.contrib.sessions',
    'rest_framework',
    'rest_framework.authtoken',
    'corsheaders',
    'errand',
]

# CorsMiddleware must sit above CommonMiddleware so preflight responses are not
# intercepted by CSRF or redirect handling.
# 中文：CorsMiddleware 必须排在 CommonMiddleware 之前，否则预检响应会被 CSRF 或重定向
# 逻辑拦截。
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'campus_errand.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
            ],
        },
    },
]

WSGI_APPLICATION = 'campus_errand.wsgi.application'


# ---------------------------------------------------------------------------
# [A13] Database
#
# OPTIONS does the heavy lifting:
#   timeout            20s of busy-wait before "database is locked" (busy_timeout)
#   init_command       WAL (readers never block writers) + NORMAL sync
#   transaction_mode   BEGIN IMMEDIATE, so a write transaction takes the write lock
#                      up front instead of failing when upgrading a read lock
# `init_command` and `transaction_mode` require Django 5.1+ - which is why the
# requirements pin 5.1.15 rather than 5.0.
#
# 中文：连接参数承担了关键职责——timeout 让写锁冲突排队 20 秒而不是立刻报错；
# init_command 打开 WAL（读不阻塞写）并把同步级别设为 NORMAL；transaction_mode 让事务
# 一开始就用 BEGIN IMMEDIATE 拿写锁，避免"先读后写"升级锁失败。这两个选项要求
# Django 5.1+，这也是 requirements 钉 5.1.15 而不是 5.0 的原因。
# ---------------------------------------------------------------------------
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': Path(os.environ.get('DJANGO_DB_PATH', BASE_DIR / 'db.sqlite3')),
        'OPTIONS': {
            'timeout': 20,
            'init_command': (
                'PRAGMA journal_mode=WAL;'
                'PRAGMA synchronous=NORMAL;'
                'PRAGMA foreign_keys=ON;'
            ),
            'transaction_mode': 'IMMEDIATE',
        },
        # Concurrency tests must run on a real file, not the default in-memory
        # test database: threads would otherwise each get their own private
        # database and the race would never happen.
        # 中文：并发测试必须用文件型测试库。默认的内存库会让每个线程拿到各自独立的库，
        # 竞态根本不会发生，"并发测试"会永远通过。
        'TEST': {
            'NAME': BASE_DIR / 'test_concurrency.sqlite3',
        },
    }
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTH_USER_MODEL = 'errand.User'

# Password rules live in the serializer (F01: 8-64 chars, letters and digits).
# Django's own validators are left empty so seeded demo accounts such as
# `123456` are not rejected during data generation.
# 中文：密码规则放在序列化器（F01：8–64 位、含字母与数字）。这里清空 Django 自带的
# 校验器，避免种子数据里的演示账号（如 123456）被拒绝。
AUTH_PASSWORD_VALIDATORS = []


# ---------------------------------------------------------------------------
# [A13] Internationalisation
#
# The schema stores UTC text (see schema.sql). USE_TZ=True keeps Django's
# adapters in UTC too, so Python datetime and stored text always agree.
# 中文：库里存的是 UTC 文本（见 schema.sql）。USE_TZ=True 让 Django 的适配器也工作在
# UTC，Python 的 datetime 与库里的文本才不会差 8 小时。
# ---------------------------------------------------------------------------
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = False
USE_TZ = True

STATIC_URL = 'static/'


# ---------------------------------------------------------------------------
# [A13] Django REST Framework
#
# TokenAuthentication only: the SPA sends `Authorization: Token <key>` and never
# relies on cookies, which keeps CSRF out of the client code.
# The exception handler and pagination class are the two project-wide pieces of
# the API contract: every error becomes {code, message, fields?} and every list
# endpoint becomes {count, page, page_size, results}.
# 中文：只用 TokenAuthentication —— 前端发 `Authorization: Token <key>`，不依赖 Cookie，
# 客户端因此完全不用管 CSRF。异常处理器与分页类是接口契约的两个全局落点：所有错误统一
# 为 {code, message, fields?}，所有列表统一为 {count, page, page_size, results}。
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.TokenAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_PAGINATION_CLASS': 'errand.utils.StandardPagination',
    'PAGE_SIZE': 20,
    'EXCEPTION_HANDLER': 'errand.utils.api_exception_handler',
    'COERCE_DECIMAL_TO_STRING': False,
}


# ---------------------------------------------------------------------------
# [A13] CORS
#
# Only the Vite dev server may call the API from a browser. Credentials stay off
# because authentication travels in the Authorization header, not in cookies.
# 中文：只放行 Vite 开发服务器。凭证开关保持关闭——身份放在 Authorization 头里，
# 不靠 Cookie。
# ---------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = [
    'http://localhost:5173',
    'http://127.0.0.1:5173',
]
CORS_ALLOW_CREDENTIALS = False
CSRF_TRUSTED_ORIGINS = [
    'http://localhost:5173',
    'http://127.0.0.1:5173',
]


# ---------------------------------------------------------------------------
# [A13] Logging
#
# Money and state transitions log at INFO with the task id (see the service
# layer). Console only - the project has no log aggregation.
# 中文：资金与状态变更在服务层以 INFO 级别记录订单号。只输出到控制台，本项目不做日志聚合。
# ---------------------------------------------------------------------------
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'simple': {'format': '[{levelname}] {asctime} {name}: {message}', 'style': '{'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'simple'},
    },
    'loggers': {
        'errand': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
    },
}
