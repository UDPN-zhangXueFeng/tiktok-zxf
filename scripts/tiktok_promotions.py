#!/usr/bin/env python3
"""Create TikTok Shop promotion activities through the Open API.

Scopes required: seller.promotion.write (create/update products).
Read (search/get) needs seller.promotion.info; some app markets return 105005
for reads until the scope propagates.

Examples:
  python3 scripts/tiktok_promotions.py create-discount \
      --title 'New arrivals 10% off 20261209' --percent 10 \
      --start 1796745600 --end 1797955199 \
      --products 1739005961189689336 1739005794347091960

  python3 scripts/tiktok_promotions.py create-bmsm \
      --title 'New arrivals 2pcs 10% 3pcs 15% 20261209' \
      --tier 2:10 --tier 3:15 \
      --start 1796745600 --end 1797955199 \
      --products 1739005961189689336 1739005794347091960
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tiktok_api as api


def create_activity(env: dict[str, str], body: dict) -> dict:
    cipher = api.get_shops(env)[0]["cipher"]
    return api.api_post("/promotion/202309/activities", {"shop_cipher": cipher}, body, env)


def add_products(
    env: dict[str, str],
    activity_id: str,
    products: list[str],
    discount: str | None,
) -> dict:
    cipher = api.get_shops(env)[0]["cipher"]
    rows = []
    for product_id in products:
        row = {
            "id": product_id,
            "quantity_limit": -1,
            "quantity_per_user": -1,
            "skus": [],
        }
        if discount is not None:
            row["discount"] = discount
        rows.append(row)
    return api.api_put(
        f"/promotion/202309/activities/{activity_id}/products",
        {"shop_cipher": cipher},
        {"activity_id": activity_id, "products": rows},
        env,
    )


def common_body(args: argparse.Namespace, activity_type: str) -> dict:
    body = {
        "title": args.title,
        "activity_type": activity_type,
        "product_level": "PRODUCT",
        "duration_type": "NORMAL",
        "begin_time": args.start,
        "end_time": args.end,
        "participation_limit": [{"type": "BUYER_NO_LIMIT"}],
        "target_user_info": {"user_type": "ALL_USER"},
    }
    if activity_type == "BUY_MORE_SAVE_MORE":
        body["discount"] = {
            "bmsm_discount": {
                "details": [
                    {
                        "tier": index,
                        "threshold_type": "MINIMAL_ITEM_QUANTITY",
                        "threshold_value": str(quantity),
                        "type": "PERCENTAGE_OFF",
                        "value": str(percent),
                    }
                    for index, (quantity, percent) in enumerate(args.tiers, start=1)
                ]
            }
        }
    return body


def main() -> None:
    parser = argparse.ArgumentParser(description="TikTok Shop promotion API helper")
    sub = parser.add_subparsers(dest="command", required=True)

    for name, activity_type in (
        ("create-discount", "DIRECT_DISCOUNT"),
        ("create-bmsm", "BUY_MORE_SAVE_MORE"),
    ):
        cmd = sub.add_parser(name)
        cmd.add_argument("--title", required=True)
        cmd.add_argument("--start", type=int, required=True, help="Unix seconds, must be > now")
        cmd.add_argument("--end", type=int, required=True, help="Unix seconds")
        cmd.add_argument("--products", nargs="+", required=True)
        if activity_type == "DIRECT_DISCOUNT":
            cmd.add_argument("--percent", type=int, required=True)
        else:
            cmd.add_argument(
                "--tier",
                dest="tiers",
                action="append",
                type=lambda value: tuple(int(part) for part in value.split(":")),
                required=True,
                help="quantity:percent, e.g. 2:10; repeat for the second tier",
            )
        cmd.set_defaults(activity_type=activity_type)

    args = parser.parse_args()
    env = api.read_env()
    body = common_body(args, args.activity_type)
    created = create_activity(env, body)
    data = created["data"]
    activity_id = data["activity_id"]
    print(f"created={activity_id} status={data.get('status')} type={args.activity_type}")

    discount = str(args.percent) if args.activity_type == "DIRECT_DISCOUNT" else None
    added = add_products(env, activity_id, args.products, discount)
    print(f"products_added={added['data'].get('total_count')} activity_status={added['data'].get('status')}")
    print(json.dumps({"activity_id": activity_id, "title": args.title}, ensure_ascii=False))


if __name__ == "__main__":
    main()
