"""Pin a single SVN revision and export fresh sources without Git conversion."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

from .common import Runner, write_json

ROOT = Path(__file__).resolve().parents[1]
STATE_FILE = '.acbr-source.json'
SOURCE_FOLDERS = ('Fontes', 'Pacotes/Lazarus', 'Projetos/ACBrLib/Fontes',
                  'Projetos/ACBrMonitorPLUS', 'Exemplos/ACBrDFe/Schemas')


def validate(lock):
    revision = str(lock.get('revision', ''))
    if not revision.isascii() or not revision.isdigit() or int(revision) <= 0:
        raise ValueError('Fixe uma revisão SVN numérica positiva')
    url = lock.get('svn_url', '')
    if not isinstance(url, str) or not url.startswith(('https://', 'file://')) or '@' in url:
        raise ValueError('Origem SVN inválida')
    if not isinstance(lock.get('uuid'), str) or not lock['uuid']:
        raise ValueError('UUID do repositório SVN ausente')
    return {'svn_url': url.rstrip('/'), 'revision': revision, 'uuid': lock['uuid']}


def svn_info(target, revision=None):
    args = ['svn', 'info', '--non-interactive', '--xml']
    if revision is not None:
        args.extend(['-r', str(revision)])
    entry = ET.fromstring(subprocess.check_output([*args, str(target)])).find('entry')
    return validate({'svn_url': entry.findtext('url'), 'revision': entry.get('revision'),
                     'uuid': entry.findtext('repository/uuid')})


def resolve(url, revision=None):
    if revision is not None and (not str(revision).isascii() or not str(revision).isdigit() or int(revision) <= 0):
        raise ValueError('Fixe uma revisão SVN numérica positiva')
    selected = str(revision) if revision is not None else 'HEAD'
    return svn_info(f'{url.rstrip("/")}@{selected}', selected)


def export(destination, lock, runner, *, folders=SOURCE_FOLDERS, include_dlls=False):
    lock = validate(lock)
    destination = Path(destination)
    if destination.exists() and any(destination.iterdir()):
        raise ValueError(f'A pasta de exportação deve estar vazia: {destination}')
    # Check repository identity at the pinned revision; never consult HEAD here.
    if resolve(lock['svn_url'], lock['revision']) != lock:
        raise ValueError('Origem/revisão/UUID SVN diferem dos fontes fixados')
    destination.mkdir(parents=True, exist_ok=True)
    for folder in (*folders, *(('DLLs',) if include_dlls else ())):
        target = destination / folder
        target.parent.mkdir(parents=True, exist_ok=True)
        runner.run(['svn', 'export', '--non-interactive', '--ignore-externals', '--ignore-keywords',
                    '--native-eol', 'LF', '-r', lock['revision'],
                    f'{lock["svn_url"]}/{folder}@{lock["revision"]}', target])
    # Only completed exports receive provenance. No text payload is decoded.
    write_json(destination / STATE_FILE, lock)
    return lock


def source_info(root):
    root = Path(root)
    state = {'path': str(root), 'revision': None}
    if (root / STATE_FILE).is_file():
        lock = validate(json.loads((root / STATE_FILE).read_text(encoding='utf-8')))
    elif (root / '.svn').is_dir():
        lock = svn_info(root)
    else:
        return state
    state.update(revision=lock['revision'], url=lock['svn_url'], uuid=lock['uuid'])
    return state


def verify(folder, lock):
    lock = validate(lock)
    state = source_info(folder)
    if (state.get('url'), state['revision'], state.get('uuid')) != (lock['svn_url'], lock['revision'], lock['uuid']):
        raise ValueError('Os fontes não correspondem à revisão/origem/UUID SVN fixados')
    return state


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT / 'config/toolchain.json')
    parser.add_argument('--revision', help='vazio consulta a revisão atual uma única vez')
    parser.add_argument('--output', type=Path, default=Path('dist/source-lock.json'))
    args = parser.parse_args(argv)
    cfg = json.loads(args.config.read_text(encoding='utf-8'))
    lock = resolve(cfg['acbr_svn_url'], args.revision)
    write_json(args.output, lock)
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
            print(f'revision={lock["revision"]}', file=out)
    print(json.dumps(lock, indent=2))
    return 0


def export_main(argv=None):
    parser = argparse.ArgumentParser(description='Baixa fontes da revisão SVN fixada para esta execução.')
    parser.add_argument('--lock', type=Path, required=True)
    parser.add_argument('--sources', type=Path, required=True)
    parser.add_argument('--include-dlls', action='store_true')
    parser.add_argument('--log', type=Path, default=Path('dist/source-download.log'))
    args = parser.parse_args(argv)
    export(args.sources, json.loads(args.lock.read_text(encoding='utf-8')),
           Runner(args.log), include_dlls=args.include_dlls)
    return 0
