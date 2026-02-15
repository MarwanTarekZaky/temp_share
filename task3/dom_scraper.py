# dom_scraper.py - Task 3 (DOM Scraping Assessment) - Fixed version
import asyncio
import json
import base64
from playwright.async_api import async_playwright
from urllib.parse import urljoin

URL = "https://egypt.blsspainglobal.com/Global/CaptchaPublic/GenerateCaptcha?data=4CDiA9odF2%2b%2bsWCkAU8htqZkgDyUa5SR6waINtJfg1ThGb6rPIIpxNjefP9UkAaSp%2fGsNNuJJi5Zt1nbVACkDRusgqfb418%2bScFkcoa1F0I%3d"

async def main():
    print("🚀 Opening CAPTCHA page...")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)  # False عشان تشوفي الصفحة
        page = await browser.new_page()
        await page.goto(URL, wait_until="networkidle", timeout=60000)

        # انتظر تحميل الصور
        await page.wait_for_selector("img", timeout=30000)

        # 1. جلب كل الصور في الصفحة (حتى لو 100+)
        all_img_elements = await page.query_selector_all("img")
        all_images = []

        print(f"Found {len(all_img_elements)} images in DOM...")

        for img in all_img_elements:
            src = await img.get_attribute("src")
            if not src:
                continue

            try:
                if src.startswith("data:image"):
                    base64_str = src.split(",", 1)[1]
                else:
                    full_url = urljoin(URL, src)
                    response = await page.request.get(full_url)
                    if response.ok:
                        base64_str = base64.b64encode(response.body()).decode("utf-8")
                    else:
                        continue

                all_images.append({
                    "src": src[:100] + "..." if len(src) > 100 else src,
                    "base64": base64_str
                })
            except Exception as e:
                print(f"Error processing image {src}: {e}")

        # 2. الصور المرئية فقط (الـ 9 صور في الـ grid)
        visible_images = []
        for img in all_img_elements:
            # استخدم bounding_box بدل is_visible لأنه أكثر دقة في التحقق من الظهور
            box = await img.bounding_box()
            if box and box["width"] > 0 and box["height"] > 0:
                src = await img.get_attribute("src")
                if src:
                    try:
                        if src.startswith("data:image"):
                            base64_str = src.split(",", 1)[1]
                        else:
                            full_url = urljoin(URL, src)
                            response = await page.request.get(full_url)
                            if response.ok:
                                base64_str = base64.b64encode(response.body()).decode("utf-8")
                            else:
                                continue

                        visible_images.append({
                            "src": src[:100] + "..." if len(src) > 100 else src,
                            "base64": base64_str
                        })
                    except Exception as e:
                        print(f"Error processing visible image {src}: {e}")

        # 3. النصوص المرئية (التعليمات اللي بتظهر للإنسان)
        visible_texts = []
        text_selectors = ["h1", "h2", "h3", "p", "div", "span", "strong", "label"]
        for sel in text_selectors:
            elements = await page.query_selector_all(sel)
            for el in elements:
                text = (await el.inner_text()).strip()
                if text and len(text) > 3:
                    box = await el.bounding_box()
                    if box and box["width"] > 0 and box["height"] > 0:
                        visible_texts.append(text)

        # التعليمة الرئيسية (اللي فيها "Please select all boxes" أو "number")
        main_instruction = "No main instruction found"
        for t in visible_texts:
            if "select all" in t.lower() or "number" in t.lower() or "boxes with" in t.lower():
                main_instruction = t
                break

        # حفظ الملفات
        with open("allimages.json", "w", encoding="utf-8") as f:
            json.dump(all_images, f, ensure_ascii=False, indent=2)

        with open("visible_images_only.json", "w", encoding="utf-8") as f:
            json.dump(visible_images[:9], f, ensure_ascii=False, indent=2)  # أول 9 مرئية

        with open("visible_instructions.json", "w", encoding="utf-8") as f:
            json.dump({
                "main_instruction": main_instruction,
                "all_visible_texts": visible_texts
            }, f, ensure_ascii=False, indent=2)

        print("\n✅ Task 3 Completed!")
        print(f"   • All images saved → allimages.json ({len(all_images)} images)")
        print(f"   • Visible images saved → visible_images_only.json ({len(visible_images)} images)")
        print(f"   • Main visible instruction: {main_instruction}")

        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())