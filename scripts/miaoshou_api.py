#!/usr/bin/env python3
"""Miaoshou Open Platform client for this workspace.

Base URL: https://openapi-erp.91miaoshou.com (POST + JSON only)
Sign:     HmacSHA256(appSecret, appSecret + path + timestamp + appKey + body + appSecret)
          lowercase hex; timestamp is seconds; path has no domain and no query string.
Headers:  x-app-key, x-timestamp, x-sign
Credentials live in .env.local (gitignored): MIAOSHOU_APP_ID / MIAOSHOU_APP_SECRET.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env.local"
BASE_URL = "https://openapi-erp.91miaoshou.com"


def read_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for line in ENV_PATH.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            env[key] = value
    return env


def credentials(env: dict[str, str]) -> tuple[str, str]:
    app_id = env.get("MIAOSHOU_APP_ID", "")
    app_secret = env.get("MIAOSHOU_APP_SECRET", "")
    if not app_id or not app_secret:
        raise RuntimeError("missing MIAOSHOU_APP_ID / MIAOSHOU_APP_SECRET in .env.local")
    return app_id, app_secret


def sign(app_secret: str, path: str, timestamp: int, app_id: str, body: str) -> str:
    content = app_secret + path + str(timestamp) + app_id + body + app_secret
    return hmac.new(app_secret.encode(), content.encode(), hashlib.sha256).hexdigest()


def api_post(path: str, body: dict | None, env: dict[str, str]) -> dict:
    app_id, app_secret = credentials(env)
    payload = "" if body is None else json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    timestamp = int(time.time())
    headers = {
        "x-app-key": app_id,
        "x-timestamp": str(timestamp),
        "x-sign": sign(app_secret, path, timestamp, app_id, payload),
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    request = urllib.request.Request(
        BASE_URL + path,
        data=payload.encode() if payload else None,
        method="POST",
        headers=headers,
    )
    try:
        raw = urllib.request.urlopen(request, timeout=30).read().decode()
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        raise RuntimeError(f"HTTP {exc.code}: {raw[:400]}") from exc
    data = json.loads(raw)
    if data.get("result") != "success":
        raise RuntimeError(f"{data.get('code')}: {data.get('message')}")
    return data.get("data") or {}


def get_shops(env: dict[str, str], platform: str, site: str, page_size: int = 100) -> list[dict]:
    shops: list[dict] = []
    page = 1
    while True:
        data = api_post(
            "/open/v1/product/shop/shop/get_shop_list",
            {"platform": platform, "site": site, "pageNo": page, "pageSize": page_size},
            env,
        )
        batch = data.get("shopList") or []
        shops.extend(batch)
        if len(batch) < page_size:
            return shops
        page += 1


def expiry_note(gmt_expire: str) -> str:
    try:
        expire = datetime.strptime(gmt_expire, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return ""
    hours = (expire - datetime.now()).total_seconds() / 3600
    if hours < 0:
        return " 已过期"
    if hours < 24 * 7:
        return f" 临期{hours:.0f}小时"
    return ""


def cmd_shops(args: argparse.Namespace) -> None:
    env = read_env()
    shops = get_shops(env, args.platform, args.site, args.page_size)
    for shop in shops:
        expire = shop.get("gmtExpire") or ""
        print(
            f"{shop.get('shopId')}\t{shop.get('platform')}/{shop.get('site')}"
            f"\t{shop.get('platformShopName')}\tstatus={shop.get('status')}"
            f"\tgmtExpire={expire}{expiry_note(expire)}"
        )
    print(f"shops={len(shops)}")


def cmd_call(args: argparse.Namespace) -> None:
    if not args.path.startswith("/open/"):
        raise RuntimeError("path must start with /open/")
    env = read_env()
    body = json.loads(args.body) if args.body else None
    data = api_post(args.path, body, env)
    print(json.dumps(data, ensure_ascii=False, indent=1))


def main() -> None:
    parser = argparse.ArgumentParser(description="Miaoshou Open Platform helper")
    sub = parser.add_subparsers(dest="command", required=True)

    shops = sub.add_parser("shops", help="list authorized shops")
    shops.add_argument("--platform", default="tiktok")
    shops.add_argument("--site", default="MY")
    shops.add_argument("--page-size", type=int, default=100)
    shops.set_defaults(func=cmd_shops)

    call = sub.add_parser("call", help="signed POST to any /open/ endpoint")
    call.add_argument("--path", required=True, help="e.g. /open/v1/product/shop/shop/get_shop_list")
    call.add_argument("--body", default="", help="JSON request body; omit for no-body endpoints")
    call.set_defaults(func=cmd_call)

    args = parser.parse_args()
    try:
        args.func(args)
    except Exception as exc:  # noqa: BLE001 - CLI boundary
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
