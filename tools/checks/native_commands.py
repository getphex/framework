#!/usr/bin/env python3
"""Exercise installed native command UX with a compiler and server stand-in."""

import errno
import json
import os
from pathlib import Path
import pty
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True


DIAGNOSTIC = ("error: elephc 0.27.10 is not installed\n"
              "  requested by .elephc-version\n"
              "  install it with: elvm install 0.27.10\n")


def terminal(command, project, environment, answer=None):
    master, slave = pty.openpty()
    process = None
    output = bytearray()
    try:
        process = subprocess.Popen(command, cwd=project, env=environment,
                                   stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
        os.close(slave)
        slave = None
        deadline = time.monotonic() + 20
        answered = False
        while True:
            if time.monotonic() > deadline:
                raise RuntimeError('Native command did not finish:\n' + output.decode())
            ready, _, _ = select.select([master], [], [], 0.1)
            if ready:
                try:
                    chunk = os.read(master, 8192)
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    break
                if not chunk:
                    break
                output.extend(chunk)
            if answer is not None and not answered and b'Compile the native server now?' in output:
                os.write(master, answer.encode() + b'\n')
                answered = True
            if not ready and process.poll() is not None:
                break
        return process.wait(timeout=5), output.decode().replace('\r\n', '\n')
    finally:
        if process is not None and process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)
        os.close(master)
        if slave is not None:
            os.close(slave)


