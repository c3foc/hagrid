from datetime import timedelta
from unittest.mock import patch

import requests
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from hagrid.engelsystem.export_pdf import generate_shift_pdf


def build_shift(shift_id, starts_in_hours, needed_angel_types=(), shift_type="Sale"):
    start = timezone.now() + timedelta(hours=starts_in_hours)
    return {
        "id": shift_id,
        "name": f"Shift {shift_id}",
        "starts_at": start.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        "ends_at": (start + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        "location": {"id": 1, "name": "Merch"},
        "shift_type": {"id": 4, "name": shift_type},
        "needed_angel_types": [
            {
                "angel_type": {"id": i, "name": name},
                "needs": 3,
                "entries": [{"id": 1, "user": {"id": 1, "name": n}} for n in angels],
            }
            for i, (name, angels) in enumerate(needed_angel_types)
        ],
    }


def build_response(data=None, status=200):
    response = requests.Response()
    response.status_code = status
    response.json = lambda: {"data": data}
    return response


@override_settings(ENGELSYSTEM_API_KEY="secret-key", ENGELSYSTEM_SHIFT_TYPE_IDS=[3, 4])
@patch("hagrid.engelsystem.client.requests.get")
class TestEngelsystem(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("operator")

    def setUp(self):
        self.client.force_login(self.user)
        self.url = reverse("engelsystem_shifts")
        self.pdf_url = reverse("engelsystem_shift_pdf")

    def test_requires_login(self, get):
        self.client.logout()
        for url in (self.url, self.pdf_url):
            self.assertEqual(self.client.get(url).status_code, 302)
        get.assert_not_called()

    def test_lists_current_shifts_in_order(self, get):
        get.side_effect = [
            build_response([build_shift(4, 3, shift_type="Queue")]),
            build_response([build_shift(1, 5), build_shift(2, -31 / 60), build_shift(3, -29 / 60)]),
        ]
        response = self.client.get(self.url)
        self.assertEqual([s["id"] for s in response.context["shifts"]], [3, 4, 1])
        self.assertContains(response, "Queue: Shift 4")
        self.assertNotContains(response, "secret-key")
        self.assertEqual(
            [call.args[0].partition("/api/v0-beta")[2] for call in get.call_args_list],
            ["/shifttypes/3/shifts", "/shifttypes/4/shifts"],
        )
        self.assertEqual(get.call_args.kwargs["headers"]["Authorization"], "Bearer secret-key")

    @patch("hagrid.engelsystem.views.generate_shift_pdf", wraps=generate_shift_pdf)
    def test_pdf_groups_by_angel_type_and_sorts(self, generate_pdf, get):
        shift = build_shift(
            1, 1, [("Merch", ["zoe", "Bob", "alice"]), ("Cashier <b>", ["<b>eve"]), ("Empty", [])]
        )
        shift["name"] = "Sale <i> & more"
        get.return_value = build_response([shift])
        response = self.client.get(self.pdf_url, {"shift": 1})
        self.assertEqual(
            [(a["name"], a["angels"]) for a in generate_pdf.call_args.args[0]["angel_types"]],
            [("Cashier <b>", ["<b>eve"]), ("Empty", []), ("Merch", ["alice", "Bob", "zoe"])],
        )
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertRegex(
            response["Content-Disposition"],
            r'^attachment; filename="c3foc-shift_[\d_-]+_sale-i-more\.pdf"$',
        )
        self.assertTrue(response.content.startswith(b"%PDF"))
        # one page per angel type
        self.assertIn(b"/Count 3", response.content)
        self.assertEqual(self.client.get(self.pdf_url, {"shift": 99}).status_code, 404)

    def test_pdf_breaks_long_lists_into_pages(self, get):
        get.return_value = build_response([
            build_shift(1, 1, [("Merch", [f"angel{i}" for i in range(60)])])
        ])
        response = self.client.get(self.pdf_url, {"shift": 1})
        self.assertIn(b"/Count 2", response.content)

    def test_errors_are_shown(self, get):
        for result, message in (
            ({"return_value": build_response(status=403)}, "rejected the API key"),
            ({"side_effect": requests.ConnectionError}, "Could not load shifts"),
        ):
            with self.subTest(message):
                get.configure_mock(**result)
                self.assertContains(self.client.get(self.url), message)
                response = self.client.get(self.pdf_url, {"shift": 1})
                self.assertRedirects(response, self.url, fetch_redirect_response=False)

    @override_settings(ENGELSYSTEM_API_KEY="")
    def test_missing_api_key(self, get):
        self.assertContains(self.client.get(self.url), "ENGELSYSTEM_API_KEY is not configured")
        get.assert_not_called()
