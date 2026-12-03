# 从 GitHub 安装：通用 HPC 版本

本说明面向提供 **Slurm + Singularity／Apptainer + NVIDIA GPU** 的Linux x86_64算力平台，不使用任何学校的账号、IP、项目账户、模块名或分区名。PBS、LSF、Kubernetes平台需要另写调度适配，不能将本文的Slurm命令直接照搬。

当前安装和启停入口为 `deploy/portable/hpc.py`。`deploy/hpc` 提供本入口依赖的服务、任务、账号维护及运行绑定工具。`session.ps1` 等兼容控制文件仍被 V2/V3 绑定清单要求保留，含原平台默认参数，不作为通用安装入口。旧固定交付、历史候选和首次迁移资料已从当前目录移除。

## 1. 向平台管理员确认参数

| 参数 | 含义和示例；均需换成实际值 |
| --- | --- |
| 登录地址、端口、用户 | `login.example.org`、`22`、`alice`；是否需要VPN／堡垒机 |
| CPU／GPU分区 | `cpu`、`gpu80`；不是硬编码为amd、A800 |
| Slurm account／QoS | 可为空；若平台要求，填写管理员分配的值 |
| GPU申请语法 | 如 `gpu:1` 或 `gpu:a800:1`，以平台为准 |
| 容器运行器 | 平台模块加载后可用的 `apptainer` 或 `singularity`，需支持现有隔离参数 |
| Java与Python | Java17完整安装目录、Python3.10+；登录节点和计算节点都能访问 |
| 持久工作区 | 绝对路径、当前用户所有、0700、无空格，例如 `/project/alice/mds-instance` |
| 网络策略 | 计算节点是否可通过SSH直达／ProxyJump，是否只能使用平台提供的端口转发 |

CPU会话默认7核／24GiB；标准GPU会话默认单卡／7核／96GiB，应用60分钟、调度额外预留15分钟启动和退出时间。本入口沿用已存在的A800／L40模型档位，`--gpu-type` 是软件档位而非平台分区名。其他GPU需先验证FP8、驱动、vLLM及内存，不能只改GPU名称便声称支持。队列CPU配额不同应调整提交脚本并核对任务资源，不绕过调度器。

登录节点仅用于连接、提交、查询和轻量配置。模型下载按平台要求在传输节点／联网准备机进行；构建SIF、模型哈希、安装、数据库、应用、索引和推理在计算作业内执行。平台不允许Docker时不得自行启动Docker daemon。

## 2. 在联网准备机克隆、构建和导出

准备机可以是普通Linux工作站或Windows的WSL，**不需要GPU即可构建CPU业务镜像**；运行问答才需要GPU。按[本地说明](./本地启动说明.md)安装Git、Python、Java17、Maven、Docker及Compose，然后：

```bash
GIT_LFS_SKIP_SMUDGE=1 git clone https://github.com/YanHan3629/MdsPlatform.git
cd MdsPlatform
git switch master
git rev-parse HEAD
python3 -m venv .venv
source .venv/bin/activate
pip install huggingface_hub modelscope
python deploy/portable/models.py clip
python deploy/portable/models.py qa --destination "$PWD/models/qa"
python deploy/portable/local.py init --model-dir "$PWD/models/qa"
python deploy/portable/local.py build
python deploy/portable/export_images.py "$PWD/data/hpc-images"
```

此处只借用本地构建工具，**无需启动本地服务或初始化本地管理员**。生成的本地私有配置不上传HPC；HPC安装器会为全新实例生成自己的密钥。

导出产生8个镜像归档及 `image-identities.json`：postgres、minio、mc、redis、index、search、qa、vllm。旧导出脚本遗漏Redis，新入口已包含。镜像标签只是下载入口，导出记录实际Docker镜像ID，后续记录实际SIF摘要；应保存发布清单，不依赖可变化的latest标签重现部署。

把以下内容通过平台批准的SFTP／rsync／SCP传输到自己的准备目录：

