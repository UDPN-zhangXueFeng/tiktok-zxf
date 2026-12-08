# AGENTS.md — TikTok Shop × 妙手 ERP 数据运营工作区

本仓库是跨境电商店铺的**数据分析 + 运营管理**工作区，不是应用代码库。
服务对象：

- **TikTok Shop 店铺**：订单、结算、流量、商品、达人/联盟、退款、店铺健康。
- **妙手 ERP（Miaoshou）**：SKU、库存、采购、发货、成本与订单利润。

默认工作语言中文。所有金额必须标币种；所有报告开头必须写数据范围与统计口径。

## 1. 目录约定

```
data/
  tiktok/      # TikTok Shop 后台导出（订单/结算/流量/商品/退款/达人）
  miaoshou/    # 妙手 ERP 导出（库存/采购/商品/利润/发货）
  manual/      # 人工补充：SKU 映射表、供应商报价、物流报价、费率
reports/       # 分析报告（Markdown），入库
scripts/       # 可复现的分析脚本（Python + pandas），入库
ops/           # 每次运营写操作（改价/库存/上架/采购）的审计日志，入库
```

- `data/` 下原始导出**只读**：脚本不得改写、覆盖。清洗与中间结果写到临时目录或 `reports/` 附件。
- `data/` 含买家 PII 与店铺经营数据，已被 `.gitignore` 排除；`reports/`、`scripts/`、`ops/` 入库。
- 文件命名：`data/<来源>/<域>_<开始日期>_<结束日期>.<扩展名>`，日期用 ISO（如 `orders_2026-12-01_2026-12-07.csv`）；单日导出只写一个日期。

## 2. 数据接入

| 来源 | 数据 | 建议频率 | 关键字段 |
|---|---|---|---|
| TikTok 后台 | 订单导出 | 每日/每周 | order_id, sku, qty, status, create_time, paid_amount |
| TikTok 后台 | 结算/资金明细 | 每周 | settlement_id, fees, refunds, net_amount |
| TikTok 后台 | 商品与流量分析 | 每周 | impressions, clicks, ctr, cvr, gmv, sku |
| TikTok 后台 | 退款退货明细 | 每周 | order_id, refund_amount, reason, status |
| TikTok 后台 | 达人/联盟佣金 | 每周 | creator, commission, orders, gmv |
| 妙手 ERP | SKU 主数据 + 采购成本 | 按变更 | sku, cost, supplier, status |
| 妙手 ERP | 库存 + 在途 | 每日 | sku, warehouse, available, inbound |
| 妙手 ERP | 采购单 | 按需 | po_id, supplier, qty, cost, eta |
| 妙手 ERP | 订单利润/发货状态 | 每周 | order_id, cogs, shipping, fees, profit |

- 已接入妙手 ERP MCP（`miaoshou-erp`，HTTP）：配置在 `.omp/mcp.json`（含密钥，已 gitignore）。调用链：`gettoolgrouplist` → `gettoollistbygroup <group>` → `calltool <toolName> --params '<json>'`。
- 已授权店铺以 `productshopgetshoplist` 实时结果为准（当前：Modern Nest Lifestyle，shopId 19345865，马来 MY）；`gmtExpire` 是授权到期时间，过期会导致数据调用失败，发现临期先提醒用户续期。
- 常用工具组：`dataOrder`（订单统计）、`dataProfitTiktok`（订单/产品利润）、`dataSales`（销量）、`ewmStorage`（库存）、`purchaseOrder`（采购）、`orderPkgShip`（发货）。
- 妙手 MCP **不含商品浏览量/曝光量**：商品与销量接口只返回销量、订单、退款、金额字段。流量数据走 TikTok Analytics API（已接入，见 2.1）。
- TikTok Shop API 凭证与 token 放 `.env.local`（gitignore），脚本 `scripts/tiktok_api.py` 读取；不要把 App Secret 或 token 写入报告。

- MCP 含写操作工具（刊登、发货、采购等）：仍按第 5 节审批，只读分析优先。
- 也支持用户投放导出文件；凭证只放 `.env.local` 或 `.omp/mcp.json`，不得写入代码、报告或终端输出。
- 同一分析涉及多份数据源时，先核对日期区间、店铺、币种是否一致，不一致先报告再分析。

