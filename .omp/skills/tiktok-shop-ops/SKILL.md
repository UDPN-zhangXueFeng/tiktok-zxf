---
name: tiktok-shop-ops
description: Operate the Modern Nest Lifestyle TikTok Shop (MY) and Miaoshou ERP. Use when the user gives an order number, product ID, price change, discount, bundle/multi-buy strategy, or asks to check profit, edit SKU prices, create/edit promotions, or verify settlements for this shop.
---

# TikTok Shop × 妙手 ERP 运营 Skill

先读仓库根目录 `AGENTS.md`；本 skill 是操作手册，冲突时以 `AGENTS.md`（尤其 §3.1 利润底线、§5 写操作审批）为准。

## 硬规则（必须遵守）

- 任何定价、折扣、多买多优惠、优惠券、组合装，**单件净利率必须 ≥10%**。
- 净收入率取近 30 天同店/同类订单的**最差值**；本店观测：2 件单 53.3%，4 件单 56.6%，默认用 **53.3%**。
- 成本 = 1688 货值（CNY × 0.6257）+ 头程/物流 + 包装；物流用后台实际成本，不用乐观估算。
- 促销叠加按**最不利规则**核算。TikTok 商家出资促销按层级**相加**：单品促销（商品折扣等）+ 购物车级（多买多优惠）+ 优惠券；同层级多个活动才取折扣最大者。2026-12-08 已在卖家中心「叠加规则」页核实。
- **退款不纳入 10% 基准计算**；但任何退款按 **100% 全损**：货值、头程、平台费全部损失，不得假设退货可二次销售。
- 写操作先给预览（对象、旧值→新值、利润表），用户明确确认后执行；完成后记 `ops/YYYY-MM.md`。

## 快速路径

- 用户给**单号**：妙手查订单/利润 → TikTok 结算核对 → 1688 货值 + 物流 + 包装 → 算利润/件与净利率 → 标出是否 ≥10%、退款是否全损。
- 用户给**促销策略**：解析商品/档位/折扣/日期 → 按 53.3% 最差净收入率算利润 → 给预览 → 建/改多买多优惠或 SKU 价格 → 核对 Seller Center 列表 → 记 `ops/YYYY-MM.md`。

## 店铺与商品

以下为 2026-12-08 快照；执行前以 Seller Center / Product API / 妙手实时值为准。

- 店铺：Modern Nest Lifestyle，TikTok shop ID `7494969309427632120`，马来 MY，跨境；妙手 shopId `19345865`。
- 应用：`rnail`，App Key `6m5jvko706952`，Service ID `7716474064449963783`；scope：`seller.authorization.info`、`data.shop_analytics.public.read`、`seller.product.basic`；授权 ID `7716751614807951105`（无限期）。
- 凭证：`.env.local`（gitignore）。不要输出 App Secret/token。
- 重点商品 `1738020891672610808`（太阳能壁灯）：
  - SKU：4 珠 / 6 珠 / 8 珠；当前零售价 **33.76 / 37.20 / 43.30 MYR**。
  - 20% 活动价：27.01 / 29.76 / 34.64 MYR。
  - 1688：4 珠 ¥13.99（220g）、6 珠 ¥14.90（260g）、8 珠 ¥16.77（320g）；RGB 更贵。
  - 包裹 350g，商品编辑页显示跨境物流 **RM2.62/单**；若实际按 100g 计，6 珠≈6.81、8 珠≈8.38，需确认。
  - 历史两单（6 珠×2 + 8 珠×4）：到账 RM32.63，货值 RM60.62 → 亏 RM27.99（未计头程）。
  - 退款率 50.5%；TikTok listing 写“人体感应”，1688 实为光控 → 必须修正或换货源。
- 商品 `1738457878072297464`（DJI Action 5 配件收纳包）：
  - 4 个颜色 SKU 同价 **RM20.43**；1688 货值 ¥10/件（用户 2026-12-08 提供）；
  - 2026-12-08 已移出 20% 活动 `7706795984292038418`（136→135 件）；现挂 2 件 11% 多买多优惠 `7716826932672530197`（2026/12/09 00:00–12/23 23:59）；
  - 5% 智能券（RM1.02）叠加后：单价展示价 **RM19.41**；2 件 11% 到手 **RM17.16/件**，净利率 10.4%；
  - 11/10–12/07 曝光 274、点击 15、0 单（新品）。

