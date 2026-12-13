"""Match public Voltverk assets to a successful protected Windows build before signing."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile

REPO = 'alexanderpett/Voltverk'
WORKFLOW = '.github/workflows/windows-release.yml'


def api(endpoint):
    return json.loads(subprocess.check_output(['gh', 'api', f'repos/{REPO}/{endpoint}']))


def require(check, description):
    if not check:
        raise ValueError(description)


def sha256(path):
    with path.open('rb') as stream:
        return 'sha256:' + hashlib.file_digest(stream, 'sha256').hexdigest()


def resolve(run_id, tag):
    require(re.fullmatch(r'[1-9][0-9]+', run_id), 'Invalid Windows workflow run')
    require(re.fullmatch(r'v[0-9]{4}\.(?:0?[1-9]|1[012])\.[0-9]+', tag), 'Invalid final release tag')
    name = f'Voltverk-{tag[1:]}-Windows-x64.zip'
    run = api(f'actions/runs/{run_id}')
    require(run['repository']['full_name'] == REPO and run['head_repository']['full_name'] == REPO
            and run['path'] == WORKFLOW and run['event'] == 'workflow_dispatch'
            and run['head_branch'] == 'main' and run['conclusion'] == 'success',
            'Not a successful Windows release from this project')
    commit = api(f'commits/{tag}')['sha']
    require(run['head_sha'] == commit, 'Windows workflow and release tag must point to the same commit')
    release = api(f'releases/tags/{tag}')
    require(release['tag_name'] == tag and not release['draft'] and not release['prerelease'],
            'Only published final releases are eligible')
    assets = {a['name']: a for a in release['assets'] if a['state'] == 'uploaded'}
    artifacts = api(f'actions/runs/{run_id}/artifacts')['artifacts']
    artifact, = [x for x in artifacts if x['name'] == 'verified-windows' and not x['expired']]
    return name, assets, artifact, commit


def prepare(run_id, tag, output):
    name, assets, artifact, commit = resolve(run_id, tag)
    output.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory() as temp:
        download = Path(temp) / 'actions.zip'
        with download.open('wb') as f:
            subprocess.run(['gh', 'api', f"repos/{REPO}/actions/artifacts/{int(artifact['id'])}/zip"],
                           stdout=f, check=True)
        require(sha256(download) == artifact['digest'], 'Unexpected artifact digest')
        with ZipFile(download) as z:
            require(sorted(z.namelist()) == sorted([name, 'SHA256SUMS.txt']), 'Unexpected build contents')
            for file in (name, 'SHA256SUMS.txt'):
                path = output / file
                path.write_bytes(z.read(file))
                require(sha256(path) == assets[file]['digest'], f'Public file differs from build: {file}')
    package = output / name
    digest = sha256(package).split(':')[1]
    require((output / 'SHA256SUMS.txt').read_text('ascii').split() == [digest, name], 'Checksum mismatch')
    with ZipFile(package) as z:
        require(z.namelist().count('Voltverk/Voltverk.exe') == 1, 'Missing or duplicate launcher')
        (output / 'Voltverk.exe').write_bytes(z.read('Voltverk/Voltverk.exe'))
    print('Verified source', commit, 'ZIP', digest, 'Launcher', sha256(output / 'Voltverk.exe'))
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
        f.write(f'name={name}\nversion={tag[1:]}\nhash={digest}\n')


if __name__ == '__main__':
    prepare(os.environ['BUILD_ID'], os.environ['RELEASE_TAG'], Path('verified'))
