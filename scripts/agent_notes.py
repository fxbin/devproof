"""
[INPUT]: 决策目录第一层的日期笔记和索引，或指定提交中的同名文件。
[OUTPUT]: 校验替代关系，生成生效索引，界定进度和原始证据目录。
[POS]: 供项目记忆与合并检查共用。只解析同主题追加链。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
from datetime import date
from pathlib import PurePosixPath
import re
import os

NOTES = ".agents/notes"
STATE = ".agents/state"
LOCAL_DIRS = (STATE, ".agents/evidence")
INDEX = "README.md"
MARKER = "<!-- DevProof Agent Notes -->"
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
NAME = rf"[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}-{SLUG}\.md"
HEADINGS = ("决定", "依据", "放弃的方案", "影响与复议条件")


def git_environment():
    """只以指定工作树定位 Git 数据和索引。"""
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def local_state(path):
    normalized = "/" + PurePosixPath(path.lower()).as_posix() + "/"
    return any("/" + directory + "/" in normalized for directory in LOCAL_DIRS)


def note_path(path):
    name = path.removeprefix(NOTES + "/")
    return name != path and (name == INDEX or bool(re.fullmatch(NAME, name)))


def field(value):
    value = value.strip()
    require(value and len(value.splitlines()) == 1 and "\x00" not in value, "expected one nonempty line")
    return value


def slug(value):
    require(re.fullmatch(SLUG, value) and len(value) <= 80, "use a short lowercase slug")
    return value


def make_note(topic, title, previous, values):
    link = f"[{previous}]({previous})" if previous else "-"
    header = f"# {field(title)}\n\nTopic: {slug(topic)}\nSupersedes: {link}\n"
    return header + "".join(f"\n## {key}\n{field(v)}\n" for key, v in zip(HEADINGS, values, strict=True))


def parse(name, text):
    require(re.fullmatch(NAME, name), f"invalid note filename: {name}")
    date.fromisoformat(name[:10])
    lines = text.splitlines()
    require(len(lines) == 16 and lines[0].startswith("# ") and lines[2].startswith("Topic: ")
            and lines[3].startswith("Supersedes: "), f"invalid decision format: {name}")
    topic = slug(lines[2][7:])
    previous = lines[3][12:]
    match = re.fullmatch(rf"\[({NAME})\]\(\1\)", previous)
    require(previous == "-" or match, f"invalid replacement link: {name}")
    parent = match[1] if match else None
    values = [lines[n] for n in (6, 9, 12, 15)]
    title = field(lines[0][2:])
    require(make_note(topic, title, parent, values).splitlines() == lines, f"invalid sections: {name}")
    return {"name": name, "topic": topic, "title": title, "previous": parent}


def resolve(files):
    """每个主题只有一条从首条记录到当前记录的链。"""
    records = {name: parse(name, body) for name, body in files.items() if name != INDEX}
    parents = set()
    for key, item in records.items():
        prev = item["previous"]
        if prev:
            require(prev in records, f"broken replacement: {key}")
            require(records[prev]["topic"] == item["topic"], f"topic mismatch: {key}")
            require(prev not in parents, f"conflicting replacements: {prev}")
            parents.add(prev)
    active, visited = {}, set()
    for key in sorted(records.keys() - parents):
        topic = records[key]["topic"]
        require(topic not in active, f"multiple active decisions: {topic}")
        active[topic] = key
        while key:
            visited.add(key)
            key = records[key]["previous"]
    require(visited == records.keys(), "cyclic replacement")
    return active, records


def render_index(files):
    active, records = resolve(files)
    lines = [MARKER, "# Agent Notes", "", "按主题列出生效决定。打开笔记可沿链接追溯历史。", ""]
    for topic, name in sorted(active.items()):
        lines.append(f"- `{topic}` · [{name}]({name}) — {records[name]['title']}")
    return "\n".join(lines) + "\n"


def validate(files):
    if files:
        require(files.get(INDEX) == render_index(files), "missing or stale Agent Notes index")
