"""Shared public HTTPS checks for embedded pages and external Chrome."""
import re
from urllib.parse import unquote
from PySide6.QtCore import QUrl


def safe(u):
    return (u.isValid() and u.scheme()=='https' and bool(u.host()) and not u.userInfo()
            and not re.search(r'(?i)(?:^|[/?&=._-])(?:logout|signout|delete|unsubscribe|purchase|pay-now|confirm-order|remove-account|注销|退订|删除|付款)(?:$|[/?&=._-])',unquote(u.toString())))


def public_url(raw):
    if not isinstance(raw, str) or not raw.startswith('https://') or len(raw) > 800:
        return None
    u = QUrl(raw, QUrl.StrictMode)
    host = u.host().rstrip('.')
    if not safe(u) or u.port(443) != 443 or u.userInfo() or '@' in u.authority():
        return None
    if not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}', host) or host.endswith(('.local','.localhost','.internal','.lan','.home','.test')):
        return None
    if re.search(r'login|sign-?in|oauth|checkout|cart|purchase|submit|download|unsubscribe|token[=/]|password|session=|\.exe\b|\.zip\b', unquote(raw), re.I):
        return None
    u.setFragment(None)
    return u
