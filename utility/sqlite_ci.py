"""Run a GitHub data job against SQLite and publish without overwriting another writer."""
import argparse
import os
from pathlib import Path
import subprocess
import time

from utility.sqlite_sync import ROOT, publish, restore


def git(*args, check=True):
    return subprocess.run(['git', *args], cwd=ROOT, check=check)


def run(task, attempts=4):
    if os.getenv('GITHUB_ACTIONS') != 'true':
        raise RuntimeError('This checkout/reset/push runner is restricted to disposable GitHub Actions checkouts.')
    script = ROOT / '.github/tasks' / (task + '.sh')
    if Path(task).name != task or not script.exists(): raise ValueError('Unknown SQLite task')
    branch = os.environ['GITHUB_REF_NAME']
    if branch.startswith('-') or '..' in branch: raise ValueError('Invalid publication branch')
    path = ROOT / '.local/ci.sqlite'
    env = dict(os.environ, NCAA_SQLITE_PATH=str(path), NCAA_PERSONAL_SQLITE_PATH=str(ROOT / '.local/ci-personal.sqlite'),
               ESPN_POLLING_ENABLED='0', PREGAME_ARCHIVING_ENABLED='0', MODEL_DOWNLOAD_ENABLED='0')
    env.pop('DATABASE_URL', None)
    env.pop('NEON_DATABASE_URL', None)
    git('config', 'user.name', 'github-actions[bot]')
    git('config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com')
    for attempt in range(1, attempts + 1):
        git('fetch', '--depth=1', 'origin', branch)
        # Never merge two binary database snapshots. Replay the idempotent task
        # on the latest successful data commit if another job wins the race.
        git('checkout', '-B', 'sqlite-publication', 'origin/' + branch)
        git('reset', '--hard', 'origin/' + branch)
        restore(path, force=True)
        subprocess.run(['bash', str(script)], cwd=ROOT, env=env, check=True)
        publish(path, seed_personal=False)
        git('add', '--', 'data/sqlite')
        if task == 'model-development': git('add', '--', 'models')
        if git('diff', '--cached', '--quiet', check=False).returncode == 0:
            print('No database or model changes to publish.', flush=True)
            return
        git('commit', '-m', f'Update local SQLite data: {task} [skip ci]')
        if git('push', 'origin', 'HEAD:refs/heads/' + branch, check=False).returncode == 0:
            return
        if attempt < attempts:
            print(f'Publication raced another writer; reloading and replaying ({attempt}/{attempts}).', flush=True)
            time.sleep(attempt * 2)
    raise RuntimeError('Snapshot publication could not fast-forward. No remote data was overwritten; rerun the job.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task', required=True)
    args = parser.parse_args()
    run(args.task)


if __name__ == '__main__': main()
