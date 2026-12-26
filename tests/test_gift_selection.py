"""Synthetic protocol fixtures only. No platform access or commercial assets."""

import base64
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/gift-planning/scripts"
sys.path.insert(0, str(SCRIPTS))
from plan_gift import finalize
from prepare_brief import prepare
from research_round import make_agenda, merge_research
from render_html import render_html
from selection import matches_price, strategy


NOW = "2026-10-01T10:00:00+08:00"
PIXEL = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/aZkAAAAASUVORK5CYII="


def scenario(personal=False):
    request = {"recipient_relation": "女朋友", "occasion": "生日", "budget_range": "1500 元"}
    if personal:
        request.update(known_preferences=["拍照", "旅行"], recipient_profile="养了一只猫", previous_gifts=["拍立得"])
    initial = prepare(request, offline=True)
    queries = [("拆开就能一起玩的生日礼物", "occasion"), ("值得珍藏的生日礼物", "occasion")]
    if personal:
        queries = [("旅行拍照 回来怎么留念", "known_preferences"), ("养猫人的生日惊喜", "recipient_profile")]
    terms = [dict(id=str(i), query=q, question_id="discover", stage="discovery", input_fields=[field],
                  rationale="夹具，比较不同使用场景", channels=["web", "xiaohongshu"]) for i, (q, field) in enumerate(queries)]
    keywords = dict(version=2, mode="personalized" if personal else "open",
                    request_fingerprint=initial["request_fingerprint"], keywords=terms)
    agenda = make_agenda(initial, xiaohongshu_available=False, keyword_plan=keywords)
    record = dict(agenda_id=agenda["agenda_id"], retrieved_at=NOW, candidates=[], queries=[],
                  evidence={"web": [], "xiaohongshu": []}, source_status={
                      "web": dict(attempted=True, status="ready", reason="仅协议夹具"),
                      "xiaohongshu": dict(attempted=False, status="not_configured", reason="测试环境未配置")})
    for term in terms:
        record["queries"].append(dict(id="q"+term["id"], keyword_id=term["id"], source="web", query=term["query"],
                                      question_id="discover", stage="discovery", operation="search", tool="fixture",
                                      status="success", checked_at=NOW, outcome="夹具检索"))
    reviews = []
    for i, name in enumerate(["拍立得", "照片册", "宠物木雕", "旅行手账", "数码相框"]):
        query = record["queries"][i % 2]
        read, url = f"read{i}", f"https://www.example.org/item{i}"
        record["queries"].append(dict(query, id=read, query=url, stage="detail", operation="read"))
        summary = f"夹具中的{name}标价为 400 元，原图仅供测试。"
        record["evidence"]["web"].append(dict(query_id=query["id"], detail_query_id=read, query=query["query"],
            content_ref=url, title=name, kind="official", publisher="夹具", detail_status="verified",
            independence_key="fixture", summary=summary, relevance="对照夹具中的规格、价格与准备时间。"))
        reviews.append(dict(ref=url, decision="used", basis_excerpt=summary, effect="仅校验夹具价格和规格。"))
        row = dict(id=str(i), name=name, family=name, category="纪念", brand="夹具品牌", model=f"A-{i}",
                   price_yuan=400, price_read_id=read, price_excerpt="标价为 400 元", price_kind="listed",
                   read_ids=[read], photos=[dict(file="test.png", read_id=read)], hook="拆开时一起看",
                   why="在生日当天就可以使用，留住回忆。", condition="如果有合适的素材且可以公开使用",
                   give="写上生日日期。", risk="确认准备时间。", note="想和你一起拆开它。")
        if personal:
            row["anchor"] = "猫" if i == 2 else "旅行"
        record["candidates"].append(row)
    options = []
    for r in record["candidates"][int(personal):int(personal)+3]:
        options.append(dict(candidate_id=r["id"], name=r["name"], best_for=r["condition"], why_fit=r["why"],
                            items=[dict(name=r["name"], quantity="1 份", role="主礼", budget_yuan=400)],
                            total_budget_yuan=400, preparation=[r["give"]], conditions=[r["condition"]], risks=[r["risk"]]))
    plan = dict(request=request, version=2, headline="首选"+options[0]["name"], decision_status="provisional",
                primary=options[0], alternatives=options[1:], avoid=[], needs_confirmation=[], card_message="生日快乐！",
                decision=dict(why_primary="协议夹具比较三种礼物的准备要求和使用条件，不做真实的推荐。",
                              evidence_review=reviews, research_synthesis="协议夹具用于验证候选与原始证据追溯，不是实际在线检索。"))
    return initial, agenda, record, plan