def verify_native_commands(project, directory):
    from http_smoke import check

    build = project / 'var/build'
    generated = project / 'var'
    check(not generated.exists(), 'Native command tests require a fresh project.')
    fixture = directory / 'native command compiler'
    fixture.mkdir()
    compiler = fixture / 'elephc'
    server_source = ("#!/usr/bin/env python3\nimport json, os, sys\n"
                     "print('SERVER_ARGUMENTS=' + json.dumps(sys.argv[1:]))\n"
                     "sys.exit(int(os.environ.get('PHEX_TEST_NATIVE_EXIT', '0')))\n")
    compiler.write_text('''#!/usr/bin/env python3
import os, pathlib, sys
mode = os.environ.get('PHEX_TEST_NATIVE_FAILURE', '')
if mode == 'diagnostic':
    sys.stderr.write(@DIAGNOSTIC@)
    sys.exit(9)
if '--help' in sys.argv:
    print('--web-lifecycle MODE')
    sys.exit(0)
if mode == 'silent':
    sys.exit(9)
if mode == 'large':
    sys.stdout.write('o' * 131072)
    sys.stdout.flush()
    sys.stderr.write('e' * 131072 + '\\n  install it with: elvm install 0.27.10\\n')
    sys.exit(9)
source = pathlib.Path(sys.argv[-1])
binary = source.with_suffix('')
binary.write_text(@SERVER@)
binary.chmod(0o755)
with (pathlib.Path(os.environ['PHEX_TEST_NATIVE_DIR']) / 'calls').open('a') as calls:
    calls.write('compile\\n')
'''.replace('@DIAGNOSTIC@', repr(DIAGNOSTIC)).replace('@SERVER@', repr(server_source)))
    compiler.chmod(0o755)
    environment = dict(os.environ, PHEX_ELEPHC=str(compiler), PHEX_TEST_NATIVE_DIR=str(fixture))
    for name in ['PHEX_LISTEN', 'PHEX_WORKERS', 'PHEX_MAX_REQUESTS', 'PHEX_TEST_NATIVE_FAILURE', 'PHEX_TEST_NATIVE_EXIT']:
        environment.pop(name, None)
    configuration = project / 'config/server.php'
    original = configuration.read_text()
    manifest_path = project / 'composer.json'
    original_manifest = manifest_path.read_text()

    def run(*arguments, extra=None):
        result = subprocess.run(['composer', '--no-interaction', *arguments], cwd=project,
                                env=environment | (extra or {}), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=20)
        check('returned with error code' not in result.stdout and 'terminated with an exception' not in result.stdout,
              'Composer added a generic failure summary:\n' + result.stdout)
        return result.returncode, result.stdout

    def calls():
        path = fixture / 'calls'
        return path.read_text().count('compile\n') if path.exists() else 0

    def arguments(output):
        rows = [line for line in output.splitlines() if line.startswith('SERVER_ARGUMENTS=')]
        check(len(rows) == 1, 'The server did not run exactly once:\n' + output)
        return json.loads(rows[0].split('=', 1)[1])

    try:
        status, output = run('serve:native')
        check(status != 0 and 'not been compiled' in output and '--build' in output,
              'Missing builds need actionable instructions:\n' + output)
        check('Compile the native server now?' not in output and calls() == 0, 'Noninteractive startup asked or compiled.')
        status, output = terminal(['composer', '--no-interaction', 'serve:native'], project, environment)
        check(status != 0 and 'Compile the native server now?' not in output, 'Composer --no-interaction prompted on a TTY.')
        status, output = terminal(['composer', 'serve:native'], project, environment | {'COMPOSER_NO_INTERACTION': '1'})
        check(status != 0 and 'Compile the native server now?' not in output, 'COMPOSER_NO_INTERACTION prompted on a TTY.')
        interactive = environment.copy()
        interactive.pop('COMPOSER_NO_INTERACTION', None)
        status, output = terminal(['composer', 'serve:native'], project, interactive, '')
        check(status != 0 and 'Server not started' in output and calls() == 0, 'Declining compilation did not leave the server stopped:\n' + output)
        status, output = terminal(['composer', 'serve:native', '--', '--workers', '2'], project, interactive, 'yes')
        check(status == 0 and calls() == 1, 'Accepting compilation did not build and start:\n' + output)
        check(arguments(output) == ['--listen', '127.0.0.1:3131', '--workers', '2', '--max-requests', '1000'],
              'Interactive startup lost defaults or options.')
        status, output = run('serve:native', '--', '--workers=3', '--', '--canary', "a '$; value")
        check(status == 0 and calls() == 1, 'An existing build was recompiled:\n' + output)
        check(arguments(output)[-2:] == ['--canary', "a '$; value"], 'Native arguments were changed by command forwarding.')
        (build / 'start').unlink()
        status, output = run('serve:native')
        check(status == 0 and calls() == 1 and (build / 'start').is_file(), 'A missing launcher required recompilation.')
        status, output = run('serve:native', extra={'PHEX_TEST_NATIVE_EXIT': '7'})
        check(status != 0, 'Composer hid a failing native server exit.')
        direct = subprocess.run(['php', 'vendor/bin/phex', 'serve:native', 'config/build.php'], cwd=project,
                                env=environment | {'PHEX_TEST_NATIVE_EXIT': '7'}, capture_output=True, timeout=20)
        check(direct.returncode == 7, 'The direct CLI lost the server exit status.')
        status, output = run('serve:native', '--', '--build')
        check(status == 0 and calls() == 2, '--build did not rebuild an existing server.')
        (build / 'server').unlink()
        status, output = run('serve:native', '--', '--build', extra={'PHEX_TEST_NATIVE_FAILURE': 'diagnostic'})
        check(status != 0 and output.count(DIAGNOSTIC) == 1 and 'SERVER_ARGUMENTS=' not in output,
              'A failed build did not preserve its diagnostic or started the server:\n' + output)
        check('Native compilation failed' not in output, 'Phex appended a generic compilation failure.')
        check(not (build / 'server').exists() and not (build / 'server.lifecycle').exists(), 'Failed builds retained success artifacts.')
        status, output = run('build:native', extra={'PHEX_TEST_NATIVE_FAILURE': 'diagnostic'})
        check(status != 0 and output.count(DIAGNOSTIC) == 1 and 'Native compilation failed' not in output,
              'Composer build duplicated the compiler error:\n' + output)
        manifest = json.loads(original_manifest)
        manifest['scripts']['build:native'] = [manifest['scripts']['build:native'], '@php -r "echo \'SECOND_NATIVE_CALLBACK\';"']
        manifest_path.write_text(json.dumps(manifest, indent=4) + '\n')
        status, output = run('build:native', extra={'PHEX_TEST_NATIVE_FAILURE': 'diagnostic'})
        check(status != 0 and 'SECOND_NATIVE_CALLBACK' not in output, 'A failed build continued later Composer callbacks.')
        manifest_path.write_text(original_manifest)
        status, output = run('build:native', extra={'PHEX_TEST_NATIVE_FAILURE': 'large'})
        check(status != 0 and 'o' * 131072 in output and 'e' * 131072 in output,
              'Large compiler streams were lost or blocked.')
        status, output = run('build:native', extra={'PHEX_TEST_NATIVE_FAILURE': 'silent'})
        check(status != 0 and 'without an error message' in output and 'PHEX_ELEPHC' in output,
              'Silent compiler failure had no guidance.')
        status, output = run('build:native', extra={'PHEX_ELEPHC': str(fixture / 'absent')})
        check(status != 0 and 'not found or not executable' in output and 'elvm install' in output,
              'A missing compiler needs installation guidance.')
        status, output = run('build:native')
        check(status == 0, output)
        configuration.write_text(original.replace('NativeLifecycle::Request', 'NativeLifecycle::Application'))
        status, output = run('serve:native')
        check(status != 0 and 'lifecycle has changed' in output, 'A changed lifecycle started an old executable.')
        status, output = run('build:native', extra={'PHEX_TEST_NATIVE_FAILURE': 'diagnostic'})
        check(status != 0 and output.count(DIAGNOSTIC) == 1 and 'does not support application' not in output,
              'SDK help failure was mistaken for missing lifecycle capability.')
        status, output = run('serve:native', '--', '--build')
        check(status == 0 and (build / 'server.lifecycle').read_text() == 'application\n', 'Application lifecycle was not rebuilt.')
        print('Native command prompts, noninteractive startup, argument forwarding and single compiler diagnostics verified.', flush=True)
    finally:
        configuration.write_text(original)
        manifest_path.write_text(original_manifest)
        if generated.exists():
            shutil.rmtree(generated)
        shutil.rmtree(fixture)


if __name__ == '__main__':
    from application_smoke import install_project

    with tempfile.TemporaryDirectory(prefix='native-commands-', dir=Path(__file__).resolve().parents[2] / 'var') as temporary:
        directory = Path(temporary)
        verify_native_commands(install_project(directory), directory)
