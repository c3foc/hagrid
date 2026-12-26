import csv
import math
from typing import Any

import numpy
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_GET

from hagrid.operations.models import Event, EventTime
from hagrid.products.models import DesignVariation, SizeVariation

MAX_FIT_DEGREE = 2


@login_required()
@require_GET
def product_count_csv(request, event_id):
    """
    view for csv download with every size variation in this event with columns
    event, product, design, size, amount_initial, amount_preordered, last_count, last_count_datetime
    """
    event = get_object_or_404(Event, id=event_id)
    size_variations = (
        SizeVariation.objects
        .filter(design_variation__design__event=event)
        .select_related("size", "design_variation__design")
        .prefetch_related("count_events")
    )

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{event}-counts.csv"'

    writer = csv.writer(response)
    writer.writerow([
        "event",
        "product",
        "design",
        "size",
        "amount_initial",
        "amount_preordered",
        "last_count",
        "last_count_datetime",
    ])

    for size_variation in size_variations:
        design_variation = size_variation.design_variation
        design = design_variation.design
        last_count = None
        last_count_datetime = None
        if size_variation.count_events.exists():
            count_event = size_variation.count_events.order_by("-datetime").first()
            last_count = count_event.count
            last_count_datetime = count_event.datetime

        writer.writerow([
            str(event),
            str(design_variation.product),
            str(design),
            str(size_variation.size),
            size_variation.amount_initial,
            size_variation.amount_preordered,
            "" if last_count is None else last_count,
            "" if last_count_datetime is None else last_count_datetime.isoformat(),
        ])

    return response


@login_required()
@require_GET
def operator_stats(request, event_id):
    event = get_object_or_404(Event, id=event_id)
    chart_data = build_sale_rate_chart_data(event)

    design_variations = DesignVariation.objects.filter(design__event=event).prefetch_related(
        "size_variations"
    )
    design_variation_amount_open_sale = {
        str(design_variation): {
            "sizes": (
                s := {
                    str(size_variation): size_variation.amount_open_sale
                    for size_variation in design_variation.size_variations.all()
                }
            ),
            "sum": sum(s.values()),
        }
        for design_variation in design_variations
    }

    return render(
        request,
        "operator/stats.html",
        {
            "event": event,
            "chart_data": chart_data,
            "design_variation_amount_open_sale": design_variation_amount_open_sale,
            "design_variation_amount_open_sale_sum": sum(
                v["sum"] for v in design_variation_amount_open_sale.values()
            ),
        },
    )


def build_sale_rate_chart_data(event: Event) -> dict[str, Any]:
    event_time = EventTime(event)
    coefficients = numpy.zeros((MAX_FIT_DEGREE + 1,))
    for variation in SizeVariation.objects.prefetch_related("count_events").all():
        xy = {}
        for c in variation.count_events.all():
            xy[event_time.datetime_to_event_time(c.datetime)] = c.count

        # pretend full sale at end of event if we never counted
        if not xy:
            xy[event_time.total_event_duration] = 0

        # track start value
        xy[0] = variation.amount_initial

        xy = numpy.array(sorted(xy.items()))

        degree = min(MAX_FIT_DEGREE, xy.shape[0] - 1)
        poly = numpy.polynomial.Polynomial.fit(xy[:, 0], xy[:, 1], degree)
        coefficients[: degree + 1] += poly.convert().coef

    @numpy.vectorize
    def get_stock_at(x):
        return sum(c * pow(x, i) for i, c in enumerate(coefficients))

    # Calculate the derivative (rate of change) of the stock polynomial
    # This gives us the sales rate directly
    @numpy.vectorize
    def get_sale_rate_at(x):
        # Derivative of polynomial: d/dx (c0 + c1*x + c2*x^2) = c1 + 2*c2*x
        return -sum(i * c * pow(x, i - 1) for i, c in enumerate(coefficients) if i > 0)

    INTERVAL = 300
    STEPS = math.ceil(event_time.total_event_duration / INTERVAL)
    stock_times = numpy.arange(STEPS) * INTERVAL
    if len(stock_times) > 0:
        stock = get_stock_at(stock_times)
    else:
        stock = numpy.array([])

    INTERVAL = 3600
    STEPS = math.ceil(event_time.total_event_duration / INTERVAL)
    rate_times = numpy.arange(STEPS) * INTERVAL
    if len(rate_times) > 0:
        # Use the derivative to get the instantaneous rate (items per second)
        # Then convert to items per hour by multiplying by 3600
        rate_per_second = get_sale_rate_at(rate_times)
        rate = rate_per_second * 3600  # Convert to items per hour
    else:
        rate = numpy.array([])

    availabilities = []
    for i, variation in enumerate(
        SizeVariation.objects.prefetch_related("availability_events").all()
    ):
        xy = {0.0: 2}
        for c in variation.availability_events.all():
            xy[event_time.datetime_to_event_time(c.datetime)] = {
                SizeVariation.STATE_MANY_AVAILABLE: 2,
                SizeVariation.STATE_FEW_AVAILABLE: 1,
                SizeVariation.STATE_SOLD_OUT: 0,
            }[c.new_state]
        avail = sorted(xy.items())
        avail.append((event_time.total_event_duration, avail[-1][1]))
        timeline = [{"x": x, "x2": x2, "y": i, "v": v} for (x, v), (x2, _) in pairs(avail)]

        availabilities.append({"variation": str(variation), "timeline": timeline})
    chart_data = {
        "now": event_time.datetime_to_event_time(timezone.now()),
        "remainingStock": numpy.stack([stock_times, stock], axis=-1).tolist(),
        "saleRate": rate.tolist(),
        "downtimes": event_time.downtimes.tolist(),
        "availabilities": availabilities,
    }
    return chart_data


def pairs(it):
    """Iterate over pairs (tuples of consecutive items, overlapping) from the
    original iterator.
    """
    i = iter(it)
    try:
        prev = next(i)
        while True:
            cur = next(i)
            yield prev, cur
            prev = cur
    except StopIteration:
        pass
