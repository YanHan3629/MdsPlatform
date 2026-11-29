#!/usr/bin/env python3
"""Reject a backend artifact whose embedded native index code differs from its manifest."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile


def verify(path,capabilities=None):
    with zipfile.ZipFile(path) as archive:
        root='BOOT-INF/classes/workers/native-index/'
        manifest=json.loads(archive.read(root+'source-manifest.json'))
        if manifest['schema']!='NATIVE_INDEX_SOURCE_CAPSULE_V1':raise ValueError('索引源码清单格式无效。')
        for name,expected in manifest['files'].items():
            if hashlib.sha256(archive.read(root+name)).hexdigest()!=expected:
                raise ValueError('JAR内索引源码与受控清单不一致：'+name)
        for name in ('login.html','index.html','identity-session.js'):
            if not archive.read('BOOT-INF/classes/static/data-space/'+name):raise ValueError('前端资源缺失。')
        if capabilities is not None and archive.read('BOOT-INF/classes/qa-runtime/qa-capabilities.json')!=Path(capabilities).read_bytes():
            raise ValueError('JAR与问答服务的能力配置原始字节不一致，请重新构建同一版本。')
    print('JAR索引源码清单及登录资源核验通过。')


if __name__=='__main__':
    verify(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[2]/'mdsPlatform/services/backend/target/sirius-backend-1.0-SNAPSHOT.jar')
