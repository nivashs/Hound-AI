"""How many questions visitors of the one-click demo may ask. Each question costs money, and the demo needs no password.

Two limits: per visitor and hour, and for all visitors together per day. All visitors share the same accounts, so a
visitor is told apart by internet address. The counts live in memory: the app runs as one process, and starting again
after a deploy is fine. People who signed in with a password are not limited.
"""
import ipaddress
import math
import time
from collections import defaultdict, deque
from threading import Lock
from fastapi import Depends, HTTPException, Request
from app.auth import Principal, principal
from app.config import settings

HOUR, DAY = 3600, 86400
asked = defaultdict(deque)  # visitor -> times of their questions in the last hour; '' -> everyone's in the last day
lock = Lock()


def visitor(request: Request) -> str:
    # Behind Cloudflare every request comes from the tunnel. Cloudflare puts the real address in this header and
    # overwrites whatever the visitor sent, unlike X-Forwarded-For. Set it only where nothing else can reach the app.
    header = settings().visitor_ip_header
    address = (request.headers.get(header) if header else None) or (request.client.host if request.client else '')
    try: ip = ipaddress.ip_address(address)
    except ValueError: return address or 'unknown'
    # One IPv6 customer gets a whole /64 network, and could use a new address for every question.
    return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else str(ip)


def wait(times: deque, limit: int, period: int, now: float) -> float:
    """Seconds until another question is allowed; 0 when it is allowed now, or when there is no limit."""
    while times and times[0] <= now - period: times.popleft()
    return times[0] + period - now if limit and len(times) >= limit else 0


def refuse(message: str, seconds: float):
    minutes = math.ceil(seconds / 60)
    again = f'{minutes} minute{"s" if minutes != 1 else ""}' if minutes < 90 else f'{round(minutes / 60)} hours'
    raise HTTPException(429, f'{message} Try again in about {again}.', headers={'Retry-After': str(math.ceil(seconds))})


def asker(request: Request, p: Principal = Depends(principal)) -> Principal:
    """The signed-in user, after counting this question. Refused questions do not count."""
    s = settings()
    if p.with_password: return p
    now, who = time.time(), visitor(request)
    with lock:
        for key in [k for k, times in asked.items() if k and (not times or times[-1] <= now - HOUR)]: del asked[key]
        if seconds := wait(asked[who], s.demo_questions_per_hour, HOUR, now):
            refuse(f'This demo allows {s.demo_questions_per_hour} questions an hour.', seconds)
        if seconds := wait(asked[''], s.demo_questions_per_day, DAY, now):
            refuse('This demo has answered as many questions as it can for today.', seconds)
        asked[who].append(now); asked[''].append(now)
    return p
