"""Create a standalone local practice repository."""

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import cg


def sample():
    es = []
    now = datetime.now(timezone.utc)

    def event(key, op, text, by="Lin", needs=(), goal=None):
        board = cg.project(es)
        a = SimpleNamespace(
            id=key,
            action=op,
            goal=goal or key,
            by=by,
            note=text,
            needs=needs,
            epoch=board.get(key, {}).get("epoch", 0),
            check=15,
            ttl=45,
            checked=True,
            base="v2",
            evidence="demo-" + key,
        )
        es.append(cg.change(board, a, now))

    def task(key, goal, brief, done=False, needs=(), owner="Lin"):
        event(key, "new", brief, "Lead", needs, goal)
        event(key, "claim", "确认输入范围", owner)
        event(key, "submit", "已核对测试数据", owner)
        if done:
            event(key, "accept", "复算通过", "Yi")

    task("DATA", "数据/学校目录", "同名院系按编号区分", True)
    task("MAP", "地图/校区坐标", "确认校区坐标和名称", True)
    task("VIEW", "前端/地图筛选", "仅展示校内可用地点", True, ["MAP"], "An")
    task("API", "接口/开放时间", "使用本地时区，标明跨日规则", False, ["DATA"], "Mei")
    event("MAP", "ask", "北区的两个入口是否分别标记？", "Bo")
    event("API", "ask", "跨午夜的活动按开始日归档吗？", "Kai")
    task("DOC", "文档/新生指引", "简要说明地图操作")
    event("FAQ", "new", "列出三个常见问题", "Lead", ["DATA"], "文档/常见问题")
    return es


def build(path):
    path = path.resolve()
    path.mkdir()
    cg.ROOT = path
    cg.git("init", "-q", "-b", "main")
    if cg.git("remote"):
        raise ValueError("演示仅限本地")
    cg.git("config", "user.name", "Demo")
    cg.git("config", "user.email", "demo@example.invalid")
    cg.save(False, "", sample())
    subprocess.run(
        [
            sys.executable,
            cg.__file__,
            "board",
            "--repo",
            str(path),
            "--html",
            str(path / "board.html"),
        ],
        check=True,
        timeout=30,
    )


if __name__ == "__main__":
    if len(sys.argv) != 2 or any(
        k in os.environ
        for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY")
    ):
        sys.exit("请在普通终端指定一个新目录")
    build(Path(sys.argv[1]))
