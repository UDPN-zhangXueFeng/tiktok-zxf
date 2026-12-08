#!/usr/bin/env python3
"""TikTok Shop Open API client for this workspace.

Credentials live in .env.local (gitignored). Product performance metrics:
  product_impressions = 曝光量
  product_clicks      = 点击量（进入商品页的次数，最接近“浏览量”）
  ctr                 = 点击率
No separate product page-view field is exposed by this endpoint.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import hmac
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env.local"
OPEN_API = "https://open-api.tiktokglobalshop.com"
AUTH_API = "https://auth.tiktok-shops.com"
PERF_PATH = "/analytics/202605/shop_products/performance"


def read_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for line in ENV_PATH.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            env[key] = value
    return env


def write_env(updates: dict[str, str]) -> None:
    lines = ENV_PATH.read_text().splitlines()
    seen = set()
    out = []
    for line in lines:
        if "=" in line and not line.lstrip().startswith("#"):
            key = line.split("=", 1)[0].strip()
            if key in updates:
                out.append(f"{key}={updates[key]}")
                seen.add(key)
                continue
        out.append(line)
    for key, value in updates.items():
        if key not in seen:
            out.append(f"{key}={value}")
    ENV_PATH.write_text("\n".join(out) + "\n")


def secrets(env: dict[str, str]) -> list[str]:
    values = [env.get("TIKTOK_SHOP_APP_SECRET", ""), env.get("TIKTOK_SHOP_APP_SECRET_NEXT", "")]
    result = []
    for value in values:
        if value and value not in result:
            result.append(value)
    return result


def sign(secret: str, path: str, params: dict[str, str], body: str = "") -> str:
    keys = sorted(k for k in params if k not in ("sign", "access_token"))
    base = secret + path + "".join(f"{k}{params[k]}" for k in keys) + body + secret
    return hmac.new(secret.encode(), base.encode(), hashlib.sha256).hexdigest()


def request_json(
    url: str,
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
    method: str = "GET",
) -> dict:
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers=headers or {"Accept": "application/json"},
    )
    try:
        body = urllib.request.urlopen(req, timeout=30).read().decode()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode()
        raise RuntimeError(f"HTTP {exc.code}: {body[:400]}") from exc
    data = json.loads(body)
    if data.get("code") != 0:
        raise RuntimeError(f"API error {data.get('code')}: {data.get('message')}")
    return data


def api_get(path: str, params: dict[str, str], env: dict[str, str]) -> dict:
    token = env["TIKTOK_SHOP_ACCESS_TOKEN"]
    last_error = "no usable app secret"
    for secret in secrets(env):
        query = dict(params)
        query["app_key"] = env["TIKTOK_SHOP_APP_KEY"]
        query["timestamp"] = str(int(time.time()))
        query["sign"] = sign(secret, path, query)
        url = f"{OPEN_API}{path}?{urllib.parse.urlencode(query)}"
        try:
            return request_json(url, {
                "x-tts-access-token": token,
                "Content-Type": "application/json",
                "Accept": "application/json",
            })
        except RuntimeError as exc:
            message = str(exc)
            if "106001" in message or "sign' query parameter is invalid" in message:
                last_error = message
                continue
            raise
    raise RuntimeError(f"signature rejected by every configured secret: {last_error}")


def api_post(path: str, params: dict[str, str], body: dict, env: dict[str, str]) -> dict:
    return api_request(path, params, body, env, "POST")


def api_put(path: str, params: dict[str, str], body: dict, env: dict[str, str]) -> dict:
    return api_request(path, params, body, env, "PUT")


def api_request(
    path: str,
    params: dict[str, str],
    body: dict,
    env: dict[str, str],
    method: str,
) -> dict:
    payload = json.dumps(body, separators=(",", ":"))
    token = env["TIKTOK_SHOP_ACCESS_TOKEN"]
    last_error = "no usable app secret"
    for secret in secrets(env):
        query = dict(params)
        query["app_key"] = env["TIKTOK_SHOP_APP_KEY"]
        query["timestamp"] = str(int(time.time()))
        query["sign"] = sign(secret, path, query, payload)
        url = f"{OPEN_API}{path}?{urllib.parse.urlencode(query)}"
        try:
            return request_json(
                url,
                {
                    "x-tts-access-token": token,
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                data=payload.encode(),
                method=method,
            )
        except RuntimeError as exc:
            message = str(exc)
            if "106001" in message or "sign' query parameter is invalid" in message:
                last_error = message
                continue
            raise
    raise RuntimeError(f"signature rejected by every configured secret: {last_error}")


def refresh_token(env: dict[str, str]) -> dict[str, str]:
    for secret in secrets(env):
        params = urllib.parse.urlencode({
            "app_key": env["TIKTOK_SHOP_APP_KEY"],
            "app_secret": secret,
            "refresh_token": env["TIKTOK_SHOP_REFRESH_TOKEN"],
            "grant_type": "refresh_token",
        })
        data = request_json(f"{AUTH_API}/api/v2/token/refresh?{params}")["data"]
        updates = {
            "TIKTOK_SHOP_ACCESS_TOKEN": data["access_token"],
            "TIKTOK_SHOP_REFRESH_TOKEN": data["refresh_token"],
            "TIKTOK_SHOP_ACCESS_EXPIRE_IN": str(data["access_token_expire_in"]),
            "TIKTOK_SHOP_REFRESH_EXPIRE_IN": str(data["refresh_token_expire_in"]),
        }
        write_env(updates)
        env.update(updates)
        return data
    raise RuntimeError("token refresh rejected by every configured secret")


def ensure_token(env: dict[str, str]) -> None:
    expire_at = int(env.get("TIKTOK_SHOP_ACCESS_EXPIRE_IN", "0") or 0)
    if expire_at and expire_at - time.time() > 120:
        return
    refresh_token(env)


def get_shops(env: dict[str, str]) -> list[dict]:
    ensure_token(env)
    data = api_get("/authorization/202309/shops", {}, env)
    return data["data"].get("shops", [])


def get_active_products(env: dict[str, str], page_size: int = 100) -> list[dict]:
    ensure_token(env)
    shops = get_shops(env)
    if not shops:
        raise RuntimeError("no authorized shops")
    cipher = shops[0]["cipher"]
    products: list[dict] = []
    page_token = ""
    for _ in range(50):
        params = {"shop_cipher": cipher, "page_size": str(page_size)}
        if page_token:
            params["page_token"] = page_token
        data = api_post(
            "/product/202502/products/search",
            params,
            {"status": "ACTIVATE"},
            env,
        )["data"]
        products.extend(data.get("products", []))
        page_token = data.get("next_page_token", "")
        if not page_token:
            break
    return products


def get_product_performance(
    env: dict[str, str],
    start: str,
    end: str,
    status: str = "LIVE",
    page_size: int = 100,
) -> tuple[list[dict], str]:
    ensure_token(env)
    shops = get_shops(env)
    if not shops:
        raise RuntimeError("no authorized shops")
    cipher = shops[0]["cipher"]
    products: list[dict] = []
    page_token = ""
    latest = ""
    for _ in range(50):
        params = {
            "shop_cipher": cipher,
            "start_date_ge": start,
            "end_date_lt": end,
            "page_size": str(page_size),
            "currency": "LOCAL",
            "product_status_filter": status,
            "sort_field": "gmv",
            "sort_order": "DESC",
        }
        if page_token:
            params["page_token"] = page_token
        data = api_get(PERF_PATH, params, env)["data"]
        latest = data.get("latest_available_date", latest)
        products.extend(data.get("products", []))
        page_token = data.get("next_page_token", "")
        if not page_token:
            break
    return products, latest


HEADER_CN = {
    "product_id": "商品ID",
    "title": "商品标题",
    "status": "状态",
    "has_performance_data": "是否有流量数据",
    "impressions": "曝光量",
    "unique_impressions": "去重曝光量",
    "clicks": "点击量",
    "unique_clicks": "去重点击量",
    "ctr": "点击率",
    "orders": "订单数",
    "items_sold": "销量",
    "gmv": "GMV",
    "currency": "币种",
    "sku_count": "SKU数",
}


def write_csv(out: Path, rows: list[dict]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else ["product_id"]
    with out.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[HEADER_CN.get(f, f) for f in fields])
        writer.writeheader()
        for row in rows:
            writer.writerow({HEADER_CN.get(k, k): v for k, v in row.items()})


def rows_for_csv(products: list[dict]) -> list[dict]:
    rows = []
    for product in products:
        total = product.get("total_performance") or {}
        gmv = total.get("gmv") or {}
        rows.append({
            "product_id": product.get("id"),
            "impressions": total.get("product_impressions", 0),
            "unique_impressions": total.get("unique_product_impressions", 0),
            "clicks": total.get("product_clicks", 0),
            "unique_clicks": total.get("unique_clicks", 0),
            "ctr": total.get("ctr", "0"),
            "orders": total.get("orders", 0),
            "items_sold": total.get("items_sold", 0),
            "gmv": gmv.get("amount", "0"),
            "currency": gmv.get("currency", ""),
        })
    return rows


def cmd_shops(_args: argparse.Namespace) -> None:
    env = read_env()
    for shop in get_shops(env):
        print({**shop, "cipher": f"len={len(shop.get('cipher', ''))}"})


def cmd_products(args: argparse.Namespace) -> None:
    env = read_env()
    products = get_active_products(env)
    print(f"active_products={len(products)}")
    if args.out:
        out = Path(args.out)
        rows = [{
            "product_id": product.get("id"),
            "title": (product.get("title") or "").replace("\n", " ").strip(),
            "status": product.get("status"),
            "sku_count": len(product.get("skus") or []),
        } for product in products]
        write_csv(out, rows)
        print(f"out={out}")


def cmd_views(args: argparse.Namespace) -> None:
    env = read_env()
    if args.active_only:
        active = get_active_products(env)
        products, latest = get_product_performance(env, args.start, args.end, "ALL", args.page_size)
        by_id = {product.get("id"): product for product in products}
        rows = []
        for product in active:
            total = (by_id.get(product.get("id")) or {}).get("total_performance") or {}
            gmv = total.get("gmv") or {}
            rows.append({
                "product_id": product.get("id"),
                "title": (product.get("title") or "").replace("\n", " ").strip(),
                "status": product.get("status"),
                "has_performance_data": "yes" if product.get("id") in by_id else "no",
                "impressions": total.get("product_impressions", 0),
                "unique_impressions": total.get("unique_product_impressions", 0),
                "clicks": total.get("product_clicks", 0),
                "unique_clicks": total.get("unique_clicks", 0),
                "ctr": total.get("ctr", "0"),
                "orders": total.get("orders", 0),
                "items_sold": total.get("items_sold", 0),
                "gmv": gmv.get("amount", "0"),
                "currency": gmv.get("currency", ""),
            })
        rows.sort(key=lambda row: (-int(row["impressions"] or 0), row["title"]))
    else:
        products, latest = get_product_performance(env, args.start, args.end, args.status, args.page_size)
        rows = rows_for_csv(products)
    out = Path(args.out)
    write_csv(out, rows)
    impressions = sum(int(row["impressions"] or 0) for row in rows)
    clicks = sum(int(row["clicks"] or 0) for row in rows)
    extra = ""
    if args.active_only:
        with_data = sum(1 for row in rows if row["has_performance_data"] == "yes")
        extra = f" active={len(rows)} with_data={with_data}"
    print(f"products={len(rows)}{extra} impressions={impressions} clicks={clicks} latest={latest} out={out}")


def main() -> None:
    parser = argparse.ArgumentParser(description="TikTok Shop Open API helper")
    sub = parser.add_subparsers(dest="command", required=True)

    shops = sub.add_parser("shops", help="list authorized shops")
    shops.set_defaults(func=cmd_shops)

    products = sub.add_parser("products", help="count Seller Center active products")
    products.add_argument("--out", default="", help="optional CSV path")
    products.set_defaults(func=cmd_products)

    views = sub.add_parser("views", help="export product performance; --active-only joins active products")
    views.add_argument("--start", required=True, help="inclusive date YYYY-MM-DD")
    views.add_argument("--end", required=True, help="exclusive date YYYY-MM-DD")
    views.add_argument("--status", default="LIVE", choices=["LIVE", "INACTIVE", "ALL"])
    views.add_argument("--active-only", action="store_true", help="use active product list (114) and fill zero-data rows")
    views.add_argument("--page-size", type=int, default=100)
    views.add_argument("--out", default="data/tiktok/product_performance.csv")
    views.set_defaults(func=cmd_views)

    args = parser.parse_args()
    try:
        args.func(args)
    except Exception as exc:  # noqa: BLE001 - CLI boundary
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
