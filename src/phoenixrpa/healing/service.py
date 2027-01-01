import asyncio
import re

from playwright.async_api import Page

from phoenixrpa.agents.healing_agent import AIHealingAgent
from phoenixrpa.healing.matching import (
    MIN_SCORE,
    name_score,
    selector_hint,
)
from phoenixrpa.healing.models import HealingResult
from phoenixrpa.core.logger import logger

# What the element is called on screen: its label, or its own text.
VISIBLE_NAME_JS = """
el => (el.labels && el.labels[0] ? el.labels[0].innerText
      : el.matches("button, a") ? el.innerText : "").trim()
"""

# The AI needs IDs and attributes, which visible text does not contain.
# Values typed into the page are left out so they are never sent.
PAGE_CONTEXT_JS = """
body => [...body.querySelectorAll("input, textarea, button, a, select")]
  .slice(0, 200)
  .map(el => {
    const names = ["id", "name", "type", "data-testid",
                   "aria-label", "placeholder", "role", "class"];
    const attrs = names.filter(n => el.getAttribute(n))
      .map(n => ` ${n}="${el.getAttribute(n)}"`).join("");
    const tag = el.tagName.toLowerCase();
    const label = el.labels && el.labels[0] ? el.labels[0].innerText : "";
    const text = el.matches("button, a") ? el.innerText : label;
    return `<${tag}${attrs}>${text.trim().slice(0, 80)}`;
  }).join("\\n")
"""


