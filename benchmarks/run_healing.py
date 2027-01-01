"""Measure selector healing in a real Chromium page.

Each case is a page whose original selector no longer works. The correct
element carries a ``data-target`` marker, which the healer never reads.
Cases without a marker had the element removed: the only right answer is
to refuse, because clicking a different element is worse than stopping.

    python benchmarks/run_healing.py
    python benchmarks/run_healing.py benchmarks/healing_cases_holdout.json
"""

import asyncio
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("PHOENIXRPA_EXTENSION_PATH", "./extension")

from playwright.async_api import async_playwright  # noqa: E402

from phoenixrpa.core.logger import logger  # noqa: E402
from phoenixrpa.healing.service import HealingService  # noqa: E402

CASES = Path(__file__).with_name("healing_cases.json")


async def run(cases: Path) -> list[dict]:
    results = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            executable_path=os.getenv("CHROMIUM_PATH")
        )
        page = await browser.new_page()
        for case in json.loads(cases.read_text(encoding="utf-8")):
            await page.set_content("<!doctype html>" + case["html"])
            healed = await HealingService(page).find_best_selector(case["failed"])
            expects_match = "data-target" in case["html"]
            if healed is None:
                outcome = "missed" if expects_match else "correct"
            else:
                hit = await page.locator(healed).first.get_attribute("data-target")
                outcome = "correct" if hit is not None else "wrong"
            results.append({**case, "healed": healed, "outcome": outcome})
        await browser.close()
    return results


def main() -> int:
    logger.remove()
    results = asyncio.run(run(Path(sys.argv[1]) if sys.argv[1:] else CASES))
    table = defaultdict(lambda: defaultdict(int))
    for row in results:
        print(f"{row['outcome']:8} {row['id']:26} {row['failed']:22} -> {row['healed']}")
        table[row["kind"]][row["outcome"]] += 1
        table["ALL"][row["outcome"]] += 1
    print(f"\n{'kind':18}{'correct':>9}{'missed':>9}{'wrong':>9}")
    for kind, counts in table.items():
        print(f"{kind:18}{counts['correct']:>9}{counts['missed']:>9}{counts['wrong']:>9}")
    # A wrong element is the dangerous outcome, so it fails the run.
    return 1 if table["ALL"]["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
