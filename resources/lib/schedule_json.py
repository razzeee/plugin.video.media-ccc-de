# coding: utf-8
import json

from .schedule import session, text


def objects(values):
    if isinstance(values, list):
        yield from (value for value in values if isinstance(value, dict))


def speakers(talk):
    for person in objects(talk.get('persons')):
        yield text(person.get('public_name')) or text(person.get('name'))


def parse(content):
    try:
        days = json.loads(content)['schedule']['conference']['days']
    except (TypeError, KeyError):
        return [], []
    days = list(objects(days))
    sessions = []
    for day in days:
        if not isinstance(day.get('rooms'), dict):
            continue
        for room, talks in day['rooms'].items():
            for talk in objects(talks):
                entry = session(talk, day, room, speakers(talk))
                if entry:
                    sessions.append(entry)
    return sessions, days
