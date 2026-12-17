import hashlib
import hmac
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest.mock import patch
from datetime import date, datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

import app


class NewFeatureTests(unittest.TestCase):
    def setUp(self):
        self.old_file = app.DATA_FILE
        self.old_token = os.environ.get("BOT_TOKEN")
        self.temp = tempfile.TemporaryDirectory()
        app.DATA_FILE = Path(self.temp.name) / "data.json"
        os.environ["BOT_TOKEN"] = "123456:test-token"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        app.DATA_FILE = self.old_file
        if self.old_token is None:
            os.environ.pop("BOT_TOKEN", None)
        else:
            os.environ["BOT_TOKEN"] = self.old_token
        self.temp.cleanup()

    def auth(self, user_id):
        values = {"auth_date": str(int(datetime.now(timezone.utc).timestamp())), "user": json.dumps({"id": user_id}, separators=(",", ":"))}
        check = "\n".join(f"{key}={values[key]}" for key in sorted(values))
        secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(), hashlib.sha256).digest()
        values["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        return urllib.parse.urlencode(values)

    def test_admin_inbox_counts_and_reply(self):
        old_admin = os.environ.get("ADMIN_TELEGRAM_ID")
        os.environ["ADMIN_TELEGRAM_ID"] = "999"
        try:
            data = app.read_data()
            data["users"]["101"] = {"telegramId": "101", "firstName": "Аня", "chart": {"birthDate": "1990-01-01"}}
            app.write_data(data)
            with patch.object(app, "telegram_api", return_value={"ok": True}):
                status, _ = self.request("/api/feedback", 101, {"message": "Помогите с картой"})
                self.assertEqual(status, 200)
                status, stats = self.request("/admin/stats", 999)
                self.assertEqual((stats["totalUsers"], stats["withChart"], stats["newMessages"]), (1, 1, 1))
                status, inbox = self.request("/admin/feedback", 999)
                self.assertEqual(inbox["messages"][0]["firstName"], "Аня")
                message_id = inbox["messages"][0]["id"]
                status, _ = self.request("/admin/feedback", 101)
                self.assertEqual(status, 403)
                status, _ = self.request("/admin/feedback", 999, {"userId": "101", "messageId": message_id, "message": "Ответ"})
                self.assertEqual(status, 200)
                status, inbox = self.request("/admin/feedback", 999)
                self.assertEqual(inbox["messages"][0]["status"], "answered")
                self.assertEqual(inbox["messages"][0]["reply"], "Ответ")
                status, _ = self.request("/api/bot-feedback", payload={"userId": "101", "message": "Вопрос из бота"})
                self.assertEqual(status, 403)
                status, _ = self.request("/api/bot-feedback", payload={"userId": "101", "message": "Вопрос из бота"}, extra_headers={"X-Bot-Token": os.environ["BOT_TOKEN"]})
                self.assertEqual(status, 200)
                status, stats = self.request("/admin/stats", 999)
                self.assertEqual(stats["newMessages"], 1)
                status, _ = self.request("/admin/feedback/status", 999, {"messageId": message_id, "status": "closed"})
                self.assertEqual(status, 200)
                status, actions = self.request("/admin/actions", 999)
                self.assertEqual(actions["actions"][0]["action"], "feedback_status")
        finally:
            if old_admin is None: os.environ.pop("ADMIN_TELEGRAM_ID", None)
            else: os.environ["ADMIN_TELEGRAM_ID"] = old_admin

    def test_browser_admin_login_and_session(self):
        old_password = os.environ.get("ADMIN_PASSWORD")
        os.environ["ADMIN_PASSWORD"] = "long-test-admin-password"
        try:
            status, session = self.request("/admin/session")
            self.assertEqual(status, 200)
            self.assertFalse(session["authenticated"])
            status, _ = self.request("/admin/login", payload={"password": "wrong"})
            self.assertEqual(status, 401)
            login = urllib.request.Request(self.base + "/admin/login", data=json.dumps({"password": os.environ["ADMIN_PASSWORD"]}).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(login) as response:
                cookie = response.headers["Set-Cookie"]
                self.assertIn("HttpOnly", cookie)
                self.assertIn("SameSite=Strict", cookie)
            session_request = urllib.request.Request(self.base + "/admin/session", headers={"Cookie": cookie.split(";", 1)[0]})
            with urllib.request.urlopen(session_request) as response:
                self.assertTrue(json.loads(response.read())["authenticated"])
            status, stats = self.request("/admin/stats", extra_headers={"Cookie": cookie.split(";", 1)[0]})
            self.assertEqual(status, 200)
            status, _ = self.request("/admin/feedback/status", payload={"messageId": "x", "status": "closed"}, extra_headers={"Cookie": cookie.split(";", 1)[0], "Origin": "https://evil.example"})
            self.assertEqual(status, 403)
        finally:
            if old_password is None: os.environ.pop("ADMIN_PASSWORD", None)
            else: os.environ["ADMIN_PASSWORD"] = old_password

    def request(self, path, user_id=None, payload=None, method=None, extra_headers=None):
        headers = {"Content-Type": "application/json"}
        if user_id:
            headers["X-Telegram-Init-Data"] = self.auth(user_id)
        if extra_headers:
            headers.update(extra_headers)
        body = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(self.base + path, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            try:
                return error.code, json.loads(error.read())
            finally:
                error.close()

    def test_unknown_birth_time_hides_time_dependent_values(self):
        chart = app.calculate({"birthDate": "1990-01-01", "placeName": "Москва"})
        self.assertFalse(chart["timeKnown"])
        self.assertIsNone(chart["houses"])
        self.assertEqual(chart["aspects"], [])
        self.assertNotIn("Луна", [planet["name"] for planet in chart["planets"]])

    def test_events_and_invitation_consent(self):
        status, events = self.request("/api/events?start=2026-12-14")
        self.assertEqual(status, 200)
        self.assertEqual(len(events["days"]), 31)
        data = app.read_data()
        data["users"]["101"] = {"chart": {"birthDate": "1990-01-01"}, "subscription": {"status": "active", "permanent": True}}
        app.write_data(data)
        status, created = self.request("/api/invitations", 101, {})
        self.assertEqual(status, 200)
        token = created["token"]
        status, _ = self.request("/api/invitations/accept", 202, {"token": token, "birthDate": "1992-02-02", "consent": False})
        self.assertEqual(status, 400)
        status, result = self.request("/api/invitations/accept", 202, {"token": token, "birthDate": "1992-02-02", "consent": True})
        self.assertEqual(status, 200)
        self.assertIn("score", result)
        status, listing = self.request("/api/invitations", 101)
        self.assertEqual(listing["invitations"][0]["status"], "accepted")
        self.assertEqual(listing["invitations"][0]["result"]["score"], result["score"])
        self.assertTrue(listing["invitations"][0]["acceptedAt"])
        status, replay = self.request("/api/invitations/accept", 202, {"token": token, "birthDate": "1992-02-02", "consent": True})
        self.assertEqual(status, 200)
        self.assertEqual(replay, result)
        status, _ = self.request("/api/invitations/accept", 303, {"token": token, "birthDate": "1992-02-02", "consent": True})
        self.assertEqual(status, 400)

    def test_invitation_open_and_decline_are_visible_to_both_profiles(self):
        data = app.read_data()
        data["users"]["101"] = {"firstName": "Алексей", "chart": {"birthDate": "1990-01-01"}}
        data["users"]["202"] = {"firstName": "Мария"}
        app.write_data(data)
        status, created = self.request("/api/invitations", 101, {})
        self.assertEqual(status, 200)
        token = created["token"]
        status, _ = self.request("/api/invitations/open", payload={"token": token, "userId": "202"})
        self.assertEqual(status, 400)
        status, opened = self.request("/api/invitations/open", payload={"token": token, "userId": "202"}, extra_headers={"X-Bot-Token": os.environ["BOT_TOKEN"]})
        self.assertEqual(status, 200)
        self.assertEqual(opened["senderName"], "Алексей")
        status, reopened = self.request("/api/invitations/open", 202, {"token": token})
        self.assertEqual(status, 200)
        self.assertEqual(reopened["senderName"], "Алексей")
        status, _ = self.request("/api/invitations/open", 303, {"token": token})
        self.assertEqual(status, 400)
        status, incoming = self.request("/api/invitations", 202)
        self.assertEqual(incoming["invitations"][0]["direction"], "incoming")
        self.assertEqual(incoming["invitations"][0]["otherName"], "Алексей")
        status, declined = self.request("/api/invitations/decline", 202, {"token": token})
        self.assertEqual(status, 200)
        self.assertEqual(declined["status"], "declined")
        status, outgoing = self.request("/api/invitations", 101)
        self.assertEqual(outgoing["invitations"][0]["direction"], "outgoing")
        self.assertEqual(outgoing["invitations"][0]["otherName"], "Мария")
        self.assertEqual(outgoing["invitations"][0]["status"], "declined")

    def test_preferences_are_bound_to_telegram_user(self):
        status, saved = self.request("/api/preferences", 101, {"topics": ["отношения"], "hour": 8, "frequency": "weekly", "timezone": "Europe/Moscow"})
        self.assertEqual(status, 200)
        self.assertEqual(saved["hour"], 8)
        status, other = self.request("/api/preferences", 202)
        self.assertEqual(other["frequency"], "off")

    def test_forecast_history_and_feedback(self):
        data = app.read_data()
        data["users"]["101"] = {"chart": {"birthDate": "1990-01-01"}, "subscription": {"status": "active", "permanent": True}}
        app.write_data(data)
        original = app.ai_forecast
        app.ai_forecast = lambda chart, period, name: {"text": "Тестовый прогноз", "period": period}
        try:
            status, _ = self.request("/api/forecast/day?userId=101", 101)
            self.assertEqual(status, 200)
        finally:
            app.ai_forecast = original
        status, history = self.request("/api/forecast-history", 101)
        self.assertEqual(len(history["history"]), 1)
        record_id = history["history"][0]["id"]
        status, _ = self.request("/api/forecast-feedback", 101, {"id": record_id, "useful": True})
        self.assertEqual(status, 200)
        status, history = self.request("/api/forecast-history", 101)
        self.assertTrue(history["history"][0]["useful"])

    def test_chart_question_uses_stored_chart(self):
        data = app.read_data()
        data["users"]["101"] = {"chart": app.calculate({"birthDate": "1990-01-01", "placeName": "Москва"})}
        app.write_data(data)
        original = app.cache_ai_text
        app.cache_ai_text = lambda key, system, prompt: ("Ответ по карте", False)
        try:
            status, answer = self.request("/api/ask-chart", 101, {"question": "Какие мои сильные стороны?"})
        finally:
            app.cache_ai_text = original
        self.assertEqual(status, 200)
        self.assertEqual(answer["answer"], "Ответ по карте")

    def test_account_delete_cannot_target_another_user(self):
        data = app.read_data()
        data["users"]["101"] = {"journal": [{"dream": "private"}]}
        data["users"]["202"] = {"journal": [{"dream": "other"}]}
        app.write_data(data)
        status, _ = self.request("/api/account", 101, {"userId": "202"}, method="DELETE")
        self.assertEqual(status, 200)
        saved = app.read_data()["users"]
        self.assertNotIn("101", saved)
        self.assertIn("202", saved)

    def test_subscription_requires_confirmed_bot_payment_and_is_idempotent(self):
        payment = {"userId": "101", "plan": "monthly", "invoicePayload": "subscription:monthly:101", "telegramPaymentChargeId": "charge-1"}
        status, _ = self.request("/api/subscribe", payload=payment)
        self.assertEqual(status, 403)
        headers = {"X-Bot-Token": os.environ["BOT_TOKEN"]}
        status, first = self.request("/api/subscribe", payload=payment, extra_headers=headers)
        self.assertEqual(status, 200)
        status, second = self.request("/api/subscribe", payload=payment, extra_headers=headers)
        self.assertEqual(first, second)
        self.assertEqual(app.read_data()["paymentCharges"], ["charge-1"])


if __name__ == "__main__":
    unittest.main()
