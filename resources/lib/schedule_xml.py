# coding: utf-8
from xml.etree import ElementTree

from .schedule import session


def parse(content):
    try:
        root = ElementTree.fromstring(content)
    except (ElementTree.ParseError, LookupError, ValueError):
        return [], []
    if root.tag != 'schedule':
        return [], []
    sessions = []
    days = root.findall('day')
    for day in days:
        for room in day.findall('room'):
            for event in room.findall('event'):
                talk = {child.tag: child.text for child in event}
                talk['guid'] = event.get('guid')
                names = (p.text for p in event.findall('persons/person'))
                entry = session(talk, day, room.get('name'), names)
                if entry:
                    sessions.append(entry)
    return sessions, days
