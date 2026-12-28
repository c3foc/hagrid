from collections import namedtuple

from django import forms
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.text import slugify
from django.views import View
from django.views.generic.base import TemplateView
from django_eventstream import send_event

from hagrid.operations.models import Event
from hagrid.products.models import Product
from hagrid.products.tables import ProductTable
from hagrid.products.views.dashboard import get_current_open_status
from hagrid.reservations import emails
from hagrid.reservations.export_csv import generate_reservation_csv
from hagrid.reservations.export_pdf import generate_packing_pdf
from hagrid.reservations.models import Reservation, ReservationPosition


class ReservationStatisticsView(LoginRequiredMixin, TemplateView):
    template_name = "reservationstatistics.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        open_status = get_current_open_status()
        current_event = (
            open_status.event if open_status else Event.objects.order_by("-day_1").first()
        )  # variations_counted = SizeVariation.objects.annotate(num_reserved=Sum('reservation_positions__all__amount', filter=Q(reservation_positions__part__reservation__state!=Reservation.STATE_CANCELLED)))
        amount_reserved_by_variation_id = {
            l["variation"]: l["amount_reserved"]
            for l in ReservationPosition.objects
            .filter(part__reservation__event=current_event)
            .exclude(part__reservation__state=Reservation.STATE_CANCELLED)
            .values("variation")
            .annotate(amount_reserved=Sum("amount"))
        }

        def render_variation_count_in_reservations(variation):
            return f'<div class="text-center">{amount_reserved_by_variation_id.get(variation.id, 0)}</span></div>'

        products = Product.objects.all()
        tables = [
            table
            for event_groups, label in [
                ({current_event}, current_event.name),
                (set(Event.objects.all()) - {current_event}, "old"),
            ]
            for product in products
            if (
                table := ProductTable(
                    title=f"{label} {product.name}",
                    product=product,
                    only_events_in=event_groups,
                    render_variation=render_variation_count_in_reservations,
                    render_empty=None,
                    show_empty_rows=False,
                    table_class="count-config-table",
                )
            ).rows
        ]

        context["tables"] = tables
        context["event"] = current_event
        return context


class StateChangeForm(forms.Form):
    # Form rendering is hardcoded in ReservationAdministrationView.template_name
    reservation_id = forms.IntegerField()
    new_state = forms.ChoiceField(choices=Reservation.STATES)


class ReservationAdministrationView(LoginRequiredMixin, View):
    template_name = "reservationadministration.html"
    StateButton = namedtuple(
        "StateButton", ["state", "label", "active_classes", "inactive_classes"]
    )
    state_buttons = [
        StateButton(
            Reservation.STATE_UNAPPROVED,
            "Unapproved",
            "btn-secondary",
            "btn-outline-secondary",
        ),
        StateButton(
            Reservation.STATE_EDITABLE,
            "Editable",
            "btn-secondary",
            "btn-outline-secondary",
        ),
        StateButton(
            Reservation.STATE_SUBMITTED,
            "Submitted",
            "btn-secondary",
            "btn-outline-secondary",
        ),
        StateButton(
            Reservation.STATE_PACKING,
            "Packing",
            "btn-secondary",
            "btn-outline-secondary",
        ),
        StateButton(Reservation.STATE_PACKED, "Packed", "btn-secondary", "btn-outline-secondary"),
        StateButton(Reservation.STATE_READY, "Ready", "btn-secondary", "btn-outline-secondary"),
        StateButton(
            Reservation.STATE_PICKED_UP,
            "Picked up",
            "btn-success",
            "btn-outline-success",
        ),
        StateButton(Reservation.STATE_CANCELLED, "Cancelled", "btn-danger", "btn-outline-danger"),
    ]

    def post(self, request):
        form = StateChangeForm(request.POST)
        if form.is_valid():
            reservation = get_object_or_404(Reservation, id=form.cleaned_data["reservation_id"])
            old_state = reservation.state
            reservation.state = form.cleaned_data["new_state"]
            reservation.save()
            emails.send_reservation_state_changed_by_admin_mail(
                reservation, old_state, reservation.state
            )
            self.send_htmx_update(reservation)
        else:
            messages.add_message(request, messages.ERROR, "This action could not be performed.")
        return redirect("reservationadministration")

    def get(self, request):
        if not (os := get_current_open_status()):
            raise Http404("Must first configure open status")
        event = os.event
        return render(
            request,
            self.template_name,
            {
                "reservations": Reservation.objects.filter(event=event).order_by("id"),
                "state_buttons": self.state_buttons,
                "event": event,
            },
        )

    def send_htmx_update(self, reservation):
        send_event(
            "reservation-state-form",
            f"reservation-{reservation.id}",
            data=render_to_string(
                "reservation_state_buttons.html",
                {
                    "reservation": reservation,
                    "state_buttons": self.state_buttons,
                },
            ),
            json_encode=False,
        )


