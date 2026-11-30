import asyncio
import re

from asgiref.sync import async_to_sync
from django.dispatch import receiver
from django.template.loader import render_to_string

from hagrid.operations.models import Event
from hagrid.products.views.dashboard import built_product_tables, get_current_open_status
from hagrid.staticpages.templating import template_variables


def _render_sections(sections, context):
    request = context.flatten().get("request") if context is not None else None
    return render_to_string(
        "dashboard/product_availability.html",
        {"sections": sections},
        request=request,
    )


async def _build_event_sections(events, pricing_event):
    async def build_section(event):
        current_event = pricing_event or event
        tables = await built_product_tables(current_event, [event])
        return {"title": event.name, "tables": tables, "description": ""}

    return await asyncio.gather(*(build_section(event) for event in events))


async def _build_all_event_sections(open_status):
    if open_status is None:
        return []

    current_event = open_status.event
    current_tables = await built_product_tables(current_event, [current_event])
    sections = [
        {
            "title": current_event.name,
            "tables": current_tables,
            "description": "",
        }
    ]

    previous_event_ids = [
        event_id
        async for event_id in open_status.selling_items_from.exclude(
            id=current_event.id
        ).values_list("id", flat=True)
    ]
    if previous_event_ids:
        previous_tables = await built_product_tables(current_event, previous_event_ids)
        if previous_tables:
            sections.append({
                "title": "Previous Events",
                "tables": previous_tables,
                "description": "",
            })

    return sections


@receiver(template_variables, dispatch_uid="products.template_variables")
def provide_template_variables(sender, **kwargs):
    """Provide availability tables for all events and individual events."""
    events = list(Event.objects.all())
    current_status = get_current_open_status()
    current_event = current_status.event if current_status else None

    variables = {
        "all_products_table": lambda page, context: _render_sections(
            async_to_sync(_build_all_event_sections)(current_status),
            context,
        )
    }

    # Group by slugified event name so collisions are omitted
    event_names = {}
    for event in events:
        placeholder_name = f"{re.sub(r'[^A-Za-z0-9_]+', '_', event.name).strip('_')}_products_table"
        event_names.setdefault(placeholder_name, []).append(event)

    for placeholder_name, matching_events in event_names.items():
        if len(matching_events) == 1 and placeholder_name not in variables:
            event = matching_events[0]
            variables[placeholder_name] = lambda page, context, event=event: _render_sections(
                async_to_sync(_build_event_sections)([event], current_event),
                context,
            )

    return variables
