from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from subprocess import run
import sys
from urllib.parse import quote

root = Path(__file__).resolve().parent / 'FlowHMR'
sys.path.insert(0, str(root))
from flowhmr.runtime_environments import WHEELS
from flowhmr.model_sources import PUBLIC_ASSETS, SAM2_CODE

cache = root / '.cache' / 'segments'
cache.mkdir(parents=True, exist_ok=True)


def download(asset, destination, urls):
    if destination.exists() and destination.stat().st_size == asset.size:
        return
    size = 16 * 1024**2
    starts = list(range(0, asset.size, size))

    def fetch(start):
        end = min(start + size, asset.size) - 1
        path = cache / f'{destination.name}-{start}'
        for attempt in range(8):
            if path.exists() and path.stat().st_size == end - start + 1:
                return path
            url = urls[(start // size + attempt) % len(urls)]
            transfer = run(['curl.exe', '-fsSL', '--connect-timeout', '12', '--max-time', '90',
                            '--range', f'{start}-{end}', '--max-filesize', str(size), '-o', str(path), url])
            if transfer.returncode == 0 and path.stat().st_size == end - start + 1:
                return path
        raise OSError(f'failed at {start} of {asset.relative}')

    temporary = destination.with_suffix('.joining')
    digest = sha256()
    with ThreadPoolExecutor(max_workers=12) as pool, temporary.open('wb') as output:
        for index, path in enumerate(pool.map(fetch, starts)):
            chunk = path.read_bytes()
            digest.update(chunk)
            output.write(chunk)
            if index % 10 == 0:
                print(destination.name, index + 1, '/', len(starts), flush=True)
    if digest.hexdigest() != asset.sha256:
        raise ValueError(f'invalid hash {digest.hexdigest()} for {asset.relative}')
    temporary.replace(destination)
    print('Verified', destination.name, flush=True)
    for start in starts:
        (cache / f'{destination.name}-{start}').unlink()


if __name__ == '__main__':
    wheel = WHEELS['cu121'][0]
    torch_links = [f'https://{host}/pytorch-wheels/cu121/{quote(wheel.relative)}'
                   for host in ['mirror.sjtu.edu.cn', 'mirrors.aliyun.com']]
    torch_links.extend(wheel.urls)
    if 'cuda' in sys.argv:
        download(wheel, root / '.cache/runtime-downloads/cu121' / wheel.relative, torch_links)
    if 'models' in sys.argv:
        for asset in [PUBLIC_ASSETS['yolox'][0], PUBLIC_ASSETS['flowhmr'][1]]:
            choices = list(asset.urls)
            if 'github.com' in choices[0]:
                choices = [host + choices[0] for host in ['https://ghfast.top/', 'https://gh-proxy.com/']]
            else:
                choices = [choices[0], choices[0].replace('1eb105e554e0cfc1846ea5feac8c2d516a36d319', 'main')]
            download(asset, root / 'models' / asset.relative, choices)
