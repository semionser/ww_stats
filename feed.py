"""Сводка для настольной коробочки SVR (ESP32 с экраном 128×64).

Раз в FEED_EVERY секунд берёт те же данные, что дашборд (ozon_data.collect), ужимает до нужных экрану цифр
и кладёт в Cloudflare Worker (папка feed-worker). Коробочка читает её оттуда своим токеном и не знает
ни ключа Ozon, ни токена Telegram. Данных покупателей в сводке нет.
Включается, только если заданы секреты FEED_URL и FEED_PUSH_TOKEN; без них бот работает как раньше."""
import json, os, time, logging, urllib.request

import ozon_data

log = logging.getLogger('feed')
URL = os.environ.get('FEED_URL', '').rstrip('/')
TOKEN = os.environ.get('FEED_PUSH_TOKEN', '')
EVERY = int(os.environ.get('FEED_EVERY', '300'))
ITEMS = 6
NAME_LEN = 20


def enabled():
    return bool(URL and TOKEN and URL.startswith('https://'))


def compact(A):
    s = A['summary']
    it = sorted(A['items'], key=lambda r: (-r['orders'], r['cover'] if r['cover'] is not None else 1e9))[:ITEMS]
    return {
        'v': 1,
        'updated': s['updated'],                       # 'дд.мм чч:мм' МСК
        'balance': s['balance'], 'accrued': s['accrued'], 'sales': s['sales'],
        'orders': s['orders'], 'y_orders': s['y_orders'], 'orders_sum': s['orders_sum'], 'y_sum': s['y_sum'],
        'cancelled': s['cancelled'], 'last_order': s['last_order'], 'hour': s['hour'],
        'h_today': A['hours']['today'], 'h_yest': A['hours']['yest'],
        'days': [{'d': r['day'][8:], 'a': round(r['accrued']), 'o': r['orders']} for r in A['days']],
        'items': [{'n': r['item'][:NAME_LEN], 'o': r['orders'], 's': r['stock'], 'c': r['cover']} for r in it],
    }


def push(data):
    body = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()
    req = urllib.request.Request(URL + '/feed', data=body, method='PUT',
                                 headers={'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json',
                                          'User-Agent': 'ww-stats-feed'})
    with urllib.request.urlopen(req, timeout=20) as r:
        r.read()


def feeder(stop=lambda: False):
    if not enabled():
        log.info('feed: выключен (нет FEED_URL / FEED_PUSH_TOKEN)')
        return
    time.sleep(60)
    while not stop():
        t0, fails0 = time.time(), ozon_data.FAILS[0]
        try:
            push(compact(ozon_data.collect()))
        except Exception as e:  # без текста ответа и заголовков: там мог бы оказаться токен
            log.error('feed: %s', type(e).__name__)
            # сбои Ozon в сводке для коробочки не должны заканчивать смену бота раньше срока
            ozon_data.FAILS[0] = fails0
            ozon_data.FAIL_TIMES[:] = [t for t in ozon_data.FAIL_TIMES if t < t0]
        time.sleep(EVERY)
