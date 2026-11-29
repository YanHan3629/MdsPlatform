#!/usr/bin/env python3
"""Reproduce enterprise sample datasets from the original synthetic 4.0.2 corpus."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import uuid

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'mdsPlatform/services/business-worker'))
from scope_ownership import Corpus,sha256
from enterprise_view import Builder,RULE_VERSION


def dump(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


class SampleBuilder(Builder):
    def source_metadata(self,path,item):
        value=super().source_metadata(path,item)
        # Source catalogs use both a stage string and a list of stage labels.
        if isinstance(value.get('business_stage'),list):
            value['business_stage']='、'.join(value['business_stage'])
        return value


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    a=p.parse_args();source=a.source.resolve(strict=True);out=a.output.resolve()
    if out.exists():raise ValueError('输出目录已存在，不覆盖已发布样例。')
    assets=json.loads((source/'catalog/assets.json').read_text(encoding='utf-8'))
    for item in assets:
        path=(source/item['path']).resolve(strict=True)
        if source not in path.parents or sha256(path)!=item['sha256'] or path.stat().st_size!=item['bytes']:
            raise ValueError('源资产摘要或大小不匹配：'+item['path'])
    namespace=uuid.uuid5(uuid.NAMESPACE_URL,'mds-synthetic-appliance-4.0.2')
    with tempfile.TemporaryDirectory() as tmp:
        cache=Path(tmp)/'cache';cache.mkdir();files=[]
        for path in sorted(source.rglob('*')):
            if not path.is_file() or path.relative_to(source).parts[0] not in {'corpus','catalog'}:continue
            name=path.relative_to(source).as_posix();fid=str(uuid.uuid5(namespace,name))
            shutil.copyfile(path,cache/fid)
            files.append({'file_id':fid,'logical_path':name,'sha256':sha256(path),'size_bytes':path.stat().st_size})
        manifest=Path(tmp)/'manifest.json'
        dump(manifest,{'datasetId':str(namespace),'version':{'version_id':str(uuid.uuid5(namespace,'version')),'raw_commit_id':str(uuid.uuid5(namespace,'raw')),'raw_file_count':len(files)},'inventoryFileCount':len(files),'files':files})
        corpus=Corpus(manifest,cache)
        out.mkdir(parents=True)
        # Keep all original facts, including cross-company material that cannot be
        # assigned safely to one enterprise. This is a reference archive, not an ACL grant.
        shutil.copytree(source,out/'reference-original')
        results=[];assigned=collections.defaultdict(list)
        for enterprise,company in sorted(corpus.companies.items()):
            grants={}
            for item in assets:
                if Path(item['path']).suffix.lower() not in {'.pdf','.txt','.png','.jpg','.jpeg','.svg','.obj','.step','.stp'}:continue
                records=sorted({m.get('record_id') for m in item.get('record_metadata',[]) if m.get('record_id')})
                if not records or any(enterprise not in corpus.record_owner(record) for record in records):continue
                # This is a sample packaging decision, never a live platform permission.
                grants[item['path']]={'enterprise_id':enterprise,'source_sha256':item['sha256'],'review_state':'PENDING_PUBLICATION_REVIEW','request_sha256':hashlib.sha256((enterprise+item['sha256']).encode()).hexdigest(),'record_ids':records}
            work=Path(tmp)/enterprise
            builder=SampleBuilder(corpus,enterprise,work,uuid.uuid5(namespace,enterprise),grants,review_pending=True)
            result=builder.run()
            if builder.pending:raise ValueError('存在未解析的公式或结构：'+json.dumps(builder.pending,ensure_ascii=False))
            target=out/'enterprises'/enterprise
            shutil.copytree(work/'public',target)
            stages=set()
            for asset in builder.assets:
                for stage in asset.get('business_stages',[]):stages.update(stage.split('、'))
            provenance=[]
            for item in builder.provenance:
                assigned[item['sourcePath']].append(enterprise)
                provenance.append({k:v for k,v in item.items() if k not in {'requestSha256','reviewReceiptId'}})
            dump(out/'provenance'/(enterprise+'.json'),{'enterpriseId':enterprise,'ruleVersion':RULE_VERSION,'files':provenance})
            row={'enterpriseId':enterprise,'name':company['name'],'role':company['role'],'businessStages':sorted(stages),'path':target.relative_to(out).as_posix(),'businessFiles':len(builder.assets),'formats':result['formats']}
            results.append(row)
        missing=[{'path':item['path'],'sha256':item['sha256'],'reason':'不能由现有规则完整判定企业责任；保留原件，跨企业协作须另行授权。'} for item in assets if item['path'] not in assigned]
        dump(out/'enterprise-index.json',{'sourceVersion':'4.0.2','synthetic':True,'sourceCatalogSha256':sha256(source/'catalog/assets.json'),'enterprises':results})
        dump(out/'cross-enterprise-review.json',missing)
        dump(out/'source-coverage.json',[{'sourcePath':item['path'],'sourceSha256':item['sha256'],'originalPath':'reference-original/'+item['path'],'derivedFor':sorted(set(assigned[item['path']]))} for item in assets])
        dump(out/'checksums.json',[{'path':path.relative_to(out).as_posix(),'bytes':path.stat().st_size,'sha256':sha256(path)} for path in sorted(out.rglob('*')) if path.is_file()])
        print(json.dumps({'enterprises':len(results),'sourceAssets':len(assets),'derivedBusinessFiles':sum(x['businessFiles'] for x in results),'unassignedSourceAssets':len(missing)},ensure_ascii=False))


if __name__=='__main__':main()
