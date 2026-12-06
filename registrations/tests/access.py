"""Mint a scoped verified grant for tests unrelated to the OTP exchange itself."""
from django.core import signing
from registrations.otp import SALT, cookie_name, digest
from registrations.mobile import normalize_mobile


def access_headers(row):
    grant=signing.dumps({'registration':str(row.pk),'mobile':digest('mobile',normalize_mobile(row.phone)),
                         'version':row.tracking_access_version,'challenge':'test-verified'},salt=SALT)
    return {'HTTP_COOKIE':f'{cookie_name(row.pk)}={grant}'}
