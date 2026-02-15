# test_v3_fixed.py
import asyncio
import time
import json
import re
from typing import Any, Dict, Optional

from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError


URL = "https://cd.captchaaiplus.com/recaptcha-v3-2.php"


def _safe_json_loads(text: str) -> Optional[Dict[str, Any]]:
    """
    حاول تعمل parse للـ JSON اللي جوه <pre>.
    لو النص مش JSON مضبوط، يرجّع None.
    """
    text = text.strip()

    # أحيانًا بيبقى فيه BOM أو مسافات غريبة
    text = text.lstrip("\ufeff").strip()

    try:
        return json.loads(text)
    except Exception:
        return None


def _extract_with_regex(pre_text: str) -> Dict[str, Any]:
    """
    fallback extraction بالـ regex لو json.loads فشل.
    """
    out: Dict[str, Any] = {}

    # success داخل google_response غالباً
    m_success = re.search(r'"success"\s*:\s*(true|false)', pre_text, re.I)
    if m_success:
        out["success"] = (m_success.group(1).lower() == "true")

    m_score = re.search(r'"score"\s*:\s*([0-9.]+)', pre_text)
    if m_score:
        try:
            out["score"] = float(m_score.group(1))
        except Exception:
            out["score"] = m_score.group(1)

    m_action = re.search(r'"action"\s*:\s*"([^"]+)"', pre_text)
    if m_action:
        out["action"] = m_action.group(1)

    m_host = re.search(r'"hostname"\s*:\s*"([^"]+)"', pre_text)
    if m_host:
        out["hostname"] = m_host.group(1)

    m_ts = re.search(r'"challenge_ts"\s*:\s*"([^"]+)"', pre_text)
    if m_ts:
        out["challenge_ts"] = m_ts.group(1)

    return out


async def run_single_test(headless: bool = False, slow_mo_ms: int = 250) -> None:
    print("=== Starting reCAPTCHA v3 Page Test (Extraction from <pre>) ===")
    print("Time:", time.strftime("%Y-%m-%d %H:%M:%S"))

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=headless,
            slow_mo=slow_mo_ms
        )

        context = await browser.new_context(
            viewport={"width": 1366, "height": 768},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            locale="en-US",
            timezone_id="Africa/Cairo",
        )

        # ✅ إصلاح الـ init script (=> بدل &gt;)
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
        """)

        page = await context.new_page()

        print("Opening page...")
        await page.goto(URL, wait_until="networkidle", timeout=60_000)

        # لقطة شاشة قبل الضغط (للتأكد)
        await page.screenshot(path="before_click.png", full_page=True)

        # ✅ اضغط زرار Run (بالـ role + name)
        print("Trying to click Run/Test button...")
        clicked = False
        try:
            btn = page.get_by_role("button", name=re.compile(r"(run|test)", re.I)).first
            await btn.wait_for(state="visible", timeout=10_000)
            await btn.click(timeout=10_000)
            clicked = True
            print("→ Clicked Run/Test button.")
        except PlaywrightTimeoutError:
            print("⚠️ Button not found/visible. ممكن الصفحة اتغيرت أو الاسم مختلف.")
        except Exception as e:
            print("⚠️ Could not click button:", repr(e))

        if not clicked:
            print("ℹ️ لو الزرار مش اتضغط، جرّب تضغطه يدويًا مرة وشوف الـ <pre> بيتحدّث؟")

        # ✅ استنى ظهور <pre> وتحديثه بمحتوى فيه google_response/score
        pre = page.locator("pre").first
        try:
            await pre.wait_for(state="visible", timeout=30_000)
        except PlaywrightTimeoutError:
            # لو مفيش <pre> ظاهر، احفظ dump للـ HTML للمراجعة
            html = await page.content()
            with open("page_dump.html", "w", encoding="utf-8") as f:
                f.write(html)

            await page.screenshot(path="no_pre_found.png", full_page=True)
            raise RuntimeError("مش لاقي <pre> في الصفحة. راجع page_dump.html ولقطة الشاشة.")

        # أحياناً <pre> بيبقى موجود من الأول بس فاضي، فبنستنى لحد ما يظهر النص المتوقع
        pre_text = ""
        for _ in range(80):  # ~40 ثانية (80 * 0.5)
            pre_text = (await pre.inner_text()).strip()
            if ("google_response" in pre_text) and ("score" in pre_text or '"success"' in pre_text):
                break
            await asyncio.sleep(0.5)

        # لقطة شاشة بعد النتيجة
        await page.screenshot(path="after_result.png", full_page=True)

        print("\n=== Extracted <pre> Text ===")
        print(pre_text)
        print("================================\n")

        # ✅ حاول parse كـ JSON الأول
        parsed = _safe_json_loads(pre_text)

        # استخراج قيم مهمّة من parsed لو نجح
        extracted: Dict[str, Any] = {}
        if isinstance(parsed, dict):
            # شكل الداتا غالباً:
            # {
            #   "pass": true,
            #   "human_score": 0.1,
            #   "received_action": "submit",
            #   "google_response": {"success": true, "score": 0.1, ...},
            #   "notes": [],
            #   "debug": {...}
            # }
            google = parsed.get("google_response") if isinstance(parsed.get("google_response"), dict) else {}

            extracted["pass"] = parsed.get("pass")
            extracted["human_score"] = parsed.get("human_score")
            extracted["received_action"] = parsed.get("received_action")

            extracted["success"] = google.get("success")
            extracted["score"] = google.get("score")
            extracted["action"] = google.get("action")
            extracted["hostname"] = google.get("hostname")
            extracted["challenge_ts"] = google.get("challenge_ts")

        else:
            # fallback regex
            extracted = _extract_with_regex(pre_text)

        # لو score نصي — حوّله float
        if "score" in extracted and isinstance(extracted["score"], str):
            try:
                extracted["score"] = float(extracted["score"])
            except Exception:
                pass

        print("=== Final Fields ===")
        for k in ["success", "score", "action", "hostname", "challenge_ts", "pass", "human_score", "received_action"]:
            if k in extracted:
                print(f"{k:>14}: {extracted[k]}")
        print("====================\n")

        # ✅ احفظ الناتج
        result = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "url": URL,
            "extracted": extracted,
            "raw_pre_text": pre_text,
            "parsed_json": parsed,  # ممكن تكون None لو فشل
        }

        with open("single_run_result.json", "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        print("Saved → single_run_result.json")
        print("Screenshots → before_click.png / after_result.png")

        await browser.close()
        print("=== Done ===")


if __name__ == "__main__":
    asyncio.run(run_single_test(headless=False, slow_mo_ms=250))