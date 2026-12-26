#!/usr/bin/env python3
"""
[INPUT]: 请求原文、引用屏蔽、动作否定和发布核验判断。
[OUTPUT]: 返回精简资料建议或显式请求的 v9.3 只读视图。
[POS]: 按需查询资料，日常开发直接执行。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import argparse
import json
import re

from request_intents import command_text, release_review_requested


# --- 只索引资料。关键词没有授权、否决和风险评级的作用。 ---
PRINCIPLES = {
    "first-principles": (
        r"第一性原理|技术选型|方案选型|(?:新?功能|架构|系统|方案)设计|设计.{0,16}(?:功能|架构|系统|网关)"
        r"|[a-z][a-z0-9_.+-]{0,48}\s*还是\s*[a-z][a-z0-9_.+-]{0,48}.{0,12}(?:合适|选|更好)"
        r"|(?:用|选)\s*[a-z][a-z0-9_.+-]*\s*还是\s*[a-z]|(?:选用|选|比较|对比)\s*[a-z][a-z0-9_.+-]*\s*(?:和|与|还是|vs\.?)\s*[a-z]"
        r"|\b[\w.-]+ or [\w.-]+ for .{0,24}(?:cache|search|storage|queue|database)\b"
        r"|(?:是否|要不要|有没有必要|需要|该不该).{0,10}(?:引入|接入|上|使用)(?:\s*[a-z]|缓存|消息队列)"
        r"|\b(?:first[- ]principles|technology (?:choice|selection)|system design|feature design"
        r"|design (?:an? |the )?.{0,35}(?:feature|architecture|system|gateway)|should we (?:add|use|adopt) (?:an? )?(?:redis|cache|queue|database|service|framework))\b"
    ),
    "ablation": (
        r"消融(?:实验|研究|分析|测试)?|(?:各自|分别(?!看)|每[个项种]).{0,16}(?:贡献|起了多大作用)"
        r"|(?:缓存|预取|压缩|模块|索引|优化|策略|组件|接口).{0,28}(?:各自|分别(?!看)|每[个项种]).{0,16}(?:效果|收益)"
        r"|(?:哪一个|哪一项|哪项|谁|哪个).{0,20}(?:变快|起作用|贡献|收益更大)|(?:关掉?|禁用)\s*[a-z]\s*(?:为|后)?\s*\d+\s*ms\b"
        r"|which (?:change|optimization).{0,25}(?:faster|improved|helped)"
        r"|(?:逐项|分别|单独).{0,6}(?:关闭|禁用|移除).{0,20}(?:影响|效果|变化)"
        r"|\b(?:ablation|ablate|isolate (?:the )?(?:effect|impact)|contribution of each)\b"
    ),
    "occam": (
        r"奥卡[姆木](?:剃刀)?|过度(?:设计|抽象|工程化)|架构(?:简化|重构)|(?:精简|简化).{0,8}(?:架构|抽象|设计)"
        r"|(?:能否|能不能|是否可以|要不要).{0,12}(?:层|抽象|依赖).{0,4}(?:删除|去掉|移除)"
        r"|(?:can|should) we remove .{0,20}(?:layer|abstraction|dependency)"
        r"|(?:能否|能不能|是否可以|要不要).{0,8}(?:删|去掉|移除).{0,10}(?:层|抽象|依赖)"
        r"|\b(?:occam(?:['’]s razor)?|over[- ]?engineer\w*|simplify (?:this |the )?(?:architecture|design))\b"
    ),
}


# 只把带有任务线索的续接请求视为查阅项目记忆。
RESUME = (
    r"(?:接续|续接)(?=\s+[a-z0-9_]|.{0,16}(?:任务|工作|进度|会话|断点))"
    r"|任务续接|(?:上个|上次|前一)(?:会话|任务).{0,6}接着做"
    r"|\b(?:resume|continue)\s+from (?:the |our )?(?:last |previous )?checkpoint\b"
    r"|\b(?:resume|continue)\s+.{0,24}\b(?:task|work|session)\b"
)
HISTORY = r"(?:核对|比对)迁移|数据库.{0,12}迁移|迁移(?:历史|记录|顺序|分叉|漂移)"
INDEPENDENT = r"独立(?:复核|审查|评审|验证)|\bindependent(?:ly)? (?:review|audit|verify|verification)\b"
TASK_REVIEW = r"任务(?:记录|完成状态|标为\s*done)|(?:只读复核|核对进度)\s+[a-z0-9]+[-_/][a-z0-9_./-]+"
READINGS = {
    "project-memory.md": (
        RESUME + "|" + TASK_REVIEW + r"|决策(?:笔记|历史|记录|依据|变更|索引)|重大决策|已否决|任务(?:状态|进度|断点)|(?:继续|接手|恢复|接续|续接).{0,8}(?:上次|之前|未完成|上回|任务)|上次.{0,8}做到哪"
        r"|(?:保留|记录|替代|推翻|回顾|查阅|覆盖|查看|查|看上次).{0,12}(?:决策|决定|否决的方案)"
        r"|\.agents/(?:notes|state)\b|\bagent (?:notes?|state)\b|\b(?:decision (?:log|notes?|history|records?)"
        r"|(?:record|supersede|revisit|preserve) .{0,32}(?:decision|rejected)"
        r"|task (?:state|progress|checkpoint))\b"
    ),
    "feedback-loop-first-protocol.md": r"repeated failures|反复(?:失败|修复)|屡次|多次.{0,12}失败|还是失败|仍然失败|\b(?:repeated attempts|recurring failure|still fail\w*|keeps? failing)\b",
    "iteration-protocol.md": r"多轮优化|量化优化|对比基线|性能基线|\b(?:benchmark|measured optimization)\b|(?:优化|提速|降低|提升|减少|降到|提高|对比|\b(?:reduce|improve|optimi[zs]e|cut|lower|compare)\b).{0,40}(?:lcp|inp|cls|p\d\d|延迟|吞吐|耗时|latency|throughput|[0-9]\s*(?:ms|s\b|%))",
    "migration.md": rf"\bmigrate (?:the |a )?(?:production )?(?:database|schema|data)\b|{HISTORY}|迁移脚本|(?:database|data|schema) migration|migration (?:history|drift)",
    "production-bound-delivery-protocol.md": rf"生产(?:环境|数据|发布|配置|迁移|版本|接口)|{HISTORY}|上线(?!了)|部署|线上(?:版本|验证)|production|deploy|(?:schema|database|data) migration|migration (?:history|drift)",
    "release-gate-playbook.md": r"发布(?:到|检查|证据)|发版|上线(?!了)",
    "adaptive-verification-protocol.md": INDEPENDENT + r"|支付|鉴权|认证|权限|凭据|不可逆|删除.{0,6}数据|独立验收|payment|auth(?:entication|orization)|permission|credential|irreversible",
    "delegated-review.md": (
        r"代码(?:审查|评审)|(?:审查|评审|复核).{0,16}(?:代码|变更|提交|diff|pr\b|mr\b|补丁|迁移脚本|差异)"
        r"|(?:pr|mr)\s*(?:审查|评审)|(?:支付|权限|认证).{0,10}(?:代码变更|逻辑改动|模块重构)|大规模重构"
        r"|\b(?:(?:code|pr|mr|pull request) review|review (?:the |this |my )?(?:pr|mr|pull request|diff|commit|changes|code)|large refactor)\b"
    ),
    "coordination-handoff-templates.md": r"交接|下个会话|handoff|session transfer",
    "git-workflow-playbook.md": r"合并分支|提交代码|推送到|git (?:commit|merge|push|revert)|merge (?:the |this )?(?:branch|pr)",
}

# --- 过滤被否定的动作，保留同一请求内其他动作和风险。 ---
DENIAL = (
    r"(?<![要能该])(?:不要|不用|无需|不必|禁止|禁用|不能|不许|不允许|不需要|请勿|不得|跳过|别|不(?!是))"
    r"|\b(?:do not|don['’]t|never|without|skip|disable|no)\b"
)
PREFIX = "(?:" + DENIAL + r")\s*(?:(?:再|继续|核对|复核|帮我|替我|真的|实际|直接|执行|做|进行|使用|用|运行|调用|任何|run|use|using|perform|do|any|an?|the)\s*){0,4}"
TOOL = r"(?:ocr|open[- ]?code[- ]?review)(?![a-z0-9_-])"
REVIEW = r"(?:代码(?:审查|评审)|审查|评审|(?:code )?review\b)"
TOOL_OPT_OUT = TOOL + r"(?!\s*(?:的)?(?:自动)?(?:更新|updates?))"
SKIP_OCR = re.compile(
    PREFIX + TOOL_OPT_OUT
    + rf"|{TOOL}\s*(?:已?禁用|不允许使用|disabled\b)"
    + "|" + PREFIX + rf"[^，,。；;！？\n]{{1,20}}(?:和|或|、|以及|\bor\b)\s*(?:使用|调用|用|use|run)\s*(?:任何|any )?\s*{TOOL_OPT_OUT}"
)
SKIP_MEMORY = re.compile(
    PREFIX + r"(?:(?:查阅?|读取?|访问|加载|查看)(?:任何|当前)?\s*项目记忆|项目记忆"
    r"|(?:(?:read|access|load)(?:ing)?\s+)?(?:any |the )?project memory\b)"
)
MEMORY = r"(?:agent (?:state|notes?)|task (?:state|progress|checkpoint)|decision(?: notes?| records?| history| log)?)"
ACTION = (
    r"(?:(?:查看|读写|读取?|写入?|更新|保存|记录|修改|更改|查阅|创建|访问|加载|刷新)?(?:当前|本次|这个|我的|任何)?\s*"
    r"(?:任务(?:状态|进度|断点|记录|完成状态)|决策(?:笔记|记录|历史|索引)?|重大决策|agent (?:state|notes?))"
    r"|看上次的?(?:决定|决策)"
    r"|(?:接续|续接|继续|恢复)(?:上次的?|之前的?)?(?:任务|工作|会话|断点)|(?:接续|续接)(?=\s+[a-z0-9_])"
    r"|(?:resume|continue)\b|任务续接|(?:分析|性能|延迟)?归因"
    rf"|(?:read|write?|update?|change?|save?|record|modify|create?|check)(?:ing)? (?:the |a |current )*{MEMORY}"
    r"|消融(?:实验|测试|研究|分析)?|技术选型|架构设计|第一性原理|奥卡姆剃刀|ablation(?: study)?|first[- ]principles|occam['’]s razor"
    r"|(?:部署|发布|上线|发版)(?:到|至)?(?:生产环境|生产|线上)?|(?:deploy(?:ment|ing)?|release|ship)(?: (?:it |this |the (?:app|service) )?to production)?"
    rf"|{INDEPENDENT}|独立验收|只读复核|{REVIEW}|{TOOL}"
    r"|(?:检查|比对|查看)?(?:生产|线上)?(?:数据库|数据|表结构)?迁移|migrate|(?:database )?migration|交接|handoff|提交代码|推送到(?:生产环境|生产|线上)?|合并分支|git (?:push|merge|commit))"
)
DENIED_ACTION = re.compile(PREFIX + ACTION + rf"(?:\s*(?:、|或是?|以及|和|\b(?:or|and)\b)\s*{ACTION})*")
EXPLANATION = r"^(?:请帮我|帮我|请|please )?(?:先|只|仅|just |only )?(?:解释|什么是|翻译|what is\b|explain\b|translate\b)"
COPY_EDIT = r"(?:标题|文案|按钮).{0,16}(?:错别字|拼写|标点).{0,8}(?:改|修)|(?:修|改|纠正|校对|fix|correct).{0,35}(?:错别字|拼写|标点|文案|typo|spelling|punctuation)"


def actionable_clauses(text: str) -> list[str]:
    """解释中的并列名词不触发阅读。新动作恢复匹配。"""
    result = []
    for sentence in re.split(r"[。！？；;\n]|[.!?](?:\s+|$)|然后|随后|但是?|\b(?:then|but)\b", text):
        explaining = False
        # “without OCR”只限制工具，后续带明确对象的 review 仍是请求。
        sentence = re.sub(rf"\bwithout\s+(?:using\s+)?{TOOL}\s+and\s+(?=review\s+)", ", ", sentence)
        sentence = DENIED_ACTION.sub(" ", sentence)
        for part in re.split(
            r"[，,]|(?<!合)并(?!发|行)且?|(?<=后)(?=按计划|部署|发布|上线|审查|检查)"
            r"|再(?=修|改|查|评|部署|上线|核对)"
            r"|\band\b(?=\s+(?:deploy|migrate|review|audit|check|verify|update|run|compare|fix|correct|release|merge|push)\b)",
            sentence,
        ):
            part = part.strip()
            if re.match(EXPLANATION, part):
                explaining = True
            elif re.match(r"再|请|审查|检查|核对|判断|评估|设计|比较|更新|部署|发布|上线|优化|(?:review|check|verify|design|compare|audit|deploy|reduce|migrate)\b", part):
                explaining = False
            if not explaining and not re.search(COPY_EDIT, part):
                result.append(part)
    return result


def method_hints(clauses: list[str], readings: list[str]) -> list[str]:
    """沿用工程原则的适用条件。方法只用于选择同一份文档。"""
    methods = {key for key, pattern in PRINCIPLES.items() if any(re.search(pattern, part) for part in clauses)}
    if "first-principles" in methods or any(
        re.search(READINGS["delegated-review.md"], part) or re.search(INDEPENDENT, part)
        for part in clauses
    ):
        methods.add("occam")
    if "iteration-protocol.md" in readings or "feedback-loop-first-protocol.md" in readings:
        methods.add("first-principles")
    return [name for name in PRINCIPLES if name in methods]


def inline_name(match: re.Match) -> str:
    """保留选型对象和工具限制。其他内联代码沿用引用屏蔽。"""
    left = match.string[max(0, match.start() - 12):match.start()]
    right = match.string[match.end():match.end() + 12]
    # 反引号内的续接对象不能变成命令。
    if re.search(r"(?:接续|续接|只读复核|核对进度|\bresume|\bcontinue)\s*$", left):
        return " task-id "
    if re.fullmatch(TOOL, match[1]) or re.search(r"(?:引入|使用|还是|比较|对比|选择|采用|选用)\s*$", left) or re.match(r"\s*还是", right):
        return match[1]
    return match[0]


# 只隐藏明确处于任务名位置的标识，保留其后的真实操作。
TASK_NAME = re.compile(
    r"((?:接续|续接)\s+|(?:只读复核|核对进度)\s+(?=[a-z0-9]+[-_/])|\b(?:resume|continue)\s+task\s+)"
    rf"(?!{DENIAL}|(?:from|and|but|then|with|or)\b)[a-z0-9_][a-z0-9_./-]*"
    r"|(\b(?:resume|continue)\s+)[a-z0-9]+[-_./][a-z0-9_./-]+(?=\s+from\b)"
)


# v9.3 的显式展示选项只投影主题，不包含任务执行或派单逻辑。
TOPICS = {
    "migration": ("migration.md",),
    "measurement": ("iteration-protocol.md",),
    "production": ("production-bound-delivery-protocol.md", "release-gate-playbook.md"),
    "debugging": ("feedback-loop-first-protocol.md",),
    "review": ("adaptive-verification-protocol.md", "delegated-review.md"),
    "handoff": ("coordination-handoff-templates.md",),
    "project-memory": ("project-memory.md",),
    "engineering-principles": ("engineering-principles.md",),
}


def suggest(text: str, *, detailed: bool = False) -> dict:
    source = command_text(re.sub(r"(?<!`)`([a-z0-9_.+/-]+)`(?!`)", inline_name, text.lower()))
    source = TASK_NAME.sub(lambda m: (m[1] or m[2]) + "task-id", source)
    parts = actionable_clauses(source)
    # 归因问题里的既往上线只描述实验背景。其他部分仍独立检查。
    if any(re.search(PRINCIPLES["ablation"], part) for part in parts) and not re.search(r"请|安排|计划|准备|能否|能不能|可以|需要|再|然后", source):
        parts = [re.sub(r"一起上线$", "", part) for part in parts]
    # 单独的数值或营销归因不构成工程测量请求。
    timed = any(re.search(r"\d+(?:\.\d+)?\s*(?:ms(?![a-z])|毫秒)", p) for p in parts)
    attribution = timed and any(re.search(r"能否归因|能不能归因|性能归因|延迟归因", p) for p in parts)
    reads = []
    for name, pattern in READINGS.items():
        if name == "project-memory.md" and SKIP_MEMORY.search(source):
            continue
        if name == "iteration-protocol.md" and attribution:
            reads.append(name)
        elif name == "release-gate-playbook.md" and any(release_review_requested(part) for part in parts):
            reads.append(name)
        elif any(re.search(pattern, part) for part in parts):
            reads.append(name)
    if "delegated-review.md" in reads and SKIP_OCR.search(source):
        reads.remove("delegated-review.md")
        if "adaptive-verification-protocol.md" not in reads:
            reads.append("adaptive-verification-protocol.md")
    methods = method_hints(parts, reads)
    if methods:
        reads.append("engineering-principles.md")
    result = {"view": "reading-hints/v1", "advisory_only": True,
              "next_read": ["references/" + name for name in reads]}
    if detailed:
        topic = next((key for key, names in TOPICS.items() if any(n in reads for n in names)), "direct")
        result.update(view="reading-hints/v2", principles=methods, workflow_bundle=topic,
                      intent_confirmation_required=False,
                      checks={"harness_required": False, "team_engine_required": False, "acceptance_gates": []})
    return result


def main():
    parser = argparse.ArgumentParser(
        allow_abbrev=False,
        description="Optional reference lookup only. Does not inspect a repository or write logs.",
    )
    parser.add_argument("--text", required=True)
    parser.add_argument("--view", choices=("summary", "full"), help="Include v9.3 advisory fields.")
    parser.add_argument("--no-event-log", action="store_true", help="Request the v9.3 view. No view writes logs.")
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    print(json.dumps(suggest(args.text, detailed=bool(args.view or args.no_event_log)), indent=2 if args.pretty else None))


if __name__ == "__main__":
    main()
