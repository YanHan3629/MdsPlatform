# HPC 部署与运维

全新安装使用 [通用 HPC 启动说明](../portable/通用HPC启动说明.md)；本地 Docker 安装使用 [本地启动说明](../portable/本地启动说明.md)。`portable` 是新安装入口，`hpc` 保留其共用运行器及现有实例的维护工具。

| 使用场景 | 入口 |
| --- | --- |
| 已有固定交付实例 | [交付版使用说明](./交付版使用说明.md)、`delivery.ps1` |
| 原 HPC 实例启停与隧道 | [使用说明](./使用说明.md)、`session.ps1`、`session_control.py` |
| 独立候选 | [目标06候选使用说明](./目标06候选使用说明.md)、[目标07候选使用说明](./目标07候选使用说明.md) |
| 管理员初始化、恢复和企业权限 | [账号与权限操作说明](./账号与权限操作说明.md)、`accounts*`、`identity_maintenance_binding.py` |
| 服务与后台任务运行 | `serve.py`、`run_platform.sh`、`runtime_cli.py`、`slurm_exec.py` |
| 更新、回退和运行版本核验 | [运行绑定与发布核验](./运行绑定与发布核验.md)、`runtime_source_binding.py` |
| 开发环境交接 | [CODEX_HANDOFF.md](./CODEX_HANDOFF.md) |

交付版本清单、问答使用示例以及身份审阅、授权和任务输入输出协议仍供相应实例使用。候选文档不代表正式实例已经切换。

## 目录维护范围

2026-12-03 清理了首次迁移使用的旧镜像导出、快照采集与打包、传输清单、上传、固定路径镜像转换及 CPU/GPU 探测脚本；这些操作不参与当前正常启动。重复的账号操作说明已合并。

旧工具如需追溯，可在清理前提交 `e52d4e908cedb94ed15de03aec7debbb07ef0f99` 中读取。不要用历史迁移工具覆盖正在演进的数据库、对象或候选环境。

## Platform constraints

The platform administrator confirmed that Docker is unsupported and Singularity
is the supported alternative. Never start Docker, use sudo, or run application
workloads on a login node. Prepare archives locally; perform SIF conversion and
execution in finite Slurm jobs. Do not reserve an idle GPU while transferring data.

## Execution adapter

`slurm_exec.py` starts a Singularity payload as a step inside the current Slurm
allocation. `runtime_cli.py` implements the backend's run/inspect/events/logs/
stop/rm command contract. Unknown options fail; registry image pulls are not
permitted during execution. Register local SIF paths in `MDS_IMAGE_MANIFEST`.
Set `MDS_RUNTIME_STATE` to a private persistent audit directory and
`MDS_EVIDENCE_LOCK_DIR` to the shared evidence lock directory.

The intended backend configuration is `APP_DOCKER_BINARY` pointing to the
executable `runtime_cli.py`, with Java 17 running on the host inside the Slurm
allocation. The Docker configuration remains the default locally. The platform's
default Java 11 is insufficient; private Temurin 17.0.21 has now been installed
and tested in the project directory. `serve.py` supplies the adapter configuration
to the backend. A real application index build completed in job 3193736;
job 3193742 completed quality-gated product publication, consumer authorization,
actual receiver delivery, signed receipt retrieval and byte-for-byte package checks.

CPU and memory ceilings are enforced by Slurm steps. Process limits use a hard
RLIMIT_NPROC ceiling inherited by the payload; this counts the real Linux UID's
processes across jobs and is stricter than a per-container PID limit. Jobs asking
for no swap are rejected on a node with active swap. GPU execution requires
Slurm-assigned visible devices. No resource option is silently discarded.

Lifecycle operations currently retain working directories and state for audit.
Historical task recovery across allocations has a local regression check and
still requires integration validation. Retention cleanup is not automatic.

## 镜像准备与历史备份恢复

新安装按 [通用 HPC 启动说明](../portable/通用HPC启动说明.md) 导出镜像并在有限 CPU 作业内转换 SIF，使用 `deploy/portable/export_images.py` 生成镜像身份清单。传输后核对实际大小与 SHA-256，保留旧运行版本；不能以同名文件存在或大小相同认定新版本已经生效。

`prepare_bundle.py`、`prepare_bundle.sh` 和 `verify_archive.py` 仅保留给历史迁移归档的校验与解包，不参与新安装。它们需要原有的归档及 `bundle-checksums.json`，固定使用当前 HPC 账号下的 `packages/mds-platform`、`apps/mds-platform/source` 和 `backup/mds-platform/snapshot-01`。已有目录标记不匹配会拒绝继续；不得删除标记强行覆盖。恢复须事先核对目标、保留当前数据，并在有限 CPU Slurm 作业内执行。

