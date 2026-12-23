from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from hagrid.operations.models import Event, OpenStatus
from hagrid.products.models import Product, SizeVariation
from hagrid.reservations.models import Reservation, ReservationPart


class TestCommonViews(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("devdata", stdout=StringIO())
        cls.admin = get_user_model().objects.get(username="admin")
        cls.event = Event.objects.get(name="49C3")
        cls.open_status = OpenStatus.objects.get(event=cls.event, mode=OpenStatus.Mode.OPEN)
        cls.open_status.allow_reservations_from.add(cls.event)

    def test_dashboard_operator_and_gallery_views_render(self):
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("gallery")).status_code, 200)

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("operator_overview")).status_code, 200)

    @patch("hagrid.products.models.send_event")
    def test_operator_can_change_product_availability(self, send_event):
        product = Product.objects.get(name="Hoodie")
        variations = list(SizeVariation.objects.filter(design_variation__product=product))
        target = variations[0]
        new_availability = SizeVariation.STATE_SOLD_OUT
        self.assertNotEqual(target.availability, new_availability)
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("variation_availability_config", args=[product.pk]),
            data={
                f"variation_{variation.pk}": (
                    new_availability if variation == target else variation.availability
                )
                for variation in variations
            },
        )

        self.assertRedirects(response, reverse("variation_availability_config", args=[product.pk]))
        target.refresh_from_db()
        self.assertEqual(target.availability, new_availability)
        send_event.assert_called()

    @patch("hagrid.reservations.emails.send_new_reservation_mail")
    @patch("hagrid.reservations.emails.send_reservation_submitted_mail")
    @patch("hagrid.reservations.emails.send_reservation_state_changed_by_admin_mail")
    @patch("hagrid.reservations.views.administration.send_event")
    def test_customer_and_backend_reservation_flow_and_downloads(
        self,
        send_event,
        send_state_change_mail,
        send_submitted_mail,
        send_new_reservation_mail,
    ):
        application_url = reverse("reservationapplication")
        response = self.client.post(
            application_url,
            data={
                "team_name": "Test Team",
                "contact_name": "Test Contact",
                "contact_mail": "test@example.com",
                "contact_dect": "1234",
                "comment": "Please reserve these items.",
            },
        )
        reservation = Reservation.objects.get(team_name="Test Team")
        self.assertRedirects(
            response,
            reverse("reservationdetail", args=[reservation.secret]),
        )
        self.assertEqual(
            self.client.get(reverse("reservationdetail", args=[reservation.secret])).status_code,
            200,
        )

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("reservationadministration")).status_code, 200)
        response = self.client.post(
            reverse("reservationadministration"),
            data={
                "reservation_id": reservation.pk,
                "new_state": Reservation.STATE_EDITABLE,
            },
        )
        self.assertRedirects(response, reverse("reservationadministration"))
        reservation.refresh_from_db()
        self.assertEqual(reservation.state, Reservation.STATE_EDITABLE)

        self.client.logout()
        response = self.client.post(reverse("reservationpartcreate", args=[reservation.secret]))
        part = ReservationPart.objects.get(reservation=reservation)
        self.assertRedirects(
            response,
            reverse(
                "reservationpartdetail",
                args=[reservation.secret, part.pk],
            ),
        )
        part_detail_url = reverse(
            "reservationpartdetail",
            args=[reservation.secret, part.pk],
        )
        self.assertEqual(self.client.get(part_detail_url).status_code, 200)

        variations = SizeVariation.objects.filter(design_variation__design__event=self.event)
        target = variations.first()
        self.assertIsNotNone(target)
        response = self.client.post(
            part_detail_url,
            data={
                "title": "Test Team #1",
                **{
                    key: value
                    for variation in variations
                    for key, value in (
                        (f"{variation.pk}-variation", variation.pk),
                        (f"{variation.pk}-amount", 1 if variation == target else 0),
                    )
                },
            },
        )
        self.assertRedirects(response, reverse("reservationdetail", args=[reservation.secret]))
        reservation.refresh_from_db()
        self.assertEqual(reservation.parts.get().positions.get().variation, target)

        response = self.client.post(reverse("reservationsubmit", args=[reservation.secret]))
        self.assertRedirects(response, reverse("reservationdetail", args=[reservation.secret]))
        reservation.refresh_from_db()
        self.assertEqual(reservation.state, Reservation.STATE_SUBMITTED)

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("reservationadministration")).status_code, 200)
        response = self.client.post(
            reverse("reservationadministration"),
            data={
                "reservation_id": reservation.pk,
                "new_state": Reservation.STATE_PACKING,
            },
        )
        self.assertRedirects(response, reverse("reservationadministration"))
        pdf = self.client.get(reverse("reservationpdf", args=[reservation.pk]))
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))

        csv = self.client.get(reverse("reservationcsv", args=[reservation.pk]))
        self.assertEqual(csv.status_code, 200)
        self.assertEqual(csv["Content-Type"], "text/csv")
        self.assertIn(b"Test Team", csv.content)

        send_new_reservation_mail.assert_called_once()
        send_submitted_mail.assert_called_once()
        self.assertEqual(send_state_change_mail.call_count, 2)
        self.assertGreaterEqual(send_event.call_count, 2)
