#!/usr/bin/env python3
#
# Copyright (c) 2026 Novusion
# Website: https://novusion.com
# Contact: info@novusion.com
#
# Author: Pavel Dostál
# Project: Novusion (all applications)
# Module: Licensing
# Description: Generates licenses/ into a deployed application folder and checks the deployment against the licence rules (release gate P1-5)
# Created: 2026-11-11
#
"""Generate the licence package of a deployed Novusion application.

Run after windeployqt, before packaging:

    make_licenses.py --deploy-dir build/deploy/NovuSnip --app NovuSnip
                     --version 0.01.048 --registry tools/licensing/registry.json
                     --qt-dir C:/Qt/6.12.0/msvc2022_64 [--gate warn|fail]
                     [--report build/license-check.txt] [--exclude-dir release ...]

What it writes into <deploy-dir>/licenses/ (LICENSE_REMEDIATION_PLAN.md P1-3):

    README.txt                what is here, your rights, where the sources are
    THIRD-PARTY-NOTICES.txt   every shipped component: version, licence, copyright, origin
    texts/                    full licence texts the notices reference
    qt/QT-NOTICE.txt          Qt version and kit, LGPLv3, how to replace Qt, private APIs, source
    qt/attributions/          Qt's third-party attributions for the Qt repositories shipped

The gate (P1-5) fails on a GPL-only Qt file, and in 'fail' mode also on a
file that no component accounts for. Only the Python standard library is used.
The master copy lives in J:/Github/RefactorApp/tools/licensing/; every
application carries an identical copy in its own tools/licensing/.
"""

import argparse
import fnmatch
import json
import os
import re
import sys

TOOL_VERSION = '1.0.5'

# Qt modules that are GPL-3.0-only in Qt 6.12 (QT_612_OPEN_SOURCE_COMPLIANCE.md 2.1),
# as the file names they ship under. Matched case-insensitively on the relative path.
GPL_ONLY_PATTERNS = [
    'Qt6HttpServer*.dll', 'Qt6Quick3D*.dll', 'Qt6QuickTimeline*.dll', 'Qt6Lottie*.dll',
    'Qt6VirtualKeyboard*.dll', 'Qt6Graphs*.dll', 'Qt6Grpc*.dll', 'Qt6Protobuf*.dll',
    'Qt6NetworkAuth*.dll', 'Qt6Mqtt*.dll', 'Qt6Coap*.dll', 'Qt6CanvasPainter*.dll',
    'Qt6QmlCompiler*.dll', 'Qt6WaylandCompositor*.dll', 'Qt6AssetImport*.dll',
    'Qt6ShaderToolsQuick3D*.dll',
    'platforminputcontexts/qtvirtualkeyboardplugin.dll', 'qmltooling/qmldbg_quick3dprofiler.dll',
    'vectorimageformats/qlottievectorimage.dll', 'assetimporters/*',
    'qml/QtQuick3D/*', 'qml/QtQuick/Timeline/*', 'qml/QtQuick/VirtualKeyboard/*',
    'qml/Qt/labs/lottieqt/*', 'qml/QtGraphs/*',
]

# Qt repositories that are GPL-3.0-only as a whole.
GPL_ONLY_REPOS = {'qthttpserver', 'qtquick3d', 'qtquicktimeline', 'qtlottie', 'qtvirtualkeyboard',
                  'qtgraphs', 'qtgrpc', 'qtnetworkauth', 'qtmqtt', 'qtcoap', 'qtcanvaspainter',
                  'qtquick3dphysics', 'qtwayland'}

# Path parts of a Qt source tree whose attributions never reach a Windows build.
SKIP_ATTRIBUTION_PARTS = {'tests', 'examples', 'doc', 'cmake', 'coin', 'util', 'android', 'wasm', 'xcb', 'wayland',
                          'dbus-ifaces', 'forkfd', 'gradle', 'ios', 'darwin', 'macos', 'linux',
                          'qnx', 'vxworks', 'integrity', 'eglfs', 'gstreamer', 'pulseaudio',
                          'alsa', 'pipewire', 'coreaudio', 'avfoundation', 'opensles'}

