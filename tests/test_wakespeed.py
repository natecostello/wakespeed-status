"""Tests for WakespeedMonitor.

These replay recorded frames. They never open a CAN interface and write no
files. Run from the repository root:

    python3 -m pytest tests
"""
import os

import can

from context import WakespeedMonitor

DATA = os.path.join(os.path.dirname(__file__), 'data', 'engine_start_2022_wakespeed.txt')


def frame(ident: str, payload: str) -> can.Message:
    """Build a frame from text such as ('19FEA380', '31 01 46 0A 02 00 7D 45')."""
    return can.Message(
        arbitration_id=int(ident, 16),
        data=bytes(int(b, 16) for b in payload.split()),
        is_extended_id=len(ident) > 3)


def recorded_frames():
    """Frames from a candump of an engine start (2022-06-16, WS500 firmware
    2.5.0), Wakespeed frames only. Lines look like:
    can0  19FEA380   [8]  31 01 46 0A 02 00 7D 45"""
    with open(DATA) as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 4 and parts[0] == 'can0':
                yield frame(parts[1], ' '.join(parts[3:]))


def test_no_value_before_the_first_frame():
    ws = WakespeedMonitor()
    for param in ws.parameters:
        assert ws.getmeasurement(param) == ''
    assert set(ws.allmeasurements.values()) == {''}


def test_existing_columns_keep_their_order_and_state_is_last():
    ws = WakespeedMonitor()
    assert ws.parameters == [
        'ws-can.CVT.V',
        'ws-can.CCT.A',
        'ws-can.CV.V',
        'ws-can.CC.A',
        'ws-can.Alternator Temperature.C',
        'ws-can.Alternator Speed.RPM',
        'ws-can.Engine Speed.RPM',
        'ws-can.Field Drive.%',
        'ws-can.State.string',
    ]


def test_charger_status_targets_and_state():
    ws = WakespeedMonitor()
    ws(frame('19FFC780', '31 32 02 6D 92 C8 07 05'))
    assert ws.getmeasurement('ws-can.CVT.V') == '28.1'
    assert ws.getmeasurement('ws-can.CCT.A') == '274.25'
    assert ws.getmeasurement('ws-can.State.string') == 'Constant voltage/current'
    ws(frame('19FFC780', '31 10 02 E0 92 00 01 05'))
    assert ws.getmeasurement('ws-can.State.string') == 'Not charging'


def test_unknown_state_code_is_reported_with_its_number():
    ws = WakespeedMonitor()
    ws(frame('19FFC780', '31 32 02 6D 92 C8 09 05'))
    assert ws.getmeasurement('ws-can.State.string') == 'Unknown (9)'


def test_charger_status_2_voltage_current_temperature():
    ws = WakespeedMonitor()
    ws(frame('19FEA380', '31 01 46 0A 02 00 7D 45'))
    assert ws.getmeasurement('ws-can.CV.V') == '26.1'
    assert ws.getmeasurement('ws-can.CC.A') == '0.0'
    assert ws.getmeasurement('ws-can.Alternator Temperature.C') == '29.0'


def test_not_available_current_is_blank_not_1676_amps():
    ws = WakespeedMonitor()
    ws(frame('19FEA380', '31 01 46 0A 02 00 7D 45'))
    ws(frame('19FEA380', '31 01 46 09 02 FF FF 44'))
    assert ws.getmeasurement('ws-can.CC.A') == ''
    assert ws.getmeasurement('ws-can.CV.V') == '26.05'
    assert ws.getmeasurement('ws-can.Alternator Temperature.C') == '28.0'


def test_not_available_alternator_speed_is_blank_not_32767_rpm():
    ws = WakespeedMonitor()
    ws(frame('18FED580', '60 0D FD FF FF FF FF FF'))
    assert ws.getmeasurement('ws-can.Alternator Speed.RPM') == '1712.0'
    ws(frame('18FED580', 'FF FF FC FF FF FF FF FF'))
    assert ws.getmeasurement('ws-can.Alternator Speed.RPM') == ''


def test_engine_speed():
    ws = WakespeedMonitor()
    ws(frame('1DF20080', '00 70 08 FF FF 7F FF FF'))
    assert ws.getmeasurement('ws-can.Engine Speed.RPM') == '540.0'


def test_field_drive_keeps_its_value_when_a_frame_does_not_carry_it():
    ws = WakespeedMonitor()
    ws(frame('19F21680', '41 FF FF FF FF 2D FF FF'))
    assert ws.getmeasurement('ws-can.Field Drive.%') == '45'
    ws(frame('19F21680', '41 FF FF FF FF FF FF FF'))
    assert ws.getmeasurement('ws-can.Field Drive.%') == '45'


def test_short_frame_does_not_raise():
    ws = WakespeedMonitor()
    ws(frame('19FEA380', '31 01'))
    assert ws.getmeasurement('ws-can.CV.V') == ''


def test_frames_from_other_devices_are_ignored():
    ws = WakespeedMonitor()
    ws(frame('351', '15 01 F0 0A F0 0A EB 00'))
    ws(frame('1CEFFFE1', '66 99 FF 0F F4 1A 00 00'))
    assert set(ws.allmeasurements.values()) == {''}


def test_recording_of_an_engine_start_never_decodes_a_marker_as_a_value():
    ws = WakespeedMonitor()
    seen = {param: set() for param in ws.parameters}
    count = 0
    for msg in recorded_frames():
        ws(msg)
        count += 1
        for param, value in ws.allmeasurements.items():
            seen[param].add(value)
    assert count == 1344

    def numbers(param):
        return [float(v) for v in seen[param] if v != '']

    # The two values the old decoder produced from "not available" markers.
    assert max(numbers('ws-can.CC.A')) < 1000
    assert max(numbers('ws-can.Alternator Speed.RPM')) < 20000
    # What the recording actually holds.
    assert max(numbers('ws-can.CVT.V')) == 28.1
    assert max(numbers('ws-can.CCT.A')) == 280.0
    assert max(numbers('ws-can.Engine Speed.RPM')) == 540.0
    assert max(numbers('ws-can.Field Drive.%')) == 45.0
    assert {'Not charging', 'Constant voltage/current'} <= seen['ws-can.State.string']
