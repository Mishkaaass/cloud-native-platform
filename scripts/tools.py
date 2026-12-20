#!/usr/bin/env python3
"""Install reviewed CLI versions in this checkout only; no privileged install."""
import hashlib
import io
import os
import platform
import re
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / '.lab' / 'bin'
K3D = 'v5.9.0'
KUBERNETES = 'v1.37.4'
HELM = 'v3.22.2'
TERRAFORM = '1.17.3'
K3D_DIGESTS = {
    'linux-amd64': '06d8f25bc3a971c4eb29e0ff08429b180402db0f4dec838c9eac427e296800a0',
    'linux-arm64': '03cde5cf23e6e8e67de5a039ecf26e5b85aca82fba3e5d13dadf904cd218a250',
    'darwin-amd64': 'b4aabc37534f95b9c764e7823f2df923f50d57600837aa60a06266cce47db732',
    'darwin-arm64': 'fe106541d5d0a3f18debcd4d432a16f8c0ce3e6ddc06f8fbb6f696a122313e00',
}

def machine():
    system = platform.system().lower()
    arch = {'x86_64':'amd64','amd64':'amd64','arm64':'arm64','aarch64':'arm64'}.get(platform.machine().lower())
    if system not in ('linux','darwin') or arch is None:
        raise SystemExit('Use Linux, macOS, or Windows WSL2 with Docker integration.')
    return system, arch

def download(url, maximum=220*1024*1024):
    if not url.startswith('https://'):
        raise ValueError('HTTPS required')
    with urllib.request.urlopen(url, timeout=60) as response:
        if not response.geturl().startswith('https://'):
            raise ValueError('Insecure redirect')
        data = response.read(maximum+1)
    if len(data)>maximum:
        raise ValueError('Download exceeds bounded size')
    return data

def checked(data, digest):
    if not re.fullmatch(r'[a-f0-9]{64}', digest) or hashlib.sha256(data).hexdigest()!=digest:
        raise ValueError('SHA256 mismatch; refusing to install')
    return data

def write(name, data):
    BIN.mkdir(mode=0o700, parents=True, exist_ok=True)
    target=BIN/name
    tmp=target.with_suffix('.new')
    if tmp.exists() or tmp.is_symlink():
        raise ValueError('Unexpected temporary path')
    with tmp.open('xb') as out:
        out.write(data)
    tmp.chmod(0o755)
    os.replace(tmp,target)
    print(f'Installed {name}: {target}',flush=True)

def install(terraform_only=False):
    system,arch=machine(); pair=f'{system}-{arch}'
    if not terraform_only:
        name=f'k3d-{pair}'
        write('k3d',checked(download(f'https://github.com/k3d-io/k3d/releases/download/{K3D}/{name}'),K3D_DIGESTS[pair]))
        base=f'https://dl.k8s.io/release/{KUBERNETES}/bin/{system}/{arch}/kubectl'
        write('kubectl',checked(download(base),download(base+'.sha256',4096).decode().strip().split()[0]))
        base=f'https://get.helm.sh/helm-{HELM}-{pair}.tar.gz'
        archive=checked(download(base),download(base+'.sha256sum',4096).decode().strip().split()[0])
        with tarfile.open(fileobj=io.BytesIO(archive),mode='r:gz') as t:
            member=t.getmember(f'{pair}/helm')
            if not member.isfile():raise ValueError('Unexpected Helm archive member')
            write('helm',t.extractfile(member).read())
    else:
        base=f'https://releases.hashicorp.com/terraform/{TERRAFORM}/terraform_{TERRAFORM}'
        filename=f'terraform_{TERRAFORM}_{system}_{arch}.zip'
        checks=download(base+'_SHA256SUMS',65536).decode().splitlines()
        matches=[x.split()[0] for x in checks if len(x.split())==2 and x.split()[1].lstrip('*')==filename]
        if len(matches)!=1:raise ValueError('Terraform checksum missing')
        archive=checked(download(f'https://releases.hashicorp.com/terraform/{TERRAFORM}/{filename}'),matches[0])
        with zipfile.ZipFile(io.BytesIO(archive)) as z:write('terraform',z.read('terraform'))

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--terraform',action='store_true');a=p.parse_args();install(a.terraform)
