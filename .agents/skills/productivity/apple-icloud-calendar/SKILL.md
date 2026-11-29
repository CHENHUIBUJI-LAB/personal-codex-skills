---
name: apple-icloud-calendar
description: Create, correct, and verify Apple Calendar events or dated Reminders through iCloud on Windows, including China-mainland setup, recurring events, lunar birthdays, travel lookup, zero-duration events, and safe replacement when iCloud rejects an update.
---

# Apple iCloud Calendar

Use this skill when the user wants information written to Apple Calendar through iCloud, or wants existing iCloud calendar entries corrected and verified.

## Evidence Before Writing

Use all relevant evidence already present in the conversation, not only the latest sentence. Search prior text and image attachments for identifiers such as train or flight numbers, dates, locations, titles, and deadlines. Treat "do not invent missing details" as a requirement to verify available facts, not as permission to ignore an identifier or an earlier screenshot.

When a concrete identifier is available, proactively look it up before asking the user for information that an authoritative source can answer. For travel, use the exact travel date and the operator's current schedule; the train/flight number alone is not enough to assume a timetable. If sources conflict, state both and follow the verified exact-date result.

Never fabricate an unverified station, departure/arrival role, duration, recurrence, location, or reminder. Preserve genuine uncertainty in the event description.

## Use the Existing Connection

Prefer an authenticated iCloud MCP calendar tool when it is available in the current thread. If it is not loaded, use the installed CalDAV path with:

```text
ICLOUD_USERNAME
ICLOUD_APP_PASSWORD
ICLOUD_CHINA=1
```

For setup, authentication, endpoint behavior, and troubleshooting, read [references/icloud-calendar-operations.md](references/icloud-calendar-operations.md).

For routine operations, use [scripts/icloud_calendar.py](scripts/icloud_calendar.py):

```bash
uv run scripts/icloud_calendar.py list-calendars
uv run scripts/icloud_calendar.py list-events --calendar "个人"
uv run scripts/icloud_calendar.py create --calendar "个人" --uid "stable-id" --title "标题" --start "2026-11-30T14:40:00+08:00" --zero-duration
uv run scripts/icloud_calendar.py delete --calendar "个人" --uid "stable-id"
```

The script declares its Python dependencies inline for `uv`, reads credentials only from environment variables, uses stable UIDs for idempotency, and prints JSON suitable for verification.

## Write Reliably

Resolve relative dates from the current date in `Asia/Shanghai` unless the user specifies another timezone. Preserve the user's requested local clock time in the reply even if the stored iCalendar data is UTC.

Choose the narrowest existing calendar that matches the content. Create a dedicated calendar when the user is importing a distinct source or activity and isolation will make later correction easier.

Before creating, inspect the target calendar for an existing stable UID. After creating, re-read the event from iCloud and verify title, location, start, end, recurrence, alarms, and calendar. Do not report success from the HTTP response alone.

For a timed event whose duration is unknown, store a zero-duration event with:

```text
DTSTART:...
DURATION:PT0S
```

Do not send a timed `VEVENT` with neither `DTEND` nor `DURATION`; iCloud can reject it with `404`. For an all-day event, use a date-only `DTSTART` and an exclusive next-day `DTEND`.

If iCloud rejects an in-place update with `403` or similar, create a replacement under a new stable UID first, verify it, and only then delete the old event. Leave the old event intact if the replacement cannot be verified.

## Choose One Representation

Apple can display Reminders together with Calendar. Do not create both representations for the same item by default:

- Use Calendar for meetings, classes, performances, travel, reservations, and other events with a meaningful time span or overlap behavior.
- Use Reminders for actionable tasks, deliverables, forms, submissions, and small errands with a due date or time.
- A dated Reminder is enough when it already gives the needed Calendar visibility.
- Create both only when the user explicitly asks for both, or when a task genuinely needs a separate occupied time block in addition to completion tracking.
- If a task has no date, create only the Reminder.

Verify the chosen destination after writing. Do not duplicate a dated task merely because it also needs a completion checkbox.

## Special Cases

For multiple notices about the same activity, preserve explicit times and keep uncertain times as clearly marked all-day placeholders rather than inventing a schedule.

For lunar birthdays, read the lunar workflow in [references/icloud-calendar-operations.md](references/icloud-calendar-operations.md). Never treat a lunar date as a normal yearly Gregorian recurrence.

For trains and flights, read the travel-verification workflow in the same reference. Use the exact travel date and operator data. A prior ticket screenshot is strong evidence, but still verify the exact-date schedule when possible.

## Reporting

Report what was actually created or changed, the calendar name, local date/time, location, and verification result. Surface conflicts such as "Beijing Station" versus "Beijing South" explicitly.

## Known Failure to Avoid

In a prior task, an earlier ticket screenshot already showed `G796`, Shanghai Hongqiao, Beijing South, and 14:40. A later instruction said only the latest fields were supplied and not to invent others. The assistant incorrectly treated that as a reason to ignore the earlier screenshot and left a zero-duration placeholder. The correct behavior is:

1. Treat all current-thread evidence as available.
2. Use the known train number and date to query the timetable.
3. Fill only verified facts and label any remaining uncertainty.
4. Verify the written event after the update.
