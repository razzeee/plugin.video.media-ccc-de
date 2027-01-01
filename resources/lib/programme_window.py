# coding: utf-8
from datetime import datetime
from os.path import join

import xbmc
import xbmcaddon
import xbmcgui

DAY = 100
TALKS = 101
GRID = 102
GRID_X = 300
GRID_WIDTH = 760
GRID_SPAN = 2 * 3600
TICK_INTERVAL = 30 * 60
LEFT, RIGHT, UP, DOWN = range(1, 5)
PAGE_UP = 5
PAGE_DOWN = 6
BACK = (10, 92)


def open_programme(days, event_url):
    if not days:
        xbmcgui.Dialog().ok(
            'Programme',
            'No scheduled sessions or dated recordings are available.')
        return
    path = xbmcaddon.Addon().getAddonInfo('path')
    window = ProgrammeWindow('Programme.xml', path, 'Default', '1080i')
    window.days = days
    window.texture = join(path, 'resources', 'skins', 'Default', 'media',
                          'programme-white.png')
    window.dates = list(days)
    window.event_url = event_url
    window.doModal()


def talk_item(start, event):
    label = start.strftime('%H:%M') + '  ' + event['title']
    if not event.get('url'):
        label += '  No recording'
    item = xbmcgui.ListItem(label)
    item.setProperty('title', event['title'])
    item.setProperty('time', start.strftime('%H:%M'))
    item.setProperty('status', 'Recording' if event.get('url')
                     else 'No recording')
    item.setProperty('speakers', ', '.join(event.get('persons') or []))
    item.setProperty('language', event.get('original_language') or '')
    description = event.get('description') or ''
    if event.get('day'):
        details = [event['room']] if event.get('room') else []
        if event.get('length'):
            details.append('%d min' % (event['length'] // 60))
        description = (', '.join(details) + '\n' + description).strip()
    item.setProperty('description', description)
    item.setArt({'thumb': event.get('thumb_url') or ''})
    return item


def room_rows(talks):
    rows = {}
    for i, (_, event) in enumerate(talks):
        room = event.get('room')
        name = room.strip() if isinstance(room, str) else ''
        rows.setdefault(name, []).append(i)
    if not any(rows):
        return []
    return sorted(rows.items(), key=lambda row: (not row[0], row[0]))


class ProgrammeWindow(xbmcgui.WindowXML):
    index = 0
    position = 0
    blocks = None
    left = None
    top = 0

    def onInit(self):
        self.show_day()

    def show_day(self, index=None):
        if index is not None:
            self.index = index
            self.position = 0
            self.left = None
            self.top = 0
        day = self.dates[self.index]
        self.getControl(DAY).setLabel(day.isoformat())
        talks = self.getControl(TALKS)
        talks.selectItem(0)
        talks.reset()
        self.entries = self.days[day]
        talks.addItems([talk_item(*talk) for talk in self.entries])
        talks.selectItem(self.position)
        self.rows = room_rows(self.entries)
        talks.setVisible(not self.rows)
        grid = self.getControl(GRID)
        grid.setVisible(bool(self.rows))
        if self.blocks:
            self.removeControls(self.blocks)
            self.blocks = None
        if self.rows:
            midnight = datetime.combine(day, datetime.min.time())
            self.times = []
            for start, event in self.entries:
                local = start.replace(tzinfo=None)
                seconds = (local - midnight).total_seconds()
                length = event.get('length') or 0
                self.times.append((seconds, seconds + max(0, length)))
            self.draw_grid()
        self.setFocus(grid if self.rows else talks)

    def selected_row(self):
        return next(i for i, (_, indices) in enumerate(self.rows)
                    if self.position in indices)

    def move(self, key):
        row = self.selected_row()
        indices = self.rows[row][1]
        if key in (LEFT, RIGHT):
            column = indices.index(self.position) + (1 if key == RIGHT else -1)
            if not 0 <= column < len(indices):
                return
            self.position = indices[column]
        else:
            row += 1 if key == DOWN else -1
            if row < 0:
                self.setFocus(self.getControl(DAY))
                return
            if row >= len(self.rows):
                return
            start, end = self.times[self.position]

            def distance(index):
                other, finish = self.times[index]
                gap = max(start - finish, other - end)
                return gap, abs(other - start)

            self.position = min(self.rows[row][1], key=distance)
        self.getControl(TALKS).selectItem(self.position)
        self.draw_grid()

    def grid_x(self, seconds):
        return round((seconds - self.left) * GRID_WIDTH / GRID_SPAN)

    def visible_rows(self):
        rows = []
        for name, indices in self.rows:
            lanes = [[]]
            for index in indices:
                start, end = self.times[index]
                x = self.grid_x(start)
                right = max(x + 12, self.grid_x(end))
                if right <= 0 or x >= GRID_WIDTH:
                    continue
                for lane in lanes:
                    if not lane or lane[-1][2] <= x:
                        break
                else:
                    lane = []
                    lanes.append(lane)
                lane.append((index, max(0, x), min(GRID_WIDTH, right)))
            rows.extend((name, lane) for lane in lanes)
        return rows

    def draw_grid(self):
        start, end = self.times[self.position]
        if (self.left is None or start < self.left
                or max(start + 120, end) > self.left + GRID_SPAN):
            self.left = start - start % TICK_INTERVAL
        rows = self.visible_rows()
        row = next(i for i, (_, lane) in enumerate(rows)
                   if any(index == self.position for index, _, _ in lane))
        self.top = min(row, max(self.top, row - 6))
        blocks = []

        def label(x, y, width, text, color='FFFFFFFF'):
            blocks.append(xbmcgui.ControlLabel(
                x, y, width, 90, text, font='font13', textColor=color,
                alignment=4))

        for offset in range(0, GRID_SPAN, TICK_INTERVAL):
            tick = self.left + offset
            minutes = int(tick // 60)
            x = self.grid_x(tick)
            label(GRID_X + x, 150, self.grid_x(tick + TICK_INTERVAL) - x,
                  '%02d:%02d' % (minutes // 60 % 24, minutes % 60),
                  'FF7CE6DF')
        visible = rows[self.top:self.top + 7]
        for row, (name, lane) in enumerate(visible):
            y = 245 + row * 108
            label(80, y, 210, name or 'Unknown room')
            for index, x, right in lane:
                width = right - x
                x += GRID_X
                color = 'FF007F89' if index == self.position else 'FF243E50'
                blocks.append(xbmcgui.ControlImage(
                    x, y, max(1, width - 4), 90, self.texture,
                    colorDiffuse=color))
                if width > 50:
                    title = self.entries[index][1]['title']
                    label(x + 12, y, width - 28, title)
        if self.blocks:
            self.removeControls(self.blocks)
        self.addControls(blocks)
        self.blocks = blocks

    def onAction(self, action):
        key = action.getId()
        if key in BACK:
            self.close()
        elif key in (PAGE_UP, PAGE_DOWN):
            step = 1 if key == PAGE_DOWN else -1
            self.show_day((self.index + step) % len(self.dates))
        elif self.rows and key in (LEFT, RIGHT, UP, DOWN):
            if self.getFocusId() == GRID:
                self.move(key)
            elif key in (DOWN, RIGHT):
                self.setFocus(self.getControl(GRID))

    def onClick(self, control):
        if control == DAY:
            selection = xbmcgui.Dialog().select(
                'Programme', [day.isoformat() for day in self.dates],
                preselect=self.index)
            if selection >= 0:
                self.show_day(selection)
        elif control in (TALKS, GRID):
            self.position = self.getControl(TALKS).getSelectedPosition()
            day = self.dates[self.index]
            _, event = self.days[day][self.position]
            if event.get('url'):
                xbmc.Player().play(self.event_url(event))
            else:
                xbmcgui.Dialog().ok(event['title'], event.get('description')
                                    or 'No recording')
