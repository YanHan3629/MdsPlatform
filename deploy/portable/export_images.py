#!/usr/bin/env python3
"""Export the built containers for an offline HPC install, including Redis."""
import argparse
import json
from pathlib import Path
import subprocess

def main():
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--vllm-image',default='vllm/vllm-openai:v0.17.0');a=p.parse_args()
    images={'postgres':'postgres:16','minio':'minio/minio:latest','mc':'minio/mc:latest','redis':'redis:7',
            'index':'sirius-mm-index-builder:latest','search':'sirius-mm-search-service:latest','qa':'sirius-mm-qa-service:latest','vllm':a.vllm_image}
    a.directory.mkdir(parents=True,exist_ok=True)
    identities={}
    for name,ref in images.items():
        if name in {'postgres','minio','mc','redis','vllm'}:subprocess.run(['docker','pull',ref],check=True)
        info=json.loads(subprocess.check_output(['docker','image','inspect',ref]))[0]
        subprocess.run(['docker','save','--output',str(a.directory/(name+'.tar')),info['Id']],check=True)
        identities[name]={'reference':ref,'image_id':info['Id']}
    (a.directory/'image-identities.json').write_text(json.dumps(identities,indent=2))

if __name__=='__main__':main()
