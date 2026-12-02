"""Moving scenes and Demo Scripts between Kodi installs (pure Python; scenes.py does the Kodi side).

Scenes are saved with local identifiers (library id, file path), which mean nothing on another
box. The export file carries portable ones instead - the film's TMDB / IMDb id, title, year and
edition; for an episode the show's ids, season and episode number - plus the file name as a hint.
Importing matches each scene to the local library with the rules used to merge duplicate copies
(model._title_key: id, else title + year + edition).

    {"format": "kscape-scenes", "version": 1,
     "scenes":  [{"ref": "s1", "media": "movie", "title": "Heat", "year": 1995, "edition": "",
                  "tmdb": "949", "imdb": "tt0113277", "filename": "Heat.mkv",
                  "name": "Lobby Shootout", "start": 6270.0, "end": 6460.0, "description": "",
                  "favourite": false},
                 {"ref": "s2", "media": "episode", "title": "Pilot", "show": "Lost", "show_year": 2004,
                  "show_ids": {"tvdb": "73739"}, "season": 1, "episode": 1, ...}],
     "scripts": [{"name": "...", "description": "", "scenes": ["s1"], "transition": "black",
                  "transition_s": 2.0, "loop": "once", "loop_ref": ""}]}

Files with a higher version than this code knows are refused; older ones keep working (every
field but the format marker is optional).
"""
import re

from .model import EDITION

FORMAT = 'kscape-scenes'
VERSION = 1
ID_KEYS = ('tmdb', 'imdb', 'tvdb')


class BadFile(ValueError):
    """The file is not a KScape scenes export (or is from a newer version)."""


def norm(text):
    return ' '.join((text or '').casefold().split())


def edition_text(title, file):
    found = EDITION.findall(f'{title} {file}')
    return ' '.join(sorted({re.sub(r'[^a-z]', '', f.lower()) for f in found}))


def ids_of(uniqueid):
    """{'tmdb': .., 'imdb': .., 'tvdb': ..} - only the ids present, as strings."""
    return {k: str(v) for k, v in (uniqueid or {}).items() if k in ID_KEYS and v}


def basename(path):
    return re.split(r'[\\/]', path.rstrip('\\/'))[-1] if path else ''


# ---- export -----------------------------------------------------------------------------------------

def scene_ref(scene, info):
    """The portable description of `scene`. `info` is what the library says about its video:
    movie: {title, year, file, uniqueid}; episode: the same plus {season, episode, show, show_year,
    show_uniqueid}. Missing info (the video left the library) falls back to what the scene saved."""
    info = info or {}
    title = info.get('title') or scene.get('title', '')
    file = info.get('file') or scene.get('file', '')
    out = {'ref': scene['id'], 'media': scene['media'], 'title': title, 'year': int(info.get('year') or 0),
           'edition': edition_text(title, file), 'filename': basename(file)}
    if scene['media'] == 'episode':
        out.update(show=info.get('show', ''), show_year=int(info.get('show_year') or 0),
                   show_ids=ids_of(info.get('show_uniqueid')), season=int(info.get('season', -1)),
                   episode=int(info.get('episode', -1)))
        out['ids'] = ids_of(info.get('uniqueid'))
    else:
        out.update(ids_of(info.get('uniqueid')))
    out.update(name=scene['name'], start=float(scene['start']), end=float(scene['end']),
               description=scene.get('description', ''), favourite=bool(scene.get('favourite')))
    return out


def build_export(scenes, scripts, infos, all_scenes=()):
    """The export document for `scripts` (with the scenes they use, found in `all_scenes`) and any
    extra `scenes`. `infos` maps (media, dbid) to library info (see scene_ref)."""
    by_id = {s['id']: s for s in list(all_scenes) + list(scenes)}
    wanted = list(scenes)
    for d in scripts:
        for sid in d.get('scenes', []):
            if sid in by_id and by_id[sid] not in wanted:
                wanted.append(by_id[sid])
    kept = {s['id'] for s in wanted}
    return {'format': FORMAT, 'version': VERSION,
            'scenes': [scene_ref(s, infos.get((s['media'], s['dbid']))) for s in wanted],
            'scripts': [{'name': d['name'], 'description': d.get('description', ''),
                         'scenes': [i for i in d.get('scenes', []) if i in kept],
                         'transition': d.get('transition', 'cut'), 'transition_s': d.get('transition_s', 0),
                         'loop': d.get('loop', 'once'),
                         'loop_ref': d.get('loop_scene') if d.get('loop_scene') in kept else ''}
                        for d in scripts]}


