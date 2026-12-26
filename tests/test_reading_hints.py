"""
[INPUT]: 资料查询样例、中英文混合动作和被排除的指令。
[OUTPUT]: 核验任务复查、工具禁用和审查请求各自的作用范围。
[POS]: 补充 CLI 隔离测试。不导入专家编排或写入项目。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from route_request import actionable_clauses, method_hints, suggest


class ReadingHints(unittest.TestCase):
    def test_exact_lists_and_contract(self):
        corpus = json.loads((ROOT / "evals/evals.json").read_text(encoding="utf-8"))["evals"]
        self.assertTrue(corpus)
        for row in corpus:
            with self.subTest(case=row["id"]):
                paths = [item for item in row["files"] if item.startswith("references/")]
                self.assertEqual(suggest(row["prompt"]), {
                    "view": "reading-hints/v1", "advisory_only": True, "next_read": paths,
                })
                self.assertTrue(all((ROOT / path).is_file() for path in paths))

    def test_principles_follow_decision_not_tool_name(self):
        cases = [
            ("设计一个新的搜索功能", ["first-principles", "occam"]),
            ("优化搜索 p95 延迟", ["first-principles"]),
            ("优化搜索 p95 延迟，看两个模块各自贡献多少", ["first-principles", "ablation"]),
            ("Compare p95 before and after with no ablation study", ["first-principles"]),
            ("Please explain first principles in a sentence.", []),
            ("Should we add a comma here?", []),
            ("不做代码审查，只对比性能基线", ["first-principles"]),
            ("多次修复还是失败", ["first-principles"]),
            ("审查这个 PR", ["occam"]),
            ("逐项关闭预加载看影响", ["ablation"]),
            ("只读核对数据库迁移历史", []),
            ("只改按钮文字，不用 OpenCodeReview。", []),
            ("Review this PR without OpenCodeReview.", ["occam"]),
            ("修改推荐策略，分别看留存和转化的效果", []),
            ("缓存和预取一起上线了，怎么知道是哪一个让首页变快了？", ["ablation"]),
            ("Redis or Postgres for our search cache?", ["first-principles", "occam"]),
            ("原始 420 ms，开 A 和 B 后 300 ms，关 A 为 395 ms，关 B 为 355 ms。", ["ablation"]),
            ("只改 Redis 配置项的注释", []),
            ("解释第一性原理，然后审查这个 PR", ["occam"]),
            ("请不要做消融实验，只修复按钮样式", []),
        ]
        for prompt, expected in cases:
            with self.subTest(prompt=prompt):
                paths = suggest(prompt)["next_read"]
                methods = method_hints(actionable_clauses(prompt.lower()), [Path(path).name for path in paths])
                self.assertEqual(methods, expected)
                self.assertEqual("references/engineering-principles.md" in paths, bool(expected))

    def test_review_without_ocr_keeps_host_checks(self):
        for text in (
            "审查当前 PR，禁止使用任何 OCR 工具", "审查 PR，禁止上传源码和使用 OCR",
            "审查这个 PR，OCR 禁用", "审查代码，不要用OCR工具", "Review this diff, do not use OCR",
            "不要用 OCR，请审查这个 PR。", "Review the diff without OCR.",
            "Do not use OpenCodeReview. Review this PR.", "请只读独立验证这个修复",
            "Independently verify this fix.", "Review this diff without using OpenCodeReview.",
        ):
            with self.subTest(text=text):
                self.assertEqual(suggest(text)["next_read"], [
                    "references/adaptive-verification-protocol.md", "references/engineering-principles.md",
                ])

    def test_opt_out_and_quoted_mentions(self):
        for text in (
            "不要用 OCR，也不要审查 PR。", "Do not review this PR. Do not use OCR.",
            "不用 OCR。", "请勿独立验证这个修复", "不要独立审查这个 PR。",
            "请帮我解释技术选型、消融实验和奥卡姆剃刀", "不要提交代码或推送到生产环境",
            "只改按钮，别更新 Agent State", "不要写 Agent Notes", "不要部署、发布或上线",
            "只翻译“发布到生产环境”", "Explain first principles, ablation and Occam’s razor.",
            "把 `update task state` 改成小写", "给代码审查文档修一个错别字",
        ):
            with self.subTest(text=text):
                self.assertEqual(suggest(text)["next_read"], [])

    def test_technical_names_and_contrasts(self):
        for text in (
            "我想知道用 Redis 还是 PostgreSQL", "讨论一下要不要把缓存层移除",
            "搜索慢，要不要引入 `Redis`？", "`Elasticsearch` 还是 `PostgreSQL` 更合适？",
            "不要做技术选型，评估能否移除适配层", "缓存和预取一起上线，如何判断谁贡献更大？",
        ):
            with self.subTest(text=text):
                self.assertEqual(suggest(text)["next_read"], ["references/engineering-principles.md"])

    def test_new_action_resets_explanation_and_tool_updates_are_separate(self):
        for text in ("解释什么是缓存，然后判断这个 PR 能不能上线", "先解释消融实验，但请核对能不能上线"):
            with self.subTest(text=text):
                self.assertEqual(suggest(text)["next_read"], [
                    "references/production-bound-delivery-protocol.md", "references/release-gate-playbook.md",
                ])
        self.assertIn("references/delegated-review.md", suggest("审查这个 PR，禁止 OCR 自动更新")["next_read"])

    def test_resume_is_scoped_to_the_requested_task(self):
        memory = "references/project-memory.md"
        handoff = "references/coordination-handoff-templates.md"
        scenarios = [
            ("只读接续 search，给下个会话写一段交接消息，不更新任务状态。", [memory, handoff]),
            ("请续接 `deploy`，不要部署。", [memory]),
            ("请续接 deploy，不部署。", [memory]),
            ("只读接续 feature/deploy，给下个会话交接。", [memory, handoff]),
            ("Resume feature/deploy from the last checkpoint.", [memory]),
            ("先看上次的决定。", [memory]),
            ("不要看上次的决定，只写交接。", [handoff]),
            ("不要继续核对生产数据库迁移，只做交接。", [handoff]),
            ("接续 search，然后部署到生产环境。", [memory, "references/production-bound-delivery-protocol.md"]),
            ("请接续 `feature/search`，只做交接。", [memory, handoff]),
            ("Resume feature/search from the previous checkpoint.", [memory]),
            ("Resume `feature/deploy` from the previous checkpoint.", [memory]),
            ("只读接续 search，请不要读取任何项目记忆。", []),
            ("Resume task search without reading project memory.", []),
            ("Resume task without reading project memory.", []),
            ("Resume task without OCR and review the diff.", [
                memory, "references/adaptive-verification-protocol.md", "references/engineering-principles.md"]),
            ("Resume task search without writing project memory.", [memory]),
            ("接续 search，禁止更新项目记忆。", [memory]),
            ("只处理交接消息，不要接续任务。", [handoff]),
            ("只读接续 search，不要查项目记忆。", []),
            ("请勿读取决策索引，先做交接。", [handoff]),
            ("Resume task cache-v2, without updating task progress.", [memory]),
            ("Resume a file download from the last checkpoint.", []),
            ("Resume network playback.", []),
            ("Resume video from last checkpoint.", []),
            ("接续 `release-gate`，不要上线。", [memory]),
            ("只读接续 `production`，别部署。", [memory]),
            ("无需继续执行发布门禁，只检查权限。", ["references/adaptive-verification-protocol.md"]),
            ("不要继续部署到生产环境，只检查权限。", ["references/adaptive-verification-protocol.md"]),
            ("不要复核独立验收。", []),
            ("Do not resume the search task. Write a handoff.", [handoff]),
            ("把标题改为“接续 search”。", []),
            ("不要核对迁移顺序，仅准备交接。", [handoff]),
            ("不要做独立验收，只查看决策索引。", [memory]),
        ]
        for text, expected in scenarios:
            with self.subTest(text=text):
                self.assertEqual(suggest(text)["next_read"], expected)

    def test_evidence_gaps_survive_an_unrelated_opt_out(self):
        scenarios = [
            ("核对迁移和发布证据，指出还缺什么。不要上线。",
             ["migration", "production-bound-delivery-protocol", "release-gate-playbook"]),
            ("只读审核公共接口改动，禁止用 OCR，能否签独立验收？",
             ["adaptive-verification-protocol"]),
            ("两组耗时是 300ms 和 120ms。能否归因？不跑新实验。",
             ["iteration-protocol", "engineering-principles"]),
            ("请核对数据库线上导出的迁移顺序，今天只评估能不能上线，不要部署。",
             ["migration", "production-bound-delivery-protocol", "release-gate-playbook"]),
            ("不要做性能归因，只说明 200ms 的含义。", []),
            ("把“能否归因”翻译成英文，等待 20ms。", []),
        ]
        for text, expected in scenarios:
            with self.subTest(text=text):
                self.assertEqual(suggest(text)["next_read"], [f"references/{name}.md" for name in expected])
