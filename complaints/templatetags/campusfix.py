from django import template
from django.templatetags.static import static
from django.utils.html import format_html, format_html_join

register = template.Library()


@register.filter
def hours(value):
    """Show 5.5 as "5.5 h" and 60 as "2.5 days"."""
    if value is None:
        return "No data yet"
    return f"{value:g} h" if value < 48 else f"{value / 24:.1f} days"


@register.filter
def percent(value):
    return "No data yet" if value is None else f"{value * 100:.0f}%"


@register.filter
def orempty(value):
    return "No data yet" if value is None else value


@register.simple_tag
def plate(location):
    """The door plate: building on top, block, floor and room beneath."""
    parts = []
    if location.block:
        parts.append(format_html("<span><i>Block</i>{}</span>", location.block))
    if location.floor:
        parts.append(format_html("<span><i>Floor</i>{}</span>", location.floor))
    parts.append(format_html("<span><i>Room</i>{}</span>", location.room))
    return format_html(
        '<div class="plate"><b>{}</b><div>{}</div></div>',
        location.building,
        format_html("{}" * len(parts), *parts),
    )


@register.simple_tag
def danger_dots(level):
    """Danger as filled bars plus a number, so it never depends on colour alone."""
    bars = format_html(
        "{}" * 5,
        *(format_html('<i class="{}"></i>', "on" if n <= level else "") for n in range(1, 6)),
    )
    return format_html(
        '<span class="danger danger-{0}" title="Danger {0} of 5">{1}<em>Danger {0}</em></span>',
        level,
        bars,
    )


@register.simple_tag
def things(names):
    """Drawings from static/things.svg that drop into a page heading."""
    return format_html(
        '<div class="things" aria-hidden="true">{}</div>',
        format_html_join(
            "",
            '<svg><use href="{}#{}"/></svg>',
            ((static("things.svg"), name) for name in names.split()),
        ),
    )


@register.simple_tag
def cat_icon(name):
    """One icon from static/icons.svg. Decorative: the text next to it says the same."""
    return format_html(
        '<svg class="icon" aria-hidden="true"><use href="{}#{}"/></svg>', static("icons.svg"), name
    )


STEPS = ["open", "assigned", "in_progress", "resolved"]


@register.simple_tag
def step_of(status):
    """How far along the four stops a complaint is, from 1 to 4."""
    return {"on_hold": 3, "reopened": 1}.get(status) or (
        STEPS.index(status) + 1 if status in STEPS else 0
    )
