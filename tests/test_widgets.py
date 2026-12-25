"""Tests for custom widget import/export schema, validation, and safe live tokens."""

from __future__ import annotations

import pytest

from windowcon.core.config import (
    CustomWidgetSpec,
    custom_widget_to_export_dict,
    custom_widgets_pack_dict,
    parse_imported_widgets,
)
from windowcon.core.validation import ValidationError
from windowcon.widgets.overlay import render_custom_template


def test_single_widget_export_import_roundtrip() -> None:
    src = CustomWidgetSpec(
        id="abc123",
        title="System Card",
        body="{time} · CPU {cpu}",
        position="bottom_right",
        opacity=0.8,
        locked=True,
        accent_hex="#2DD4BF",
    )
    exported = custom_widget_to_export_dict(src)
    assert exported["format"] == "custom-widget-v1"
    imported = parse_imported_widgets(exported, new_id_fn=lambda: "new1")
    assert len(imported) == 1
    got = imported[0]
    assert got.id == "new1"
    assert got.title == "System Card"
    assert got.body == "{time} · CPU {cpu}"
    assert got.position == "bottom_right"
    assert got.opacity == 0.8
    assert got.locked is True
    assert got.accent_hex == "#2DD4BF"


def test_pack_export_import_and_sanitization() -> None:
    specs = [
        CustomWidgetSpec(id="a", title="One", body="Hello"),
        CustomWidgetSpec(id="b", title="Two", body="World", accent_hex="#818CF8"),
    ]
    pack = custom_widgets_pack_dict(specs)
    assert pack["format"] == "custom-widget-pack-v1"
    counter = iter(["id1", "id2"])
    parsed = parse_imported_widgets(pack, new_id_fn=lambda: next(counter))
    assert [p.id for p in parsed] == ["id1", "id2"]
    assert [p.title for p in parsed] == ["One", "Two"]

    # Invalid fields clamp safely instead of crashing or injecting garbage
    dirty = {
        "title": "  Clean Title\x00  ",
        "body": "Body\x00text",
        "position": "not_a_position",
        "opacity": 99.0,
        "accent_hex": "javascript:alert(1)",
    }
    res = parse_imported_widgets(dirty, new_id_fn=lambda: "safe1")[0]
    assert "\x00" not in res.title
    assert "\x00" not in res.body
    assert res.position == "top_left"
    assert res.opacity == 1.0
    assert res.accent_hex == "#38BDF8"


@pytest.mark.parametrize("bad", [[], "string", {"widgets": "nope"}, {}, {"title": "   "}])
def test_import_rejects_invalid_payloads(bad: object) -> None:
    with pytest.raises(ValidationError):
        parse_imported_widgets(bad, new_id_fn=lambda: "x")


def test_render_custom_template_tokens_safe() -> None:
    out = render_custom_template("CPU {cpu} | RAM {ram} | {time} | {date} | {unknown}")
    assert "{cpu}" not in out
    assert "{ram}" not in out
    assert "{time}" not in out
    assert "{date}" not in out
    assert "{unknown}" in out  # untouched, zero eval
    assert render_custom_template("plain text") == "plain text"
