# coding: utf-8
from datetime import date, datetime


def parse_time(value):
    if not isinstance(value, str) or len(value) < 16:
        return None
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return None


def event_time(event):
    return parse_time(event.get('date'))


def agenda(events):
    days = {}
    for event in events:
        start = event_time(event)
        if start:
            day = start.date()
            if event.get('day'):
                day = date.fromisoformat(event['day'])
            days.setdefault(day, []).append((start, event))
    for talks in days.values():
        talks.sort(key=lambda talk: talk[0].replace(tzinfo=None))
    return dict(sorted(days.items()))
