#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["caldav", "icalendar"]
# ///
"""Idempotent Apple Calendar operations through iCloud CalDAV."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import json
import os
from typing import Any

from caldav import DAVClient
from icalendar import Alarm, Calendar, Event


def _client() -> tuple[DAVClient, Any]:
    username = os.environ.get("ICLOUD_USERNAME")
    password = os.environ.get("ICLOUD_APP_PASSWORD")
    if not username or not password:
        raise SystemExit("Set ICLOUD_USERNAME and ICLOUD_APP_PASSWORD in the environment.")
    client = DAVClient(
        url="https://caldav.icloud.com",
        username=username,
        password=password,
    )
    return client, client.principal()


def _calendar(principal: Any, name: str) -> Any:
    calendars = {calendar.get_display_name(): calendar for calendar in principal.calendars()}
    if name not in calendars:
        raise SystemExit(f"Calendar not found: {name}; available={sorted(calendars)}")
    return calendars[name]


def _events(calendar: Any) -> list[tuple[Any, Any]]:
    result = []
    for obj in calendar.events():
        for event in obj.icalendar_instance.walk("VEVENT"):
            result.append((obj, event))
    return result


def _event_json(event: Any) -> dict[str, Any]:
    def prop(name: str) -> Any:
        value = event.get(name)
        if hasattr(value, "dt"):
            value = value.dt
        if isinstance(value, timedelta):
            return value.total_seconds()
        if hasattr(value, "isoformat"):
            return value.isoformat()
        return value

    alarms = []
    for alarm in event.walk("VALARM"):
        trigger = alarm.get("TRIGGER")
        alarms.append(str(trigger.to_ical().decode()) if trigger else None)
    return {
        "uid": str(event.get("UID", "")),
        "title": str(event.get("SUMMARY", "")),
        "start": prop("DTSTART"),
        "end": prop("DTEND"),
        "duration": prop("DURATION"),
        "location": str(event.get("LOCATION", "")),
        "description": str(event.get("DESCRIPTION", "")),
        "rrule": str(event.get("RRULE", "")),
        "alarms": alarms,
    }


def _parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise SystemExit("Timed values must include a UTC offset, e.g. +08:00.")
    return parsed.astimezone(timezone.utc)


def _parse_start(value: str) -> date | datetime:
    return date.fromisoformat(value) if len(value) == 10 else _parse_datetime(value)


def _print(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, default=str))


def list_calendars(_: argparse.Namespace) -> None:
    _, principal = _client()
    _print([
        {
            "name": calendar.get_display_name(),
            "url": str(calendar.url),
        }
        for calendar in principal.calendars()
    ])


def list_events(args: argparse.Namespace) -> None:
    _, principal = _client()
    calendar = _calendar(principal, args.calendar)
    result = []
    for _, event in _events(calendar):
        item = _event_json(event)
        if args.uid_prefix and not item["uid"].startswith(args.uid_prefix):
            continue
        result.append(item)
    _print(result)


def create(args: argparse.Namespace) -> None:
    _, principal = _client()
    calendars = {
        calendar.get_display_name(): calendar
        for calendar in principal.calendars()
    }
    calendar = calendars.get(args.calendar)
    if calendar is None:
        if args.create_calendar:
            calendar = principal.make_calendar(name=args.calendar, supported_calendar_component_set=["VEVENT"])
        else:
            raise SystemExit(f"Calendar not found: {args.calendar}; available={sorted(calendars)}")

    current = {item["uid"]: item for _, event in _events(calendar) for item in [_event_json(event)]}
    if args.uid in current:
        _print({"status": "exists", "event": current[args.uid]})
        return

    start = _parse_start(args.start)
    ics_calendar = Calendar()
    ics_calendar.add("prodid", "-//Codex//apple-icloud-calendar//ZH")
    ics_calendar.add("version", "2.0")
    event = Event()
    event.add("uid", args.uid)
    event.add("dtstamp", datetime.now(timezone.utc))
    event.add("summary", args.title)
    event.add("dtstart", start)
    if isinstance(start, date) and not isinstance(start, datetime):
        if args.zero_duration:
            raise SystemExit("--zero-duration is only valid for timed events.")
        end = date.fromisoformat(args.end) if args.end else start + timedelta(days=1)
        event.add("dtend", end)
    elif args.zero_duration:
        if args.end or args.duration_minutes:
            raise SystemExit("Use only one of --zero-duration, --end, or --duration-minutes.")
        event.add("duration", timedelta(0))
    elif args.end:
        event.add("dtend", _parse_datetime(args.end))
    elif args.duration_minutes:
        event.add("duration", timedelta(minutes=args.duration_minutes))
    else:
        event.add("duration", timedelta(0))
    if args.location:
        event.add("location", args.location)
    if args.description:
        event.add("description", args.description)
    if args.rrule:
        event.add("rrule", args.rrule)
    if args.transparent:
        event.add("transp", "TRANSPARENT")
    event.add("status", "CONFIRMED")
    for minutes in args.alarm_minutes:
        alarm = Alarm()
        alarm.add("action", "DISPLAY")
        alarm.add("description", args.title)
        alarm.add("trigger", timedelta(minutes=-minutes))
        event.add_component(alarm)
    ics_calendar.add_component(event)
    calendar.add_event(ical=ics_calendar.to_ical(), no_overwrite=True)

    verified = None
    for _, current_event in _events(calendar):
        item = _event_json(current_event)
        if item["uid"] == args.uid:
            verified = item
            break
    if verified is None:
        raise SystemExit("Write returned without a readable event.")
    _print({"status": "created", "event": verified})


def delete(args: argparse.Namespace) -> None:
    _, principal = _client()
    calendar = _calendar(principal, args.calendar)
    for obj, event in _events(calendar):
        if str(event.get("UID", "")) == args.uid:
            obj.delete()
            _print({"status": "deleted", "uid": args.uid})
            return
    _print({"status": "not_found", "uid": args.uid})


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(required=True)

    p = sub.add_parser("list-calendars")
    p.set_defaults(func=list_calendars)

    p = sub.add_parser("list-events")
    p.add_argument("--calendar", required=True)
    p.add_argument("--uid-prefix")
    p.set_defaults(func=list_events)

    p = sub.add_parser("create")
    p.add_argument("--calendar", required=True)
    p.add_argument("--create-calendar", action="store_true")
    p.add_argument("--uid", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--start", required=True, help="Date YYYY-MM-DD or ISO datetime with offset")
    p.add_argument("--end")
    p.add_argument("--duration-minutes", type=int)
    p.add_argument("--zero-duration", action="store_true")
    p.add_argument("--location")
    p.add_argument("--description")
    p.add_argument("--rrule")
    p.add_argument("--alarm-minutes", type=int, action="append", default=[])
    p.add_argument("--transparent", action="store_true")
    p.set_defaults(func=create)

    p = sub.add_parser("delete")
    p.add_argument("--calendar", required=True)
    p.add_argument("--uid", required=True)
    p.set_defaults(func=delete)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
