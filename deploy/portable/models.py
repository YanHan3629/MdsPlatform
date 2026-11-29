#!/usr/bin/env python3
"""Download models at recorded revisions; never substitute a smaller QA model."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[2]


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block)
    return h.hexdigest()


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser();p.add_argument('model',choices=['clip','qa']);p.add_argument('--destination',type=Path);a=p.parse_args()
    if a.model=='clip':
        from huggingface_hub import HfApi, snapshot_download
        repo='OFA-Sys/chinese-clip-vit-base-patch16'
        revision=HfApi().model_info(repo).sha
        cache=Path(snapshot_download(repo_id=repo,revision=revision))
        for target in [ROOT/'mdsPlatform/services/index-builder/clip_model_chinese',ROOT/'mdsPlatform/services/search-service/app/clip_model_chinese']:
            shutil.copytree(cache,target,dirs_exist_ok=True,ignore=shutil.ignore_patterns('.cache','.git'))
        print('CLIP revision:',revision);return
    from modelscope import snapshot_download
    cfg=json.loads((ROOT/'mdsPlatform/services/qa-service/qa-capabilities.json').read_text())
    dest=(a.destination or ROOT/'models/qa').resolve()
    if dest.exists() or dest.with_name(dest.name+'.json').exists():raise RuntimeError('模型目标已存在；请核查后选择新目录，不覆盖已部署权重。')
    cache=Path(snapshot_download(cfg['model'],revision=cfg['modelRevision']))
    shutil.copytree(cache,dest,ignore=shutil.ignore_patterns('.cache','.git','.msc','.mdl','.mv'))
    quant=json.loads((dest/'config.json').read_text())['quantization_config']
    if quant.get('quant_method')!='fp8' or quant.get('weight_block_size')!=[128,128]:raise RuntimeError('下载模型量化身份与平台不符。')
    manifest={'repository':cfg['model'],'provider':cfg['modelProvider'],'revision':cfg['modelRevision'],'quantization':quant,
              'files':{p.relative_to(dest).as_posix():{'bytes':p.stat().st_size,'sha256':digest(p)} for p in sorted(dest.rglob('*')) if p.is_file()}}
    path=dest.with_name(dest.name+'.json');path.write_text(json.dumps(manifest,indent=2));path.chmod(0o600)
    print('模型及摘要清单已保存：',dest)


if __name__=='__main__':main()
