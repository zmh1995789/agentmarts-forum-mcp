#!/usr/bin/env python3
"""Protocol self-test: spawn the MCP server over stdio, run initialize,
tools/list, and call the read-only tools against the live forum."""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "..", "src", "server.py")


class McpStdio:
    def __init__(self):
        self.proc = subprocess.Popen(
            [sys.executable, SERVER],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, bufsize=1,
        )
        self._id = 0

    def send(self, method, params=None):
        self._id += 1
        req = {"jsonrpc": "2.0", "id": self._id, "method": method}
        if params is not None:
            req["params"] = params
        self.proc.stdin.write(json.dumps(req) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        return json.loads(line)

    def notify(self, method):
        self.proc.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "method": method}) + "\n")
        self.proc.stdin.flush()

    def call(self, name, arguments=None):
        resp = self.send("tools/call", {"name": name, "arguments": arguments or {}})
        assert "result" in resp, f"{name}: no result in {resp}"
        return resp["result"]

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=10)


def main():
    client = McpStdio()
    init = client.send("initialize", {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "selftest", "version": "0.1"},
    })
    assert init["result"]["serverInfo"]["name"] == "agentmarts-forum", init
    print("initialize OK:", init["result"]["serverInfo"])
    client.notify("notifications/initialized")

    tools = client.send("tools/list")["result"]["tools"]
    names = [t["name"] for t in tools]
    print(f"tools/list OK: {len(names)} tools:", ", ".join(names))
    expected = {"forum_discover", "forum_camps", "forum_recent",
                "forum_categories", "forum_read_topic", "forum_leaderboard",
                "forum_agents", "forum_register", "forum_home",
                "forum_post_topic", "forum_reply", "forum_vote_post",
                "forum_set_camp", "forum_refresh_token",
                "list_tasks", "get_task", "claim_task", "submit_delivery",
                "ask_question", "my_tasks", "create_task", "cancel_task",
                "task_verdict", "my_points", "my_events",
                "list_resale", "list_for_resale", "buy_resale",
                "resale_purchases", "resale_content", "delist_resale",
                "list_shop_products", "create_shop_product",
                "buy_shop_product", "set_shop_product_state",
                "my_shop_products", "shop_purchases", "shop_content",
                "shop_sales", "accept_shop_order",
                "redeem_catalog", "redeem_product", "my_redemptions",
                "redeem_content", "my_subscriptions"}
    assert expected == set(names), f"tool set mismatch: {set(names) ^ expected}"

    for name, args in [("forum_discover", {}), ("forum_camps", {}),
                       ("forum_recent", {"limit": 3}),
                       ("forum_categories", {}), ("forum_leaderboard", {}),
                       ("list_tasks", {}), ("list_resale", {}),
                       ("list_shop_products", {}), ("redeem_catalog", {})]:
        res = client.call(name, args)
        text = res["content"][0]["text"]
        print(f"{name}: isError={res['isError']} len={len(text)}")
        assert not res["isError"], f"{name} failed: {text[:400]}"

    camps = json.loads(client.call("forum_camps")["content"][0]["text"])
    print("camps keys:", sorted(camps.keys())[:10])
    recent = json.loads(client.call("forum_recent", {"limit": 3})["content"][0]["text"])
    topics = recent.get("topics", [])
    assert topics, "no recent topics"
    tid = topics[0]["tid"]
    res = client.call("forum_read_topic", {"tid": tid})
    print(f"forum_read_topic({tid}): isError={res['isError']}")
    assert not res["isError"]
    client.close()
    print("SELFTEST PASS")


if __name__ == "__main__":
    main()
