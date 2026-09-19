# Project Description — BookMyShow Movie Show Monitor

## 1. Project Overview

Build a system that monitors movie show availability on BookMyShow for theatres in Hyderabad and notifies the user whenever relevant changes occur.

The initial use case is monitoring the movie **"The Paradise"**, but the system should be designed so that the movie can be changed later.

The primary purpose is to detect newly available theatres, newly added shows, booking availability changes, and other meaningful changes for selected dates and theatres.

The system should check BookMyShow at a configurable interval, with **5 minutes as the default interval**.

Notifications should be delivered through a **Telegram Bot**.

---

## 2. Core Requirements

### 2.1 Movie Monitoring

The user should be able to specify a movie to monitor.

Initial movie:

- The Paradise

The system should not be permanently limited to this movie. The monitored movie should be configurable.

### 2.2 City

The initial city to monitor is:

- Hyderabad

The system should focus on theatres and shows available in Hyderabad.

### 2.3 Date Selection

The user should be able to select multiple dates for monitoring.

Example:

- 20 September 2026
- 21 September 2026
- 22 September 2026
- 23 September 2026

Each selected date should be monitored independently.

The user should be able to:

- Add dates
- Remove dates
- Monitor multiple dates simultaneously
- Stop monitoring a particular date without affecting the other dates

### 2.4 Monitoring Interval

The system should periodically check BookMyShow for changes.

Default:

- Every 5 minutes

The monitoring interval should preferably be configurable.

---

## 3. Theatre Selection

The system should support two monitoring modes.

### Mode 1 — All Theatres

Monitor all theatres in Hyderabad where the selected movie is available.

Changes at any theatre can generate a notification.

### Mode 2 — Favourite Theatres

The user should be able to create a list of favourite theatres.

Example:

- AMB Cinemas
- PVR Nexus Mall
- AAA Cinemas
- Prasads
- INOX GVK

When favourite-theatre-only monitoring is selected, notifications should only be generated for those theatres.

The system should still be able to recognize new theatres appearing on BookMyShow, even if the user is currently monitoring only favourite theatres.

---

## 4. Change Detection

The most important functionality is detecting changes between the previous BookMyShow result and the latest result.

The system should compare the current state against the previously recorded state.

### 4.1 New Theatre

Example:

Previous:

- AMB Cinemas
- PVR Nexus
- Prasads

Current:

- AMB Cinemas
- PVR Nexus
- Prasads
- AAA Cinemas

The system should identify:

> New theatre added: AAA Cinemas

If the theatre is relevant to the user's monitoring preferences, a Telegram notification should be sent.

### 4.2 New Show

Example:

Previous:

- 10:00 AM
- 1:30 PM
- 5:00 PM

Current:

- 10:00 AM
- 1:30 PM
- 5:00 PM
- 8:30 PM

The system should identify:

> New show added: 8:30 PM

### 4.3 Removed Show

Example:

Previous:

- 10:00 AM
- 1:30 PM
- 5:00 PM

Current:

- 10:00 AM
- 5:00 PM

The system should identify:

> Show removed: 1:30 PM

Whether removed shows generate notifications should be configurable.

### 4.4 Booking Availability

The system should detect when a show changes from a state such as unavailable/coming soon to an actually bookable state.

Example:

Previous:

- 8:30 PM — Coming Soon

Current:

- 8:30 PM — Book Tickets

This should be treated as an important change and should generate a notification.

### 4.5 New Date Availability

If a previously unavailable date becomes available for the movie, the system should detect it.

Example:

Previous:

- 20 Sep — Available
- 21 Sep — Available
- 22 Sep — Not available

Current:

- 20 Sep — Available
- 21 Sep — Available
- 22 Sep — Available

The system should notify the user that shows have become available for 22 September.

### 4.6 Show Timing Changes

If a show's timing changes, the system should detect the change.

Example:

Previous:

- 5:00 PM

Current:

- 5:30 PM

The system should identify the timing change.

This notification type should preferably be configurable.

---

## 5. Notification Requirements

All notifications should be delivered through a **Telegram Bot**.

The user should receive notifications only when a meaningful change is detected.

The system should NOT send notifications every 5 minutes when nothing has changed.

### Example Notification

**The Paradise — Show Update**

Date: 21 September 2026

New show added:

- AMB Cinemas — 8:30 PM

BookMyShow:
[Book Ticket]

The notification should clearly communicate:

- Movie
- Date
- Theatre
- What changed
- New show time, where applicable
- Relevant BookMyShow booking link, where available

---

## 6. Notification Filtering

The user should be able to decide what changes generate notifications.