## 查订单

1. 妙手 MCP（`miaoshou-erp`）：
   - 订单利润：`orderDataProfitTiktokSearchOrderList` 或 `orderDataProfitTiktokSearchOrderAndItemList`
   - 参数：`platform=tiktok`、`shopIds=[19345865]`、`orderGmtType=start`、`gmtStartFrom/To`；可用 `platformOrderSn` 或 `platformItemId`。
   - 读 `platformOrderSn`、`items`、`saleCount`、`profitInfo.buyerPayAmount/currentSellerRealIncomeAmount/refundAmount/costDetail`。
   - 采购成本为空时 `profit=income` **不可信**。
2. TikTok 结算：Seller Center → 财务 → 结算单，核对“收入/结算金额”。
3. 利润：净收入 = 结算到账；成本 = 1688 货值 + 物流 + 包装；退款 = 全损。
4. 输出：订单号、SKU、件数、买家支付、到账、货值、物流、利润/件、净利率、是否 ≥10%。

## 查商品与流量

- 在售商品数：`python3 scripts/tiktok_api.py products`（Product API `ACTIVATE`，当前 120，权威）。
- 商品表现：`python3 scripts/tiktok_api.py views --start YYYY-MM-DD --end YYYY-MM-DD --active-only --out data/tiktok/xxx.csv`
  - 120 个在售中 89 个有区间数据；31 个无记录；26 个已下架仍有历史数据。`LIVE` 计数不是在售数。
- 商品编辑页：`https://seller.tiktokshopglobalselling.com/product/edit/<productId>?shop_region=MY&tab=2`
  - SKU 价格在「变体列表」；改完点「更新」，回商品管理核对零售价/促销价。

## 建/改多买多优惠

### Open API 直连（优先）

scope：`seller.promotion.info`（读）、`seller.promotion.write`（建/改）。App 已开通；加 scope 后需重新授权，读接口约 15 分钟内可能仍返回 `105005`，写接口不受影响。

- 创建活动：`POST /promotion/202309/activities`，`activity_type` 用 `DIRECT_DISCOUNT`（百分比折扣）或 `BUY_MORE_SAVE_MORE`（多买多优惠）。
- 创建 body 不含商品；创建后用 `PUT /promotion/202309/activities/{activity_id}/products` 加商品。
  - `DIRECT_DISCOUNT`：product 行必须带 `discount`（如 `"10"`），`skus: []`。
  - `BUY_MORE_SAVE_MORE`：product 行不要带 `discount`/`activity_price_amount`。
- BMSM 档位：`discount.bmsm_discount.details[]`，最多 2 档；`threshold_value`/`value` 逐档递增。
- 脚本：`python3 scripts/tiktok_promotions.py create-discount|create-bmsm ...`；`--start/--end` 用 Unix 秒（GMT+8 换算），`begin_time` 必须大于当前时间。
- 读校验：`POST /promotion/202309/activities/search` 与 `GET /promotion/202309/activities/{id}`；返回 `products[]` 与档位。
- 2026-12-08 实测：`新品9折_20261209` = `7716855432782251828`（DIRECT_DISCOUNT 10%）；`新品2件9折_3件85折_20261209` = `7716855685665212166`（2 件 10% / 3 件 15%）。

### Seller Center 网页（兜底）

- 创建：`https://seller.tiktokshopglobalselling.com/promotion/marketing-tools/buy-more-save-more/create?back=1&shop_region=MY`
- 管理：`.../promotion/marketing-tools/management?tab=all&shop_region=MY`
- 编辑：`.../promotion/marketing-tools/buy-more-save-more/edit/<promotionId>?back=1&shop_region=MY`
- 步骤：
  1. 活动类型「商品数量」；填名称、开始/结束时间（GMT+8）。
  2. 折扣档次：填「购买数量 + 折扣%」；最多 2 档；删除档位点右侧删除图标。
  3. 适用范围「特定商品」→「选择商品」→ 搜商品 ID → 勾选 → 完成。
  4. 「同意并发布」→ 管理列表核对名称/状态/时间/类型。
