"""Package an allowlisted supplementary ZIP without credentials, weights or caches.

By default this produces a preparation-stage source bundle. --experiments packages completed experiments and the AI audit, without claiming a final report. --final additionally
requires completed experiments and the verified 6-8-page final-report PDF.
"""
import argparse
import json
import os
import sys
import zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from memorylab.data import save_json


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--final',action='store_true')
    mode.add_argument('--experiments',action='store_true')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    if args.final or args.experiments:
        status=root/'results/final-status.json'
        if not status.exists() or json.loads(status.read_text()).get('status')!='experiments_complete':
            raise SystemExit('Final package blocked: experiments are incomplete')
    if args.final:
        report=root/'docs/final/main.pdf'
        if not report.exists(): raise SystemExit('Final package blocked: report PDF missing')
        from pypdf import PdfReader
        if not 6<=len(PdfReader(report).pages)<=8:
            raise SystemExit('Final package blocked: report must be 6-8 pages')
    files=[]
    for folder in ['memorylab','scripts','tests','docs','results','reviews','data/processed','.github']:
        for path in (root/folder).rglob('*'):
            if path.is_file() and path.suffix.lower() in {'.py','.md','.txt','.tex','.sty','.csv','.json','.jsonl','.png','.pdf','.yml'} and '__pycache__' not in path.parts:
                files.append(path)
    files += [root/name for name in ['README.md','NOTICE.md','pyproject.toml','uv.lock','.env.example']]
    # Only inspect credential values locally; do not write or print their contents.
    secrets=[]
    candidates = [root.parent/'DeepSeek_ApiKey.txt', root.parent/'5203_api_key']
    candidates += [Path(os.environ[name]) for name in ['DEEPSEEK_API_KEY_FILE', 'HKUST_API_KEY_FILE'] if os.environ.get(name)]
    for candidate in candidates:
        if candidate.exists():
            for line in candidate.read_text().splitlines():
                value=line.strip()
                if len(value)>=16 and ' ' not in value:
                    secrets.append(value.encode())
    for path in files:
        content=path.read_bytes()
        if any(secret in content for secret in secrets):
            raise SystemExit('Credential value detected; package not created')
    out=root/'output'
    out.mkdir(exist_ok=True)
    destination=out/('supplementary.zip' if args.final else 'experiment-evidence-bundle.zip' if args.experiments else 'prepared-source.zip')
    with zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for path in sorted(set(files)):
            archive.write(path,Path('arin5203-evidence-aware-memory')/path.relative_to(root))
    if destination.stat().st_size>=10_000_000:
        destination.unlink()
        raise SystemExit('Package exceeds 10 MB; reduce nonessential materials')
    save_json(out/'package-check.json',{'stage':'final' if args.final else 'experiments_and_ai_review_complete' if args.experiments else 'prepared_not_run',
        'files':len(set(files)),'zip_bytes':destination.stat().st_size,'credential_scan':'passed',
        'excludes':['raw dataset','model checkpoints','virtualenv','request cache','credentials','.env'],
        'note':'This is not a finished final submission; independent human review and final report are pending.' if not args.final else 'Submit report PDF separately.'})
    print(f'{destination}: {destination.stat().st_size:,} bytes; {len(set(files))} files')


if __name__=='__main__': main()