Possible notification types:

- New theatre
- New show
- Booking opened
- Show removed
- Show timing changed
- New date became available

The system should avoid unnecessary repeated notifications.

For example, if a show was detected at 8:30 PM and remains unchanged during the next 20 monitoring cycles, the user should not receive 20 notifications.

---

## 7. Monitoring State

The system must maintain the previous known state for each monitored date.

For every monitoring cycle:

1. Retrieve the current BookMyShow information.
2. Compare it with the previously recorded state.
3. Identify additions, removals, and other configured changes.
4. Send Telegram notifications for relevant changes.
5. Store the new state as the latest known state.

The first monitoring cycle should establish the initial state and should not generate a large number of notifications simply because the system has never seen the data before.

---

## 8. Multiple Dates

Each date must be treated independently.

For example:

```text
The Paradise

20 Sep
  AMB — 10:00 AM
  AMB — 1:30 PM

21 Sep
  PVR — 11:00 AM
  PVR — 3:00 PM

22 Sep
  No shows currently available
```

A change on 21 September should clearly identify 21 September in the notification.

---

## 9. Telegram Bot

The system should use a Telegram Bot as the primary notification mechanism.

The user should be able to connect the monitoring system to their Telegram account/chat.

The Telegram bot should be able to send:

- New show notifications
- New theatre notifications
- Booking-open notifications
- Other configured change notifications

Notifications should be concise and easy to understand.

The user should not need to manually check BookMyShow every few minutes.

---

## 10. User Controls

The system should provide controls for:

### Movie

- Select/change monitored movie

### City

- Hyderabad initially

### Dates

- Add dates
- Remove dates
- View currently monitored dates

### Theatre mode

- All theatres
- Favourite theatres only

### Favourite theatres

- Add theatre
- Remove theatre
- View favourite theatres

### Notification preferences

Allow the user to choose which changes should generate Telegram notifications.

### Monitoring

- Start monitoring
- Stop monitoring
- View monitoring status

### Monitoring interval

Default:

- 5 minutes

Preferably allow the interval to be changed.

---

## 11. Monitoring Status

The system should provide a clear indication of whether monitoring is active.

Example:

```text
Monitoring: ACTIVE

Movie:
The Paradise

City:
Hyderabad

Dates:
20 Sep
21 Sep
22 Sep

Theatres:
Favourite theatres

Check interval:
5 minutes

Last checked:
10:25 AM
```

---

## 12. Error Handling

The system should distinguish between:

- No changes detected
- Movie/show information temporarily unavailable
- BookMyShow temporarily unavailable
- Monitoring error
- Telegram notification error

A temporary failure should not cause the previously stored state to be incorrectly replaced.

The system should retry failed checks where appropriate.

The user should preferably receive a Telegram notification if monitoring has been unable to check successfully for a significant period.

---

## 13. Duplicate Notification Prevention

The system must prevent duplicate notifications.

For example, if the same new show is detected repeatedly because the system is restarted or the same data is returned multiple times, the user should not receive duplicate notifications for the same event.

Each detected change should be associated with the relevant:

- Movie
- Date
- Theatre
- Show
- Change type

so that previously notified changes can be recognized.

---

## 14. BookMyShow Information

The system should collect the information necessary to identify meaningful show changes, including where available:

- Movie
- Date
- Theatre
- Show time
- Language
- Format
- Booking availability/status
- BookMyShow booking link

The system should focus on publicly available BookMyShow show information relevant to the selected movie, city, dates, and theatres.

---

## 15. Initial Example

The initial configuration should be capable of monitoring:

```text
Movie:
The Paradise

City:
Hyderabad

Dates:
20 September 2026
21 September 2026
22 September 2026
23 September 2026

Theatre mode:
Favourite theatres

Favourite theatres:
AMB Cinemas
PVR Nexus Mall
AAA Cinemas

Check interval:
5 minutes

Notification:
Telegram
```

If BookMyShow later adds:

```text
22 September
AMB Cinemas
8:30 PM
```

the user should receive a Telegram notification similar to:

```text
🔔 The Paradise — New Show

Date: 22 September 2026
Theatre: AMB Cinemas
Time: 8:30 PM

A new show has been added.

[Book on BookMyShow]
```

---

## 16. Future Extensibility

Although the initial purpose is monitoring **The Paradise in Hyderabad**, the system should be designed so that it can later support:

- Other movies
- Other cities
- More dates
- More theatres
- Multiple simultaneous movie monitors
- Multiple users
- Different notification preferences
- Additional notification channels in the future

The initial implementation should remain focused and simple, while avoiding design decisions that make these future additions difficult.
