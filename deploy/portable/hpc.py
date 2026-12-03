#!/usr/bin/env python3
"""Site-neutral first installation and finite Slurm sessions; no embedded accounts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[2]
# Install only current runtime and maintenance dependencies, never local probes/tests.
HPC_SCRIPTS=('serve.py','runtime_cli.py','slurm_exec.py','runtime_source_binding.py',
             'identity_maintenance_binding.py','accounts.py','accounts_control.py',
             'accounts_compute.py','accounts.ps1','run_platform.sh','session_control.py','session.ps1')


def run(args,**kw):
    # Some clusters retain Python 3.6 for Slurm control tools.
    if kw.pop('capture_output',False):kw.update(stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if 'text' in kw:kw['universal_newlines']=kw.pop('text')
    return subprocess.run([str(x) for x in args],check=True,**kw)


def write(path,value):
    with path.open('x') as f:json.dump(value,f,indent=2)
    path.chmod(0o600)


def install(a):
    if not os.environ.get('SLURM_JOB_ID','').isdigit():raise RuntimeError('安装和哈希核验须在有限 CPU Slurm 作业中执行。')
    root=a.workspace.resolve()
    if root.exists():raise RuntimeError('安装仅接受不存在的新工作区；不覆盖旧实例。')
    for path in (a.packages,a.model,a.java):
        if not path or not path.is_dir():raise RuntimeError('需要已准备的 SIF、模型及 Java17 目录。')
    runtime=shutil.which(a.runtime)
    if not runtime:raise RuntimeError('未找到指定容器运行器。先加载平台容器模块。')
    jar=ROOT/'mdsPlatform/services/backend/target/sirius-backend-1.0-SNAPSHOT.jar'
    required=[jar,a.java/'bin/java',a.model/'config.json',a.model.with_name(a.model.name+'.json'),a.packages/'image-identities.json']
    required += [a.packages/(name+'.sif') for name in ('postgres','minio','mc','redis','index','search','qa','vllm')]
    required += [ROOT/'deploy/hpc'/name for name in HPC_SCRIPTS]
    if any(not path.is_file() or path.stat().st_size==0 for path in required):
        raise RuntimeError('安装材料缺失或为空：请核对运行脚本、JAR、Java、八个 SIF、镜像身份及模型清单。')
    if not list(a.model.glob('*.safetensors')):raise RuntimeError('缺少完整模型权重。')
    from verify_jar import verify
    verify(jar,ROOT/'mdsPlatform/services/qa-service/qa-capabilities.json')
    root.mkdir(parents=True,mode=0o700)
    app=root/'apps/mds-platform';app.mkdir(parents=True)
    data=root/'data/mds-platform';data.mkdir(parents=True)
    packages=root/'packages/mds-platform';shutil.copytree(a.packages,packages)
    source=app/'source'
    shutil.copytree(ROOT/'mdsPlatform/services',source,ignore=shutil.ignore_patterns('target','__pycache__','*.pyc','.venv','Qwen*','tests'))
    for name in HPC_SCRIPTS:
        shutil.copy2(ROOT/'deploy/hpc'/name,app/name)
    shutil.copy2(jar,app/'sirius-backend.jar')
    shutil.copy2(source/'backend/src/main/resources/script/command.sh',app/'command.sh')
    shutil.copytree(a.java,app/'java17/runtime')
    # The existing worker adapter invokes singularity. This private shim also supports Apptainer.
    bindir=app/'bin';bindir.mkdir()
    shim=bindir/'singularity';shim.write_text('#!/bin/sh\nexec '+shlex.quote(runtime)+' "$@"\n');shim.chmod(0o700)
    config={'workspace':str(root),'cpuPartition':a.cpu_partition,'gpuPartition':a.gpu_partition,'gres':a.gres,'account':a.account,'qos':a.qos,'gpuType':a.gpu_type}
    write(app/'portable-site.json',config)
    conf=root/'config';conf.mkdir(mode=0o700)
    write(conf/'secrets.json',{'SPRING_DATASOURCE_USERNAME':'sirius','SPRING_DATASOURCE_PASSWORD':secrets.token_hex(32),
        'MINIO_ACCESS_KEY':'mdsadmin','MINIO_SECRET_KEY':secrets.token_hex(32),'MINIO_PRESIGN_ACCESS_KEY':'mds-presign','MINIO_PRESIGN_SECRET_KEY':secrets.token_hex(32),
        'MINIO_BUCKET':'siriusdb-files','MM_INTERNAL_TOKEN':secrets.token_hex(32),'MDS_JWT_SIGNING_SECRET':secrets.token_hex(32)})
    # These markers represent a fresh-source installation, not a restored historical snapshot.
    (conf/'.verified').write_text(hashlib.sha256((conf/'secrets.json').read_bytes()).hexdigest())
    (source/'.verified').write_text('portable-fresh-install; runtime-bindings.json verifies all executable bytes\n')
    wrapper=app/'run_platform.sh'
    wrapper.write_text('#!/bin/bash\nset -euo pipefail\numask 077\nexport PATH='+shlex.quote(str(bindir))+':"$PATH"\nexec python3 '+shlex.quote(str(app/'serve.py'))+' "$@"\n')
    wrapper.chmod(0o700);(app/'runtime_cli.py').chmod(0o700)
    run(['python3',app/'runtime_source_binding.py','prepare','--app-root',app,'--source-root',source,'--packages-root',packages,'--model-root',a.model.resolve(),'--manifest',app/'runtime-bindings.json'])
    print('全新实例安装完成：',root)


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['install','start','status','stop'])
    p.add_argument('--workspace',required=True,type=Path);p.add_argument('--packages',type=Path);p.add_argument('--model',type=Path);p.add_argument('--java',type=Path)
    p.add_argument('--runtime',default='apptainer');p.add_argument('--cpu-partition');p.add_argument('--gpu-partition');p.add_argument('--gres',default='gpu:1');p.add_argument('--account');p.add_argument('--qos');p.add_argument('--gpu-type',choices=['A800','L40'],default='A800')
    p.add_argument('--gpu',action='store_true');p.add_argument('--minutes',type=int,default=60);p.add_argument('--job',type=int)
    a=p.parse_args()
    if not a.workspace.is_absolute() or not re.fullmatch(r'/[A-Za-z0-9_./-]+',str(a.workspace)) or '..' in a.workspace.parts:p.error('工作区需为无空格的绝对路径。')
    if a.action=='install':
        if not a.cpu_partition or not a.gpu_partition:p.error('安装需填写实际 CPU/GPU 分区。')
        install(a);return
    root=a.workspace.resolve(strict=True);app=root/'apps/mds-platform'
    info=root.stat()
    if info.st_uid!=os.getuid() or info.st_mode&0o077:raise RuntimeError('工作区必须属于当前账号且权限0700。')
    cfg=json.loads((app/'portable-site.json').read_text());name='mds-'+hashlib.sha256(str(root).encode()).hexdigest()[:12]
    active=run(['squeue','-h','-u',str(os.getuid()),'-n',name,'-o','%i|%T|%N'],capture_output=True,text=True).stdout.strip()
    if a.action=='status':print(active or '无活动作业');return
    if a.action=='stop':
        if not a.job or str(a.job) not in {row.split('|')[0] for row in active.splitlines()}:raise RuntimeError('只能停止本实例当前账号的明确作业。')
        run(['scancel',str(a.job)]);return
    if active:raise RuntimeError('本实例已有排队或运行作业，请查询后连接，勿重复提交。')
    if not 1<=a.minutes<=120:p.error('minutes 为1至120。')
    args=['sbatch','--parsable','--nodes=1','--ntasks=1','--cpus-per-task=7','--mem=96G' if a.gpu else '--mem=24G',
          '--time='+str(a.minutes+15),'--signal=B:TERM@60','--job-name='+name,'--output='+str(app/'session-%j.log'),
          '--partition='+cfg['gpuPartition' if a.gpu else 'cpuPartition']]
    for key in ('account','qos'):
        if cfg.get(key):args+=['--'+key+'='+cfg[key]]
    if a.gpu:args+=['--gres='+cfg['gres']]
    args += [str(app/'run_platform.sh'),'--workspace-root',str(root),'--fresh-config',str(root/'config'),'--duration',str(a.minutes*60)]
    args += ['--gpu-type',cfg['gpuType'],'--gpu-partition',cfg['gpuPartition'],'--qa-profile','standard'] if a.gpu else ['--cpu-only']
    run(args)


if __name__=='__main__':main()
