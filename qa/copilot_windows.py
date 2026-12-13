r"""Offline GitHub Copilot CLI 1.0.125 smoke test. Only stdlib, Voltverk and the native CLI.

With Voltverk-Windows-x64.zip unpacked in the current folder, run in PowerShell:
  .\Voltverk\runtime\python.exe -I -B .\qa\copilot_windows.py --src .\Voltverk\program --copilot .\copilot.exe

The test uses an empty synthetic project and a temporary trusted directory.
It never reads an existing account or project, starts a hosted model or needs credentials.
The loopback HTTP handler deterministically requests the exact MCP tools under test.
"""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def isolated(home):
    env = {k: os.environ[k] for k in (
        'PATH', 'SYSTEMROOT', 'WINDIR', 'PATHEXT', 'COMSPEC', 'SYSTEMDRIVE',
        'PROCESSOR_ARCHITECTURE', 'PROGRAMFILES', 'PROGRAMFILES(X86)', 'COMMONPROGRAMFILES',
    ) if k in os.environ}
    paths = dict(HOME=home, USERPROFILE=home, APPDATA=home/'Roaming', LOCALAPPDATA=home/'Local',
                 COPILOT_HOME=home/'.copilot', COPILOT_CACHE_HOME=home/'cache',
                 XDG_CONFIG_HOME=home/'.config', XDG_CACHE_HOME=home/'.cache',
                 TMP=home/'tmp', TEMP=home/'tmp', TMPDIR=home/'tmp')
    for key, path in paths.items():
        path.mkdir(exist_ok=True)
        env[key] = str(path)
    env.update(COPILOT_OFFLINE='true', COPILOT_PROVIDER_TYPE='openai', COPILOT_MODEL='gpt-4.1',
               COPILOT_TELEMETRY_DISABLED='true', COPILOT_PLUGIN_DIR_ONLY='true',
               LANG='C.UTF-8', NO_PROXY='127.0.0.1', GIT_CONFIG_NOSYSTEM='1')
    return env


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        s = self.server
        if self.path != s.route + '/chat/completions' or s.done:
            return self.send_error(404)
        try:
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            tools = {t['function']['name'] for t in body['tools'] if t.get('type') == 'function'}
            tools = {t for t in tools if t.startswith('voltverk-')}
            check('voltverk-project_read' in tools, 'Missing project_read')
            check(('voltverk-stage_proposal' in tools) == s.write, 'Unexpected proposal permissions')
            check(len(tools) == s.count, f'Unexpected tools {sorted(tools)}')
            results = {m.get('tool_call_id'): m['content'] for m in body['messages'] if m['role'] == 'tool'}
            if s.step == 0:
                name, arguments, call_id = 'project_read', {}, 'call_read'
            elif s.step == 1:
                data = json.loads(results['call_read'])
                check(data == s.expected, 'project_read returned incorrect project or fingerprint')
                if s.write:
                    data['project']['name'] = s.proposed_name
                    data['summary'] = 'Smoke test only'
                    name, arguments, call_id = 'stage_proposal', data, 'call_stage'
                else:
                    s.done = True
            else:
                data = json.loads(results['call_stage'])
                check(data == {'file': s.output.name, 'status': 'awaiting_user_review'},
                      f'Unexpected proposal output {data}')
                s.done = True
            s.step += 1
            if s.done:
                delta, finish = {'role': 'assistant', 'content': 'TEST_OK'}, 'stop'
            else:
                function = {'name': 'voltverk-' + name, 'arguments': json.dumps(arguments)}
                call = {'index': 0, 'id': call_id, 'type': 'function', 'function': function}
                delta, finish = {'role': 'assistant', 'tool_calls': [call]}, 'tool_calls'
            meta = {'id': 'chatcmpl-local', 'created': int(time.time()), 'model': 'gpt-4.1'}
            self.send_response(200)
            if body.get('stream'):
                self.send_header('Content-Type', 'text/event-stream')
                self.end_headers()
                for chunk, reason in [(delta, None), ({}, finish)]:
                    choice = {'index': 0, 'delta': chunk, 'finish_reason': reason}
                    event = dict(meta, object='chat.completion.chunk', choices=[choice])
                    self.wfile.write(('data: ' + json.dumps(event) + '\n\n').encode())
                self.wfile.write(b'data: [DONE]\n\n')
            else:
                choice = {'index': 0, 'message': delta, 'finish_reason': finish}
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(dict(meta, object='chat.completion', choices=[choice])).encode())
        except Exception as exc:
            s.failure = str(exc)
            self.send_error(400)


