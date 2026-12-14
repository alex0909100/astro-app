"""Exercise public and authenticated endpoints on a staging URL."""
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.parse
import urllib.request

base = sys.argv[1].rstrip("/")
user_id = 9_000_000_001
values = {"auth_date": str(int(time.time())), "user": json.dumps({"id": user_id}, separators=(",", ":"))}
check = "\n".join(f"{key}={values[key]}" for key in sorted(values))
secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(), hashlib.sha256).digest()
values["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
headers = {"X-Telegram-Init-Data": urllib.parse.urlencode(values), "Content-Type": "application/json"}


def call(path, payload=None, method=None):
    body = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(base + path, data=body, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read())


print("health=" + call("/api/health")["status"])
print("lunar_phase_present=" + str(bool(call("/api/lunar")["phase"])))
print("calendar_days=" + str(len(call("/api/events")["days"])))
try:
    call("/api/preferences", {"topics": ["общий"], "hour": 8, "frequency": "off", "timezone": "Europe/Moscow"})
    print("preference_roundtrip=" + str(call("/api/preferences")["hour"] == 8))
finally:
    call("/api/account", {"userId": str(user_id)}, method="DELETE")
    print("test_user_removed=True")
