#!/usr/bin/env python3
"""
[INPUT]: 中英文请求文本。仅使用标准库，不读项目状态。
[OUTPUT]: 输出可选参考资料，包含委托审查。保留离线对照参数。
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
        r"独立(?:复核|评审|审查|验证)|代码(?:审查|评审)|(?:审查|评审|复核).{0,15}(?:代码|变更|提交|pr\b|mr\b|差异)"
        r"|(?:pr|mr)\s*(?:审查|评审)|(?:支付|权限|认证).{0,10}(?:代码变更|逻辑改动|模块重构)|大规模重构|(?:审查|评审).{0,8}迁移脚本|\bopen[- ]?code[- ]?review\b"
        r"|\b(?:independent(?:ly)? (?:review|verify|audit)|(?:code|pr|mr|pull request) review"
        r"|review (?:the |this |my )?(?:pr|mr|pull request|diff|commit|changes|code)|large refactor)\b"
    ),
    "handoff": r"(?:会话|开发|工作|上下文)交接|交接给|下个会话|\b(?:session (?:handoff|transfer)|hand off to)\b",
}
NEGATED = r"(?:不要|不用|无需|禁止|do not |don't |no )(?:再|帮我|执行)?(?:部署|发布|上线|独立复核|代码审查|审查代码|迁移|code review|review code|deploy|release|migrate|independent review)(?:到生产环境| to production)?"
EXPLANATION = r"^(?:请)?(?:解释|什么是|翻译|仅翻译|what is\b|explain\b|translate\b)"


def suggest(text: str) -> dict:
    """索引只推荐阅读，不判定权限或排除风险。"""
    text = re.sub(NEGATED, "", text.lower().strip())
    clauses = re.split(r"[。；;\n]|[，,]\s*|\.(?:\s+|$)", text)
    topics = [
        topic for topic, pattern in TOPICS.items()
        if any(not re.match(EXPLANATION, part.strip()) and re.search(pattern, part) for part in clauses)
    ]
    return {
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
