from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth.views import login_required
from django.db.models import Q
from django.http.response import Http404
from django.shortcuts import get_object_or_404, redirect, render, reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from hagrid.operations.models import EventTime
from hagrid.products.models import (
    AvailabilityEvent,
    CountAccessCode,
    CountEvent,
    Product,
    Size,
    SizeScale,
    SizeVariation,
    StoreSettings,
)
from hagrid.products.views.dashboard import get_current_open_status


class VariationCountForm(forms.ModelForm):
    availability = forms.ChoiceField(
        choices=SizeVariation.AVAILABILITY_STATES,
    )

    def __init__(self, *args, count_required=False, allow_automatic=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["count"].widget = forms.NumberInput()
        self.fields["count"].required = count_required
        if allow_automatic:
            self.fields["availability"].choices = [
                ("automatic", "Automatic"),
                *SizeVariation.AVAILABILITY_STATES,
            ]

    class Meta:
        model = CountEvent
        exclude = ["datetime", "variation", "comment"]


class VariationCountCommonForm(forms.Form):
    comment = forms.CharField(
        label="Comment",
        max_length=250,
        required=False,
        widget=forms.Textarea(attrs={"rows": "2"}),
    )
    action = forms.ChoiceField(
        choices=[
            ("save", "Save"),
            ("need_to_go", "Gotta go, sorry!"),
            ("cannot_find", "Can't find/access it"),
            ("something_wrong", "Something is not right"),
            ("other", "Other"),
        ]
    )


@require_http_methods(["POST", "GET"])
def variation_count(request, code, variation_id=None):
    if not StoreSettings.objects.first().counting_enabled:
        messages.add_message(request, messages.ERROR, "We are not counting items at the moment.")
        return redirect("dashboard")

    access_code = get_object_or_404(CountAccessCode, code=code, disabled=False)

    if access_code.as_queue:
        if not variation_id:
            form = forms.Form(request.POST or None)
            event = get_current_open_status().event
            event_time = EventTime(event)

            priorities = []
            available_variations = access_code.variations.filter(
                ~Q(count=0)
                & (
                    Q(count_reserved_until__isnull=True)
                    | Q(count_reserved_until__lt=timezone.now())
                )
                & (
                    Q(count_disabled_until__isnull=True)
                    | Q(count_disabled_until__lt=timezone.now())
                )
            )
            if not available_variations:
                messages.add_message(
                    request,
                    messages.INFO,
                    "Nothing to count at the moment, please come back later.",
                )
                return redirect("dashboard")
            else:
                for variation in available_variations:
                    priorities.append({
                        "variation": variation,
                        **variation.get_count_priority(event_time),
                    })

                priorities = sorted(priorities, key=lambda s: s["total"], reverse=True)

                if request.POST and form.is_valid():
                    top_prio = priorities[0]
                    variation = top_prio["variation"]
                    variation.count_reserved_until = timezone.now() + timedelta(minutes=15)
                    variation.save()

                    # assign a variation and redirect
                    return redirect("variation_count", code, variation.id)

                important = sum((int(p["total"] >= 0.5) for p in priorities), 0)

                return render(
                    request,
                    "counting/variation_count_queue.html",
                    {
                        "form": form,
                        "total_variations": len(priorities),
                        "high_prio_variations": important,
                    },
                )

        try:
            variations = [access_code.variations.get(id=variation_id)]
        except SizeVariation.DoesNotExist:
            raise Http404()

    elif variation_id:
        raise Http404()
    else:
        variations = list(access_code.variations)

    common_form = VariationCountCommonForm(request.POST or None)

    automatic_availability = access_code.allow_automatic_availability
    items = [
        {
            "variation": variation,
            "form": VariationCountForm(
                request.POST or None,
                prefix=f"variation_{variation.id}",
                count_required=bool(variation_id),
                allow_automatic=automatic_availability,
                initial={
                    "availability": "automatic"
                    if automatic_availability
                    else variation.availability
                },
            ),
        }
        for variation in variations
    ]

    common_name = []
    products_used = list(
        Product.objects.filter(design_variations__size_variations__in=variations).distinct()
    )
    product_column = len(products_used) > 1
    if not product_column:
        common_name.append(str(products_used[0]))

    SizeScales_used = list(SizeScale.objects.filter(sizes__variations__in=variations).distinct())
    SizeScale_column = len(SizeScales_used) > 1
    if not SizeScale_column:
        common_name.append(str(SizeScales_used[0]))

    sizes_used = list(Size.objects.filter(variations__in=variations).distinct())
    size_column = len(sizes_used) > 1
    if not size_column:
        common_name.append(str(sizes_used[0]))

    if request.POST:
        now = timezone.now()

        if common_form.is_valid() and common_form.cleaned_data["action"] != "save":
            if variation_id:
                variation = SizeVariation.objects.get(id=variation_id)
                variation.count_disabled_reason = common_form.cleaned_data["action"]
                if variation.count_disabled_reason in (
                    "cannot_find",
                    "something_wrong",
                    "other",
                ):
                    # let's skip this for 15 minutes
                    variation.count_disabled_until = now + timedelta(minutes=15)
                else:
                    variation.count_disabled_until = None
                variation.count_reserved_until = None
                variation.save()
                messages.add_message(
                    request,
                    messages.INFO,
                    "Thank you for telling us. You can still count something if you want!",
                )
                return redirect("variation_count", code)

        elif common_form.is_valid() and all(i["form"].is_valid() for i in items):
            total = 0
            items_changed = 0

            for item in items:
                form = item["form"]
                variation = item["variation"]
                count = form.cleaned_data["count"]
                if count is not None:
                    variation.count = count
                    variation.count_reserved_until = None
                    variation.count_disabled_until = None
                    variation.count_disabled_reason = None
                    variation.counted_at = now
                    variation.count_prio_bumped = False
                    variation.save()
                    total += count
                    items_changed += 1

                    CountEvent(
                        count=count,
                        variation=variation,
                        comment=common_form.cleaned_data["comment"],
                    ).save()
                old_availability = variation.availability
                new_availability = form.cleaned_data["availability"]
                availability_information_available = (
                    new_availability != "automatic" or count is not None
                )
                if new_availability != old_availability and availability_information_available:
                    if new_availability == "automatic":
                        new_availability = variation.get_computed_availability()
                    variation.availability = new_availability
                    variation.save()
                    AvailabilityEvent(
                        old_state=old_availability,
                        new_state=new_availability,
                        variation=variation,
                    ).save()
            if access_code.as_queue:
                messages.add_message(
                    request,
                    messages.INFO,
                    "Thank you for counting this item. You can do another if you want!",
                )
                return redirect("variation_count", code)
            return redirect(
                reverse("variation_count_success")
                + f"?total={total}&items_changed={items_changed}&code={code}"
            )

    if variation_id:
        return render(
            request,
            "counting/variation_count_from_queue.html",
            {
                "access_code": access_code,
                "variation": items[0]["variation"],
                "form": items[0]["form"],
                "common_form": common_form,
            },
        )

    return render(
        request,
        "counting/variation_count.html",
        {
            "product_column": product_column,
            "SizeScale_column": SizeScale_column,
            "size_column": size_column,
            "column_count": product_column + SizeScale_column + size_column,
            "common_name": " / ".join(common_name),
            "access_code": access_code,
            "items": items,
            "common_form": common_form,
        },
    )


@require_GET
def variation_count_success(request):
    try:
        total = int(request.GET.get("total"))
        items_changed = int(request.GET.get("items_changed"))
        code = request.GET.get("code")
    except (ValueError, TypeError) as _e:
        raise Http404()

    return render(
        request,
        "counting/variation_count_success.html",
        {
            "total": total,
            "items_changed": items_changed,
            "code": code,
        },
    )


class VariationBumpForm(forms.Form):
    variation = forms.IntegerField(widget=forms.HiddenInput())
    action = forms.ChoiceField(
        choices=[
            ("bump", "Bump"),
            ("unbump", "Unbump"),
            ("clear_disabled", "Clear disabled"),
        ]
    )


@login_required()
@require_http_methods(["POST", "GET"])
def variation_count_overview(request):
    if not (os := get_current_open_status()):
        raise Http404("Must first configure open status")
    event = os.event
    event_time = EventTime(event)

    priorities = []
    for variation in SizeVariation.objects.all():
        prefix = f"variation-{variation.id}"
        form = (
            VariationBumpForm(request.POST, prefix=prefix)
            if request.POST
            else VariationBumpForm(prefix=prefix, initial={"variation": variation.id})
        )

        priorities.append({
            "variation": variation,
            **variation.get_count_priority(event_time),
            "form": form,
        })

    if request.POST:
        for priority in priorities:
            form = priority["form"]
            variation = priority["variation"]
            if form.is_valid() and variation.id == form.cleaned_data["variation"]:
                if form.cleaned_data["action"] == "bump":
                    variation.count_prio_bumped = True
                elif form.cleaned_data["action"] == "unbump":
                    variation.count_prio_bumped = False
                elif form.cleaned_data["action"] == "clear_disabled":
                    variation.count_disabled_reason = None
                    variation.count_disabled_until = None
                variation.save()
                messages.info(
                    request,
                    str(variation) + (" bumped" if variation.count_prio_bumped else " unbumped"),
                )
                return redirect("variation_count_overview")

    priorities = sorted(priorities, key=lambda s: s["total"], reverse=True)

    context = {"priorities": priorities}
    return render(request, "counting/variation_count_overview.html", context)


@login_required()
@require_GET
def variation_count_log(request):
    if not (os := get_current_open_status()):
        raise Http404("Must first configure open status")
    event = os.event
    event_time = EventTime(event)
    now = event_time.datetime_to_event_time(timezone.now())
    events = CountEvent.objects.order_by("-datetime").all()
    context = {
        "items": [
            {
                "event": event,
                "age": now - event_time.datetime_to_event_time(event.datetime),
            }
            for event in events
        ]
    }
    return render(request, "counting/variation_count_log.html", context)
