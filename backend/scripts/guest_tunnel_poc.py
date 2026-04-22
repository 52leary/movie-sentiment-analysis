import asyncio
import json
from pathlib import Path

from app.workers.crawler.guest_engine import GUEST_BUCKETS, GuestTunnelCrawlerEngine, async_playwright


TARGET_URL = "https://movie.douban.com/subject/1292052/"


async def main() -> None:
    if async_playwright is None:
        raise RuntimeError("Playwright 未安装，无法执行 guest tunnel POC。")

    engine = GuestTunnelCrawlerEngine()
    requests = engine.build_fixed_page_requests(TARGET_URL)
    sample_requests = [request for request in requests if request.start_offset == 0]
    output = {
        "target_url": TARGET_URL,
        "proxy_server": engine._build_proxy_settings()["server"],
        "proxy_probe": await engine.probe_proxy_connectivity(),
        "samples": [],
    }

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            proxy=engine._build_proxy_settings(),
            args=engine._launch_args(),
        )
        context = await browser.new_context(
            locale="zh-CN",
            user_agent=engine._random_user_agent(),
            viewport={"width": 1366, "height": 900},
        )
        try:
            for request in sample_requests:
                page = await context.new_page()
                try:
                    response = await page.goto(request.page_url, wait_until="domcontentloaded", timeout=20000)
                    title = await page.title()
                    body = await page.text_content("body")
                    sample = {
                        "bucket_code": request.bucket_code,
                        "bucket_label": dict(GUEST_BUCKETS)[request.bucket_code],
                        "status": response.status if response is not None else None,
                        "final_url": page.url,
                        "title": title,
                        "body_preview": (body or "").strip()[:240],
                    }
                except Exception as exc:
                    sample = {
                        "bucket_code": request.bucket_code,
                        "bucket_label": dict(GUEST_BUCKETS)[request.bucket_code],
                        "status": None,
                        "final_url": getattr(page, "url", ""),
                        "title": "",
                        "body_preview": "",
                        "error": str(exc),
                    }
                finally:
                    output["samples"].append(sample)
                    await page.close()
        finally:
            await context.close()
            await browser.close()

    report_path = Path("runtime") / "guest_tunnel_poc.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))
    print(f"POC report saved to {report_path}")


if __name__ == "__main__":
    asyncio.run(main())