- 当前源码，包括 `deploy/`、完整 `mdsPlatform/services/`，但不含个人 `.env`、data、报告及测试凭据。
- 已构建 `mdsPlatform/services/backend/target/sirius-backend-1.0-SNAPSHOT.jar`。
- CLIP实际权重已包含在索引／搜索镜像中；源码目录中的模型文件可以一并保留。
- 8份镜像归档及身份清单。
- `models/qa/` 完整目录及同级 `models/qa.json`；保持真实文件，不留下指向准备机缓存的符号链接。
- Linux x86_64 Java17发行包，或者使用平台管理员提供的Java17目录。Windows的Java安装不能直接上传到Linux运行。

示例仅演示传输语法：

```bash
ssh -p 22 alice@login.example.org
# 核对服务器主机密钥，创建自己的准备目录后退出。
scp -P 22 data/hpc-images/*.tar data/hpc-images/image-identities.json \
  alice@login.example.org:/project/alice/mds-staging/images/
```

大文件优先使用可续传工具。先按平台渠道确认SSH主机密钥；不要关闭StrictHostKeyChecking。模型仓库、revision与FP8清单必须和该源码中的 `qa-capabilities.json` 一致，不使用原开发者的数据快照或凭据。

## 3. 在有限 CPU 作业内转换镜像并安装

以下命令在HPC登录会话执行；替换所有示例路径及分区。选择有足够临时盘、内存和允许容器转换的CPU队列：

```bash
salloc --partition=cpu --nodes=1 --ntasks=1 --cpus-per-task=7 --mem=24G --time=01:30:00
# 平台需要时在上一行追加 --account=你的项目 --qos=你的QoS
srun --pty bash
# 按平台文档加载容器、Python、Java模块；没有模块时使用已安装命令。
command -v apptainer
python3 --version
java -version

cd /project/alice/mds-staging/images
mkdir -p ../sif
for name in postgres minio mc redis index search qa vllm; do
  apptainer build "../sif/$name.sif" "docker-archive://$PWD/$name.tar"
done
cp image-identities.json ../sif/
sha256sum ../sif/*.sif
```

Singularity平台将转换命令的 `apptainer` 改为 `singularity`。转换不是Docker运行；是否允许fakeroot／user namespace及临时目录配额以平台规则为准。任一失败先处理，不能创建空SIF或伪造校验标记。

保持在同一个CPU分配内，进入上传的源码目录：

```bash
cd /project/alice/mds-staging/MdsPlatform
python3 deploy/portable/hpc.py install \
  --workspace /project/alice/mds-instance \
  --packages /project/alice/mds-staging/sif \
  --model /project/alice/mds-staging/models/qa \
  --java /project/alice/software/jdk-17 \
  --runtime apptainer \
  --cpu-partition cpu --gpu-partition gpu80 \
  --gres gpu:1 --gpu-type A800
# 有要求时追加 --account YOUR_ACCOUNT --qos YOUR_QOS
```

`--workspace`必须尚不存在。安装器创建私有应用、存储及配置目录，复制源码、JAR、Java和SIF，生成随机密钥，将实际分区、GPU申请语法写入独立平台配置，验证模型及完整运行绑定。模型仍引用 `--model` 的真实路径，安装后不能删除该目录；其权限及配额也应受控。

安装器不恢复原系统数据库，新实例由首次启动时的Flyway迁移建立表结构。`.verified`在这里标明新建安装来源，真正的代码／镜像／模型完整性仍由 `runtime-bindings.json` 逐项校验，不能手工touch文件绕过校验。

安装失败保留目录和错误，先诊断。不要对已有实例强行重跑install；可选新的空目录重新准备。成功后退出计算shell及allocation，并用 `squeue -u "$USER"` 确认安装作业已结束。

## 4. 启动 CPU 会话与初始化管理员

回到登录节点，仍在源码目录执行：

```bash
python3 deploy/portable/hpc.py status --workspace /project/alice/mds-instance
python3 deploy/portable/hpc.py start --workspace /project/alice/mds-instance --minutes 60
```

记录返回的真实作业号，例如12345。`PENDING`表示排队，不重复提交。查询：

