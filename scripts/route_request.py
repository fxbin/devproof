#!/usr/bin/env python3
"""
[INPUT]: 中英文请求文本。仅使用标准库，不读项目状态。
[OUTPUT]: 输出可选参考资料，包含工程原则和委托审查。保留离线对照参数。
[POS]: 文档查询工具。模型自行判断风险和执行范围。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import argparse
import json
import re

# --- 仅索引主题，同一请求可匹配多个主题 ---
TOPICS = {
    "migration": r"(?:数据库|数据|表结构|生产|schema|database|data)\s*(?:迁移|migrations?\b)|迁移(?:历史|脚本|漂移|核对)|\bmigration (?:drift|history|scripts?)",
    "measurement": r"量化优化|对比基线|性能基线|\b(?:benchmark|measured optimization)\b|(?:优化|降低|提升|减少|降到|提高|对比|\b(?:reduce|improve|optimi[zs]e|cut|lower|compare)\b).{0,40}(?:lcp|inp|cls|p\d\d|延迟|吞吐|耗时|latency|throughput|[0-9]\s*(?:ms|s\b|%))",
    "production": r"生产(?:环境|数据库|发布|部署|接口|配置|迁移)|上线(?:前|后|验收|检查)|发布(?:前|到线上|验收)|线上(?:版本|验证|回滚|验收)|\b(?:production|release readiness|ship or hold|release gate|live deploy(?:ment)?)\b",
    "debugging": r"反复(?:失败|修复)|屡次|多次.{0,12}失败|还是失败|仍然失败|\b(?:repeated attempts|recurring failure|still fail\w*|keeps? failing)\b",
    "review": (
        r"独立(?:复核|评审|审查|验证)|代码(?:审查|评审)|(?:审查|评审|复核).{0,15}(?:代码|变更|提交|diff|pr\b|mr\b|差异)"
        r"|(?:pr|mr)\s*(?:审查|评审)|(?:支付|权限|认证).{0,10}(?:代码变更|逻辑改动|模块重构)|大规模重构|(?:审查|评审).{0,8}迁移脚本|\bopen[- ]?code[- ]?review\b"
        r"|\b(?:independent(?:ly)? (?:review|verify|audit)|(?:code|pr|mr|pull request) review"
        r"|review (?:the |this |my )?(?:pr|mr|pull request|diff|commit|changes|code)|large refactor)\b"
    ),
    "handoff": r"(?:会话|开发|工作|上下文)交接|交接给|下个会话|\b(?:session (?:handoff|transfer)|hand off to)\b",
}
NEGATED = (
    r"(?:不要|不用|无需|禁止|不做|do not |don't |no |without )(?:再|帮我|执行|做|进行|run |an? )*\s*"
    r"(?:消融实验|技术选型|架构设计|ablation(?: study)?|部署|发布|上线|独立复核|代码审查|审查|评审|迁移"
    r"|open[- ]?code[- ]?review|ocr\b|code review|review|deploy|release|migrate|independent review)(?:到生产环境| to production)?"
)
EXPLANATION = r"^(?:请|please )?(?:解释|什么是|翻译|仅翻译|what is\b|explain\b|translate\b)"
COPY_EDIT = r"(?:修|改|纠正|校对|fix|correct).{0,35}(?:错别字|拼写|标点|文案|typo|spelling|punctuation)"


def actionable_clauses(text: str) -> list[str]:
    """解释中的并列名词不触发阅读。新动作可恢复匹配。"""
    result = []
    for sentence in re.split(r"[。！？；;\n]|[.!?](?:\s+|$)", text):
        explaining = False
        for part in re.split(r"[，,]", sentence):
            part = part.strip()
            if re.match(EXPLANATION, part):
                explaining = True
            elif re.match(r"然后|再|并|请|审查|检查|(?:then|review|check)\b", part):
                explaining = False
            if not explaining and not re.search(COPY_EDIT, part):
                result.append(re.sub(NEGATED, "", part))
    return result


# --- 方法可叠加，保留原验证主题的优先顺序 ---
PRINCIPLES = {
    "first-principles": (
        r"第一性原理|技术选型|(?:新?功能|架构|系统|方案)设计|设计.{0,16}(?:功能|架构|系统|网关)"
        r"|[a-z][\w.-]+\s*还是\s*[a-z][\w.-]+.{0,12}(?:合适|选|更好)"
        r"|\b[\w.-]+ or [\w.-]+ for .{0,24}(?:cache|search|storage|queue|database)\b"
        r"|(?:是否|要不要|有没有必要|需要).{0,10}(?:引入|接入|上|使用)(?:\s*[a-z]|缓存|消息队列)"
        r"|\b(?:first principles|technology (?:choice|selection)|system design|feature design"
        r"|design (?:an? |the )?.{0,35}(?:feature|architecture|system|gateway)|should we (?:add|use|adopt) (?:an? )?(?:redis|cache|queue|database|service|framework))\b"
    ),
    "ablation": (
        r"消融(?:实验|研究|分析|测试)|(?:各自|分别(?!看)|每[个项种]).{0,16}(?:贡献|效果|收益|起了多大作用)"
        r"|(?:哪一个|哪一项|哪项).{0,20}(?:变快|起作用|贡献)|(?:关掉?|禁用)\s*[a-z]\s*(?:为|后)?\s*\d+\s*ms\b"
        r"|which (?:change|optimization).{0,25}(?:faster|improved|helped)"
        r"|(?:逐项|分别|单独).{0,6}(?:关闭|禁用|移除).{0,20}(?:影响|效果|变化)"
        r"|\b(?:ablation|ablate|isolate (?:the )?(?:effect|impact)|contribution of each)\b"
    ),
    "occam": (
        r"奥卡[姆木]剃刀|过度(?:设计|抽象|工程化)|架构(?:简化|重构)|(?:精简|简化).{0,8}(?:架构|抽象|设计)"
        r"|(?:can|should) we remove .{0,20}(?:layer|abstraction|dependency)"
        r"|(?:能否|能不能|是否可以).{0,8}(?:删|去掉|移除).{0,10}(?:层|抽象|依赖)"
        r"|\b(?:occam['’]s razor|over[- ]?engineer\w*|simplify (?:this |the )?(?:architecture|design))\b"
    ),
}


def method_hints(clauses: list[str], topics: list[str]) -> list[str]:
    methods = {key for key, pattern in PRINCIPLES.items() if any(re.search(pattern, part) for part in clauses)}
    if "first-principles" in methods or "review" in topics:
        methods.add("occam")
    if "measurement" in topics or "debugging" in topics:
        methods.add("first-principles")
    return [name for name in PRINCIPLES if name in methods]


def suggest(text: str) -> dict:
    """索引只推荐阅读，不判定权限或排除风险。"""
    clauses = actionable_clauses(text.lower().strip())
    topics = [
        topic for topic, pattern in TOPICS.items()
        if any(re.search(pattern, part) for part in clauses)
    ]
    methods = method_hints(clauses, topics)
    if methods:
        topics.append("engineering-principles")
    return {
        "principles": methods,
        "view": "reading-hints/v2",
        "advisory_only": True,
        "workflow_bundle": topics[0] if topics else "direct",
        "next_read": [f"references/{topic}.md" for topic in topics],
        "intent_confirmation_required": False,
        "checks": {"harness_required": False, "team_engine_required": False, "acceptance_gates": []},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Suggest reading only. No logging or execution.")
    parser.add_argument("--text", required=True)
    parser.add_argument("--view", choices=("summary", "full"), default="summary")
    parser.add_argument("--no-event-log", action="store_true", help="Compatibility flag. Logging is always off.")
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    print(json.dumps(suggest(args.text), indent=2 if args.pretty else None))