# ---- import -----------------------------------------------------------------------------------------

def check(data):
    """The document's (scenes, scripts), or BadFile."""
    if not isinstance(data, dict) or data.get('format') != FORMAT:
        raise BadFile('not a KScape scenes file')
    if int(data.get('version') or 0) > VERSION:
        raise BadFile('made by a newer KScape')
    scenes = [s for s in data.get('scenes') or [] if isinstance(s, dict) and s.get('ref') and s.get('media')
              in ('movie', 'episode') and isinstance(s.get('start'), (int, float))
              and isinstance(s.get('end'), (int, float))]
    return scenes, [d for d in data.get('scripts') or [] if isinstance(d, dict) and d.get('name')]


class Library:
    """Local library entries indexed for matching. `movies`: [{movieid, title, year, file,
    uniqueid}]; `episodes`: [{episodeid, season, episode, file, show, show_year, show_uniqueid}]."""

    def __init__(self, movies=(), episodes=()):
        self.movies = list(movies)
        self.episodes = list(episodes)
        self.by_id = {}
        for m in self.movies:
            for k, v in ids_of(m.get('uniqueid')).items():
                self.by_id.setdefault((k, v), []).append(m)
        self.by_title = {}
        for m in self.movies:
            self.by_title.setdefault((norm(m['title']), int(m.get('year') or 0)), []).append(m)
        self.by_show = {}
        for e in self.episodes:
            self.by_show.setdefault((int(e['season']), int(e['episode'])), []).append(e)

    def movie_for(self, ref):
        """The local movie a scene is from: same TMDB / IMDb id (then edition), else title + year
        + edition. Of several copies the one whose file name matches wins, then the lowest id."""
        want_ed = ref.get('edition', '')
        found = []
        for k in ('tmdb', 'imdb'):
            if ref.get(k):
                found = self.by_id.get((k, str(ref[k]))) or []
                if found:
                    break
        if not found:
            found = self.by_title.get((norm(ref.get('title')), int(ref.get('year') or 0))) or []
            if int(ref.get('year') or 0) == 0:
                found = [m for (t, _y), ms in self.by_title.items() if t == norm(ref.get('title')) for m in ms]
        same = [m for m in found if edition_text(m['title'], m.get('file', '')) == want_ed]
        return self._best(same, ref.get('filename', ''), 'movieid')

    def episode_for(self, ref):
        """The local episode: same show (a TVDB / TMDB / IMDb id in common, else name + year),
        season and episode number."""
        show_ids = ref.get('show_ids') or {}
        found = []
        for e in self.by_show.get((int(ref.get('season', -1)), int(ref.get('episode', -1))), []):
            have = ids_of(e.get('show_uniqueid'))
            if show_ids and have:
                ok = any(have.get(k) == v for k, v in show_ids.items())
            else:
                ok = norm(e.get('show')) == norm(ref.get('show')) and \
                    (not ref.get('show_year') or not e.get('show_year') or ref['show_year'] == e['show_year'])
            if ok:
                found.append(e)
        return self._best(found, ref.get('filename', ''), 'episodeid')

    @staticmethod
    def _best(found, filename, key):
        if not found:
            return None
        return min(found, key=lambda m: (basename(m.get('file', '')) != filename, m[key]))


def match(ref, library):
    """(media, dbid, library entry) for the scene `ref`, or None."""
    if ref['media'] == 'movie':
        m = library.movie_for(ref)
        return ('movie', int(m['movieid']), m) if m else None
    e = library.episode_for(ref)
    return ('episode', int(e['episodeid']), e) if e else None
