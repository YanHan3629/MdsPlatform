# 按企业划分的家电产业链示例数据集

版本：4.0.2。这里的企业、合同、订单、测量和图像均为 AI 生成／确定性生成的模拟数据，不是真实企业资料。划分模拟真实业务责任，不能据此声明任何真实法人授权或产品认证。

## 应导入哪些目录

- `enterprises/<企业ID>/`：28个企业独立数据包。每个目录的 `corpus/` 与 `catalog/` 一起作为一个数据集导入；不要把28家企业合并导入一个企业账号。
- `reference-original/`：完整原始参考档案，保留511份业务资产和目录说明，用于追溯与复现。它含跨企业记录，不应直接当作某一企业的私有业务包导入。
- `enterprise-index.json`：企业名称、角色、业务环节、目录和文件数量。
- `provenance/`：逐文件来源摘要、原行／工作表／JSON位置及投影规则；这些是随数据交付的出处清单，不是测试输出。
- `source-coverage.json`：511份原始业务资产的保留位置及派生去向。
- `cross-enterprise-review.json`：83份未能由现有责任规则归入企业包的来源文件。涉及联合合同、混合业务凭证、跨主体测量等，原件完整保留，使用时须另外明确协作参与方与授权范围。
- `checksums.json`：交付文件摘要，校验时按原字节读取，不自动转换换行。

## 划分原则

按显式企业、节点和业务主键确定归属：制造商保留自己的产品、生产与质检；供应商保留对应物料、供应批和加工记录；仓储保留自身节点的出入库与包装；承运商保留自身运次和交接；客户保留自身订单及履约投影；服务商保留自身服务记录。

CSV按行筛选，跨主体交易只给相关方必要字段；JSON/JSONL按业务记录投影；XLSX只重建可见且归属明确的单元格并计算获准范围内公式。PDF、图片和工程模型仅在其全部登记业务记录都支持该企业归属时保留完整原字节。企业被引用或出现在供数方列表中，本身不构成整份文件的权限。

共生成677份企业业务文件，外加各包目录元数据。该数量包含同一交易在参与方中的必要投影，不是新增677个独立业务事实。11种源格式均保留。每家企业至少有一个有效业务包；本次没有改动原始数据目录。

## 导入与账号操作

1. 按本地或通用HPC说明启动空库服务，创建初始管理员。
2. 通过组织管理建立企业，名称参考下表；为企业创建账号类型和成员，授予创建、上传、草稿、发布及索引权限。管理员管理资格不自动授予全部业务数据权限。
3. 用该企业成员登录总览，创建独立数据集，将对应 `enterprises/<企业ID>/` 内的 `catalog/` 和 `corpus/` 按原相对路径上传。浏览器文件夹上传时，选择企业目录作为根；检查上传结果不多包一层企业ID目录。
4. 发布并等待索引就绪，确认企业身份映射与数据集业务标签后再供其他账号使用。不要导入 `provenance/`、参考档案或根目录README作为问答正文。
5. 跨企业检索／问答通过资源授权及多数据集选择完成，不通过复制所有企业资料到一个账号绕过权限。共享文件或联合合同需单独建立受控协作数据集。

## 企业目录

