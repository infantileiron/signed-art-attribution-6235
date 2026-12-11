# 瓴墨版社·署名版画溯源核查

瓴墨版社的三位编目员需要回答买家中英日查询中的版号和作者署名。底本、翻刻和学生临摹会使用同名系列；多份记录还可能引用同一原始库存证据。

交接结果为给买家附馆册引文和署名风险等级的印次归属核查卡。

## 约拍引文与底册名额

每张核查卡除署名证据外，还给出 `citations`（别名 `shoot_citations`）：摄影师照此逐册约拍，每册只占一个拍摄名额。

- 一条引文由 `origin`（馆藏/底册来源）与 `locator`（`<册号>-<页码>`）组成；拉丁册号不分大小写，`NORTHLD7`、`northld7`、`NoRtHlD7`、`ｎｏｒｔｈｌｄ７` 都归为同一册，只占一个名额。四百张抄签混用册号大小写也只列出一本。
- 每册只选一页：优先保留别处拍不到的证据。**可辨认的缺角原印优先于齐全的题款**——原印是区分翻刻的唯一实物标记，而完整题款可以从目录文字转录；题款只在原印条件相同时用来定页。北馆这册因此定在 19 页（半行题款 + 可辨认原印），不选 12 页（题款齐全但印章磨掉）。排序由策略字段 `shoot_priority` 指定，默认为 `["seal", "inscription"]`。
- 登记页记录（`plate_register`/原页）决定该册页码；抄签与目录抄件只计入同一名额，不另占名额。只有抄签、没有登记页的册子仍然列出（`physical: false`），不会漏掉实物。
- `sources` 仍按来源去重计票；来源只引一册时，附带 `shoot_page`/`shoot_locator` 供直接翻页。

## 重裱更页

北馆重裱后题款与原印一起移到 31 页，用业务操作 `refile_page` 登记（`change_page` 等同义名亦可）：

```json
{"command": "refile_page",
 "payload": {"edition": "FC-081", "edition_revision": 1,
             "volume": "nl7", "page": 31,
             "reason": "重裱后题款与原印一并移到31页"},
 "expected_generation": 1}
```

- 只改写该册自己登记的原页记录（这里恰好两条，记录 `previous_page`），抄签照旧留档。
- 切换采用比较并交换：`expected_generation` 冲突时沿用旧页码（仍为 19 页），成功后约拍页码为 31 页。
- 同一张更页单用同一幂等键重试只返回原回执，不新增目录版本。

## 本地运行

使用 Python 3.11.2。应用只依赖标准库，SQLite 以 WAL 模式保存状态。
在新数据文件上运行演示。命令接受 JSON 文件，也可使用 `-` 从标准输入读取。

```sh
export CATALOG_DB=data/example.sqlite3
python3 -m app seed
python3 -m app demo
python3 -m app --actor demo-viewer --role viewer search examples/query.json
python3 -m app --actor demo-viewer --role viewer search examples/dirty-query.json
python3 -m app operate examples/operation.json --key sample-operation
python3 -m app --actor demo-viewer --role viewer search examples/after-query.json
python3 -m app deltas --limit 4
python3 -m unittest
```

正常样例首条结果为 `PN-22`。异常样例命令报告结构化输入错误。
可在已配置 pytest 的测试环境中运行 `pytest -q`。

## 业务流程

- 08:40 对照日文版单载入印次 PN-22。
- 08:55 用 moon bridge 按编号及名称查询。
- 09:05 查看供应商录入的多条记录引用的是否为同一底册。
- 09:20 区分作者、作坊与后来题签。
- 09:35 撤回归属于后来翻刻的库册引证。
- 09:40 重新按可信档位查印次。

## HTTP 服务

通过环境变量传入三枚不同、长度至少 24 位的 ASCII 令牌。
`viewer` 可查询和反馈，`editor` 可导入和预演，`publisher` 可发布、回滚和审计。
`CATALOG_DB` 指定本地 SQLite 文件。`CATALOG_PORT` 可覆盖 Compose 的宿主机端口。

```sh
export CATALOG_VIEWER_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
export CATALOG_EDITOR_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
export CATALOG_PUBLISHER_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
docker compose up --build -d
```

默认 Compose 端口为 19847，健康检查为 `/healthz`。本地可运行 `python3 -m app serve --seed`。
可用接口见 [HTTP 字段](docs/http.md)，上线与回滚规则见 [变更发布](docs/releases.md)。

## 目录结构

```text
app/                  Python 应用入口、命令和 HTTP 服务
  access.py           三角色授权与请求身份
  cli*.py             JSON 子命令、输入解析和错误退出
  http_api.py         ThreadingHTTPServer 与请求并发上限
  protocol.py         版本化 HTTP 路由及 JSON 请求边界
  db.py / schema.py   SQLite WAL 初始化、事务和表约束
  inventory.py        有序输入、软撤回与草稿快照
  postings.py         版本化倒排词项及增量更新
  releases.py         发布代次、校验与回滚
  release_checks.py   样例预演及校验签名
  search.py           请求读取固定代次并分发给领域引擎
  mutations.py        在同一事务内执行领域操作和重新发布
  feedback.py        曝光与反馈登记
  journal.py         幂等回执和审计事件
  domain/            本业务查询、写入规则与演示数据
    contracts.py    项目约定、演示数据和可用操作
    engine.py       在线检索、推荐或答案选择
    workflow.py     业务变更校验及生成记录变更
    attribution.py   查询和写入共用的业务规则
    citations.py    馆册引文归并、约拍页码与大小写不敏感的册号匹配
tests/               unittest 业务规则、并发、发布与端到端测试
examples/            正常查询、异常查询和上线操作 JSON
docs/                HTTP 合约和发布运行说明
Dockerfile           固定到 Python 3.11.2 的基础镜像
compose.yaml         API 服务和 SQLite 命名卷
requirements.txt     空依赖清单
pyproject.toml       工程元数据和可选 pytest 发现配置
```
