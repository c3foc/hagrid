import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_GET

from .client import EngelsystemError, get_current_shifts
from .export_pdf import generate_shift_pdf

logger = logging.getLogger(__name__)


@login_required()
@require_GET
def engelsystem_shifts(request):
    """Pick a shift to export."""
    shifts = None
    try:
        shifts = get_current_shifts()
    except EngelsystemError as e:
        logger.warning("Loading Engelsystem shifts failed", exc_info=e)
        messages.error(request, str(e))
    return render(request, "engelsystem/shifts.html", {"shifts": shifts})


@login_required()
@require_GET
def engelsystem_shift_pdf(request):
    """Download the attendance list of a single shift as PDF."""
    try:
        shifts = get_current_shifts()
    except EngelsystemError:
        # the shift list loads the shifts again and shows the error
        return redirect("engelsystem_shifts")

    shift_id = request.GET.get("shift")
    shift = next((shift for shift in shifts if str(shift["id"]) == shift_id), None)
    if shift is None:
        raise Http404("Shift not found or started too long ago.")

    starts_at = timezone.localtime(shift["starts_at"])
    filename = f"c3foc-shift_{starts_at:%m-%d_%H%M}_{slugify(shift['name'])}.pdf"
    data = generate_shift_pdf(shift, filename)

    response = HttpResponse(data, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