class HealingService:

    def __init__(
        self,
        page: Page,
        ai_agent: AIHealingAgent | None = None,
    ):
        self.page = page
        self.ai_agent = ai_agent
        self.last_failure_reason: str | None = None

    async def _validate_selector(
        self,
        selector: str,
    ) -> bool:
        """
        Validate that an AI-generated selector is valid,
        resolves successfully, and identifies exactly one element.
        """

        if not selector:
            return False

        try:
            count = await self.page.locator(selector).count()

            if count != 1:
                logger.warning(
                    f"AI selector rejected: "
                    f"{selector} (matches {count} elements)"
                )
                return False

            return True

        except Exception as e:
            logger.warning(
                f"AI selector validation failed: "
                f"{selector} -> {e}"
            )
            return False

    async def _ai_heal(
        self,
        failed_selector: str,
    ) -> str | None:
        """
        Ask the AI healing agent for a selector and
        validate the result before returning it.
        """

        if self.ai_agent is None:
            self.last_failure_reason = "NO_AI_AGENT"
            logger.info(
                "AI healing is not configured."
            )
            return None

        try:
            page_context = await self.page.locator(
                "body"
            ).evaluate(PAGE_CONTEXT_JS)

            logger.info(
                f"Attempting AI selector healing for: "
                f"{failed_selector}"
            )

            suggested_selector = await asyncio.wait_for(
                self.ai_agent.suggest_selector(
                    failed_selector,
                    page_context,
                ),
                timeout=30.0,
            )

            if not suggested_selector:
                self.last_failure_reason = "AI_NO_SELECTOR"
                logger.warning(
                    "AI healing returned no selector."
                )
                return None

            suggested_selector = (
                suggested_selector.strip()
            )

            # Remove accidental markdown code fences.
            if suggested_selector.startswith("```"):
                suggested_selector = (
                    suggested_selector
                    .replace("```css", "")
                    .replace("```", "")
                    .strip()
                )

            logger.info(
                f"AI suggested selector: "
                f"{suggested_selector}"
            )

            if not await self._validate_selector(
                suggested_selector
            ):
                self.last_failure_reason = "AI_VALIDATION_FAILED"
                logger.warning(
                    "AI suggested selector failed "
                    "Playwright validation."
                )
                return None

            logger.success(
                f"AI selector healed: "
                f"{failed_selector} -> "
                f"{suggested_selector}"
            )

            return suggested_selector

        except Exception as e:
            self.last_failure_reason = "AI_EXCEPTION"
            logger.exception(
                f"AI healing failed: {e}"
            )
            return None

    @staticmethod
    async def _score_element(
        element,
        hint: str,
    ) -> tuple[str | None, float]:
        """
        Return a stable selector for an element and how well
        its names match the broken selector.
        """

        element_id = await element.get_attribute("id")
        attributes = {
            name: await element.get_attribute(name)
            for name in (
                "data-testid",
                "name",
                "aria-label",
                "placeholder",
            )
        }

        selector = f'[id="{element_id}"]' if element_id else None

        if element_id and re.fullmatch(r"[A-Za-z_][\w-]*", element_id):
            selector = f"#{element_id}"

        if selector is None:
            for name, value in attributes.items():
                if value:
                    selector = f'[{name}="{value}"]'
                    break

        names = [element_id, *attributes.values()]
        score = max(
            (name_score(hint, name) for name in names if name),
            default=0.0,
        )

        visible_name = await element.evaluate(VISIBLE_NAME_JS)

        if visible_name:
            # Wording is a weaker signal than an attribute.
            score = max(score, 0.9 * name_score(hint, visible_name))

        return selector, score

    async def find_best_selector(
        self,
        failed_selector: str,
        return_result: bool = False,
    ) -> str | HealingResult | None:

        logger.info(
            f"Attempting selector healing for: "
            f"{failed_selector}"
        )

        # --------------------------------------------------------
        # 1. Check whether original selector still exists
        # --------------------------------------------------------

        try:
            locator = self.page.locator(
                failed_selector
            )

            if await locator.count() > 0:
                logger.info(
                    f"Original selector still exists: "
                    f"{failed_selector}"
                )
                return failed_selector

        except Exception:
            pass

        # --------------------------------------------------------
        # 2. Score every element that could be the replacement
        # --------------------------------------------------------

        hint = selector_hint(failed_selector)
        best_selector = None
        best_score = 0.0
        ambiguous = False

        elements = await self.page.locator(
            "input, textarea, button, a, select"
        ).all()

        for element in elements:

            try:
                selector, score = await self._score_element(
                    element,
                    hint,
                )

                if selector is None or score < MIN_SCORE:
                    continue

                if await self.page.locator(selector).count() != 1:
                    continue

            except Exception as e:
                logger.debug(
                    f"Unable to inspect healing candidate: {e}"
                )
                continue

            logger.info(
                f"Healing candidate: {selector} "
                f"(score={score:.2f})"
            )

            if score > best_score:
                best_selector, best_score = selector, score
                ambiguous = False

            elif score == best_score:
                ambiguous = True

        # Two equally good matches means a guess, so do not take one.
        if ambiguous:
            logger.warning(
                f"Several elements match {failed_selector} equally"
            )
            best_selector = None

        # --------------------------------------------------------
        # 3. Deterministic healing succeeded
        # --------------------------------------------------------

        if best_selector:

            logger.success(
                f"Best healed selector: "
                f"{failed_selector} -> "
                f"{best_selector} "
                f"(score={best_score:.2f})"
            )

            result = HealingResult(
                status="HEALED",
                original_selector=failed_selector,
                healed_selector=best_selector,
                method="DETERMINISTIC",
                confidence=best_score,
            )

            return result if return_result else best_selector

        # --------------------------------------------------------
        # 4. AI healing fallback
        # --------------------------------------------------------

        logger.warning(
            f"Deterministic healing failed for: "
            f"{failed_selector}"
        )

        self.last_failure_reason = None

        ai_selector = await self._ai_heal(
            failed_selector
        )

        if ai_selector:
            result = HealingResult(
                status="HEALED",
                original_selector=failed_selector,
                healed_selector=ai_selector,
                method="AI",
                confidence=1.0,
            )


            return result if return_result else ai_selector
        # --------------------------------------------------------
        # 5. Nothing found
        # --------------------------------------------------------

        logger.warning(
            f"Unable to heal selector: "
            f"{failed_selector}"
        )

        if return_result:
            return HealingResult(
                status="FAILED",
                original_selector=failed_selector,
                method="AI",
                failure_reason=(
                    self.last_failure_reason
                    or "DETERMINISTIC_NO_MATCH"
                ),
            )

        return None