```bash
squeue -j 12345 -o '%.18i %.10T %.30N'
tail -n 60 /project/alice/mds-instance/apps/mds-platform/session-12345.log
cat /project/alice/mds-instance/data/mds-platform/runs/12345/ready.json
```

ready.json尚不存在时继续等待并检查日志，不因队列RUNNING就认为应用就绪。不要打印 `*.env`、secrets.json或identity-maintenance-environment.json排障。

就绪后，用现有SSH受控维护工具创建管理员。先取得当前CPU作业的实例与数据库标识：

```bash
python3 /project/alice/mds-instance/apps/mds-platform/identity_maintenance_binding.py \
  --describe-job 12345 --workspace-root /project/alice/mds-instance
```

维护工具使用非交互SSH，因此客户端需要平台允许的密钥／SSH agent认证。先按平台渠道核对主机密钥，再以工具使用的主机别名建立并验证连接：

```bash
ssh -p 22 -o 'HostKeyAlias=[login.example.org]:22' alice@login.example.org
# 核对指纹后退出，再确认无需交互输入登录密码：
ssh -p 22 -o BatchMode=yes -o StrictHostKeyChecking=yes \
  -o 'HostKeyAlias=[login.example.org]:22' alice@login.example.org true
```

若平台只允许交互式MFA且没有可用于此操作的受控会话，应先由平台管理员提供获准的认证方式；不能关闭主机密钥校验或将密码写进脚本。SSH认证凭据与随后创建的数据空间管理员密码是两套独立凭据。

在自己的客户端源码目录执行（实例ID填写上一步真实结果）：

```bash
python3 deploy/hpc/accounts.py --action BootstrapAdmin \
  --job-id 12345 --server login.example.org --port 22 --user alice \
  --workspace-root /project/alice/mds-instance \
  --remote-root /project/alice/mds-instance/apps/mds-platform \
  --instance 实际instanceId --database siriusdb
```

工具先检查当前用户拥有的运行中无GPU作业、私有绑定、JAR和目标库，再交互输入用户名及两次密码。没有固定管理员凭据；重复初始化不重置账号。管理资格不自动产生全部业务数据权限，后续企业、账号、上传及资源授权按本地说明第5节操作。可使用仓库附带的[28家企业划分包](../../sample-datasets/appliance-4.0.2/README.md)，从浏览器电脑按企业分别上传，不需要复制原开发者的数据库。

## 5. 浏览器连接

所有HPC应用端口绑定计算节点回环地址。不要把计算节点IP直接写进浏览器，也不要把数据库端口开放到公网。

如果平台允许客户端通过登录节点SSH到计算节点，在客户端另开终端：

```bash
# compute123 替换为 squeue 中本次实际分配的节点；SSH端口以平台规则为准。
ssh -N -o ExitOnForwardFailure=yes \
  -J alice@login.example.org:22 \
  -L 18888:127.0.0.1:8888 -L 19000:127.0.0.1:19000 \
  alice@compute123
```

保持窗口打开，访问 **http://127.0.0.1:18888/data-space/index.html**。19000仅在需要经客户端使用相应MinIO签名地址时转发，主机名及端口须与签名一致。平台不允许计算节点SSH时，应使用平台提供的作业内端口转发功能；只连接登录节点并转发其127.0.0.1无法访问计算节点应用。不要自行起未获允许的SSH服务。

企业数据、模型权重不需要复制到浏览器电脑。应用终止后隧道也会不可用；关闭隧道不会停止Slurm计费。

## 6. 启动 GPU 问答

初始化管理员后先停止CPU应用作业并确认终态，再启动同一实例GPU会话：

```bash
python3 deploy/portable/hpc.py stop --workspace /project/alice/mds-instance --job 12345
sacct -j 12345 --format=JobID,State,ExitCode
python3 deploy/portable/hpc.py start --workspace /project/alice/mds-instance --gpu --minutes 60
```

使用新作业号及新节点重建隧道，等模型预热完成和新的ready.json。实际标准配置为Qwen能力清单指定的27B FP8模型、32768上下文、8192用户token、4096默认输出／8192最高输出、最多8个范围／8张图片、串行生成。平台没有对应GPU或显存不足时据实调整部署方案，不能用mock或0.8B模型声称完成完整问答。

