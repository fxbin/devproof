# [INPUT]: 请求原文、引用范围和明确拒绝的动作。
# [OUTPUT]: 屏蔽引用和否定范围，识别条件发布、交付包验收和商品质检。
# [POS]: 只供资料查询与发布范围预检使用。不分配角色或授予权限。
# [PROTOCOL]: Update this header on change, then check AGENTS.md
"""Small request modifiers; keyword evidence never grants execution authority."""
from __future__ import annotations

import re


METHOD_NAMES = "solution-exploration|dependency-clarification|plan-execution|complexity-reduction|session-transfer|evidence-review"
LOCAL_LABELS = "方案推演|依赖追问|计划落实|复杂度精简|会话交接|证据审查|第一性原理|奥卡姆剃刀"
# Quoted examples, code, and filenames are evidence/source mentions, not commands.
MENTION = re.compile(rf"```[\s\S]*?```|`[^`]*`|[\"“][^\"”]*[\"”]|(?<!\w)'(?:[^'\n]|(?<=\w)'(?=\w))+'(?!\w)|(?:\S*[/\\])?(?:{METHOD_NAMES}|{LOCAL_LABELS})\.[a-z0-9]+(?![a-z0-9])", re.I)
CLAUSE = re.compile(r"[;；。.!?！？\n]|\bbut\b|\bthen\b|但(?:是)?|然后|随后", re.I)
NEGATION = re.compile(r"\b(?:do\s+not|don't|never|without|no)\b|不要|请勿|禁止|不用|无需|不得|不能|不(?:做|要|用|写|改|修|提交|推送|实现|执行|启动|合并)|不(?:需要|允许|应该|应)?\s*$", re.I)
def command_text(text: str) -> str:
    return MENTION.sub(lambda match: " " * len(match.group()), text)


def is_negated(text: str, position: int) -> bool:
    """Coordinated denials share scope; a new sentence/contrast/action resets it."""
    start = 0
    for boundary in CLAUSE.finditer(text, 0, position):
        start = boundary.end()
    prefix = text[start:position]
    # An object-bearing imperative opens its own scope after a comma. A bare
    # comma list ('do not commit, push, or merge') remains under the denial.
    if re.search(r"[,，]\s*(?:please\s+|请)?$", prefix, re.I) and re.match(
        r"(?:push|commit|merge|deploy|rotate|implement|fix)\s+(?:the|a|an|approved|this|these|existing)\b|(?:推送|提交|合并|部署|轮换|实现|修复)(?:已批准|这些|该|当前|已确认)", text[position:], re.I):
        return False
    # Commas begin an independent positive instruction after a denial list.
    independent = list(re.finditer(r"[,，]\s*(?:please\s+)?(?:implement|fix|push|commit|deploy|rotate)\s+(?:the|a|an|approved|this|these|existing)\b|[,，]\s*(?:请)?(?:实现|修复|推送|提交|部署|轮换)(?:已批准|这些|该|当前|已确认)", prefix, re.I))
    if independent:
        prefix = prefix[independent[-1].start():]
    return bool(NEGATION.search(prefix))


def release_review_requested(text: str) -> bool:
    """只识别发布评估范围。未匹配也不能据此取消项目门禁。"""
    source = command_text(text)
    pattern = (
        r"(?:发布|发版|上线|提交)前验收|正式验收|发布验收|发布门禁|上线验收|发布前"
        r"|(?:没(?:有)?问题|通过|无误)(?:了)?(?:就|再|后)?(?:提交并?)?(?:发布|上线|发版)"
        r"|(?:考虑|准备)(?:上架|发布)|(?:质检|验收)(?:一下)?(?:这[个份套]|当前|离线)?(?:工作台|交付包|成品|商品)"
        r"|(?:核对|复核|检查).{0,8}(?:发布|上线)的?证据"
        r"|(?:能不能|能否|可以|要不要|是否|可否).{0,6}(?:发版|发布|上线)|能不能提交"
        r"|(?:现在|版本|这版)能(?:发布|发版|发吗|上线)|能(?:发布|发版|上线)吗|上线吗"
        r"|\b(?:ship or hold|ready to (?:ship|release|deploy)|release[ -](?:readiness|candidate|gate)"
        r"|can (?:we|i) (?:ship|deploy|release))\b"
    )
    return any(not is_negated(source, match.start()) for match in re.finditer(pattern, source, re.I))
