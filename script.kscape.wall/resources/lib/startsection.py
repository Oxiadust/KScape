"""Which section opens when the app starts: Home (default), Movies, Music or TV Shows.

Kept in the add-on setting start_section (Settings → Add-ons → KScape, and Skin settings → Home
screen). The skin string KScapeStartSectionLabel mirrors it, for Skin settings to show.
"""
import xbmc
import xbmcaddon
import xbmcgui

ADDON = xbmcaddon.Addon('script.kscape.wall')
SETTING = 'start_section'
LABEL = 'KScapeStartSectionLabel'
SECTIONS = {'home': 32601, 'movies': 32602, 'music': 32603, 'tv': 32604}
HEADING = 32600


def tr(i):
    return ADDON.getLocalizedString(i)


def current():
    value = xbmcaddon.Addon('script.kscape.wall').getSetting(SETTING)
    return value if value in SECTIONS else 'home'


def sync():
    xbmc.executebuiltin(f'Skin.SetString({LABEL},{tr(SECTIONS[current()])})')


def choose():
    names = list(SECTIONS)
    i = xbmcgui.Dialog().select(tr(HEADING), [tr(SECTIONS[n]) for n in names],
                                preselect=names.index(current()))
    if i >= 0:
        xbmcaddon.Addon('script.kscape.wall').setSetting(SETTING, names[i])
        sync()
