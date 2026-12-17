import pytest
from pid_isa import parse_tag, ISATagError


def test_basic_transmitter_with_suffix():
    i = parse_tag("FT-101A")
    assert (i.measured_variable, i.function, i.loop_number, i.suffix) == ("F", "T", "101", "A")


def test_controller():
    i = parse_tag("PIC-202")
    assert i.measured_variable == "P" and i.function == "IC" and i.suffix is None


def test_differential_and_area():
    i = parse_tag("10-PDT-3001")
    assert i.area_prefix == "10" and i.modifier == "D" and i.function == "T"


def test_alarm_levels():
    i = parse_tag("LAHH 105")
    assert i.function == "A" and i.alarm_levels == ["HH"]


def test_safety_valve_vs_switch():
    assert parse_tag("PSV-1001").modifier == "S"
    assert parse_tag("PS-1001").modifier is None


def test_user_choice_override():
    i = parse_tag("NT-10", first_letter_overrides={"N": "Nitrogen"})
    assert i.measured_variable == "N"


def test_invalid():
    with pytest.raises(ISATagError):
        parse_tag("123-ABC")
