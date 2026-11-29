# 产业链数据空间平台

面向多企业的数据管理、内容预览、多模态检索、问答与受控交付平台。前端由 Java 后端统一提供。当前问答模型身份及预算以 `mdsPlatform/services/qa-service/qa-capabilities.json` 为准。

## 从 GitHub 安装

| 部署方式 | 完整操作说明 | 启动工具 |
| --- | --- | --- |
| 本地 Linux／Windows WSL2 + Docker | [本地启动说明](deploy/portable/本地启动说明.md) | `python deploy/portable/local.py` |
| 通用 Slurm + Singularity／Apptainer HPC | [通用 HPC 启动说明](deploy/portable/通用HPC启动说明.md) | `python3 deploy/portable/hpc.py` |

两份说明覆盖克隆、设备与软件、模型准备、构建、首次安装、管理员初始化、数据上传与授权、浏览器访问、日常启停、备份和排障。通用 HPC 入口不包含原平台的账户、IP、QoS或分区名称，需要部署者填写所在平台参数。

GitHub仓库附带[按企业划分的模拟示例数据集](sample-datasets/appliance-4.0.2/README.md)，示例包不包含已有账号、密码、模型权重或部署状态。新安装是独立空库，示例数据需按企业分别导入；初始管理员由部署者通过受控交互工具创建，没有公共默认账号密码。平台管理员不自动拥有全部业务数据权限。

仅CPU模式可以提供数据管理、预览、索引和检索；完整问答需要兼容GPU及能力清单指定的模型。当前配置为27B FP8、标准上下文32768 token、用户8192 token、输出默认4096／上限8192 token、最多8个数据集与8张图片。字符上限与token上限分别检查，不能用旧4GB显存配置代表当前完整版本。

**历史根目录 `start-all.ps1`、`compose.yml` 仍是旧模型配置，不用于新安装。** 新入口使用独立私有配置与存储，不自动切换或覆盖已有实例。新增通用启动支持应在目标环境完成首次部署验证；原实例的验收记录不等于其他硬件和集群已验证。

## 日常使用

1. 先在独立登录封面验证身份，再进入获授权的模块。
2. 总览驾驶舱提供数据集上传、发布、索引、授权视图导出和每集一行的内容图片预览。企业业务节点支持多选筛选。
3. 多模态检索和问答都支持最多八个冻结范围；检索条件按实际数据类型生成，问答支持数据空间、附件及组合使用。
4. 来源与各自数据集、版本、索引及授权绑定；完整原件下载和内容预览是不同权限。低相关问题不强行引用资料。
5. 供给、消费申请、合同修订、受控交付、质量检查、账号和权限管理使用真实后端流程。模型解释和工程判断应按实际原始证据核对。

## 技术与源码

- 前端：HTML、CSS、JavaScript，打入后端JAR的 `static/data-space`。
- 后端：Java17、Spring Boot、MyBatis、Flyway。
- 检索／索引／证据：Python、FastAPI、CLIP、BGE、FAISS、OCR及专业格式解析。
- 问答：vLLM和Qwen，模型权重外置，实际身份由能力配置和部署清单核验。
- 存储：PostgreSQL16、MinIO、Redis；数据、凭据、日志不提交Git。

服务细节见 [backend](mdsPlatform/services/backend/README.md)、[index-builder](mdsPlatform/services/index-builder/README.md)、[search-service](mdsPlatform/services/search-service/README.md)、[qa-service](mdsPlatform/services/qa-service/README.md)。

## 已有实例与历史维护资料

下面是已有实例的专用说明，路径和账号约定不适用于新用户的通用安装：

- [目标07候选使用说明](deploy/hpc/目标07候选使用说明.md)
- [目标06候选使用说明](deploy/hpc/目标06候选使用说明.md)
- [固定交付版使用说明](deploy/hpc/交付版使用说明.md)
- [运行绑定与发布核验](deploy/hpc/运行绑定与发布核验.md)
- [账号与权限操作说明](deploy/hpc/账号与权限操作说明.md)
- [原平台开发交接](deploy/hpc/CODEX_HANDOFF.md)

升级前保留数据库、对象、账号授权和旧工件。拉取源码不会自动部署；程序回滚不等于数据库回滚。不要通过删库、改历史迁移、清理模型目录或伪造READY／校验标记解决部署问题。
