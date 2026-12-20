"""One-time publication of the locally checked reading copies from this repository."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import tempfile

STAGE = 'hjpa-reader-transfer-e2b6d30ec3'
STAGE_COMMIT = '4e0976652b2736ec347ba461b9437aa6659d37ca'
FINAL_TREE = 'e2b6d30ec394ae533ab130cdcce24ddea124d6d7'
BASE = '0865d8d5c044188e29743166127d5152b4380923'
ROOT = Path(__file__).resolve().parents[1]

def git(*args, env=None):
    return subprocess.check_output(['git', *args], cwd=ROOT, env=env, text=True).strip()

def main():
    if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('GITHUB_REF') != 'refs/heads/main':
        return
    # Only the intended importer commit can publish, even if the job is retried.
    commit = os.environ['GITHUB_SHA']
    if git('ls-remote','origin','refs/heads/main').split()[0] != commit:
        print('A newer revision is already published.')
        return
    git('fetch','--no-tags','--depth=2','origin','refs/heads/main')
    if git('rev-parse',commit+'^') != BASE:
        raise RuntimeError('The base commit changed.')
    git('fetch','--no-tags','--depth=1','origin','refs/heads/'+STAGE)
    if git('rev-parse','FETCH_HEAD') != STAGE_COMMIT:
        raise RuntimeError('Unexpected transfer revision.')
    manifest = json.loads(git('show',STAGE_COMMIT+':.hjpa-transfer/index.json'))
    if manifest['tree'] != FINAL_TREE:
        raise RuntimeError('Unexpected publication manifest.')
    with tempfile.TemporaryDirectory() as temp:
        env={**os.environ,'GIT_INDEX_FILE':str(Path(temp)/'index')}
        git('read-tree',STAGE_COMMIT,env=env)
        for path, entry in manifest['files'].items():
            if not path.startswith('documents/justice/') or '..' in path or not path.endswith('.pdf'):
                raise ValueError(path)
            target=Path(temp)/'document.pdf'
            with target.open('wb') as output:
                for part in entry['parts']:
                    subprocess.run(['git','cat-file','blob',part],cwd=ROOT,stdout=output,check=True)
            if git('hash-object','-w',str(target)) != entry['sha']:
                raise ValueError('Incomplete reading copy: '+path)
            git('update-index','--add','--cacheinfo','100644,'+entry['sha']+','+path,env=env)
        for path in git('ls-files','.hjpa-transfer',env=env).splitlines():
            git('update-index','--force-remove','--',path,env=env)
        if git('write-tree',env=env) != FINAL_TREE:
            raise RuntimeError('Published tree differs from the browser-tested tree.')
    git('config','user.name','github-actions[bot]')
    git('config','user.email','41898282+github-actions[bot]@users.noreply.github.com')
    final=git('commit-tree',FINAL_TREE,'-p',commit,'-m','Publish the 91-document Hanover JP law library and local accessible reader')
    git('push','origin',final+':refs/heads/main')
    print('Published checked reading copies at',final)
    # Delete only the temporary transfer ref we just verified.
    subprocess.run(['git','push','--force-with-lease=refs/heads/'+STAGE+':'+STAGE_COMMIT,'origin',':refs/heads/'+STAGE],cwd=ROOT,check=False)

if __name__=='__main__':
    main()
