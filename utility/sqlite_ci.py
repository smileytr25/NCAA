"""Run a GitHub data job against SQLite and publish without overwriting another writer."""
import argparse
import os
from pathlib import Path
import subprocess
import time

from utility import data_branch
from utility.sqlite_sync import ROOT, publish, restore


def git(*args, check=True):
    return subprocess.run(['git', *args], cwd=ROOT, check=check)


def run(task, attempts=4):
    """Run one data job and publish its snapshot to the data branch (utility.data_branch); models go to the code branch.

    The snapshot is restored from the data branch's latest commit, the task runs, and the new snapshot replaces the
    branch only if nobody published in between (compare-and-swap). If someone did, the idempotent task is replayed on
    their data. Nothing is ever merged or overwritten.
    """
    if os.getenv('GITHUB_ACTIONS') != 'true':
        raise RuntimeError('This checkout/reset/push runner is restricted to disposable GitHub Actions checkouts.')
    script = ROOT / '.github/tasks' / (task + '.sh')
    if Path(task).name != task or not script.exists(): raise ValueError('Unknown SQLite task')
    branch = os.environ['GITHUB_REF_NAME']
    if branch.startswith('-') or '..' in branch: raise ValueError('Invalid publication branch')
    path = ROOT / '.local/ci.sqlite'
    env = dict(os.environ, NCAA_SQLITE_PATH=str(path), NCAA_PERSONAL_SQLITE_PATH=str(ROOT / '.local/ci-personal.sqlite'),
               PREGAME_ARCHIVING_ENABLED='0', MODEL_DOWNLOAD_ENABLED='0')
    env.pop('DATABASE_URL', None)
    env.pop('NEON_DATABASE_URL', None)
    git('config', 'user.name', 'github-actions[bot]')
    git('config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com')
    for attempt in range(1, attempts + 1):
        git('fetch', '--depth=1', 'origin', branch)
        git('checkout', '-B', 'sqlite-publication', 'origin/' + branch)
        git('reset', '--hard', 'origin/' + branch)
        published = data_branch.fetch()
        if published:
            data_branch.checkout(published)
        elif not (data_branch.SNAPSHOTS / 'manifest.json').exists():
            raise RuntimeError(f'No snapshot: the {data_branch.BRANCH} branch is missing and {data_branch.PATH} is empty.')
        restore(path, force=True)
        subprocess.run(['bash', str(script)], cwd=ROOT, env=env, check=True)
        publish(path, seed_personal=False)

        data_done = True
        snapshot = data_branch.commit_snapshot(f'Update SQLite data: {task} [skip ci]')
        if data_branch.tree_of(snapshot) == data_branch.tree_of(published):
            print('No database changes to publish.', flush=True)
        else:
            data_done = data_branch.push(snapshot, published)

        models_done = True
        if task == 'model-development':
            git('add', '--', 'models')
            if git('diff', '--cached', '--quiet', check=False).returncode != 0:
                git('commit', '-m', f'Update models: {task} [skip ci]')
                models_done = git('push', 'origin', 'HEAD:refs/heads/' + branch, check=False).returncode == 0
        if data_done and models_done:
            return
        if attempt < attempts:
            print(f'Publication raced another writer; reloading and replaying ({attempt}/{attempts}).', flush=True)
            time.sleep(attempt * 2)
    raise RuntimeError('Snapshot publication kept racing another writer. No remote data was overwritten; rerun the job.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task', required=True)
    args = parser.parse_args()
    run(args.task)


if __name__ == '__main__': main()
