# batch_v3_runner.py - Updated stealth version (compatible with playwright-stealth >= 2.0)
import asyncio
import time
import json
import csv
import re
import random
import statistics
import os
from dataclasses import dataclass, asdict
from typing import Any, Dict, Optional, List, Tuple

from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError
from playwright_stealth import Stealth  # ← الطريقة الجديدة (2.0+)

URL = "https://cd.captchaaiplus.com/recaptcha-v3-2.php"

# قائمة User Agents قوية وحديثة
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:131.0) Gecko/20100101 Firefox/131.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.3; rv:131.0) Gecko/20100101 Firefox/131.0",
]

@dataclass
class RunResult:
    run_id: int
    timestamp: str
    success: Optional[bool]
    score: Optional[float]
    token: Optional[str]
    action: Optional[str]
    hostname: Optional[str]
    challenge_ts: Optional[str]
    pass_flag: Optional[bool]
    received_action: Optional[str]
    raw_len: int
    error: Optional[str] = None
    proxy_used: Optional[str] = None

def safe_json_loads(text: str) -> Optional[Dict[str, Any]]:
    text = text.strip().lstrip("\ufeff").strip()
    try:
        return json.loads(text)
    except Exception:
        return None

def extract_fields(pre_text: str) -> Dict[str, Any]:
    parsed = safe_json_loads(pre_text)
    out: Dict[str, Any] = {"parsed_json": parsed}

    if isinstance(parsed, dict):
        google = parsed.get("google_response", {}) if isinstance(parsed.get("google_response"), dict) else {}

        out["pass_flag"] = parsed.get("pass")
        out["received_action"] = parsed.get("received_action")
        out["token"] = google.get("token") or parsed.get("token") or google.get("g-recaptcha-response")

        out["success"] = google.get("success")
        out["score"] = google.get("score")
        out["action"] = google.get("action")
        out["hostname"] = google.get("hostname")
        out["challenge_ts"] = google.get("challenge_ts")
        return out

    # fallback regex
    m_success = re.search(r'"success"\s*:\s*(true|false)', pre_text, re.I)
    m_score   = re.search(r'"score"\s*:\s*([0-9.]+)', pre_text)
    m_token   = re.search(r'"token"\s*:\s*"([^"]+)"', pre_text) or re.search(r'g-recaptcha-response["\s:=]+["\']([^"\']+)', pre_text)
    m_action  = re.search(r'"action"\s*:\s*"([^"]+)"', pre_text)
    m_host    = re.search(r'"hostname"\s*:\s*"([^"]+)"', pre_text)
    m_ts      = re.search(r'"challenge_ts"\s*:\s*"([^"]+)"', pre_text)

    out["success"] = (m_success.group(1).lower() == "true") if m_success else None
    out["score"]   = float(m_score.group(1))   if m_score   else None
    out["token"]   = m_token.group(1)          if m_token   else None
    out["action"]  = m_action.group(1)         if m_action  else None
    out["hostname"]= m_host.group(1)           if m_host    else None
    out["challenge_ts"] = m_ts.group(1)        if m_ts      else None
    out["pass_flag"] = None
    out["received_action"] = None
    return out

async def human_like_behavior(page):
    """سلوك بشري قبل الضغط"""
    try:
        await page.evaluate("window.scrollTo({top: document.body.scrollHeight * 0.35, behavior: 'smooth'})")
        await asyncio.sleep(random.uniform(0.7, 1.6))

        await page.evaluate("window.scrollTo({top: document.body.scrollHeight * 0.68, behavior: 'smooth'})")
        await asyncio.sleep(random.uniform(0.9, 2.0))

        for _ in range(random.randint(5, 10)):
            x = random.randint(100, 1300)
            y = random.randint(100, 800)
            await page.mouse.move(x, y, steps=random.randint(18, 40))
            await asyncio.sleep(random.uniform(0.07, 0.28))

        btn = page.get_by_role("button", name=re.compile(r"(run|test)", re.I)).first
        box = await btn.bounding_box(timeout=8000)
        if box:
            tx = box["x"] + random.uniform(12, box["width"] - 12)
            ty = box["y"] + random.uniform(10, box["height"] - 10)
            await page.mouse.move(tx, ty, steps=30)
            await asyncio.sleep(random.uniform(0.45, 1.1))
    except Exception:
        pass  # لو حصل خطأ في الحركة، نكمل عادي