### 2.1 TikTok Shop Analytics API

- 已授权店铺：Modern Nest Lifestyle（TikTok shop ID `7494969309427632120`，马来 MY，跨境；授权 ID `7716751614807951105`，无限期）。
- 应用：`rnail`，App Key `6m5jvko706952`，Service ID `7716474064449963783`；scope：`seller.authorization.info`、`data.shop_analytics.public.read`、`seller.product.basic`、`seller.promotion.info`、`seller.promotion.write`。
- 拉数：`python3 scripts/tiktok_api.py shops`；`python3 scripts/tiktok_api.py products`；`python3 scripts/tiktok_api.py views --start 2026-11-10 --end 2026-12-09 --active-only --out data/tiktok/product_performance_2026-11-10_2026-12-07.csv`。
- **在售商品数以 `products`（Product API `status=ACTIVATE`）为准**：2026-12-08 为 120 个（含 12/07–12/08 新增 9 个）。Analytics 商品表现只覆盖区间内有数据的 89 个；31 个在售商品无记录（新品/无流量），另有 26 个已下架商品保留历史数据。不要把 performance 的 `LIVE` 计数当在售数。
- 指标口径：`product_impressions` = 曝光量；`product_clicks` = 点击量（进入商品页次数，最接近“浏览量”）；接口没有独立的 `product_views` 字段；数据有 1 天延迟，以响应里的 `latest_available_date` 为准。
- App Secret 轮换期：`.env.local` 可同时保留 `TIKTOK_SHOP_APP_SECRET` 与 `TIKTOK_SHOP_APP_SECRET_NEXT`，脚本会依次尝试；旧 secret 到期前切换。

### 2.2 妙手开放平台（直连）

- 域名 `https://openapi-erp.91miaoshou.com`，仅 POST + JSON；签名 HmacSHA256（AppSecret 首尾包裹 path/timestamp/appId/body），小写 hex，5 分钟有效；请求头 `x-app-key`、`x-timestamp`、`x-sign`。
- 凭证放 `.env.local`：`MIAOSHOU_APP_ID`、`MIAOSHOU_APP_SECRET`；脚本 `scripts/miaoshou_api.py`。
- 用法：`python3 scripts/miaoshou_api.py shops`；`python3 scripts/miaoshou_api.py call --path /open/v1/... --body '<json>'`。
- 文档（Apifox，密码保护）：`https://s.apifox.cn/fd54e57e-9b98-4c34-bada-306221c39e68`，239 个接口；**无流量/曝光接口**，订单侧只有分析接口。

## 3. 指标口径（默认）

| 指标 | 定义 |
|---|---|
| GMV | 已支付订单的商品金额，不含运费与税费；取消/退款订单单独列示 |
| 净 GMV | GMV − 退款金额 |
| 结算收入 | TikTok 结算单净入账（已扣平台佣金、达人佣金、支付费、退款），以结算明细为准 |
| 毛利 | 结算收入 − 采购成本（COGS）− 物流成本 − 退货处理成本 |
| 毛利率 | 毛利 / 净 GMV |
| 退款率 | 退款金额 / GMV（金额口径，报告注明） |
| 可售天数 | 可售库存 / 近 28 天日均销量 |
| 补货点 | 日均销量 ×（采购交期 + 头程时效 + 安全天数） |

规则：

- 报告必须区分**已结算**与**未结算/预估**数据，不混用；预估需列出假设。
- 退款按原订单月份回冲（权责发生制）；现金流可按结算月份另列。
- 收入为本地币种、成本多为人民币：汇率优先用结算单实际汇率，否则用报告日汇率并注明。
- TikTok listing SKU ↔ ERP SKU 用 `data/manual/sku_mapping.csv` 映射；**未映射的订单单列，不猜测归属**。
- 平台后台报表口径与本文件不一致时，以后台为准，并在报告中说明差异。

### 3.1 利润底线（硬性）

