#!/usr/bin/env python3
"""Local Linux Docker deployment. Generated private configuration is never committed."""
import argparse
import getpass
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / 'data/portable-local'
CONFIG = STATE / 'compose.json'


def run(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def compose(*args, capture=False):
    return run(['docker', 'compose', '--project-directory', str(ROOT), '-f', str(CONFIG), *args],
               capture_output=capture, text=True)


def private_json(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
    path.chmod(0o600)


def initialize(model, image):
    if CONFIG.exists() or (STATE / 'secrets.json').exists():
        raise RuntimeError('配置已存在；不覆盖现有实例、密钥或数据。')
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    STATE.chmod(0o700)
    cfg = json.loads((ROOT / 'mdsPlatform/services/qa-service/qa-capabilities.json').read_text())
    secret = {name: secrets.token_hex(32) for name in ('db', 'minio', 'presign', 'internal', 'jwt', 'labels', 'vllm')}
    secret['instance'] = 'mds-local-' + uuid.uuid4().hex
    private_json(STATE / 'secrets.json', secret)
    src = ROOT / 'mdsPlatform/services'
    def service(image, **kw):
        return dict(image=image, restart='unless-stopped', **kw)
    def volume(name, dest, mode='rw'):
        path = STATE / name
        path.mkdir(parents=True, exist_ok=True)
        return str(path) + ':' + dest + ':' + mode
    def health(port, path='/healthz'):
        return dict(test=['CMD', 'python', '-c', f"import urllib.request; urllib.request.urlopen('http://127.0.0.1:{port}{path}',timeout=3)"], interval='10s', timeout='5s', retries=90)
    common = {'MM_INTERNAL_TOKEN':secret['internal'], 'BACKEND_BASE_URL':'http://sirius:8888'}
    db_env = {'SPRING_DATASOURCE_URL':'jdbc:postgresql://db:5432/siriusdb', 'SPRING_DATASOURCE_USERNAME':'sirius', 'SPRING_DATASOURCE_PASSWORD':secret['db']}
    s = {}
    s['db'] = service('postgres:16', environment={'POSTGRES_DB':'siriusdb','POSTGRES_USER':'sirius','POSTGRES_PASSWORD':secret['db']},
        volumes=[volume('postgres','/var/lib/postgresql/data')], healthcheck={'test':['CMD','pg_isready','-U','sirius','-d','siriusdb'],'interval':'5s','retries':30})
    minio_env={'MINIO_ROOT_USER':'mdsadmin','MINIO_ROOT_PASSWORD':secret['minio']}
    s['minio']=service('minio/minio:latest', command=['server','/data'],environment=minio_env,volumes=[volume('minio','/data')])
    s['minio-init']={'image':'minio/mc:latest','restart':'no','depends_on':['minio'],
        'entrypoint':['/bin/sh','/scripts/init-minio.sh'],'volumes':[str(src/'backend/src/main/resources/script/minio')+':/scripts:ro'],
        'environment':dict(minio_env,MINIO_ENDPOINT='http://minio:9000',MINIO_BUCKET='siriusdb-files',MINIO_PRESIGN_ACCESS_KEY='mds-presign',MINIO_PRESIGN_SECRET_KEY=secret['presign'],MINIO_POLICY_NAME='mds-presign-readonly')}
    s['redis']=service('redis:7',command=['redis-server','--save','','--appendonly','no'])
    s['search-service']=service('sirius-mm-search-service:latest',build=str(src/'search-service'),
        environment=dict(common,MODEL_PATH='/app/app/clip_model_chinese',MAX_LOADED_INDEXES='1',MAX_LOADED_CAPABILITIES='8',QA_CANDIDATE_MAX_QUESTION_CHARACTERS='65536'),healthcheck=health(18080))
    s['index-builder-prewarm']={'image':'sirius-mm-index-builder:latest','build':str(src/'index-builder'),'command':['python','-V'],'restart':'no'}
    backend_env=dict(common,**db_env,MINIO_ENDPOINT='http://minio:9000',MINIO_PUBLIC_ENDPOINT='http://minio:9000',MINIO_ACCESS_KEY='mdsadmin',MINIO_SECRET_KEY=secret['minio'],MINIO_BUCKET='siriusdb-files',MINIO_PRESIGN_ACCESS_KEY='mds-presign',MINIO_PRESIGN_SECRET_KEY=secret['presign'],SPRING_DATA_REDIS_HOST='redis',MDS_JWT_SIGNING_SECRET=secret['jwt'],MDS_INSTANCE_ID=secret['instance'],MM_SEARCH_BASE_URL='http://search-service:18080',MM_EVIDENCE_WORKER_BASE_URL='http://evidence-worker:18083',QA_SERVICE_BASE_URL='http://qa-service:18081',MDS_QA_RUNTIME_PROFILE='standard',APP_DOCKER_HOST='http://sirius:8888',APP_DOCKER_JOB_NETWORK='mds-local_default',MM_INDEX_BUILDER_CMD='env MODEL_PATH=/app/clip_model_chinese python /app/build_index.py')
    s['sirius']=service('sirius-backend:latest',build=str(src/'backend'),environment=backend_env,ports=['127.0.0.1:8888:8888'],volumes=['/var/run/docker.sock:/var/run/docker.sock',volume('logs','/var/log/sirius')],depends_on={'db':{'condition':'service_healthy'},'minio-init':{'condition':'service_completed_successfully'},'search-service':{'condition':'service_healthy'},'index-builder-prewarm':{'condition':'service_completed_successfully'},'redis':{'condition':'service_started'}})
    s['evidence-worker']=service('sirius-mm-index-builder:latest',command=['python','/evidence-worker/worker.py'],environment=dict(common,PYTHONPATH='/app',PYTHONDONTWRITEBYTECODE='1',OMP_THREAD_LIMIT='1',QA_ATTACHMENT_LABEL_TOKEN=secret['labels'],EVIDENCE_CACHE_DIR='/cache',MDS_EVIDENCE_CPU_LOCK_DIR='/var/lock/mds-evidence'),volumes=[str(src/'evidence-worker')+':/evidence-worker:ro',volume('evidence-cache','/cache'),'sirius-evidence-cpu-queue:/var/lock/mds-evidence'],healthcheck=health(18083),cpus=1,mem_limit='1g',pids_limit=64,read_only=True,tmpfs=['/tmp:size=128m'])
    s['local-receiver']=service('sirius-backend:latest',entrypoint=['java','-Dloader.main=com.fwdrobo.sirius.dataspace.ReceiverMain','-cp','/app/sirius-backend.jar','org.springframework.boot.loader.launch.PropertiesLauncher'],environment={'DS_RECEIVER_TOKEN':secret['internal']},volumes=[volume('receiver','/receiver-data')])
    profile=cfg['profiles']['standard']
    s['vllm']=service(image,profiles=['gpu'],ipc='host',environment={'VLLM_API_KEY':secret['vllm']},volumes=[str(model.resolve())+':/models/qa:ro'],
        command=['--model','/models/qa','--served-model-name',cfg['model'],'--host','0.0.0.0','--port','8000','--max-model-len',str(profile['contextTokens']),'--gpu-memory-utilization','0.88','--max-num-seqs','1','--limit-mm-per-prompt','{"image":8,"video":0}','--mm-processor-kwargs',json.dumps({'min_pixels':cfg['minImagePixels'],'max_pixels':profile['maxImagePixels']}),'--mm-processor-cache-gb','0','--structured-outputs-config','{"backend":"xgrammar","disable_any_whitespace":true}','--reasoning-parser','qwen3','--enforce-eager'],
        deploy={'resources':{'reservations':{'devices':[{'driver':'nvidia','count':1,'capabilities':['gpu']}]}}})
    s['qa-service']=service('sirius-mm-qa-service:latest',build=str(src/'qa-service'),profiles=['gpu'],command=['uvicorn','app:app','--host','0.0.0.0','--port','18081'],environment=dict(common,VLLM_BASE_URL='http://vllm:8000',VLLM_API_KEY=secret['vllm'],MDS_QA_RUNTIME_PROFILE='standard',SEARCH_SERVICE_BASE_URL='http://search-service:18080',QA_ATTACHMENT_LABEL_BASE_URL='http://evidence-worker:18083',QA_ATTACHMENT_LABEL_TOKEN=secret['labels'],QA_EVIDENCE_TRACE_DIR='/traces'),volumes=[volume('qa-traces','/traces')],depends_on=['sirius','vllm','evidence-worker'],healthcheck=health(18081))
    private_json(CONFIG,{'name':'mds-local','services':s,'volumes':{'sirius-evidence-cpu-queue':{'name':'sirius-evidence-cpu-queue'}}})
    print('已生成私有配置。默认仅启动 CPU 业务服务；GPU 需显式启用。')


def bootstrap():
    secret=json.loads((STATE/'secrets.json').read_text())
    db=compose('ps','-q','db',capture=True).stdout.strip()
    if not db: raise RuntimeError('请先启动数据库及后端并等待迁移完成。')
    # Use the DB container network namespace: this maintenance JVM only accepts loopback DBs.
    env=dict(os.environ,SPRING_DATASOURCE_URL='jdbc:postgresql://127.0.0.1:5432/siriusdb',SPRING_DATASOURCE_USERNAME='sirius',SPRING_DATASOURCE_PASSWORD=secret['db'],MDS_INSTANCE_ID=secret['instance'],MDS_MAINTENANCE_CONTEXT='local-container',USER=getpass.getuser())
    command=['docker','run','--rm','-i','--network','container:'+db]
    for key in ('SPRING_DATASOURCE_URL','SPRING_DATASOURCE_USERNAME','SPRING_DATASOURCE_PASSWORD','MDS_INSTANCE_ID','MDS_MAINTENANCE_CONTEXT','USER'): command+=['-e',key]
    command+=['--entrypoint','java','sirius-backend:latest','-Dloader.main=com.fwdrobo.sirius.security.AdministratorMaintenanceMain','-cp','/app/sirius-backend.jar','org.springframework.boot.loader.launch.PropertiesLauncher']
    base={'instanceId':secret['instance'],'targetDatabase':'siriusdb'}
    def invoke(payload):
        p=subprocess.run(command,input=json.dumps(payload),env=env,text=True,capture_output=True)
        lines=[line for line in (p.stdout+p.stderr).splitlines() if line.startswith('{')]
        if not lines: raise RuntimeError('初始化工具未返回结果，请检查镜像和数据库状态。')
        result=json.loads(lines[-1]);print(json.dumps(result,ensure_ascii=False))
        if p.returncode: raise RuntimeError('受控管理员初始化未完成。')
        return result
    state=invoke(dict(base,action='Inspect'))
    if state.get('initialized'): return
    name=input('初始管理员用户名：').strip()
    password=getpass.getpass('新密码：')
    if password!=getpass.getpass('再次输入：'): raise RuntimeError('密码不一致。')
    invoke(dict(base,action='Initialize',username=name,password=password,confirm=True,reasonCode='LOCAL_FIRST_ADMIN_INITIALIZATION'))


def quality_workers():
    children={}
    tokenroot=STATE/'quality-tokens';tokenroot.mkdir(exist_ok=True,mode=0o700)
    try:
        while True:
            command=['docker','compose','-f',str(CONFIG),'exec','-T','sirius','java','-Dloader.main=com.fwdrobo.sirius.security.QualityWorkerCredentialMain','-cp','/app/sirius-backend.jar','org.springframework.boot.loader.launch.PropertiesLauncher']
            result=run(command,input='{"action":"IssueQualityWorkers"}',text=True,capture_output=True)
            workers=json.loads(result.stdout)['workers'];selected=set()
            for w in workers:
                sid=str(uuid.UUID(w['serviceSubjectId']));selected.add(sid)
                directory=tokenroot/sid;directory.mkdir(exist_ok=True,mode=0o700)
                temp=directory/'token.new';temp.write_text(w['token']);temp.chmod(0o600);temp.replace(directory/'token')
                name='mds-local-quality-'+sid
                if sid not in children:
                    run(['docker','run','-d','--rm','--name',name,'--network','mds-local_default','--label','mds.portable.quality=true','-e','DS_QUALITY_TOKEN_FILE=/credential/token','-e','BACKEND_BASE_URL=http://sirius:8888','-e','PYTHONPATH=/app','-v',str(directory)+':/credential:ro','-v',str(ROOT/'mdsPlatform/services/business-worker')+':/business-worker:ro','sirius-mm-index-builder:latest','python','/business-worker/worker.py'],capture_output=True)
                    children[sid]=name
            for sid in set(children)-selected: run(['docker','stop',children.pop(sid)],capture_output=True)
            time.sleep(45)
    finally:
        for name in children.values(): subprocess.run(['docker','stop',name],capture_output=True)
        for file in tokenroot.glob('*/token'): file.unlink()


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['init','build','up','status','stop','admin','quality'])
    p.add_argument('--gpu',action='store_true');p.add_argument('--model-dir',type=Path,default=ROOT/'models/qa')
    p.add_argument('--vllm-image',default='vllm/vllm-openai:v0.17.0')
    a=p.parse_args()
    if a.action=='init': initialize(a.model_dir,a.vllm_image);return
    if not CONFIG.is_file(): p.error('先运行 init。')
    if a.action=='build':
        run(['mvn','-f',str(ROOT/'mdsPlatform/services/backend/pom.xml'),'package','-DskipTests'])
        from verify_jar import verify
        verify(ROOT/'mdsPlatform/services/backend/target/sirius-backend-1.0-SNAPSHOT.jar',ROOT/'mdsPlatform/services/qa-service/qa-capabilities.json')
        compose('--profile','gpu','build');return
    if a.action=='admin': bootstrap();return
    if a.action=='quality': quality_workers();return
    if a.action=='up':
        if a.gpu:
            config=json.loads(CONFIG.read_text())
            model=Path(config['services']['vllm']['volumes'][0].rsplit(':/models/qa:ro',1)[0])
            if not (model/'config.json').is_file() or not list(model.glob('*.safetensors')):
                raise RuntimeError('完整模型尚未准备；不会用空模型目录启动GPU服务。')
        compose(*(['--profile','gpu'] if a.gpu else []),'up','-d');return
    if a.action=='status': compose('--profile','gpu','ps');return
    compose('--profile','gpu','stop')


if __name__=='__main__':
    try: main()
    except KeyboardInterrupt: pass