# QML import directories -> Qt repository (the first match wins).
QML_REPOS = [
    ('QtQuick3D', 'qtquick3d'), ('QtQuick/Timeline', 'qtquicktimeline'),
    ('QtQuick/VirtualKeyboard', 'qtvirtualkeyboard'), ('QtMultimedia', 'qtmultimedia'),
    ('QtWebEngine', 'qtwebengine'), ('QtWebChannel', 'qtwebchannel'),
    ('QtWebSockets', 'qtwebsockets'), ('QtWebView', 'qtwebview'), ('Qt5Compat', 'qt5compat'),
    ('QtPositioning', 'qtpositioning'), ('QtLocation', 'qtlocation'), ('QtCharts', 'qtcharts'),
    ('QtQuick/Shapes', 'qtdeclarative'), ('QtQuick', 'qtdeclarative'), ('QtQml', 'qtdeclarative'),
    ('QtCore', 'qtdeclarative'), ('QtNetwork', 'qtdeclarative'), ('QtTest', 'qtdeclarative'),
    ('Qt/labs', 'qtdeclarative'), ('QML', 'qtdeclarative'),
]

# Files Qt's own bin directory brings beside the modules, by component.
QT_EXTRA = [
    ('av*.dll', 'qtmultimedia', 'ffmpeg'), ('sw*.dll', 'qtmultimedia', 'ffmpeg'),
    ('d3dcompiler_47.dll', None, 'microsoft-d3dcompiler'),
    ('opengl32sw.dll', None, 'mesa-llvmpipe'),
    ('dxcompiler.dll', None, 'microsoft-dxc'), ('dxil.dll', None, 'microsoft-dxc'),
    ('QtWebEngineProcess.exe', 'qtwebengine', None),
]

LGPL_SENTENCE = ('This application uses the Qt framework, version {qt}, under the GNU Lesser '
                 'General Public License version 3 (LGPLv3). Qt is a trademark of The Qt Company Ltd.')


def norm(path):
    return path.replace('\\', '/')


def match_any(rel, patterns):
    low = rel.lower()
    return any(fnmatch.fnmatch(low, p.lower()) or fnmatch.fnmatch(low.split('/')[-1], p.lower())
               for p in patterns if '/' not in p) or \
        any(fnmatch.fnmatch(low, p.lower()) for p in patterns if '/' in p)


