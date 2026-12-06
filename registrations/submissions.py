"""A stable nonce deduplicates a retry, never a family, phone or browser."""
import hashlib
import json
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import ValidationError


def submission_identity(key,*,user,program_id,answers,uploads,**data):
    if key is None: return None,''  # Compatibility for existing API clients.
    files={}
    for name,file in (uploads or {}).items():
        checksum=hashlib.sha256();size=0
        for chunk in file.chunks():
            size+=len(chunk)
            if size>5*1024*1024:
                file.seek(0)
                raise ValidationError({'answers':{name.removeprefix('file_'):'حجم فایل باید حداکثر ۵ مگابایت باشد.'}})
            checksum.update(chunk)
        file.seek(0);files[name]={'name':file.name,'hash':checksum.hexdigest()}
    payload=dict(program=program_id,user=user.pk if user.is_authenticated else None,answers=answers,files=files,**data)
    fingerprint=salted_hmac('registrations.submission.payload',json.dumps(payload,sort_keys=True,ensure_ascii=True,default=str),algorithm='sha256').hexdigest()
    return salted_hmac('registrations.submission.key',str(key),algorithm='sha256').hexdigest(),fingerprint
