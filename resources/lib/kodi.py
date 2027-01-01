# coding: utf-8
from __future__ import print_function, division, absolute_import

import re

from . import gui

try:
    import xbmc
    import xbmcaddon
except ImportError:
    xbmc = None


def inputstream_available():
    if xbmc.getCondVisibility('System.AddonIsEnabled(inputstream.adaptive)'):
        return True

    addon = xbmcaddon.Addon()
    if xbmc.getCondVisibility('System.HasAddon(inputstream.adaptive)'):
        gui.warn(addon.getLocalizedString(30122))
    else:
        gui.err(addon.getLocalizedString(30123))
    return False


def major_version():
    verstr = xbmc.getInfoLabel('System.BuildVersion')
    match = re.match(r'(\d+)\.', verstr)
    if match:
        return int(match.group(1))
    return None


def log(msg):
    if xbmc:
        xbmc.log(msg)
    else:
        print(msg)
