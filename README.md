# S2-CRM-025 企业列表筛选与搜索（clawhunt-2836）

会员空间平台 CRM 核心对象模块的**企业列表接口**：`GET /api/crm/companies`。
单条读写不属本单范围（另有工单）。本仓库为独立可跑的最小服务 + 查询构造函数 + pytest 用例 + 5 万条虚构数据压测。

技术栈：Python 3.11 / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16（`pg_trgm`）。

## 目录

```
src/crm_companies/
  main.py        FastAPI 应用入口
  api.py         路由：参数校验 -> 调用查询构造函数 -> 分页装配
  filters.py     查询构造函数（本单核心）：条件谓词、排序、org 隔离、EXISTS 子查询
  models.py      ORM：crm_companies / crm_memberships（统一审计列）
  schemas.py     列表项与分页信封
  security.py    S2-IAM 接口桩（请求头透传身份，见「依赖与对接点」）
  config.py      配置：只从环境变量读取
  db.py          引擎与会话工厂
alembic/versions/0001_companies.py   建表 + pg_trgm 与查询索引
tests/          pytest 用例（73 条）
scripts/        seed.py 造数、bench.py 压测、ac_check.py 逐条 AC 打点、run_all.ps1 一键复跑
docs/checks/    AC 状态日志
artifacts/      pytest 报告与压测结果
```

## 依赖与环境

