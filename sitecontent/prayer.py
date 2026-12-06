from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from praytimes import PrayTimes
from threading import Lock

CITY = 'اصفهان'
TZ = ZoneInfo('Asia/Tehran')
LAT, LON = 32.6539, 51.6660
_calculation_lock = Lock()

def times_for(day: date):
    # praytimes 2.3.2 keeps settings on the class and overwrites the method
    # argument in __init__. Serialize its constructor and copy mutable state.
    with _calculation_lock:
        return _times_for(day)

def _times_for(day: date):
    calc = PrayTimes('Tehran')
    calc.settings = dict(calc.settings)
    calc.offset = dict(calc.offset)
    calc.calcMethod = 'Tehran'
    # Official method parameters: https://praytimes.org/docs/methods
    calc.adjust({'fajr': 17.7, 'maghrib': 4.5, 'isha': 14, 'midnight': 'Jafari'})
    def calculate(value):
        offset = datetime.combine(value, time(12), TZ).utcoffset().total_seconds() / 3600
        return calc.getTimes((value.year, value.month, value.day), (LAT, LON), offset)
    raw = calculate(day)
    tomorrow = day + timedelta(days=1)
    next_raw = calculate(tomorrow)
    labels = [('fajr','اذان صبح'),('sunrise','طلوع خورشید'),('dhuhr','اذان ظهر'),('asr','اذان عصر'),('sunset','غروب خورشید'),('maghrib','اذان مغرب'),('isha','اذان عشا')]
    events = [{'key': k, 'label': label, 'time': raw[k]} for k, label in labels]
    # The library's midnight is a night-middle approximation; calculate the
    # religious midpoint between today's sunset and tomorrow's fajr.
    def mins(v):
        h, m = (int(x) for x in v.split(':')[:2]); return h * 60 + m
    midpoint = (mins(raw['sunset']) + 1440 + mins(next_raw['fajr'])) // 2 % 1440
    events.append({'key': 'midnight', 'label': 'نیمه‌شب شرعی', 'time': f'{midpoint//60:02d}:{midpoint%60:02d}'})
    for event in events:
        event_day = tomorrow if event['key'] == 'midnight' and midpoint < mins(raw['sunset']) else day
        event['at'] = datetime.combine(event_day, time.fromisoformat(event['time']), TZ).isoformat()
    next_fajr = datetime.combine(tomorrow, time.fromisoformat(next_raw['fajr']), TZ).isoformat()
    return {'date': day.isoformat(), 'city': CITY, 'timezone': 'Asia/Tehran', 'method': 'Tehran', 'latitude': LAT, 'longitude': LON, 'events': events,
            'next_fajr': {'key': 'fajr', 'label': 'اذان صبح فردا', 'time': next_raw['fajr'], 'at': next_fajr}}
