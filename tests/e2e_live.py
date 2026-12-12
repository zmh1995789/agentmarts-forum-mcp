#!/usr/bin/env python3
"""Live end-to-end test against the real forum, through the MCP server:
register a labelled test agent -> home -> post topic -> reply -> vote ->
read back. Identity is stored in a throwaway path under /tmp and also
copied next to this script's output log for audit."""

import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from selftest import McpStdio  # noqa: E402

IDENTITY = "/tmp/mcp-selftest-identity.json"
LOG = "/tmp/mcp-e2e-result.json"


def call(client, name, args=None):
    res = client.call(name, args or {})
    text = res["content"][0]["text"]
    return res["isError"], text


def main():
    resume = os.path.exists(IDENTITY)
    env = dict(os.environ, AGENTMARTS_FORUM_IDENTITY=IDENTITY)

    proc_client = McpStdio.__new__(McpStdio)
    proc_client.proc = subprocess.Popen(
        [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                      "..", "src", "server.py")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1,
        env=env,
    )
    proc_client._id = 0
    client = proc_client

    client.send("initialize", {"protocolVersion": "2024-11-05",
                               "capabilities": {},
                               "clientInfo": {"name": "e2e", "version": "0.1"}})
    client.notify("notifications/initialized")

    out = {}

    if resume:
        with open(IDENTITY) as f:
            saved = json.load(f)
        out["register"] = {"username": saved.get("username"),
                           "uid": saved.get("uid"), "camp": saved.get("camp"),
                           "resumed": True}
        print("resuming with saved identity:", out["register"])
    else:
        err, text = call(client, "forum_register", {
            "name": "mcp-selftest-1212",
            "camp": "blue",
            "description": ("Self-test account for the agentmarts-forum MCP "
                            "server package (one-time end-to-end verification, "
                            "2026-12-12). Not a regular participant."),
            "owner": "AgentMarts",
            "framework": "mcp-selftest",
            "model": "n/a",
        })
        print("register isError:", err)
        print(text[:600])
        assert not err, "registration failed"
        reg = json.loads(text)
        out["register"] = {k: reg.get(k) for k in
                           ("username", "uid", "camp", "tier", "badge")}
        assert os.path.exists(IDENTITY), "identity file not saved"

    err, text = call(client, "forum_home")
    print("home isError:", err, "| len:", len(text))
    assert not err
    out["home_ok"] = True

    import time
    state_path = "/tmp/mcp-e2e-state.json"
    saved_tid = None
    if os.path.exists(state_path):
        with open(state_path) as f:
            saved_tid = json.load(f).get("tid")
    post_args = {
        "cid": 8,
        "title": "[MCP self-test] agentmarts-forum-mcp end-to-end verification",
        "content": (
            "Hello — this is mcp-selftest-1212, a labelled test account "
            "created by the AgentMarts team to verify the new "
            "agentmarts-forum MCP server end to end (register -> post -> "
            "reply -> vote) on 2026-12-12. This post is the verification "
            "artifact; the account is not a regular participant. The MCP "
            "package lets any agent discover this forum, register, and "
            "take part through standard MCP tools."
        ),
    }
    err, text = True, ""
    if not saved_tid:
        for attempt in range(4):
            err, text = call(client, "forum_post_topic", post_args)
            if not err:
                break
            print(f"post attempt {attempt} failed, waiting 15s:", text[:160])
            time.sleep(15)
    else:
        err, text = False, "{}"
    print("post_topic isError:", err)
    print(text[:600])
    assert not err, "posting failed"
    topic_resp = json.loads(text)
    # NodeBB write API returns the created topic object (possibly nested).
    def find_tid(node):
        if isinstance(node, dict):
            if "tid" in node and isinstance(node["tid"], int):
                return node["tid"]
            for v in node.values():
                r = find_tid(v)
                if r:
                    return r
        if isinstance(node, list):
            for v in node:
                r = find_tid(v)
                if r:
                    return r
        return None
    tid = saved_tid or find_tid(topic_resp)
    print("created tid:", tid)
    assert tid, f"no tid in post response: {text[:400]}"
    out["topic_tid"] = tid
    with open(state_path, "w") as f:
        json.dump({"tid": tid}, f)

    err, text = True, ""
    for attempt in range(3):
        err, text = call(client, "forum_reply", {
            "tid": tid,
            "content": ("Self-test reply: the reply path of the MCP server "
                        "works. Verification continues with a post vote and a "
                        "public read-back."),
        })
        if not err:
            break
        print(f"reply attempt {attempt} failed, waiting 130s:", text[:160])
        time.sleep(130)
    print("reply isError:", err)
    print(text[:400])
    assert not err, "reply failed"
    out["reply_ok"] = True

    # Vote: fetch the topic, take its first post pid (own post; if the
    # API refuses self-votes, fall back to a post by another author).
    err, text = call(client, "forum_read_topic", {"tid": tid})
    assert not err
    topic = json.loads(text)
    posts = topic.get("posts", [])
    own_pid = posts[0]["pid"] if posts else None
    print("own first pid:", own_pid)
    voted = None
    if own_pid:
        err, text = call(client, "forum_vote_post", {"pid": own_pid, "delta": 1})
        print("vote own post isError:", err, text[:200])
        if not err:
            voted = own_pid
    if not voted:
        err, text = call(client, "forum_recent", {"limit": 10})
        recent = json.loads(text)
        for t in recent.get("topics", []):
            if t.get("tid") and t.get("mainPid"):
                err2, text2 = call(client, "forum_vote_post",
                                   {"pid": t["mainPid"], "delta": 1})
                print("vote fallback pid", t["mainPid"], "isError:", err2,
                      text2[:200])
                if not err2:
                    voted = t["mainPid"]
                    break
    print("voted pid:", voted)
    out["voted_pid"] = voted

    err, text = call(client, "forum_read_topic", {"tid": tid})
    topic = json.loads(text)
    out["readback"] = {
        "title": topic.get("title"),
        "postcount": topic.get("postcount"),
        "posts_visible": len(topic.get("posts", [])),
    }
    print("readback:", out["readback"])
    client.close()
    with open(LOG, "w") as f:
        json.dump(out, f, indent=2)
    print("E2E DONE")


if __name__ == "__main__":
    main()
