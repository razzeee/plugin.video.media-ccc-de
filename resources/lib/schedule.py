# coding: utf-8
import re
from codecs import BOM_UTF8
from datetime import date, datetime, time, timedelta
from urllib.parse import urlsplit

import requests

from .programme import event_time, parse_time

MAX_BYTES = 16 * 1024 * 1024


def duration(value):
    if isinstance(value, str):
        match = re.fullmatch(r'(\d{1,3}):([0-5]\d)(?::([0-5]\d))?', value)
        if match:
            hours, minutes, seconds = map(int, match.groups('0'))
            return hours * 3600 + minutes * 60 + seconds or None


def day_start(day):
    return parse_time(day.get('day_start') or day.get('start'))


def local_time(start, boundary):
    if start.tzinfo and boundary.tzinfo:
        return start.astimezone(boundary.tzinfo)
    return start.replace(tzinfo=boundary.tzinfo)


def session_time(day, stamp, clock):
    start = parse_time(stamp)
    boundary = day_start(day)
    if start and boundary:
        start = local_time(start, boundary)
    try:
        label = date.fromisoformat(day.get('date', ''))
    except (TypeError, ValueError):
        return (start.date(), start) if start else (None, None)
    if not start:
        try:
            start = datetime.combine(label, time.fromisoformat(clock))
        except (TypeError, ValueError):
            return label, None
        if boundary:
            if start.time() < boundary.time():
                if label == date.max:
                    return label, None
                start += timedelta(days=1)
            if not start.tzinfo:
                start = start.replace(tzinfo=boundary.tzinfo)
    return label, start


def talk_code(link):
    if not isinstance(link, str):
        return None
    try:
        path = urlsplit(link).path
    except ValueError:
        return None
    match = re.search(r'/talk/([\w-]+)/?$', path)
    if match:
        return match.group(1)


def text(value):
    return value.strip() if isinstance(value, str) else ''


def session(talk, day, room, names):
    title = text(talk.get('title'))
    label, start = session_time(day, text(talk.get('date')),
                                text(talk.get('start')))
    if not start or not title:
        return None
    code = text(talk.get('code'))
    linked = talk_code(talk.get('url'))
    guid = text(talk.get('guid'))
    if code and linked and code != linked:
        code = linked = guid = None
    return dict(
        guid=guid, code=code or linked,
        day=label.isoformat(), date=start.isoformat(),
        room=text(room) or text(talk.get('room')), title=title,
        persons=list(filter(None, names)),
        length=duration(talk.get('duration')),
        original_language=text(talk.get('language')),
        description=text(talk.get('description')) or text(talk.get('abstract'))
    )


def identifiers(event, code):
    keys = set()
    guid = event.get('guid')
    if isinstance(guid, str) and guid.strip():
        keys.add(('guid', guid.strip().lower()))
    if code:
        keys.add(('code', code))
    return keys


def unique_matches(source, target):
    index = {}
    for i, keys in enumerate(target):
        for key in keys:
            index[key] = None if key in index else i
    for keys in source:
        choices = {index[key] for key in keys if key in index}
        yield choices.pop() if len(choices) == 1 else None


def day_ranges(days):
    starts = [day_start(day) for day in days]
    for index, (day, begin) in enumerate(zip(days, starts)):
        if not begin:
            continue
        end = parse_time(day.get('day_end') or day.get('end'))
        if not end and index + 1 < len(starts):
            end = starts[index + 1]
        if not end and begin.date() < date.max:
            end = begin + timedelta(days=1)
        if end and bool(begin.tzinfo) == bool(end.tzinfo):
            yield begin, end


def recording_day(recording, ranges):
    start = event_time(recording)
    if not start:
        return recording
    for begin, end in ranges:
        local = local_time(start, begin)
        if begin <= local < end:
            return dict(recording, day=begin.date().isoformat(),
                        date=local.isoformat())
    return recording


def distinct_recordings(recordings):
    seen = {}
    unique = []
    for recording in recordings:
        url = recording.get('url')
        if isinstance(url, str) and url:
            if url in seen:
                index = seen[url]
                previous = unique[index]
                if previous != recording:
                    entry = previous if event_time(previous) else recording
                    unique[index] = dict(entry, guid=None, link=None)
                continue
            seen[url] = len(unique)
        unique.append(recording)
    return unique


def combine(sessions, recordings, days):
    recordings = distinct_recordings(recordings)
    scheduled = [identifiers(s, s['code']) for s in sessions]
    codes = [talk_code(r.get('link')) for r in recordings]
    recorded = [identifiers(r, code) for r, code in zip(recordings, codes)]
    session_for_recording = list(unique_matches(recorded, scheduled))
    recording_for_session = unique_matches(scheduled, recorded)
    used = set()
    for session_index, recording_index in enumerate(recording_for_session):
        if recording_index is None:
            continue
        if session_for_recording[recording_index] != session_index:
            continue
        entry = sessions[session_index]
        code = codes[recording_index]
        if code and entry['code'] and entry['code'] != code:
            continue
        used.add(recording_index)
        for key, value in recordings[recording_index].items():
            if value and key not in ('day', 'date', 'room', 'length'):
                entry[key] = value
    ranges = list(day_ranges(days))
    return sessions + [recording_day(r, ranges)
                       for j, r in enumerate(recordings) if j not in used]


def schedule_url(conference):
    url = conference.get('schedule_url')
    if isinstance(url, str) and url.strip():
        return url.strip()
    slug = str(conference.get('slug'))
    if not re.fullmatch(r'congress/20[0-9]{2}', slug):
        return None
    acronym = conference.get('acronym')
    if acronym and not re.fullmatch(r'[0-9]+c3', str(acronym), re.I):
        return None
    location = conference.get('webgen_location')
    if location and location != slug:
        return None
    edition = re.match(r'https?://events\.ccc\.de/(congress/\d{4})\b',
                       str(conference.get('link')))
    if edition and edition.group(1) != slug:
        return None
    return f'https://api.events.ccc.de/{slug}/schedule.json'


def events(conference):
    from . import schedule_json, schedule_xml
    recordings = conference['events']
    url = schedule_url(conference)
    if not url:
        return recordings
    try:
        with requests.get(url, timeout=5, stream=True) as response:
            response.raise_for_status()
            content = bytearray()
            for chunk in response.iter_content(65536):
                if len(content) + len(chunk) > MAX_BYTES:
                    return recordings
                content.extend(chunk)
        if content.startswith(BOM_UTF8):
            del content[:len(BOM_UTF8)]
        if content.lstrip().startswith(b'{'):
            sessions, days = schedule_json.parse(content)
        else:
            sessions, days = schedule_xml.parse(content)
    except (requests.RequestException, ValueError, RecursionError):
        return recordings
    return combine(sessions, recordings, days)