| 企业 | 企业ID | 角色 | 业务文件数 |
| --- | --- | --- | ---: |
| 扬宁储运模拟有限公司 | [ENT-06F51BA2EC](enterprises/ENT-06F51BA2EC/catalog/assets.json) | 仓储 | 6 |
| 泽安安装服务模拟有限公司 | [ENT-24B92FF7B5](enterprises/ENT-24B92FF7B5/catalog/assets.json) | 服务 | 20 |
| 净岚厨电模拟有限公司 | [ENT-2747B4D515](enterprises/ENT-2747B4D515/catalog/assets.json) | 制造 | 44 |
| 沐川制冷模拟有限公司 | [ENT-2CC48BE6D4](enterprises/ENT-2CC48BE6D4/catalog/assets.json) | 零件供应 | 8 |
| 乾序家电模拟有限公司 | [ENT-33E6D80C93](enterprises/ENT-33E6D80C93/catalog/assets.json) | 制造 | 46 |
| 星衡电子模拟有限公司 | [ENT-37C427FD](enterprises/ENT-37C427FD/catalog/assets.json) | 电子供应 | 10 |
| 锐芯电控模拟有限公司 | [ENT-3A1A8B90F8](enterprises/ENT-3A1A8B90F8/catalog/assets.json) | 零件供应 | 10 |
| 扬常承运模拟有限公司 | [ENT-45814C3D08](enterprises/ENT-45814C3D08/catalog/assets.json) | 承运 | 10 |
| 合序机械模拟有限公司 | [ENT-5264A0E6](enterprises/ENT-5264A0E6/catalog/assets.json) | 机械供应 | 31 |
| 益达密封模拟有限公司 | [ENT-56F440A45E](enterprises/ENT-56F440A45E/catalog/assets.json) | 零件供应 | 13 |
| 泓泉水路模拟有限公司 | [ENT-5A12ACD3A2](enterprises/ENT-5A12ACD3A2/catalog/assets.json) | 零件供应 | 15 |
| 常澄仓储模拟有限公司 | [ENT-69AB9D53BE](enterprises/ENT-69AB9D53BE/catalog/assets.json) | 仓储 | 6 |
| 安序服务模拟有限公司 | [ENT-734C3223](enterprises/ENT-734C3223/catalog/assets.json) | 服务 | 47 |
| 岚动风机模拟有限公司 | [ENT-7A8A504B85](enterprises/ENT-7A8A504B85/catalog/assets.json) | 零件供应 | 21 |
| 霁辰生活家电模拟有限公司 | [ENT-7CE2992E45](enterprises/ENT-7CE2992E45/catalog/assets.json) | 制造 | 45 |
| 致衡塑胶模拟有限公司 | [ENT-9030B5D9C6](enterprises/ENT-9030B5D9C6/catalog/assets.json) | 零件供应 | 36 |
| 汇泉驱动模拟有限公司 | [ENT-93C349C0](enterprises/ENT-93C349C0/catalog/assets.json) | 驱动供应 | 9 |
| 澄汇渠道模拟有限公司 | [ENT-9D2A1E67E8](enterprises/ENT-9D2A1E67E8/catalog/assets.json) | 客户 | 8 |
| 江宁储运模拟有限公司 | [ENT-ACC079A8](enterprises/ENT-ACC079A8/catalog/assets.json) | 仓储 | 12 |
| 衡拓金属模拟有限公司 | [ENT-C9186A2F5D](enterprises/ENT-C9186A2F5D/catalog/assets.json) | 零件供应 | 62 |
| 悦棠商厨模拟有限公司 | [ENT-CCA5285537](enterprises/ENT-CCA5285537/catalog/assets.json) | 客户 | 8 |
| 澄江承运模拟有限公司 | [ENT-D484CDE8C3](enterprises/ENT-D484CDE8C3/catalog/assets.json) | 承运 | 12 |
| 青禾公寓模拟有限公司 | [ENT-D4E0265B](enterprises/ENT-D4E0265B/catalog/assets.json) | 客户 | 11 |
| 栖月家居模拟有限公司 | [ENT-D4FDD152](enterprises/ENT-D4FDD152/catalog/assets.json) | 客户 | 10 |
| 清源热交换模拟有限公司 | [ENT-E28DB6875A](enterprises/ENT-E28DB6875A/catalog/assets.json) | 零件供应 | 9 |
| 宁镇承运模拟有限公司 | [ENT-EAE985EA](enterprises/ENT-EAE985EA/catalog/assets.json) | 承运 | 22 |
| 启越传感模拟有限公司 | [ENT-FB75B39088](enterprises/ENT-FB75B39088/catalog/assets.json) | 零件供应 | 14 |
| 澄岚家电制造有限公司 | [ENT-FF29F425](enterprises/ENT-FF29F425/catalog/assets.json) | 制造 | 132 |

## 复现

从仓库根目录运行，输出必须是不存在的新目录：

```bash
python3 deploy/portable/partition_samples.py \
  --source sample-datasets/appliance-4.0.2/reference-original \
  --output /你的工作目录/appliance-enterprises-rebuilt
```

工具先验证原目录资产摘要，再执行现有企业责任规则。目录划分不是运行中的数据库权限；导入后仍须由管理员配置账号和资源授权。
