# iCloud Calendar Operations

## Connection and Setup

Use CalDAV at `https://caldav.icloud.com` for calendar events. Authentication is the Apple Account email plus a revocable app-specific password.

For a mainland China account, set:

```text
ICLOUD_USERNAME=<Apple Account>
ICLOUD_APP_PASSWORD=<app-specific password>
ICLOUD_CHINA=1
```

`ICLOUD_CHINA=1` matters for the unofficial Reminders `pyicloud` path. Calendar CalDAV uses the same server URL, but the flag keeps all related iCloud operations consistent.

Do not put credentials in a Skill, repository, command line, or event description. The helper script reads them from the user environment.

The local Windows installation used during the source task is:

```text
E:\codex\计算机维护\icloud-mcp
```

If a future machine does not have it, install `uv`, copy or clone `nnabilsayed/icloud-mcp`, register the MCP server, set the user environment variables, and perform the interactive 2FA login once. A trust session is local to the machine and must not be copied between computers.

## Event Model

Calendar events use `VEVENT`. Reminders use CloudKit `VTODO`-like records through the unofficial `pyicloud` API; do not confuse the two when the user asks for a calendar event.

Use UTC timestamps in the stored event when possible:

```text
Asia/Shanghai 14:40 -> UTC 06:40
```

For a trip, a useful location is:

```text
上海虹桥站 → 北京南站
```

For a timed event with no duration, use `DURATION:PT0S`. A missing end/duration can be rejected by iCloud. For all-day placeholders, use `DTSTART;VALUE=DATE` and an exclusive `DTEND;VALUE=DATE` on the next day.

## Idempotency and Corrections

Use a deterministic UID such as:

```text
codex-train-g796-20261130-full@codex
```

Read all UIDs in the target calendar before creating. If the UID exists, inspect and update or skip rather than duplicating.

When an in-place CalDAV PUT returns `403`, do not assume the event changed. Create a replacement UID, read it back, verify all fields, and only then delete the old UID. This preserves recoverability if the replacement fails.

## Choosing Calendar or Reminders

Apple can display Reminders in Calendar, so creating both representations for one dated task normally produces duplicate entries. Choose one:

- Calendar: events with a meaningful duration, participants, location movement, or conflict implications.
- Reminders: actionable tasks that need completion state, a checkbox, or a due date.

A dated Reminder is sufficient for a small errand because it already appears in Calendar on the user's devices. Create both only when the user explicitly requests both or when the task needs a separate occupied time block beyond its due time.

Use the authenticated `icloud` MCP Reminders tools when loaded. Otherwise use the installed `icloud-mcp` CLI:

```powershell
$env:ICLOUD_CHINA = '1'
uv run --directory E:\codex\计算机维护\icloud-mcp icloud reminders lists --username $env:ICLOUD_USERNAME --format json
uv run --directory E:\codex\计算机维护\icloud-mcp icloud reminders create --username $env:ICLOUD_USERNAME --list-id "<list-id>" --title "<title>" --due-date "2026-11-21T08:40:00" --time-zone "Asia/Shanghai"
```

Before creating, search or list reminders to avoid duplicates. After creating, read the reminder back and verify its title, list, due time, and alarm. Reminders use an unofficial iCloud endpoint and can fail independently of Calendar, so report partial success if the Calendar event exists but the timed Reminder does not.

If the user previously has both representations for one item and asks about duplication, remove the separate Calendar event and retain the Reminder unless they explicitly prefer the other representation.

## Lunar Birthdays

Chinese lunar birthdays cannot be represented reliably as a normal Gregorian `FREQ=YEARLY` event. For each requested year:

1. Convert lunar month/day to the gregorian solar date.
2. Cross-check with at least two independent libraries.
3. Create one birthday event and, if requested, one seven-day-early reminder.
4. Store the lunar date in the description.

The source task used `lunardate` and `lunar_python`; both produced identical results for:

```text
LLC: lunar 7/27
Mom: lunar 9/23
Years: 2027-2031
```

Avoid a lunar `RRULE`; generate concrete annual solar dates instead.

## Train Verification

When a train number and date are known, query the exact-date timetable before writing or asking for the missing details. Use the official 12306 query where possible; a travel site can be a secondary check.

The source task used station codes:

```text
上海虹桥 AOH
北京南 VNP
北京站 BJP
```

Example 12306 query:

```text
https://kyfw.12306.cn/otn/leftTicket/query?leftTicketDTO.train_date=2026-11-30&leftTicketDTO.from_station=AOH&leftTicketDTO.to_station=VNP&purpose_codes=ADULT
```

Filter the returned rows for `G796`. The verified 2026-11-30 result was:

```text
上海虹桥 14:40 -> 北京南 20:47
duration 06:07
```

The user called the destination "北京站", but both the supplied ticket screenshot and the query showed "北京南站". Surface that discrepancy rather than silently replacing one with the other. Create the event using the verified station and mention the conflict in the report.

For other travel or performance notices, use the same principle: resolve relative dates, search authoritative details when an identifier exists, and only ask the user for facts that cannot be verified.

## UI and Yellow Border

This skill does not require screen capture or Computer Use. If a future task uses those tools, follow the global rule to close the capture state and verify that the yellow border is gone before reporting completion.
