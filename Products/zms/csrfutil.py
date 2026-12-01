"""
Reusable CSRF helpers for ZMS management requests.

Call C{get_token(request)} while rendering an authorized management form and
include the result in a hidden field named C{CSRF_TOKEN_NAME}. Before applying
the mutation, call C{validate_request(request)}. This module intentionally does
not install a publication subscriber or infer which requests are mutations;
callers remain responsible for protecting the appropriate write endpoints.
"""

import hmac
import secrets
from urllib.parse import urlsplit

from AccessControl.SecurityInfo import ModuleSecurityInfo
import OFS.misc_
import zExceptions


security = ModuleSecurityInfo('Products.zms.csrfutil')

CSRF_SESSION_KEY = 'ZMS.csrf_token'
CSRF_TOKEN_NAME = '_zms_csrf_token'


security.declarePublic('get_token')
def get_token(request):
    """
    Return the session-bound CSRF token for a request.

    A token is created once per Zope session and reused by management forms.
    @param request: Current Zope request.
    @return: Existing or newly-created random token.
    @rtype: C{str}
    """
    session = request.get('SESSION')
    if session is None:
        raise zExceptions.Forbidden('A session is required for this ZMS request.')
    token = session.get(CSRF_SESSION_KEY)
    if not isinstance(token, str) or not token:
        token = secrets.token_urlsafe(32)
        if hasattr(session, 'set'):
            session.set(CSRF_SESSION_KEY, token)
        else:
            session[CSRF_SESSION_KEY] = token
    return token


security.declarePublic('validate_request')
def validate_request(request, operation='ZMS request'):
    """
    Require POST, a same-origin source, and a valid session token.

    @param request: Current Zope request.
    @param operation: Human-readable operation used in method errors.
    """
    method = request.get('REQUEST_METHOD', getattr(request, 'method', ''))
    if not isinstance(method, str) or method.upper() != 'POST':
        raise zExceptions.MethodNotAllowed('%s requires POST.' % operation)
    validate_token(request, operation)


security.declarePublic('validate_token')
def validate_token(request, operation='ZMS request'):
    """
    Require a same-origin source and a valid session token.

    This lower-level helper supports legacy mutation endpoints that still use
    GET. New mutation endpoints should use C{validate_request}, which also
    requires POST.

    @param request: Current Zope request.
    @param operation: Human-readable operation used in validation errors.
    """
    if not _validation_enabled():
        return

    source = request.get('HTTP_ORIGIN') or request.get('HTTP_REFERER')
    if source:
        target = request.get('BASE0') or request.get('URL0') or request.get('URL')
        source_origin = _request_origin(source)
        target_origin = _request_origin(target)
        if source_origin is None or target_origin is None or source_origin != target_origin:
            raise zExceptions.Forbidden('Cross-origin %s.' % operation)

    session = request.get('SESSION')
    expected = session.get(CSRF_SESSION_KEY) if session is not None else None
    submitted = request.get(CSRF_TOKEN_NAME)
    if not isinstance(expected, str) or not isinstance(submitted, str) or \
            not hmac.compare_digest(expected, submitted):
        raise zExceptions.Forbidden('Invalid CSRF token for %s.' % operation)


def _validation_enabled():
    """Return whether deployment configuration enables CSRF validation."""
    zms = getattr(OFS.misc_.misc_, 'zms', None)
    confdict = zms.get('confdict', {}) if isinstance(zms, dict) else {}
    value = confdict.get('_ZMS.csrf_validation_enabled', True)
    if isinstance(value, str):
        return value.strip().lower() not in ('0', 'false', 'no', 'off')
    return bool(value)


def _request_origin(url):
    """Return a normalized C{(scheme, hostname, port)} origin tuple."""
    if not isinstance(url, str) or not url:
        return None
    try:
        parsed = urlsplit(url)
        if parsed.scheme.lower() not in ('http', 'https') or parsed.hostname is None:
            return None
        port = parsed.port
        if port is None:
            port = 443 if parsed.scheme.lower() == 'https' else 80
        return parsed.scheme.lower(), parsed.hostname.lower(), port
    except ValueError:
        return None


security.apply(globals())
