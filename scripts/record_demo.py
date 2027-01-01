"""Record docs/demo.gif from a real healing run.

    uv run --with pillow python scripts/record_demo.py
"""

import asyncio
import io
import os
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("PHOENIXRPA_EXTENSION_PATH", "./extension")

from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

from phoenixrpa.healing.service import HealingService  # noqa: E402

PAGE = """<!doctype html><style>
body{{margin:0;font:18px system-ui,sans-serif;background:{bg};color:#17202a}}
main{{width:420px;margin:34px auto;background:#fff;padding:26px 32px;border-radius:{r};
box-shadow:0 2px 14px #0002}} h1{{font-size:24px;margin:0 0 16px}}
label{{display:block;margin:12px 0 5px;font-size:15px}}
input{{box-sizing:border-box;width:100%;font:inherit;padding:10px;border:1px solid #9aa5b1;border-radius:{r}}}
button{{margin-top:20px;font:inherit;padding:10px 22px;border:0;border-radius:{r};background:{c};color:#fff}}
.hit{{outline:4px solid #f39c12;outline-offset:2px}}</style>
<main><h1>{title}</h1><label for="{a}">Email</label><input id="{a}">
<label for="{b}">Invoice number</label><input id="{b}"><button id="{s}">Submit</button></main>"""

V1 = PAGE.format(bg="#eef2f5", r="3px", c="#34495e", title="Vendor portal",
                 a="userEmail", b="invoiceNumber", s="submitBtn")
V2 = PAGE.format(bg="#eafaf1", r="12px", c="#117a65", title="Vendor portal, redesigned",
                 a="user_email_field", b="invoice-number", s="submit-button")
STEPS = [("#userEmail", "asha@example.com"), ("#invoiceNumber", "INV-2041"), ("#submitBtn", None)]

WIDTH, HEIGHT, PANEL = 800, 400, 150


def font(size: int):
    return ImageFont.load_default(size)


async def main() -> None:
    frames, lines = [], []

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            executable_path=os.getenv("CHROMIUM_PATH")
        )
        page = await browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})

        async def frame(ms: int) -> None:
            shot = Image.open(io.BytesIO(await page.screenshot())).convert("RGB")
            canvas = Image.new("RGB", (WIDTH, HEIGHT + PANEL), "#17202a")
            canvas.paste(shot, (0, 0))
            draw = ImageDraw.Draw(canvas)
            for i, (text, colour) in enumerate(lines[-4:]):
                draw.text((24, HEIGHT + 14 + i * 31), text, font=font(19), fill=colour)
            frames.append((canvas, ms))

        async def act(selector: str, value: str | None) -> None:
            target = page.locator(selector)
            await target.evaluate("el => el.classList.add('hit')")
            if value is None:
                await target.click(timeout=1000)
            else:
                await target.fill(value, timeout=1000)

        for html, name in ((V1, "Original site"), (V2, "Site redesigned: every ID changed")):
            await page.set_content(html)
            lines[:] = [(name, "#ffffff")]
            await frame(1500)
            for selector, value in STEPS:
                if await page.locator(selector).count():
                    await act(selector, value)
                    lines.append((f"{selector}  ok", "#7dcea0"))
                else:
                    lines.append((f"{selector}  not found", "#f1948a"))
                    await frame(1000)
                    healed = await HealingService(page).find_best_selector(selector)
                    assert healed, f"{selector} was not healed"
                    await act(healed, value)
                    lines[-1] = (f"{selector}  healed to  {healed}", "#7dcea0")
                await frame(1100)
            frames[-1] = (frames[-1][0], 2600)
        await browser.close()

    images = [image.quantize(96) for image, _ in frames]
    Path("docs").mkdir(exist_ok=True)
    images[0].save("docs/demo.gif", save_all=True, append_images=images[1:],
                   duration=[ms for _, ms in frames], loop=0, optimize=True)


if __name__ == "__main__":
    asyncio.run(main())
