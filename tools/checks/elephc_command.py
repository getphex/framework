"""Select the source compilation command advertised by the active ElephC SDK."""

import subprocess


def build_prefix(compiler, *, cwd, env=None):
    help_text = subprocess.check_output([compiler, '--help'], cwd=cwd, env=env, text=True)
    if 'elephc build [OPTIONS]' in help_text:
        return [compiler, 'build']
    return [compiler]
