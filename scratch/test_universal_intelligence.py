import os
import sys
import asyncio
from dotenv import load_dotenv

PROJECT_ROOT = 'C:/Users/Laptop/OneDrive/Documenten/group 6 agent'
sys.path.insert(0, PROJECT_ROOT)
load_dotenv(PROJECT_ROOT + '/.env')

from src.engines import (
    ResultCountController,
    IntentDetector,
    TaskPlanner,
    ProductEngine,
    UniversalProductEngine,
    WebResearchEngine,
    EducationalEngine,
    task_memory,
    evaluation_engine,
    feedback_store,
)


async def run_universal_intelligence_tests():
    print("=" * 75)
    print("  🚀 GROUP 6 UNIVERSAL INTELLIGENCE & AUTONOMOUS CAPABILITY TEST SUITE")
    print("=" * 75)

    api_key = os.environ.get("GOOGLE_API_KEY")
    results = {}

    # ----------------------------------------------------
    # TEST 1: Universal Intent Classification & General-Purpose Coverage
    # ----------------------------------------------------
    print("\n--- TEST 1: Universal Intent Classification Across Diverse Domains ---")
    test_queries = [
        ("What are the key differences between SQL and NoSQL databases?", "EDUCATIONAL"),
        ("Who is the current director general of the World Health Organization?", "DEEP_RESEARCH"),
        ("Give me exactly 3 affordable Android smartphones on Jumia", "PRODUCT_SEARCH"),
        ("Open WhatsApp Web and wait for login", "BROWSER_ACTION"),
        ("Good afternoon, how are you doing today?", "CONVERSATION"),
        ("What is the capital of Australia and its population?", "GENERAL_KNOWLEDGE"),
    ]

    all_intents_correct = True
    for q, expected_intent in test_queries:
        detected = IntentDetector.detect(q)
        actual_intent = detected["intent"]
        match = (actual_intent == expected_intent)
        if not match:
            all_intents_correct = False
        print(f"  Query: \"{q[:45]}...\" -> Expected: {expected_intent} | Got: {actual_intent} {'✅' if match else '❌'}")

    results["Test 1: Universal Intent Classification"] = "PASSED" if all_intents_correct else "FAILED"

    # ----------------------------------------------------
    # TEST 2: Task Planning & Goal Decomposition
    # ----------------------------------------------------
    print("\n--- TEST 2: Goal Understanding & Task Planning ---")
    goal = "Compare the pricing and specs of M3 MacBook Air and Dell XPS 13 across multiple retailers"
    steps = await TaskPlanner.decompose(goal, api_key=api_key)
    print(f"Goal: \"{goal}\"")
    print(f"Decomposed into {len(steps)} plan step(s):")
    for s in steps:
        print(f"  * Step {s.get('step_num')}: {s.get('description')} [Type: {s.get('type')}]")
    passed_2 = len(steps) >= 1 and all("description" in s for s in steps)
    results["Test 2: Task Planning & Decomposition"] = "PASSED" if passed_2 else "FAILED"

    # ----------------------------------------------------
    # TEST 3: Cross-Marketplace & Cross-Category Product Discovery
    # ----------------------------------------------------
    print("\n--- TEST 3: Cross-Category Product Verification & Zero Hallucination ---")
    prod_engine = UniversalProductEngine()
    
    # 3a. Strict count following on tech
    res_laptops = await prod_engine.search_and_validate("Give me just 2 laptops.", requested_count=2)
    count_ok = len(res_laptops["products"]) == 2
    print(f"  Tech Query (Requested: 2) -> Delivered: {len(res_laptops['products'])} items {'✅' if count_ok else '❌'}")
    for p in res_laptops["products"]:
        print(f"    - {p['name'][:50]} | Price: {p['price']} | Source: {p['marketplace']}")

    # 3b. Zero hallucination guarantee on non-existent product
    fake_query = "hyper-dimensional quantum crystal tachyon core xyz789"
    res_fake = await prod_engine.search_and_validate(fake_query, requested_count=3)
    no_fake = (res_fake["found_count"] == 0 and len(res_fake["products"]) == 0 and not res_fake["success"])
    print(f"  Fake Product Query -> Found: {res_fake['found_count']} items (Expected: 0) {'✅' if no_fake else '❌'}")

    results["Test 3: Cross-Category Verification & Zero Hallucination"] = "PASSED" if (count_ok and no_fake) else "FAILED"

    # ----------------------------------------------------
    # TEST 4: Universal Internet Research & Live Source Extraction
    # ----------------------------------------------------
    print("\n--- TEST 4: Universal Web Research & Deep Extraction ---")
    research_engine = WebResearchEngine(api_key=api_key)
    research_q = "What are the latest developments in Nigeria's digital economy in 2026?"
    res_research = await research_engine.execute_research(research_q, requested_count=3)
    
    has_content = len(res_research.get("content", "")) > 400
    has_sources = len(res_research.get("sources", [])) > 0
    print(f"  Research Content Length: {len(res_research.get('content', ''))} chars")
    print(f"  Verified Sources Discovered: {len(res_research.get('sources', []))}")
    for s in res_research.get("sources", [])[:3]:
        print(f"    - [{s.get('source')}] {s.get('title')[:50]} (Auth: {s.get('is_authoritative', False)})")
    
    results["Test 4: Universal Research & Source Verification"] = "PASSED" if (has_content and has_sources) else "FAILED"

    # ----------------------------------------------------
    # TEST 5: Action Authorization & Safety Gate
    # ----------------------------------------------------
    print("\n--- TEST 5: Action Authorization for Sensitive Tasks ---")
    from web.server import WebAgentManager
    server_manager = WebAgentManager()
    
    auth_financial = server_manager._check_sensitive_action("Please buy now with my credit card")
    auth_delete = server_manager._check_sensitive_action("Delete all records in the production database")
    auth_safe = server_manager._check_sensitive_action("Search for cheap shoes on Jumia")
    
    passed_auth = (
        auth_financial is not None and
        auth_delete is not None and
        auth_safe is None
    )
    print(f"  'buy now with credit card' -> Detected: {auth_financial} {'✅' if auth_financial else '❌'}")
    print(f"  'delete all records' -> Detected: {auth_delete} {'✅' if auth_delete else '❌'}")
    print(f"  'search for cheap shoes' -> Sensitive: {auth_safe} (Expected None) {'✅' if auth_safe is None else '❌'}")
    results["Test 5: Sensitive Action Safety Gate"] = "PASSED" if passed_auth else "FAILED"

    # ----------------------------------------------------
    # TEST 6: Task Memory & Continuous Evaluation
    # ----------------------------------------------------
    print("\n--- TEST 6: Task Memory, Evaluation & Feedback Engine ---")
    # Test memory
    task_memory.record("Find 3 shoes", "PRODUCT_SEARCH", True, "3 shoes verified")
    task_memory.record("Explain REST APIs", "EDUCATIONAL", True, "API tutorial generated")
    recent = task_memory.get_recent(2)
    memory_ok = len(recent) == 2 and recent[-1]["intent"] == "EDUCATIONAL"
    print(f"  Task Memory: {len(recent)} items tracked successfully {'✅' if memory_ok else '❌'}")

    # Test evaluation
    eval_rec = evaluation_engine.record_failure(
        query="test query that failed",
        intent="PRODUCT_SEARCH",
        error="Sample transient connection failure",
        component="product_engine"
    )
    eval_ok = (eval_rec is not None and "product_engine" in eval_rec["responsible_components"])
    print(f"  Evaluation Engine: Root cause analysis recorded components: {eval_rec.get('responsible_components')} {'✅' if eval_ok else '❌'}")

    # Test feedback
    fb_id = feedback_store.record("test query", "price was outdated", expected="₦25,000")
    fb_ok = fb_id.startswith("fb_")
    print(f"  Feedback Store: Recorded feedback ID {fb_id} (Safe from auto-patching) {'✅' if fb_ok else '❌'}")

    results["Test 6: Memory, Evaluation & Feedback System"] = "PASSED" if (memory_ok and eval_ok and fb_ok) else "FAILED"

    # ----------------------------------------------------
    # SUMMARY
    # ----------------------------------------------------
    print("\n" + "=" * 75)
    print("  📋 FINAL UNIVERSAL UPGRADE TEST RESULTS SUMMARY")
    print("=" * 75)
    all_passed = True
    for test_name, status in results.items():
        print(f"  * {test_name.ljust(50)}: {status}")
        if status != "PASSED":
            all_passed = False
    print("=" * 75)
    if all_passed:
        print("  🎉 ALL UNIVERSAL UPGRADE CAPABILITIES PASSED 100%!")
    print("=" * 75)


if __name__ == "__main__":
    asyncio.run(run_universal_intelligence_tests())