## Finite service sessions

`run_platform.sh --snapshot /share/home/u08162/backup/mds-platform/snapshot-01`
must run inside a single-node Slurm allocation. `--storage-only` restores and
checks storage, then exits; `--cpu-only` skips model/QA startup. Normal mode
requires an allocated GPU. `--duration` limits the ready session to 1–7200 seconds
(default 1800); always also set a Slurm wall-time limit, covering startup and
shutdown. Keep queue deadlines separate from allocated runtime limits.

Persistent data is under `~/data/mds-platform/`; a deployment lock prevents two
sessions opening the same database. Service logs live under `runs/JOB_ID`.
Exit stops project child processes, requests dynamic task cancellation and
retains data. Startup failure also runs cleanup. SSH disconnection does not
cancel an sbatch job: cancel an unwanted test explicitly with `scancel JOB_ID`.

Backend and storage listen on loopback. Access requires a tunnel terminating on
the allocated compute node; forwarding to the login node's localhost will not
reach these services. A user-facing tunnel/start/stop workflow is provided by
`session.ps1` and `session_control.py`. The real login,
upload, snapshot publication, index build, product publication and delivery smoke
tests have passed. Model and document QA integration have also run on an L40.
The overall Slurm allocation bounds the service stack; per-service Compose
limits have not all been reproduced. Dynamic index tasks use dedicated Slurm
steps and the stricter UID-wide process limit described above.

## Native-host configuration differences

The backend exposes `app.job-script-path` (environment `APP_JOB_SCRIPT_PATH`),
defaulting to the original Docker path. Copy the original LF `command.sh` to
`~/apps/mds-platform/command.sh`. The HPC launcher selects this path.
`DS_RECEIVER_BIND` and `EVIDENCE_BIND_HOST` allow loopback-only listeners on
shared nodes; Docker defaults remain unchanged. Stage the updated evidence
worker as `~/apps/mds-platform/evidence-worker.py` and rebuild the backend JAR.

MinIO uses `127.0.0.1:19000` both internally and in generated public URLs so
the same signed URL works through the local port 19000 tunnel. Backend 8888 is
forwarded to local 18888, preserving local Docker's existing ports.

Singularity environment files use shell-safe quoting even with `--no-eval`;
see the [SingularityCE 4.2 environment documentation](https://docs.sylabs.io/guides/4.2/user-guide/environment_and_metadata.html).
Dynamic tasks bind private persistent `/root` and `/tmp` directories instead of
relying on the small Singularity session filesystem. Index inputs still go
through the original scoped-token, pagination and SHA-256 verification.

## Task filesystem and process isolation

The candidate execution adapter requires --containall, private IPC, and
--no-mount cwd,home,hostfs,bind-paths. The initial working directory is /tmp.
Each task receives its own /root and /tmp bind directories. Only explicitly
registered read-only input or lock mounts may be added by trusted runtime code.
Host PID visibility, host IPC, privileged execution, arbitrary host mounts, and
implicit host working-directory mounts are not supported. Requests for host IPC
fail before a task is created, including GPU tasks.

Both runtime_cli.py and slurm_exec.py must come from the same verified
candidate source. Switching only the JAR does not update these helpers. Stage
and verify both helper hashes before the controlled deployment switch, retain
the previous helper pair for rollback, and run no task across that switch.

Network access uses the allocated host network so workers can reach the
authenticated backend on loopback. This isolation does not replace per-request
business authorization or grant validation. Do not put unrestricted service
credentials in an untrusted task environment. The adapter runs under the HPC
account and does not certify a production multi-tenant OS security boundary.

## Enterprise identity and administrator maintenance

The feature-04 candidate separates operation capabilities, protected management
qualifications and complete current resource grants. See
[账号与权限操作说明](./账号与权限操作说明.md) for CPU administrator initialization,
target discovery, legacy upgrade, credential recovery, reviewed views and rollback.

Deploy identity_maintenance_binding.py with serve.py and the accounts helpers.
The launcher binds its current job, instance, database, Java and JAR hash before
backend startup. Its private database environment is removed on normal exit and
startup failure. The stable non-secret instance identifier survives sessions.

Historical migration results do not certify the current candidate or a
completed cutover. Validate actual source/SIF bindings, the identity matrix,
browser behavior and model-input evidence before formal deployment.


当前账号与受控视图候选采用经审核的运行绑定清单。首次部署、更新和回退前请按[运行绑定与发布核验](./运行绑定与发布核验.md)准备并验证 `runtime-bindings.json`；Start 不会自动安装新代码。