class GiftSelectionTest(unittest.TestCase):
    def test_preference_routing(self):
        self.assertEqual(strategy({"occasion": "春节", "previous_gifts": ["相机"]})["mode"], "open")
        self.assertEqual(strategy({"recipient_profile": "未知"})["mode"], "open")
        self.assertEqual(strategy({"gift_ideas": ["一起动手做点东西"]})["mode"], "personalized")
        self.assertEqual(strategy({"recipient_profile": "每天骑行通勤"})["mode"], "personalized")

    def test_first_pass_and_context(self):
        initial, agenda, record, _ = scenario(True)
        for change in ("mode", "model", "context", "repeat"):
            kp = copy.deepcopy(agenda["keyword_plan"])
            if change == "mode":
                kp["mode"] = "open"
            elif change == "model":
                kp["keywords"][0]["query"] = "品牌 Mini 41"
            elif change == "context":
                for k in kp["keywords"]:
                    k["input_fields"] = ["occasion"]
            else:
                kp["keywords"][0]["query"] = "拍立得生日礼物"
            with self.assertRaises(ValueError):
                make_agenda(initial, xiaohongshu_available=False, keyword_plan=kp)
        record["candidates"][1]["anchor"] = "阅读"
        with self.assertRaisesRegex(ValueError, "anchor"):
            merge_research(initial, None, agenda, record)

    def test_filters_and_audit(self):
        initial, agenda, record, plan = scenario(True)
        c = record["candidates"]
        c.extend([dict(c[1], id="dup"), dict(c[2], id="expensive", model="extra", price_yuan=1501),
                  dict(c[3], id="missing", model="extra2", photos=[]), dict(c[3], id="risk", reject_reason="来不及")])
        brief = merge_research(initial, None, agenda, record)
        self.assertEqual([r["id"] for r in brief["selection"]["excluded"]], ["0", "dup", "expensive", "missing", "risk"])
        self.assertEqual(len(finalize(brief, plan)["selection"]["eligible"]), 4)
        for bad in ("0", "dup", "expensive", "missing", "risk", "bogus"):
            with self.assertRaisesRegex(ValueError, "eligible"):
                finalize(brief, dict(plan, primary=dict(plan["primary"], candidate_id=bad)))
        brief["selection"]["eligible"][0]["price_yuan"] = 1
        with self.assertRaisesRegex(ValueError, "changed"):
            finalize(brief, plan)

    def test_reject_unverified_or_unsafe_gifts(self):
        for changes in [dict(price_yuan=399), dict(price_read_id="bogus"), dict(read_ids=["q1"]),
                        dict(photos=[dict(read_id="read0", file="../secret.png")]), dict(anchor="旅游"),
                        dict(note="只要 400 元")]:
            initial, agenda, record, _ = scenario()
            record["candidates"][0].update(changes)
            with self.assertRaises(ValueError):
                merge_research(initial, None, agenda, record)
        self.assertTrue(matches_price("¥1,099.50", 1099.5))
        self.assertFalse(matches_price("型号 400，标价 400.50 元", 400))

    def test_shortage_is_provisional(self):
        initial, agenda, record, plan = scenario()
        record["candidates"] = record["candidates"][:1]
        brief = merge_research(initial, None, agenda, record)
        for opt in plan["alternatives"]:
            opt.pop("candidate_id")
        finalize(brief, plan)
        with self.assertRaisesRegex(ValueError, "eligible"):
            finalize(brief, dict(plan, decision_status="ready"))

    def test_complete_cli_with_unavailable_channel(self):
        for personal in (False, True):
            initial, agenda, record, plan = scenario(personal)
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)

                def write(name, value):
                    (folder/name).write_text(json.dumps(value, ensure_ascii=False))

                def run(script, *args):
                    proc = subprocess.run([sys.executable, str(SCRIPTS/script), *args], cwd=tmp,
                                          capture_output=True, text=True)
                    self.assertEqual(proc.returncode, 0, proc.stderr)

                write("request.json", initial["request"])
                write("keywords.json", agenda["keyword_plan"])
                run("prepare_brief.py", "request.json", "--offline", "--output", "initial.json")
                run("research_round.py", "plan", "initial.json", "--require-xiaohongshu",
                    "--keyword-plan", "keywords.json", "--output", "agenda.json")
                binding = json.loads((folder/"agenda.json").read_text())
                self.assertEqual(binding["mode"], "personalized" if personal else "open")
                record["agenda_id"] = binding["agenda_id"]
                record["source_status"]["xiaohongshu"] = dict(
                    status="blocked_by_user", attempted=False, reason="协议测试禁止发起请求",
                    failure=dict(tool="fixture", operation="offline", reason="只读测试夹具", checked_at=NOW))
                write("record.json", record)
                run("research_round.py", "merge", "initial.json", "--agenda", "agenda.json",
                    "--research", "record.json", "--output", "brief.json")
                write("plan.json", plan)
                (folder/"assets").mkdir()
                (folder/"assets/test.png").write_bytes(base64.b64decode(PIXEL))
                report = folder / "reports" / "first-run" / "report.html"
                output = folder / ".gift-research" / "first-run" / "result.json"
                run("plan_gift.py", "brief.json", "--recommendation", "plan.json",
                    "--output", str(report), "--json-output", str(output))
                page = report.read_text(encoding="utf-8")
                self.assertIn("图文参考未达标", page)
                self.assertIn("首选照片册" if personal else "首选拍立得", page)
                self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["headline"], plan["headline"])
                for path in (report, output):
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                    self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)

    def test_safe_html_and_actual_cli(self):
        for personal in (False, True):
            initial, agenda, record, plan = scenario(personal)
            record["candidates"][-1]["hook"] = '</script><script>alert("hook")</script>'
            brief = merge_research(initial, None, agenda, record)
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)
                assets = path / "assets"
                assets.mkdir()
                with self.assertRaises(ValueError):
                    render_html(finalize(brief, plan), assets=assets)
                (assets/"test.png").write_bytes(base64.b64decode(PIXEL))
                for name, payload in (("brief", brief), ("plan", plan)):
                    (path/(name+".json")).write_text(json.dumps(payload))
                result = subprocess.run([sys.executable, str(SCRIPTS/"plan_gift.py"), "brief.json", "--recommendation",
                                        "plan.json", "--output", "result.html"], cwd=path, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                page = (path/"result.html").read_text()
                for word in ("我的首选", "灵感墙", "分享预览", "data:image/png;base64,", "公开标价快照", "图1"):
                    self.assertIn(word, page)
                for word in ('<script>alert', 'test.png', str(path), 'hresh'):
                    self.assertNotIn(word, page)
                if personal:
                    self.assertNotIn('alt="拍立得"', page)
