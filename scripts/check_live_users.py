"""Read only aggregate live user counts via signed admin endpoint."""
import hashlib
import hmac
import json
import os
import time
import urllib.parse
import urllib.request

user_id = int(os.environ["ADMIN_TELEGRAM_ID"])
values = {"auth_date": str(int(time.time())), "user": json.dumps({"id": user_id}, separators=(",", ":"))}
check = "\n".join(f"{key}={values[key]}" for key in sorted(values))
secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(), hashlib.sha256).digest()
values["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
request = urllib.request.Request(
    os.environ["WEB_APP_URL"].rstrip("/") + "/admin/stats",
    headers={"X-Telegram-Init-Data": urllib.parse.urlencode(values)},
)
with urllib.request.urlopen(request, timeout=10) as response:
    data = json.loads(response.read())
    print("total_users=" + str(data["totalUsers"]))
    print("active_users=" + str(data["activeUsers"]))
users_request = urllib.request.Request(
    os.environ["WEB_APP_URL"].rstrip("/") + "/admin/users",
    headers={"X-Telegram-Init-Data": urllib.parse.urlencode(values)},
)
with urllib.request.urlopen(users_request, timeout=10) as response:
    users = json.loads(response.read())["users"]
    print("non_admin_users=" + str(sum(str(item["telegramId"]) != str(user_id) for item in users)))