- Python 3.11+（实测 3.11.9）
- PostgreSQL 16 + `pg_trgm`（迁移脚本自动 `CREATE EXTENSION IF NOT EXISTS pg_trgm`）
- 无其他外部服务依赖；不需要 Redis，不引入任何向境外发送数据的第三方 SDK

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip.exe
```

### 配置（只从环境变量读取）

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `CRM_DATABASE_URL` | 是 | SQLAlchemy 2 连接串（psycopg 3 驱动），指向你自建的 PostgreSQL；用户名/口令由部署环境注入，仓库内不保存 |
| `CRM_TEST_DATABASE_URL` | 测试时 | 测试库连接串；缺失时回退 `CRM_DATABASE_URL` |
| `CRM_BASE_URL` | 可选 | 仅当要对真实 HTTP 服务打点（而非进程内调用）时才需要 |
| `CRM_SIMILARITY_THRESHOLD` | 否 | `pg_trgm` 相似度阈值，默认 `0.3` |
| `CRM_DEFAULT_PAGE_SIZE` / `CRM_MAX_PAGE_SIZE` | 否 | 默认 20 / 100，与接口契约一致 |

连接串、口令一律不进代码、不进仓库：`alembic.ini` 的 `sqlalchemy.url` 留空，由 `alembic/env.py` 读环境变量。
`.env.example` 只有占位说明，仓库内没有任何真实凭据。

## 启动

```bash
export CRM_DATABASE_URL=...                   # PowerShell: $env:CRM_DATABASE_URL="..."
python -m alembic upgrade head                 # 建表、建 pg_trgm 与索引
python -m crm_companies.serve          # 监听地址/端口读 APP_HOST / APP_PORT（默认全接口、8000）
```

`GET /healthz` 返回 `{"status":"ok"}` 表示服务已起。

## 一键复跑

```powershell
$env:CRM_DATABASE_URL="postgresql+psycopg://..."; $env:CRM_TEST_DATABASE_URL=$env:CRM_DATABASE_URL
PowerShell -ExecutionPolicy Bypass -File .\scripts\run_all.ps1
```

依次执行：迁移 -> 灌 5 万条虚构企业 -> pytest -> 压测 -> AC 打点（进程内 ASGI，与对外服务同一套路由）；
若另设了 `CRM_BASE_URL`，末尾再对真实 HTTP 服务跑一遍同样的打点。任一步非 0 退出即视为失败。

## 接口与参数表

`GET /api/crm/companies`，响应恒为 `{items, total, page, page_size}`。

| 参数 | 类型 / 取值 | 语义 | 失败长相 |
| --- | --- | --- | --- |
| `page` | int ≥ 1，默认 1 | 页码从 1 开始 | `0` -> 422 |
| `page_size` | int 1..100，默认 20 | 每页条数 | `101` -> 422 |
| `lifecycle_status` | 逗号分隔多值 | `IN` 过滤 | 空值忽略 |
| `industry_code` | 门类字母 A–T 或 `字母+数字` | 单字母按前缀匹配该门类全部大类（`C` -> C13/C26/C35…）；完整代码精确匹配 | `C99` 合法但无结果；`Z1` 或 `35` -> 422 |
| `owner_user_id` | 逗号分隔多值，元素可为 UUID 或 `me` | `me` 展开为当前用户 | 非 UUID 且非 me -> 422 |
| `site_id` | UUID | 精确匹配站点 | 非 UUID -> 422 |
| `health_score_min` / `health_score_max` | int 0..100 | 闭区间 | 超界 -> 422；min>max -> 422 |
| `staff_size` | 逗号分隔多值 | `IN` 过滤 | 空值忽略 |
| `has_active_membership` | bool，默认 false | `true` 时用 EXISTS 子查询限定存在 `status ∈ (active, expiring)` 的会籍 | 非法布尔 -> 422 |
| `created_from` / `created_to` | ISO8601 datetime | `created_at` 闭区间 | 非日期 -> 422 |
| `q` | string，去空格后 ≥ 2 | 为 18 位且全部落在信用代码字符集 -> `uscc` 精确匹配；否则对 `name`/`short_name` 做 `pg_trgm` 相似度（阈值 0.3） | 1 个字符 -> 422 |
| `sort` | 白名单 `name` / `-updated_at` / `-health_score` / `-lifecycle_changed_at` | 白名单外 -> 422 | `created_at`、`NAME`、`name desc` -> 422 |

默认排序 `-updated_at`；**带模糊 `q` 且未显式传 `sort`** 时按 `greatest(similarity(name,q), similarity(short_name,q))` 降序，显式传 `sort` 则以 `sort` 为准。

列表项字段固定 10 个：`id, name, short_name, uscc, industry_code, lifecycle_status, health_score, owner_user_id, current_membership_tier, updated_at`。
`current_membership_tier` 取当前有效会籍（`active`/`expiring` 且未软删）中 `end_at` 最晚的一档，无则 `null`。

### 不变式（对所有查询生效，调用方无法关闭）

1. `org_id = 当前用户的 org_id`（多租户隔离）；
2. 排除 `deleted_at IS NOT NULL`（软删除）；
3. 排除 `merged_into_id IS NOT NULL`（已被合并）；
4. 若调用方带可见站点范围，则只返回该范围站点或 `site_id IS NULL` 的记录。

### 实现约束的落地

- 全部查询用 SQLAlchemy 2 `select()` / `where()` / `exists()` 表达式构造，仓库内无字符串拼接 SQL；
  `pg_trgm` 阈值通过 `set_config('pg_trgm.similarity_threshold', :v, true)` 绑定参数设置，不做文本拼接；
- 模糊匹配用 `%` 运算符而非逐行 `similarity()` 比较，以便命中 `gin_trgm_ops` 索引；
- `count` 与数据页共用同一组谓词但**不共用**列投影：count 不计算会籍档位标量子查询（5 万行时这是主要浪费）。

## 测试

```bash
export CRM_TEST_DATABASE_URL=...
python -m pytest -q
```

用例直接连真实 PostgreSQL 16 跑，不用 SQLite 替身：`pg_trgm` 相似度与 EXISTS 语义只能在目标库上验证。
测试夹具每个用例重建表并灌入 10 家虚构企业与 6 条会籍，覆盖：
每个筛选参数至少 1 条、组合筛选 8 条、分页与信封、关键字两条路径、排序白名单、多租户/软删除/合并/身份校验。

实测：`73 passed`，退出码 0（`artifacts/pytest.xml`）。

## 压测（AC2）

```bash
python scripts/seed.py --rows 50000 --reset
python scripts/bench.py --iterations 300 --warmup 50
```

固定被测查询即 AC2 指定的形态：`q=星河 & lifecycle_status=active_coop & owner_user_id=me & page_size=20`。
两种口径：`sql`（构造函数产出的语句直连库执行）与 `http`（经 FastAPI 路由，含校验与序列化）。

实测结果（`artifacts/bench/bench.json`，5 万企业 / 1 万会籍，本地容器 PG16）：

| 口径 | p50 | p95 | p99 | max | 命中行数 |
| --- | --- | --- | --- | --- | --- |
| sql | 8.60 ms | **9.63 ms** | 10.78 ms | 14.82 ms | 20 |
| http | 21.09 ms | **24.46 ms** | 29.73 ms | 38.74 ms | 795 (总数) |

两者均 `< 200 ms`，脚本判定 `verdict: PASS`（`scripts/bench.py` 在超阈时以退出码 1 结束）。

计划层面（`EXPLAIN ANALYZE`）：`ix_crm_companies_org_lifecycle_owner` 定位 795 行后按 trgm 谓词过滤，
top-N heapsort 取前 20；5 万行数据下走索引扫描而非全表扫描（冷缓存首次执行约 38 ms，预热后如上表）。

## 依赖与对接点（S2-IAM）

身份来自 S2-IAM，本单只消费不实现。当前用接口桩：请求头 `X-User-Id` / `X-Org-Id`（可选 `X-Site-Ids`）。
缺失或非 UUID 时返回 401 与 `{"code":"missing_identity"}`。
**对接点**：`src/crm_companies/security.py` 的 `get_principal()`——集成时替换为校验 IAM 令牌并解析声明即可，
路由与查询构造函数不需要改动（它们只依赖 `Principal.user_id / org_id / site_ids`）。

## 证据

| 文件 | 内容 |
| --- | --- |
| `artifacts/pytest.xml` | 73 条用例的 JUnit 结果 |
| `artifacts/bench/bench.json` | 压测原始数据与判定 |
| `docs/checks/ac-states.log` | 逐条 AC 的机器可读状态（进程内 ASGI 打点：AC/检查项/期望/实测/结果/证据文件） |
| `docs/checks/ac-states-http.log` | 同一套断言对真实 HTTP 服务的实测（起进程后 ac_check.py --base） |
| `docs/checks/pytest.log` | 逐条用例的通过记录 |

AC 状态日志由 `scripts/ac_check.py` 实测输出，不是手写：默认进程内调用 ASGI 应用（与对外服务同一套路由/校验/序列化），加 `--base` 则打真实 HTTP 服务。两份日志都是脚本产出。