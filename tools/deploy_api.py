# -*- coding: utf-8 -*-
"""git push 不可用时，用 GitHub Git Data API 推送本地提交到远端分支。

用法：在项目根目录执行  python tools/deploy_api.py [token]
token 缺省时从 ~/.git-credentials 里读取 github.com 的 PAT。
会把本地 HEAD 的全部变更文件推送到 main 与 gh-pages 两个分支。
"""
import base64
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWNER = "mfujun2025"
REPO = "diancifa"
API = "https://api.github.com/repos/%s/%s" % (OWNER, REPO)


def load_token():
    if len(sys.argv) > 1:
        return sys.argv[1]
    path = os.path.expanduser("~/.git-credentials")
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            m = re.match(r"https://([^:]+):([^@]+)@github\.com", line.strip())
            if m:
                return m.group(2).strip()
    raise SystemExit("未找到 GitHub token：传参或检查 ~/.git-credentials")


def call(method, path, token, body=None):
    url = API + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:500]
        raise SystemExit("API %s %s -> %s\n%s" % (method, path, e.code, detail))


def changed_files():
    import subprocess
    out = subprocess.check_output(
        ["git", "diff", "--name-only", "HEAD~1", "HEAD"], cwd=ROOT
    ).decode("utf-8")
    return [p for p in (x.strip() for x in out.splitlines()) if p]


def head_message():
    import subprocess
    return subprocess.check_output(
        ["git", "log", "-1", "--format=%s"], cwd=ROOT
    ).decode("utf-8").strip()


def push_branch(token, branch):
    ref = call("GET", "/git/refs/heads/" + branch, token)
    base_tree = ref["object"]["sha"]
    files = changed_files()
    entries = []
    for path in files:
        full = os.path.join(ROOT, path.replace("/", os.sep))
        with open(full, "rb") as fh:
            blob = call("POST", "/git/blobs", token, {
                "content": base64.b64encode(fh.read()).decode("ascii"),
                "encoding": "base64",
            })
        entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
    tree = call("POST", "/git/trees", token, {
        "base_tree": base_tree, "tree": entries,
    })
    base_commit = ref["object"]["sha"]
    commit = call("POST", "/git/commits", token, {
        "message": head_message(),
        "tree": tree["sha"], "parents": [base_commit],
    })
    call("PATCH", "/git/refs/heads/" + branch, token, {
        "sha": commit["sha"], "force": True,
    })
    print("[%s] 已推送 %d 个文件 -> %s" % (branch, len(files), commit["sha"][:8]))


def main():
    token = load_token()
    for branch in ("main", "gh-pages"):
        push_branch(token, branch)


if __name__ == "__main__":
    main()