def smoke(root, cli, src):
    home, work = root / 'home', root / 'Trusted test'
    work.mkdir()
    env = isolated(home)
    os.environ.clear()
    os.environ.update(env)
    os.chdir(work)
    sys.path.insert(0, str(src))
    from project import new_project
    from copilot_setup import check_server, install_config
    from mcp_server import fingerprint, read_proposal

    (home/'.copilot/config.json').write_text(json.dumps({'trustedFolders': [str(work)]}), encoding='utf8')
    model = new_project('Øving · Voltverk')
    project = work/'Øving 1.voltverk'
    project.write_text(json.dumps(model, ensure_ascii=False), encoding='utf8')
    original = hashlib.sha256(project.read_bytes()).digest()
    with HTTPServer(('127.0.0.1', 0), Stub) as s:
        s.route = '/' + secrets.token_hex(16) + '/v1'
        env['COPILOT_PROVIDER_BASE_URL'] = f'http://127.0.0.1:{s.server_port}' + s.route
        def run(*args):
            p = subprocess.run([str(cli), *args], stdin=subprocess.DEVNULL, capture_output=True,
                               env=env, cwd=work, timeout=60)
            check(p.returncode == 0 and not getattr(s, 'failure', ''),
                  f"Copilot exit {p.returncode}, {getattr(s, 'failure', '')}\n{p.stderr[-700:]!r}\n{p.stdout[-420:]!r}")
            return p.stdout
        print(run('--version').decode('utf8', 'replace').splitlines()[0], flush=True)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            for index, write in enumerate((False, True, True, False)):
                s.write, s.step, s.done, s.failure = write, 0, False, ''
                s.expected = {'project': model, 'base_sha256': fingerprint(model)}
                s.output = project.with_suffix('.2.voltforslag' if index == 2 else '.voltforslag')
                s.proposed_name = f'Øving · Forslag {index}'
                install_config(project, work, client='cli', proposals=write, confirm=lambda _: True)
                s.count = check_server(project, client='cli', proposals=write)
                check(s.count == 7 + int(write), f'Unexpected server count {s.count}')
                opts = ['--allow-tool=voltverk(project_read)']
                if write:
                    opts.append('--allow-tool=voltverk(stage_proposal)')
                out = run('--no-auto-update', '--disable-builtin-mcps', '--disable-client-telemetry',
                          '--sync-session=off', '--no-custom-instructions', '--no-ask-user',
                          *opts, '-p', 'Run the local synthetic MCP test.')
                check(s.done and b'TEST_OK' in out, f'No completed MCP round trip {out[-300:]!r}')
                check(hashlib.sha256(project.read_bytes()).digest() == original, 'Project was modified')
                if write:
                    saved = read_proposal(s.output, model)
                    check(saved['project'] == dict(model, name=s.proposed_name), 'Proposal mismatch')
                check(len(list(work.glob('*.voltforslag'))) == min(index, 2), 'Unexpected proposal count')
                print(f'PASS {index+1}/4, {s.count} tools, project_read verified, source unchanged, '
                      f'proposal {index if write else "disabled"}', flush=True)
        finally:
            s.shutdown()


if __name__ == '__main__':
    a = argparse.ArgumentParser(description='Voltverk GitHub Copilot CLI offline smoke test')
    a.add_argument('--src', required=True, type=Path)
    a.add_argument('--copilot', required=True, type=Path, help='Official native executable, no shell wrapper')
    args = a.parse_args()
    cli, src = args.copilot.resolve(strict=True), args.src.resolve(strict=True)
    check(cli.is_file() and (os.name != 'nt' or cli.suffix.lower() == '.exe'), 'Use native Copilot CLI')
    check((src/'copilot_setup.py').is_file(), 'Point --src at the unpacked program folder')
    prev = Path.cwd()
    with tempfile.TemporaryDirectory(prefix='voltverk-test-') as temp:
        try:
            smoke(Path(temp).resolve(), cli, src)
        finally:
            os.chdir(prev)