def read_text(path):
    for enc in ('utf-8', 'utf-8-sig', 'cp1252', 'latin-1'):
        try:
            with open(path, encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
        except OSError:
            return None
    return None


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8-sig', newline='\r\n') as f:
        f.write(text.rstrip() + '\n')


class QtInstall:
    """What one Qt kit installation says about its modules and plugins."""

    def __init__(self, qt_dir, qt_src):
        self.qt_dir = norm(os.path.abspath(qt_dir))
        self.qt_src = norm(os.path.abspath(qt_src)) if qt_src else None
        self.version = self._version()
        self.modules = {}      # module name (Core) -> repository (qtbase)
        self.plugins = {}      # 'imageformats/qjpeg' -> module name (Gui)
        self.plugin_repos = {}  # 'imageformats/qtiff' -> repository (qtimageformats)
        self._load_modules()
        self._load_plugins()
        self._load_plugin_repos()

    def _version(self):
        core = os.path.join(self.qt_dir, 'modules', 'Core.json')
        try:
            with open(core, encoding='utf-8') as f:
                return json.load(f).get('version', 'unknown')
        except OSError:
            m = re.search(r'(\d+\.\d+\.\d+)', self.qt_dir)
            return m.group(1) if m else 'unknown'

    def _load_modules(self):
        mdir = os.path.join(self.qt_dir, 'modules')
        if not os.path.isdir(mdir):
            return
        for name in os.listdir(mdir):
            if not name.endswith('.json'):
                continue
            try:
                with open(os.path.join(mdir, name), encoding='utf-8') as f:
                    data = json.load(f)
                self.modules[data.get('name', name[:-5])] = data.get('repository')
            except (OSError, ValueError):
                continue

    def _load_plugins(self):
        cdir = os.path.join(self.qt_dir, 'lib', 'cmake')
        if not os.path.isdir(cdir):
            return
        rx = re.compile(r'plugins/([^/"]+)/([^/"]+?)d?\.dll')
        for sub in os.listdir(cdir):
            module = sub[3:] if sub.startswith('Qt6') else sub
            path = os.path.join(cdir, sub)
            if not os.path.isdir(path):
                continue
            for name in os.listdir(path):
                if 'PluginTargets-' not in name or not name.endswith('.cmake'):
                    continue
                text = read_text(os.path.join(path, name)) or ''
                for ptype, pname in rx.findall(text):
                    self.plugins.setdefault(f'{ptype}/{pname}'.lower(), module)

    def _load_plugin_repos(self):
        """A plugin's repository from its qt_internal_add_plugin() in the Qt sources.

        The CMake package a plugin is registered under (Qt6Gui for qtiff) does
        not say which repository built it; the sources do."""
        if not self.qt_src or not os.path.isdir(self.qt_src):
            return
        rx = re.compile(r'qt_internal_add_plugin\(\s*(\w+)(.*?)\)', re.S)
        rx_out = re.compile(r'OUTPUT_NAME\s+(\w+)')
        rx_type = re.compile(r'PLUGIN_TYPE\s+(\w+)')
        for repo in os.listdir(self.qt_src):
            src = os.path.join(self.qt_src, repo, 'src')
            if not os.path.isdir(src):
                continue
            for dirpath, dirnames, filenames in os.walk(src):
                if 'CMakeLists.txt' not in filenames:
                    continue
                text = read_text(os.path.join(dirpath, 'CMakeLists.txt')) or ''
                if 'qt_internal_add_plugin' not in text:
                    continue
                for target, body in rx.findall(text):
                    out = rx_out.search(body)
                    ptype = rx_type.search(body)
                    name = (out.group(1) if out else target).lower()
                    if ptype:
                        self.plugin_repos.setdefault(f'{ptype.group(1).lower()}/{name}', repo)

    def plugin_repo(self, rel):
        parts = rel.lower().split('/')
        if len(parts) != 2 or not parts[1].endswith('.dll'):
            return None
        key = f'{parts[0]}/{parts[1][:-4]}'
        return self.plugin_repos.get(key) or self.plugin_repos.get(key[:-1] if key.endswith('d') else key)

    def repo_of_module(self, module):
        return self.modules.get(module)

    def plugin_module(self, rel):
        parts = rel.lower().split('/')
        if len(parts) != 2 or not parts[1].endswith('.dll'):
            return None
        key = f'{parts[0]}/{parts[1][:-4]}'
        if key in self.plugins:
            return self.plugins[key]
        if key.endswith('d') and key[:-1] in self.plugins:
            return self.plugins[key[:-1]]
        return None

    def licence_text_path(self, spdx_id):
        if not self.qt_src:
            return None
        for base in ('LICENSES', 'qtbase/LICENSES'):
            p = os.path.join(self.qt_src, base, f'{spdx_id}.txt')
            if os.path.isfile(p):
                return p
        for repo in sorted(os.listdir(self.qt_src)):
            p = os.path.join(self.qt_src, repo, 'LICENSES', f'{spdx_id}.txt')
            if os.path.isfile(p):
                return p
        return None

    def attributions(self, repo):
        """Every third-party attribution of one Qt source repository that can reach Windows."""
        if not self.qt_src:
            return []
        root = os.path.join(self.qt_src, repo)
        found = []
        if not os.path.isdir(root):
            return found
        for dirpath, dirnames, filenames in os.walk(root):
            rel = norm(os.path.relpath(dirpath, root)).lower().split('/')
            if any(part in SKIP_ATTRIBUTION_PARTS for part in rel):
                dirnames[:] = []
                continue
            if 'qt_attribution.json' not in filenames:
                continue
            path = os.path.join(dirpath, 'qt_attribution.json')
            try:
                with open(path, encoding='utf-8') as f:
                    data = json.load(f)
            except (OSError, ValueError):
                continue
            for entry in (data if isinstance(data, list) else [data]):
                if isinstance(entry, dict) and entry.get('Id'):
                    entry = dict(entry)
                    entry['_dir'] = dirpath
                    entry['_repo'] = repo
                    found.append(entry)
        return found


def spdx_ids(expr):
    if not expr:
        return []
    tokens = re.split(r'[\s()]+', expr)
    return [t for t in tokens if t and t not in ('AND', 'OR', 'WITH', 'and', 'or')]


class Inventory:
    def __init__(self, deploy_dir, qt, registry, exclude_dirs=()):
        self.deploy = deploy_dir
        # Top-level folders of the deploy folder that never ship (an application
        # whose packages live beside its runnable tree, e.g. dist/release/).
        self.exclude_dirs = {d.strip('/\\').lower() for d in exclude_dirs if d.strip('/\\')}
        self.qt = qt
        self.registry = registry
        self.files = []              # relative paths
        self.qt_modules = {}         # module -> [files]
        self.qt_repos = set()
        self.extra = {}              # extra component id -> [files]
        self.app = {}                # registry component id -> [files]
        self.qt_misc = []            # Qt files of a known repo (qml, translations)
        self.unknown = []
        self.gpl = []

    def scan(self):
        for dirpath, _, filenames in os.walk(self.deploy):
            for name in filenames:
                rel = norm(os.path.relpath(os.path.join(dirpath, name), self.deploy))
                if rel.lower().startswith('licenses/'):
                    continue
                if '/' in rel and rel.split('/', 1)[0].lower() in self.exclude_dirs:
                    continue
                self.files.append(rel)
        self.files.sort(key=str.lower)
        for rel in self.files:
            self.classify(rel)

    def classify(self, rel):
        if match_any(rel, GPL_ONLY_PATTERNS):
            self.gpl.append(rel)
        # The application's own registry wins: it can claim anything explicitly.
        for comp in self.registry.get('components', []):
            if match_any(rel, comp.get('file_patterns', [])):
                self.app.setdefault(comp['id'], []).append(rel)
                return
        base = rel.split('/')[-1]
        m = re.fullmatch(r'Qt6(\w+?)\.dll', base, re.IGNORECASE)
        if m and '/' not in rel:
            module = m.group(1)
            repo = self.qt.repo_of_module(module)
            if repo or os.path.isfile(os.path.join(self.qt.qt_dir, 'bin', base)):
                self.qt_modules.setdefault(module, []).append(rel)
                if repo:
                    self.qt_repos.add(repo)
                    if repo in GPL_ONLY_REPOS and rel not in self.gpl:
                        self.gpl.append(rel)
                return
        module = self.qt.plugin_module(rel)
        if module:
            self.qt_modules.setdefault(module, []).append(rel)
            repo = self.qt.plugin_repo(rel) or self.qt.repo_of_module(module)
            if repo:
                self.qt_repos.add(repo)
                if repo in GPL_ONLY_REPOS and rel not in self.gpl:
                    self.gpl.append(rel)
            return
        if rel.lower().startswith('qml/'):
            sub = rel[4:]
            for prefix, repo in QML_REPOS:
                if sub.startswith(prefix + '/'):
                    self.qt_repos.add(repo)
                    self.qt_misc.append(rel)
                    if repo in GPL_ONLY_REPOS and rel not in self.gpl:
                        self.gpl.append(rel)
                    return
        if re.fullmatch(r'translations/qt\w*_[\w-]+\.qm', rel, re.IGNORECASE) or \
                re.fullmatch(r'translations/qtwebengine_locales/.*', rel, re.IGNORECASE):
            self.qt_repos.add('qttranslations' if 'webengine' not in rel.lower() else 'qtwebengine')
            self.qt_misc.append(rel)
            return
        if re.fullmatch(r'resources/qtwebengine.*|resources/v8_context_snapshot.*|resources/icudtl\.dat',
                        rel, re.IGNORECASE):
            self.qt_repos.add('qtwebengine')
            self.qt_misc.append(rel)
            return
        for pattern, repo, comp in QT_EXTRA:
            if '/' not in rel and fnmatch.fnmatch(base.lower(), pattern.lower()) and \
                    os.path.isfile(os.path.join(self.qt.qt_dir, 'bin', base)):
                if repo:
                    self.qt_repos.add(repo)
                key = comp or repo
                self.extra.setdefault(key, []).append(rel)
                return
        self.unknown.append(rel)


def attribution_text(entry):
    lines = [f"{entry.get('Name', entry['Id'])}"]
    for label, key in (('Version', 'Version'), ('Homepage', 'Homepage'),
                       ('Download', 'DownloadLocation'), ('Licence', 'License'),
                       ('SPDX', 'LicenseId'), ('Used in Qt', 'QtUsage')):
        if entry.get(key):
            lines.append(f'{label}: {entry[key]}')
    if entry.get('Copyright'):
        cr = entry['Copyright']
        if isinstance(cr, list):
            cr = '\n'.join(cr)
        lines += ['', 'Copyright:', cr]
    files = entry.get('LicenseFiles') or entry.get('LicenseFile') or []
    if isinstance(files, str):
        files = [files]
    for lf in files:
        text = read_text(os.path.join(entry['_dir'], lf))
        if text:
            lines += ['', '-' * 72, f'Licence file: {lf}', '-' * 72, text.strip()]
    return '\n'.join(lines)


def generate(args, qt, registry, inv, out):
    app = args.app
    texts_dir = os.path.join(out, 'texts')
    texts = {}

    def want_text(spdx_id):
        if spdx_id in texts:
            return texts[spdx_id] is not None
        # The application's own text wins: it can carry the copyright lines
        # (an OFL text names its fonts), Qt's copy is a template.
        src = None
        if args.texts_dir:
            p = os.path.join(args.texts_dir, f'{spdx_id}.txt')
            src = p if os.path.isfile(p) else None
        if not src:
            src = qt.licence_text_path(spdx_id)
        texts[spdx_id] = src
        return src is not None

    for base_id in ('LGPL-3.0-only', 'GPL-3.0-only'):
        want_text(base_id)

    # Qt third-party attributions for the shipped repositories.
    attr_entries = []
    for repo in sorted(inv.qt_repos):
        for entry in qt.attributions(repo):
            attr_entries.append(entry)
    seen = set()
    attr_dir = os.path.join(out, 'qt', 'attributions')
    for entry in attr_entries:
        key = f"{entry['_repo']}__{entry['Id']}"
        if key in seen:
            continue
        seen.add(key)
        safe = re.sub(r'[^A-Za-z0-9_.-]+', '_', key)
        write_text(os.path.join(attr_dir, f'{safe}.txt'), attribution_text(entry))
        for sid in spdx_ids(entry.get('LicenseId', '')):
            want_text(sid)

    # Registry components.
    comps = registry.get('components', [])
    for comp in comps:
        for sid in spdx_ids(comp.get('spdx', '')):
            want_text(sid)

    for sid, src in sorted(texts.items()):
        if src:
            write_text(os.path.join(texts_dir, f'{sid}.txt'), read_text(src) or '')

    missing_texts = sorted(s for s, src in texts.items() if not src and not s.startswith('LicenseRef-'))
    no_source_repos = sorted(r for r in inv.qt_repos
                             if not qt.qt_src or not os.path.isdir(os.path.join(qt.qt_src, r)))

    qt_src_url = registry.get('qt_source_url') or \
        f'https://download.qt.io/official_releases/qt/{".".join(qt.version.split(".")[:2])}/' \
        f'{qt.version}/single/qt-everywhere-src-{qt.version}.zip'
    private = registry.get('qt_private_apis', [])

    # QT-NOTICE.txt
    modules_list = '\n'.join(f'  Qt6{m} ({qt.repo_of_module(m) or "?"}): ' + ', '.join(f)
                             for m, f in sorted(inv.qt_modules.items()))
    replace_rule = ('an interface-compatible build of the same Qt minor version '
                    f'({".".join(qt.version.split(".")[:2])}.x)') if not private else \
        f'a build of exactly Qt {qt.version}, because {app} uses private Qt APIs: {", ".join(private)}'
    # A Qt module the application ships in its own build of the unmodified
    # source (NovuSpace: Qt WebEngine with proprietary codecs) is named here.
    build_note = registry.get('qt_build_note') or ''
    if build_note:
        import textwrap
        build_note = '\nBuilt by Novusion\n' + textwrap.fill(build_note, 92, initial_indent='  ',
                                                            subsequent_indent='  ') + '\n'
    # GPL-only Qt modules have no LGPL option: say so instead of claiming LGPL for all of Qt.
    gpl_note = ''
    if inv.gpl:
        import textwrap
        gpl_note = ('\nException:   the following shipped Qt files belong to modules that Qt offers ONLY under\n'
                    '             GPL-3.0-only; they are not covered by the LGPLv3 statement above:\n'
                    + '\n'.join(f'               {g}' for g in inv.gpl) + '\n')
        if registry.get('gpl_exception'):
            gpl_note += textwrap.fill('Status: ' + registry['gpl_exception'], 92,
                                      initial_indent='             ', subsequent_indent='             ') + '\n'
    qt_notice = f"""Qt notice - {app} {args.version}

{LGPL_SENTENCE.format(qt=qt.version)}

Qt version:  {qt.version}, the official open-source build for Windows x64 (kit msvc2022_64,
             Microsoft Visual C++, shared/dynamic libraries)
Licence:     Qt is available under LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only;
             Novusion uses it under the LGPLv3. The texts are in ../texts/LGPL-3.0-only.txt and
             ../texts/GPL-3.0-only.txt (the LGPLv3 adds permissions to the GPLv3).
{gpl_note}
Your rights
  Qt is linked dynamically. The Qt libraries are the separate Qt6*.dll files in the
  application folder, together with the plugin folders listed below. You may modify Qt and
  replace these files with {replace_rule}. You may reverse engineer {app} to the extent needed
  to debug such modifications (LGPLv3 section 4). {app} does not refuse to start with a
  replaced Qt library.

  To build a replacement: download the Qt source below, configure it as a shared build with
  Microsoft Visual C++ 2022 or later for x64, and copy the resulting DLLs over the shipped ones.

Corresponding source
  The complete corresponding source code of Qt {qt.version}, unmodified, is available at:
    {qt_src_url}
  Novusion uses this source unmodified. On request to info@novusion.com, Novusion will also
  provide a copy of it.
{build_note}
Qt modules and plugins shipped with {app}
{modules_list}

Qt's own third-party components used by these modules are listed in attributions/ and in
../THIRD-PARTY-NOTICES.txt.
"""
    write_text(os.path.join(out, 'qt', 'QT-NOTICE.txt'), qt_notice)

    # THIRD-PARTY-NOTICES.txt
    lines = [f'Third-party notices - {app} {args.version}', '',
             f'{app} is (c) Novusion (https://novusion.com). It contains the third-party components below.',
             'Each is distributed under its own licence; that licence, not the Novusion licence, applies',
             'to the component. Full licence texts are in texts/.', '']
    lines += ['=' * 72, f'1. Qt {qt.version} (The Qt Company Ltd. and contributors)', '=' * 72,
              'Licence: LGPL-3.0-only (texts/LGPL-3.0-only.txt, texts/GPL-3.0-only.txt)',
              'Source:  ' + qt_src_url, 'Details: qt/QT-NOTICE.txt', '', 'Modules:']
    for m, f in sorted(inv.qt_modules.items()):
        lines.append(f'  Qt {m} ({qt.repo_of_module(m) or "?"})')
    if inv.qt_misc:
        lines.append(f'  plus {len(inv.qt_misc)} QML / translation / resource files of the repositories: '
                     + ', '.join(sorted(inv.qt_repos)))
    lines += ['', '=' * 72, '2. Third-party code inside the shipped Qt modules', '=' * 72,
              'Full attribution and licence text of each: qt/attributions/.', '']
    for entry in attr_entries:
        cr = entry.get('Copyright', '')
        if isinstance(cr, list):
            cr = cr[0] if cr else ''
        cr = cr.strip().splitlines()[0] if cr.strip() else ''
        lines.append(f"- {entry.get('Name', entry['Id'])} {entry.get('Version', '')}".rstrip())
        lines.append(f"    Licence: {entry.get('LicenseId') or entry.get('License', '?')}"
                     f"    (in Qt {entry['_repo']})")
        if cr:
            lines.append(f'    {cr}')
    for repo in no_source_repos:
        lines.append(f'- Qt repository {repo}: its third-party attributions are listed at '
                     f'https://doc.qt.io/qt-{".".join(qt.version.split(".")[:2])}/licenses-used-in-qt.html')
    lines += ['', '=' * 72, '3. Other components', '=' * 72]
    extra_meta = registry.get('extra_components', {})
    for key, files in sorted(inv.extra.items()):
        meta = extra_meta.get(key) or COMMON_EXTRA.get(key, {})
        lines.append(f"- {meta.get('name', key)}: {', '.join(files)}")
        if meta.get('spdx'):
            lines.append(f"    Licence: {meta['spdx']}")
            for sid in spdx_ids(meta['spdx']):
                if want_text(sid):
                    write_text(os.path.join(texts_dir, f'{sid}.txt'), read_text(texts[sid]) or '')
        if meta.get('notice'):
            lines.append(f"    {meta['notice']}")
    for comp in comps:
        if comp.get('kind') == 'own':
            continue
        files = inv.app.get(comp['id'], [])
        if not files and not comp.get('always'):
            continue
        lines.append(f"- {comp.get('name', comp['id'])} {comp.get('version', '')}".rstrip())
        if comp.get('spdx'):
            lines.append(f"    Licence: {comp['spdx']}")
        if comp.get('copyright'):
            lines.append(f"    {comp['copyright']}")
        if comp.get('origin_url'):
            lines.append(f"    Origin: {comp['origin_url']}")
        if comp.get('notice'):
            lines.append(f"    {comp['notice']}")
        if files:
            lines.append(f"    Files: {', '.join(files)}")
    write_text(os.path.join(out, 'THIRD-PARTY-NOTICES.txt'), '\n'.join(lines))

    eula = registry.get('eula_file')
    readme = f"""Licences - {app} {args.version}

{app} is software by Novusion (https://novusion.com, info@novusion.com).

{LGPL_SENTENCE.format(qt=qt.version)}

This folder:
  THIRD-PARTY-NOTICES.txt   every third-party component shipped with {app}, with its licence
  texts/                    the full licence texts referenced by the notices
  qt/QT-NOTICE.txt          Qt version, your right to replace Qt, the Qt source code
  qt/attributions/          the third-party code inside the shipped Qt modules
{'  NOVUSION-EULA.txt         the Novusion licence agreement' if eula else ''}
The open-source components are licensed under their own licences, which take precedence for
those components. Nothing in the Novusion terms restricts the rights those licences give you.

Generated by make_licenses.py {TOOL_VERSION} from the files actually shipped.
"""
    write_text(os.path.join(out, 'README.txt'), readme)
    if eula and os.path.isfile(eula):
        write_text(os.path.join(out, 'NOVUSION-EULA.txt'), read_text(eula) or '')
    return missing_texts, no_source_repos, len(seen)


COMMON_EXTRA = {
    'ffmpeg': {'name': 'FFmpeg (as built for Qt Multimedia)', 'spdx': 'LGPL-2.1-or-later',
               'notice': 'Source and build details: qt/attributions/qtmultimedia__ffmpeg.txt'},
    'microsoft-d3dcompiler': {'name': 'Microsoft D3DCompiler (redistributable)',
                              'notice': 'Microsoft redistributable; Microsoft terms.'},
    'microsoft-dxc': {'name': 'Microsoft DirectX Shader Compiler (dxcompiler, dxil)',
                      'spdx': 'NCSA', 'notice': 'dxcompiler.dll: LLVM/NCSA; dxil.dll: Microsoft redistributable.'},
    'mesa-llvmpipe': {'name': 'Mesa llvmpipe software OpenGL', 'spdx': 'MIT'},
    'qtwebengine': {'name': 'Qt WebEngine process (Chromium)', 'spdx': 'LGPL-3.0-only',
                    'notice': "Chromium's credits are shown in the application at chrome://credits."},
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--deploy-dir', required=True)
    ap.add_argument('--app', required=True)
    ap.add_argument('--version', required=True)
    ap.add_argument('--registry', required=True)
    ap.add_argument('--qt-dir', required=True)
    ap.add_argument('--qt-src', default=None, help='Qt source tree (default: <qt-dir>/../Src)')
    ap.add_argument('--texts-dir', default=None, help='extra licence texts <SPDX>.txt (default: beside the registry)')
    ap.add_argument('--gate', choices=('warn', 'fail'), default='warn')
    ap.add_argument('--report', default=None)
    ap.add_argument('--exclude-dir', action='append', default=[],
                    help='a top-level folder of the deploy folder that is not shipped (repeatable)')
    args = ap.parse_args()

    if not os.path.isdir(args.deploy_dir):
        print(f'[licenses] error: no deploy folder {args.deploy_dir}', file=sys.stderr)
        return 2
    with open(args.registry, encoding='utf-8') as f:
        registry = json.load(f)
    if args.texts_dir is None:
        cand = os.path.join(os.path.dirname(os.path.abspath(args.registry)), 'texts')
        args.texts_dir = cand if os.path.isdir(cand) else None
    qt_src = args.qt_src or os.path.join(os.path.dirname(os.path.abspath(args.qt_dir)), 'Src')
    qt = QtInstall(args.qt_dir, qt_src if os.path.isdir(qt_src) else None)

    inv = Inventory(args.deploy_dir, qt, registry, args.exclude_dir)
    inv.scan()
    out = os.path.join(args.deploy_dir, 'licenses')
    if os.path.isdir(out):
        # Generated by this tool alone; a re-run must not keep stale entries.
        import shutil
        shutil.rmtree(out)
    missing_texts, no_source_repos, n_attr = generate(args, qt, registry, inv, out)

    report = [f'License check - {args.app} {args.version} (make_licenses.py {TOOL_VERSION})',
              f'Qt {qt.version} at {qt.qt_dir}', f'Files checked: {len(inv.files)}',
              *([f'Folders not shipped, skipped: {", ".join(sorted(inv.exclude_dirs))}']
                if inv.exclude_dirs else []),
              f'Qt modules: {", ".join(sorted(inv.qt_modules))}',
              f'Qt repositories: {", ".join(sorted(inv.qt_repos))}',
              f'Qt attributions written: {n_attr}',
              f'Registry components matched: {", ".join(sorted(inv.app)) or "none"}',
              f'GPL-only Qt files: {len(inv.gpl)}']
    report += [f'  GPL  {g}' for g in inv.gpl]
    report.append(f'Unaccounted files: {len(inv.unknown)}')
    report += [f'  ???  {u}' for u in inv.unknown]
    if missing_texts:
        report.append('Licence texts not found locally: ' + ', '.join(missing_texts))
    if no_source_repos:
        report.append('Qt repositories without local source (attributions by URL): ' + ', '.join(no_source_repos))
    failed = bool(inv.gpl) or (args.gate == 'fail' and bool(inv.unknown))
    report.append('RESULT: ' + ('FAIL' if failed else ('PASS' if not inv.unknown else 'PASS with warnings')))
    text = '\n'.join(report)
    print('\n'.join('[licenses] ' + line for line in report))
    if args.report:
        write_text(args.report, text)
    if failed and args.gate == 'fail':
        return 1
    if inv.gpl:
        # GPL-only files fail even in warn mode unless the registry records the owner's exception.
        if not registry.get('gpl_exception'):
            return 1
        print(f"[licenses] GPL-only files tolerated by registry exception: {registry['gpl_exception']}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
