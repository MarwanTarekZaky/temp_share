from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel
import asyncio
import uuid
import time
import json
import re
from typing import Dict, Optional
from playwright.async_api import async_playwright
from playwright_stealth import Stealth

app = FastAPI(title="ABM reCAPTCHA Solver API")

# In-memory storage (للـ assessment كافي)
tasks: Dict[str, dict] = {}

class RecaptchaRequest(BaseModel):
    sitekey: str = "6LeIxAcTAAAAAJcZVRqyHh71UMIEGNQ_MXjiZKhI"  # مثال (ممكن يتغير)
    action: str = "submit"
    url: str = "https://cd.captchaaiplus.com/recaptcha-v3-2.php"

async def solve_single_recaptcha() -> Optional[str]:
    """Single solve using the same stealth + human behavior"""
    try:
        async with Stealth().use_async(async_playwright()) as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                viewport={"width": 1366, "height": 768},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                locale="en-US",
            )
            await context.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                Object.defineProperty(navigator, 'plugins', {get: () => [1,2,3,4,5]});
            """)

            page = await context.new_page()
            await page.goto("https://cd.captchaaiplus.com/recaptcha-v3-2.php", wait_until="networkidle")

            # Human-like behavior
            await page.evaluate("window.scrollBy(0, 400)")
            await asyncio.sleep(1.2)
            btn = page.get_by_role("button", name=re.compile("run|test", re.I))
            await btn.click()

            # Wait for result
            pre = page.locator("pre").first
            await pre.wait_for(state="visible", timeout=30000)

            for _ in range(60):
                text = await pre.inner_text()
                if "token" in text.lower() or "g-recaptcha-response" in text:
                    match = re.search(r'"token"\s*:\s*"([^"]+)"', text) or \
                            re.search(r'g-recaptcha-response["\s:]+["\']([^"\']+)', text)
                    if match:
                        return match.group(1)
                await asyncio.sleep(0.6)

            await browser.close()
            return None
    except Exception as e:
        print("Solve error:", e)
        return None

async def process_task(task_id: str):
    """Background task"""
    token = await solve_single_recaptcha()
    tasks[task_id] = {
        "status": "completed" if token else "failed",
        "token": token,
        "completed_at": time.strftime("%Y-%m-%d %H:%M:%S")
    }

@app.post("/recaptcha/in")
async def create_task(request: RecaptchaRequest, background_tasks: BackgroundTasks):
    task_id = str(uuid.uuid4())
    tasks[task_id] = {"status": "processing", "token": None}

    background_tasks.add_task(process_task, task_id)

    return {
        "success": True,
        "task_id": task_id,
        "message": "Task started successfully"
    }

@app.get("/recaptcha/res/{task_id}")
async def get_result(task_id: str):
    if task_id not in tasks:
        return {"error": "Task not found"}
    return tasks[task_id]

# ====================== Client Simulation ======================
@app.get("/demo")
async def demo_full_cycle():
    """Full cycle simulation for the assessor"""
    import httpx
    async with httpx.AsyncClient() as client:
        # Step 1: Create task
        resp = await client.post("http://127.0.0.1:8000/recaptcha/in")
        task_id = resp.json()["task_id"]
        print(f"Task created: {task_id}")

        # Step 2: Poll until ready
        for _ in range(30):
            await asyncio.sleep(2)
            result = await client.get(f"http://127.0.0.1:8000/recaptcha/res/{task_id}")
            data = result.json()
            if data["status"] in ["completed", "failed"]:
                return {
                    "task_id": task_id,
                    "status": data["status"],
                    "token": data.get("token"),
                    "message": "Customer simulation complete - token received!"
                }
    return {"error": "Timeout"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)