import os
import sys
from urllib.parse import unquote_to_bytes

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'dastpardaz_shop.settings')

from django.core.wsgi import get_wsgi_application

_django_app = get_wsgi_application()


def application(environ, start_response):
    """اصلاح انکودینگ PATH_INFO در سرورهای LSAPI/LiteSpeed برای آدرس‌های فارسی."""
    path_info = environ.get('PATH_INFO', '') or ''
    raw_uri = environ.get('REQUEST_URI') or environ.get('RAW_URI') or ''
    raw_path = raw_uri.split('?', 1)[0] if raw_uri else ''

    if any(ord(ch) > 255 for ch in path_info):
        environ['PATH_INFO'] = path_info.encode('utf-8').decode('iso-8859-1')
    elif raw_path and ('%' in raw_path or any(ord(ch) > 255 for ch in raw_path)):
        raw_bytes = unquote_to_bytes(raw_path)
        script_name = environ.get('SCRIPT_NAME', '') or ''
        script_bytes = script_name.encode('utf-8', 'ignore')
        if script_bytes and raw_bytes.startswith(script_bytes):
            raw_bytes = raw_bytes[len(script_bytes):]
        environ['PATH_INFO'] = raw_bytes.decode('iso-8859-1')

    return _django_app(environ, start_response)