- 当前活动：`2件3%_太阳能灯`（ID `7716800014558857012`），2026/12/08 16:25 → 2026/12/22 16:25，商品 1738020891672610808；状态以 Seller Center 实时列表为准。
- 现有 20% 活动：`马来家居80款-20%折扣-20261111`（ID `7706795984292038418`，进行中，覆盖该品）。若 10% 不达标，必须把该品移出或停活动。
- 注意：商品折扣（单品级）与多买多优惠（购物车级）、优惠券**相加**，不是取最大；建活动前先用「叠加规则 → 价格预测」看实际展示价。

## 促销定价心理学：诱饵效应（Decoy Effect）

- 出处：Dan Ariely《怪诞行为学》里的《经济学人》订阅实验——电子版 $59、纸质版 $125、纸质+电子版 $125；纸质版几乎没人选，但它的存在让“纸质+电子版”显得超值。
- 本店用法：诱饵档必须是**真实可选、库存充足、单件净利率 ≥10%**；用“更贵但不划算”的选项衬托目标档。
- 平台限制（2026-12-08 实测）：多买多优惠要求“更高层级必须有更高的折扣和门槛”，3 件 3% 排在 2 件 12% 之后会被拒。**数量阶梯做不了诱饵**。
- 可行的诱饵：另建一个高配 SKU 做价格锚点（同成本或略高、标价明显更高），或保留单件高价、只给 2 件档；不要伪造不可购买档位。
- 示例（DJI 配件，RM20.43，货值 ¥10）：2 件 11%（目标，5% 券下净利率 10.4%）；3 件 3% 已被平台拒绝，退回单档。
- 禁止：亏本诱饵、虚假/不可购买档位、用诱饵绕开 §3.1 利润底线；退款仍按 100% 全损另算。
- 定档前先把在跑的折扣和券算进去。例：20% 商品折扣 + 5% 智能券（RM1.02）下，RM20.43 的展示价只有 RM15.32，2 件促销无利润空间。

## 利润公式

```
单件净收入 = 售价 × (1 - 折扣) × 结算净收入率
利润/件   = 单件净收入 - 1688货值×汇率 - 物流/件 - 包装
净利率    = 利润/件 ÷ 单件净收入
```

- 汇率：1 CNY = 0.6257 MYR（2026-12-08）；实际以结算/付款日为准。
- 物流：后台 RM2.62/单（350g）；若按 100g，6 珠≈RM6.81、8 珠≈RM8.38。
- 包装：RM0.63/件。
- 53.3% 来自 2 件太阳能灯单，已含该单卖家运费（RM7.22/单）；按 AGENTS 口径再扣物流属于保守双算。报告同时标注“严格口径”和“结算口径”，结论以严格口径为准。
- 5% 智能券（RM1.02）在跑时，RM20.43 的 2 件档上限是 **11%**（10.4%）；12% 只有 9.3%，不达标。
- 退款：不进入基准；退款单按 0 收入、100% 成本损失处理。

## 常用操作（Orca 浏览器）

- 列标签：`orca tab list`
- 快照：`orca snapshot --interactive --compact`
- 点击/填写：`orca click --element <ref>`、`orca fill --element <ref> --value '...'`
- 跳转/刷新：`orca goto --url '...'`、`orca reload`
- 截图：`orca screenshot --format png --json`
- 卖家后台促销页偶发卡死：关闭该标签或新建标签，直接 goto 目标 URL，等待 8–15 秒或 reload。

## 常见问题

- 妙手 MCP `ECONNRESET`：`o2ctl mcp reconnect miaoshou-erp`，重试；单次调用可能 20–40 秒。
- 新 App Secret 对 Open API 签名报 `106001`：`.env.local` 同时保留主/备 secret，`scripts/tiktok_api.py` 会依次尝试。
- SKU 属性为空：按价格/名称映射；6 珠 35.26、8 珠 40.98（改价前）。
- 退款原因、采购成本缺失时，先标注“数据缺失”，不要编造。