- 任何定价、折扣、多买多优惠、优惠券、组合装方案，**必须保证单件净利率 ≥10%**。
- 计算口径：单件净收入 = 售价 × 实际结算净收入率（取近 30 天同店/同类订单的**最差值**）；利润 = 净收入 − 采购成本 − 头程/物流 − 包装 − 其他直接成本。
- 促销叠加按**最不利规则**核算（覆盖/叠加、平台券、达人佣金）；物流按实际账单或后台成本上限，不得用乐观估算。
- **退款不纳入 10% 利润的基准计算**；但任何退款按 **100% 全损** 处理：货值、头程、平台费用全部损失，不得假设退货可二次销售或只损失运费。
- 达不到 10% 的方案不得上架/发布；只能通过提价、降成本、换物流或停用该 SKU/促销解决。
- 每次调价/建促销前必须输出：售价、净收入率、成本、利润/件、净利率；确认 ≥10% 后才执行。

## 4. 固定分析流程

1. **数据检查**：确认最新导出覆盖的日期、店铺、币种；缺关键数据先列出缺口，再决定能出哪部分结论。
2. **清洗**：按 `order_id + sku` 去重，标记取消/退款，完成 SKU 映射，剔除测试单。
3. **核心指标**：GMV、净 GMV、结算收入、订单量、客单价、退款率、毛利率（按 SKU/店铺）。
4. **异常与机会**：负毛利 SKU、费用异常（佣金率/运费倒挂）、库存预警、流量转化下滑、达人 ROI 排名、差评与违规。
5. **输出报告 + 行动建议**：每条建议给出对象、依据数字、预期影响；执行前走第 5 节审批。

节奏默认：周报覆盖上周一至周日；月报覆盖自然月，次月 3 日前出。

## 5. 运营操作（写操作）审批

**操作通道（2026-12-08 起）**：优先、且默认只通过 API 执行——妙手开放平台（`scripts/miaoshou_api.py`）、TikTok Shop Open API；**不再通过浏览器操作平台后台网页**。仅当 API 确实没有对应能力时：先说明缺口与影响，取得用户明确同意后才可临时走网页，并在 `ops/` 记录原因。

默认**只读**。任何对 ERP 或平台后台的写操作（改价、改库存、上下架、采购下单、批量发货、改物流）必须：

1. 先给出**预览**：对象清单、数量、旧值 → 新值、依据报告、预估影响（毛利/库存/时效）；调价/促销类必须附 3.1 的 10% 利润校验。
2. 等用户明确回复“确认执行”后才操作；单批不超过 10 条，超过需再次确认。
3. 每次写操作追加记录到 `ops/YYYY-MM.md`：时间、操作、对象、旧值 → 新值、依据、结果。

绝对禁止（除非用户单独、明确授权）：提现/付款/税务数据修改、删除订单或商品、无预览的批量操作、修改结算单。

## 6. 报告与脚本规范

- 报告路径：`reports/YYYY-MM-DD_<主题>.md`；开头 3 行写结论，其后表格；金额千分位 + 币种；环比注明基期。
- 结论只基于实际数据；缺失数据标注“数据缺失”，**不编造、不插值**；估算必须标 `[估算]` 并写假设。
- 脚本放 `scripts/`，按任务命名（如 `weekly_report.py`），参数 `--start --end`，路径相对仓库根目录。
- 报告末尾列出数据源文件与生成命令，保证可由 `scripts/` + `data/` 复现。
- 报告中买家姓名/电话/地址脱敏（仅保留履约分析所需字段）。

## 7. 首次接入清单（用户提供）

TikTok Shop：

1. 订单导出（近 12 个月，CSV/XLSX）
2. 结算/资金明细（近 12 个月）
3. 商品列表（含 listing SKU、价格、状态）
4. 商品/店铺流量与转化
5. 退款退货明细
6. 达人/联盟佣金明细

妙手 ERP：

7. SKU 主数据 + 采购成本
8. 实时库存 + 在途库存
9. 采购单与供应商报价
10. 订单利润 / 发货状态导出

基础信息：

11. 店铺数量、站点、币种
12. 平台佣金率、物流报价、目标毛利率
13. 确认 ERP 为妙手（Miaoshou）；如为其他系统，改本文件与目录名

## 8. 沟通规则

- 结论先行，给数字和文件路径；不确定就标注不确定及所需补充数据。
- 数据与直觉冲突时，先查口径（时间、币种、退款、取消、SKU 映射），再下结论。