class ReservationPDFDownloadView(LoginRequiredMixin, View):
    def get(self, request, reservation_id):
        reservation = get_object_or_404(Reservation, id=reservation_id)
        filename = "c3foc-reservation_{number:02d}-{team_name}_{timestamp}.pdf".format(
            number=reservation.id,
            team_name=slugify(reservation.team_name),
            timestamp=timezone.now().strftime("%m-%d_%H%M%S"),
        )

        data = generate_packing_pdf([reservation], filename, username=request.user.username)

        response = HttpResponse(data, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class ReservationCSVDownloadView(LoginRequiredMixin, View):
    def get(self, request, reservation_id):
        reservation = get_object_or_404(Reservation, id=reservation_id)
        filename = "c3foc-reservation_{number:02d}-{team_name}_{timestamp}.csv".format(
            number=reservation.id,
            team_name=slugify(reservation.team_name),
            timestamp=timezone.now().strftime("%y-%m-%d_%H%M%S"),
        )

        data = generate_reservation_csv([reservation])

        response = HttpResponse(data, content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class ReservationPackedActionForm(forms.Form):
    BEHAVIOUR_CHOICES = [
        ("behaviour__set_packed", "Only set reservation to packed"),
        (
            "behaviour__set_ready_for_pickup",
            "Set reservation to packed and ready for pickup",
        ),
    ]

    i_checked_my_action = forms.BooleanField(label="I know what I'm doing and checked my actions")
    requested_behaviour = forms.ChoiceField(
        label="Desired Action",
        widget=forms.RadioSelect,
        choices=BEHAVIOUR_CHOICES,
        initial="behaviour__set_packed",
    )


class ReservationPackedAction(LoginRequiredMixin, View):
    template_name = "reservationactionpacked.html"

    def load_object_or_fail(self, secret, action_secret):
        reservation = get_object_or_404(Reservation, secret=secret)
        if action_secret != slugify(str(reservation.action_secret)):
            raise PermissionDenied("You don't have the permission to perform this action.")
        return reservation

    def get(self, request, secret, action_secret):
        reservation = self.load_object_or_fail(secret, action_secret)
        return render(
            request,
            self.template_name,
            {
                "reservation": reservation,
                "form": ReservationPackedActionForm(),
            },
        )

    def post(self, request, secret, action_secret):
        f = ReservationPackedActionForm(request.POST)
        reservation = self.load_object_or_fail(secret, action_secret)
        if f.is_valid() and f.cleaned_data["i_checked_my_action"]:
            # We need to imply this additional check just in case
            # someone manipulates the hypertext
            if f.cleaned_data["requested_behaviour"] == "behaviour__set_packed":
                reservation.state = Reservation.STATE_PACKED
            elif f.cleaned_data["requested_behaviour"] == "behaviour__set_ready_for_pickup":
                reservation.state = Reservation.STATE_READY
            reservation.save()
        return render(
            request,
            self.template_name,
            {
                "reservation": reservation,
                "form": f,
            },
        )