async def run_one(page, run_id: int, proxy_used: str) -> Tuple[RunResult, str]:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        await human_like_behavior(page)

        btn = page.get_by_role("button", name=re.compile(r"(run|test)", re.I)).first
        await btn.wait_for(state="visible", timeout=12000)
        await btn.click(timeout=10000)

        pre = page.locator("pre").first
        await pre.wait_for(state="visible", timeout=30000)

        pre_text = ""
        for _ in range(100):  # ~50 ثانية max
            pre_text = (await pre.inner_text()).strip()
            if "google_response" in pre_text and any(k in pre_text for k in ["score", "token", "success"]):
                break
            await asyncio.sleep(0.5)

        fields = extract_fields(pre_text)

        score = fields.get("score")
        if isinstance(score, str):
            try:
                score = float(score)
            except Exception:
                score = None

        rr = RunResult(
            run_id=run_id,
            timestamp=ts,
            success=fields.get("success"),
            score=score,
            token=fields.get("token"),
            action=fields.get("action"),
            hostname=fields.get("hostname"),
            challenge_ts=fields.get("challenge_ts"),
            pass_flag=fields.get("pass_flag"),
            received_action=fields.get("received_action"),
            raw_len=len(pre_text),
            error=None,
            proxy_used=proxy_used
        )
        return rr, pre_text

    except Exception as e:
        return RunResult(
            run_id=run_id, timestamp=ts,
            success=None, score=None, token=None, action=None, hostname=None,
            challenge_ts=None, pass_flag=None, received_action=None, raw_len=0,
            error=repr(e), proxy_used=proxy_used
        ), ""

def summarize(rows: List[RunResult]) -> Dict[str, Any]:
    scores = [r.score for r in rows if isinstance(r.score, (int, float)) and r.score is not None]
    ok = [r for r in rows if r.success is True]
    high = [r for r in rows if r.score is not None and r.score >= 0.9]

    def pct(c, t): return round((c / t * 100), 2) if t > 0 else 0.0

    return {
        "total_runs": len(rows),
        "success_true": len(ok),
        "success_false": len([r for r in rows if r.success is False]),
        "errors": len([r for r in rows if r.error]),
        "success_rate_%": pct(len(ok), len(rows)),
        "score_ge_0_9_count": len(high),
        "score_ge_0_9_%": pct(len(high), len(scores)),
        "score_ge_0_7_count": sum(1 for s in scores if s >= 0.7),
        "score_ge_0_7_%": pct(sum(1 for s in scores if s >= 0.7), len(scores)),
        "score_avg": round(statistics.mean(scores), 4) if scores else 0.0,
        "score_max": max(scores) if scores else 0.0,
    }

async def main(
    runs: int = 250,
    headless: bool = False,
    slow_mo_ms: int = 80,
    proxies: List[str] = None,
):
    print(f"=== Batch Runner v3 (Modern Stealth) started: {runs} runs ===")

    if not proxies:
        proxies = [None]

    all_rows: List[RunResult] = []
    raw_dump: Dict[int, str] = {}

    # ← الطريقة الرسمية الجديدة لـ stealth (يطبق على كل الصفحات داخل البلوك)
    async with Stealth().use_async(async_playwright()) as p:
        browser = await p.chromium.launch(headless=headless, slow_mo=slow_mo_ms)

        for i in range(1, runs + 1):
            proxy = proxies[(i - 1) % len(proxies)]
            ua = random.choice(USER_AGENTS)

            context = await browser.new_context(
                viewport={"width": random.randint(1280, 1440), "height": random.randint(720, 900)},
                user_agent=ua,
                locale=random.choice(["en-US", "en-GB", "fr-FR", "de-DE"]),
                timezone_id=random.choice(["Africa/Cairo", "Europe/London", "America/New_York"]),
                proxy={"server": proxy} if proxy else None,
            )

            await context.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
                Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
            """)

            page = await context.new_page()

            print(f"[{i}/{runs}] running... (Proxy: {proxy or 'Direct'})")
            await page.goto(URL, wait_until="networkidle", timeout=70000)

            rr, pre_text = await run_one(page, i, proxy or "Direct")
            all_rows.append(rr)
            if pre_text:
                raw_dump[i] = pre_text

            await context.close()

            await asyncio.sleep(random.uniform(2.5, 6.5))  # تأخير أكبر شوية للواقعية

        await browser.close()

    # حفظ
    ts_tag = time.strftime("%Y%m%d_%H%M%S")
    with open(f"batch_results_{ts_tag}.json", "w", encoding="utf-8") as f:
        json.dump([asdict(r) for r in all_rows], f, ensure_ascii=False, indent=2)

    with open(f"batch_results_{ts_tag}.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(asdict(all_rows[0]).keys()) if all_rows else [])
        writer.writeheader()
        writer.writerows([asdict(r) for r in all_rows])

    with open(f"batch_raw_pre_{ts_tag}.json", "w", encoding="utf-8") as f:
        json.dump(raw_dump, f, ensure_ascii=False, indent=2)

    summary = summarize(all_rows)
    with open(f"batch_summary_{ts_tag}.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("\n=== SUMMARY ===")
    for k, v in summary.items():
        print(f"{k}: {v}")

    print(f"\n✅ Saved with {summary.get('score_ge_0_9_%', 0)}% scores >= 0.9")
    print("=== Done ===")

if __name__ == "__main__":
    proxies_list = None
    if os.path.exists("proxies.txt"):
        with open("proxies.txt", "r", encoding="utf-8") as f:
            proxies_list = [line.strip() for line in f if line.strip()]

    asyncio.run(main(
        runs=250,
        headless=False,          # غيري لـ True لو عايزة بدون شاشة
        slow_mo_ms=80,
        proxies=proxies_list
    ))