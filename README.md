## wakespeed

This is a package to collect data from a Wakespeed 500 connected to a raspberry pi.  It implements this [Instrument](https://github.com/natecostello/instrument_logger) interface to allow easy logging.

## Getting Started

`WakespeedMonitor` is a python-can listener: give it frames from a live bus, or replay recorded ones.  It only reads frames and never sends any.

```
%python3 -m pip install git+https://github.com/natecostello/wakespeed-status
```
```
%python3
>>> import wakespeed
```

## What it decodes

| Column | From |
|---|---|
| `ws-can.CVT.V`, `ws-can.CCT.A` | RV-C CHARGER_STATUS (0x1FFC7): charge voltage and current targets |
| `ws-can.CV.V`, `ws-can.CC.A`, `ws-can.Alternator Temperature.C` | RV-C CHARGER_STATUS_2 (0x1FEA3) |
| `ws-can.Alternator Speed.RPM` | J1939 Alternator Information (0xFED5) |
| `ws-can.Engine Speed.RPM` | NMEA 2000 Engine Parameters, Rapid Update (0x1F200) |
| `ws-can.Field Drive.%` | NMEA 2000 Charger Configuration Status (0x1F216) |
| `ws-can.State.string` | RV-C CHARGER_STATUS operating state: Disabled, Not charging, Bulk, Absorption, Overcharge, Equalize, Float, Constant voltage/current |

A value is an empty string until a frame provides it, and whenever the Wakespeed reports it as "not available".  Field Drive is the exception: it keeps its last value when a frame does not carry it, because the Wakespeed sends that message in several forms and only one holds the field drive.  (Up to version 0.0.3 these read `0`, and "not available" decoded as numbers such as 1676.75 A and 32767.5 RPM.)

## Tests

```
%python3 -m pip install . pytest
%python3 -m pytest tests
```

The tests replay frames recorded on the van (`tests/data/`).  They do not need a Wakespeed, never open a CAN interface and write no files.