首次全新安装必须实际验证：登录封面、管理员创建、企业权限、上传→发布→索引、自动内容图、双数据集检索、有来源问答、图片依据、无权拒绝、低相关拒答和停止重启后的数据保留。原HPC实例的历史通过不等于新平台已通过。

## 7. 日常停止与重启

```bash
python3 deploy/portable/hpc.py status --workspace /project/alice/mds-instance
python3 deploy/portable/hpc.py stop --workspace /project/alice/mds-instance --job 本次作业号
squeue -j 本次作业号
sacct -j 本次作业号 --format=JobID,State,ExitCode
```

只停止本实例属于自己的明确作业，不用 `scancel -u` 停所有任务。队列中已消失且sacct有终态才算释放。数据在持久工作区保留，下次只运行start，不运行install。默认最长应用会话120分钟，持续提供生产服务需平台批准的服务托管方式，不能擅自长期占卡。

## 8. 更新、回退和排障

- **拉取Git不自动更新已安装副本。** 备份数据库、对象、账号授权、回执及私有密钥，重新构建工件；在维护窗口为新源码和配置生成新运行绑定，再验证后切换。保留旧工件和清单，数据库迁移另行核验。
- `runtime binding mismatch`：实际文件被改动或缺失，核对版本并生成经过审核的新清单，不修改清单字段去掩盖问题。
- 分区、QoS或账户拒绝：核对 `apps/mds-platform/portable-site.json` 与平台分配；启动器用独立参数核对实际GPU分区。不要修改 `qa-capabilities.json` 的内容或排版；它与JAR和问答服务必须逐字节相同。
- `Required loopback port unavailable`：同节点有端口冲突，选择平台允许的独占节点／重新分配，不杀其他用户进程。
- 模型仓库不可下载、GPU OOM、驱动不兼容：保留实际错误，检查模型身份、SIF依赖与硬件；不因READY标记存在而忽略模型未加载。
- SSH可登录但网页打不开：核对本次计算节点、隧道目标、端口及作业状态；不要关闭主机密钥校验。
- 初始数据为空：正常；从自己的获授权数据开始上传。不要索取或复用原作者的测试账号、数据库、模型缓存凭据。

调度与镜像行为参考 [Slurm sbatch官方说明](https://slurm.schedmd.com/sbatch.html)、[Apptainer OCI镜像说明](https://apptainer.org/docs/user/latest/docker_and_oci.html)。本项目通用入口仍需在目标平台完成首次适配验收。

## 9. 本次交付的验证范围

2026-11-29，使用本通用入口在同济HPC的独立新建工作区完成了实际验证；说明中的示例参数仍面向通用Slurm平台。

- CPU：全新空库、首次管理员创建、两家企业账号激活、各自完整示例包上传和发布、索引就绪、检索及跨企业越权拒绝。
- 浏览器：未登录深链接进入独立登录封面，登录后仅见获权数据集，内容图片实际加载，页面无未捕获异常。
- A800：能力配置和实际模型身份一致，真实模型回答订单数量与交期、供应批到货时间与数量；逐项核对原始CSV、Excel与JSONL。Excel未声明时区、数量未声明单位等缺项保留在回答中。
- 低相关问题：资料不支持的火星温度问题返回无足够证据，零引用，没有强行生成数据结论。
- 重启与结束：原管理员可再次登录，两份索引仍有效；停止后确认没有本实例活动作业。

这属于新安装和代表性问答验证，不代表所有业务问题或所有集群均已验证。问答界面的“模型解释／语义尚未认证”是自动校验范围的标识；上述两条业务答案另经人工对照原始记录核验，不据此移除其他回答的该标识。

本次复用了已核验的SIF和固定版本模型权重，未重新执行全部Docker镜像构建、导出、SIF转换及模型下载；这些准备步骤需在部署者自己的环境确认。本地Docker实机启动按本次任务约定未验证。测试脚本、日志、账号凭据及运行状态均不随GitHub交付。
