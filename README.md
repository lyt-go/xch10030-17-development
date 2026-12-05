# 文物修复保护档案系统

文物修复师、检测分析师和保护规划师共同管理可移动文物的检测评估、修复方案和预防性保护记录，核验修复效果后按年度汇总保护成果报告。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 文物登记 | `artifact_register` | 藏品档案 | 藏品编号、藏品名称、年代 |
| 检测导入 | `test_report_package` 等4模块 | 报告包/读数/回执/外部验真 | 报告编号、样品、检测设备、校准出处、读数状态 |
| 病害评估 | `damage_assess` | 评估记录 | 关联藏品、病害类型、病害程度 |
| 材料分析 | `material_analysis` | 分析报告 | 分析样品、分析方法、成分结果 |
| 修复方案 | `restore_plan` | 方案文档 | 关联藏品、修复目标、修复工艺 |
| 修复实施 | `restore_process` | 实施记录 | 关联方案、操作步骤、使用材料 |
| 修复验收 | `restore_accept` | 验收记录 | 关联方案、验收项目、验收标准 |
| 环境监控 | `env_monitor` | 环境记录 | 监测区域、温度、湿度 |
| 虫霉防治 | `pest_control` | 防治记录 | 监测区域、虫害种类、霉变程度 |
| 展览筹划 | `exhibit_plan` | 展览项目 | 展览名称、展览主题、借展文物 |
| 外借管理 | `loan_out` | 借展档案 | 藏品编号、借用单位、借展项目 |
| 运输记录 | `transport_record` | 运输档案 | 运输任务、文物清单、运输方式 |
| 保险管理 | `insurance_policy` | 保单档案 | 关联文物、保险公司、保险金额 |
| 数字化项目 | `digitize_project` | 采集任务 | 关联藏品、采集方式、分辨率 |
| 技艺培训 | `skill_training` | 培训记录 | 培训主题、培训对象、培训讲师 |
| 学术成果 | `research_pub` | 研究成果 | 成果标题、研究领域、作者 |
| 年度报告 | `annual_report` | 保护年报 | 报告年份、保护项目、完成数量 |
| 设备校准 | `equipment_calib` | 计量档案 | 设备名称、设备型号、校准参数 |
| 标准管理 | `standard_reg` | 标准文献 | 标准编号、标准名称、发布机构 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 检测导入工作流

检测报告不再只能逐笔录入，`/test-import` 入口支持电子检测结果整包导入，后端领域逻辑在
`app/services/test_import.py`，专用接口前缀 `/api/test-import`，数据落在四个模块：
`test_report_package`（报告包）、`test_reading`（读数）、`test_import_receipt`（回执）、
`test_external_verify`（外部验真）。

规则：

1. 按设备和试样核对电子检测结果并出具检测导入回执；回执明细真实记载每条读数采用的校准出处。
2. 只有检测时存在适用校准凭据（同设备、校准合格、校准日期不晚于检测且有效期覆盖检测时间）
   且部位标记正确的读数才能「正式采用」；无适用校准或附件错标部位的读数保存为「待复核」。
   同一样品两台仪器给出冲突读数时，只要两份校准都有效就都可采用，由材料分析后续选择。
3. 同一实验室报告同一读数（报告编号+读数编号）重复导入不新增可核销记录。
4. 分析员撤回误传只影响之后的采用：已作为成分结论依据的原始读数保留结论并可按原报告回查；
   其余读数置为撤回失效，原导入回执标记已撤回并另开撤回回执。
5. 外部校验人员可对整个报告包签回完整接收单，包内单条读数的验真可独立接续处理；
   外部按原号重交签章后，内容及部位均正确的读数恢复可采用，错标/无校准的维持待复核，
   是否成为结论仍需由材料分析在「选择检测结果」入口正式选择。
6. 出处回查：报告包历史链（原出包/撤回/重交回执、外部验真）、单条读数出处、
   回执→设备校准档案、分析报告→结论依据读数均可查询。

验收脚本（使用独立临时库，不污染运行数据）：

```bash
cd backend
.venv/bin/python -I scripts/acceptance_test_import.py
```
