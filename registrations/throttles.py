from rest_framework.throttling import SimpleRateThrottle


class PrivateTrackingThrottle(SimpleRateThrottle):
    scope='registration_private'
    rate='20/minute'

    def get_cache_key(self,request,view):
        if request.user.is_authenticated: return None
        return self.cache_format % {'scope':self.scope,'ident':self.get_ident(request)}


class TrackingActionThrottle(SimpleRateThrottle):
    def get_cache_key(self,request,view):
        return self.cache_format % {'scope':self.scope,'ident':self.get_ident(request)}


class PublicStatusThrottle(TrackingActionThrottle):
    scope='tracking_status_minute'
    rate='30/minute'


class PublicStatusHourlyThrottle(TrackingActionThrottle):
    scope='tracking_status_hour'
    rate='120/hour'


class OTPSendThrottle(TrackingActionThrottle):
    scope='otp_send_burst'
    rate='10/minute'


class OTPResendThrottle(TrackingActionThrottle):
    scope='otp_resend_burst'
    rate='10/minute'


class OTPVerifyThrottle(TrackingActionThrottle):
    scope='otp_verify_burst'
    rate='30/minute'


class PrivateTrackingHourlyThrottle(PrivateTrackingThrottle):
    scope="registration_private_hour"
    rate="120/hour"
