import pytest

from phoenixrpa.agents.healing_agent import AIHealingAgent
from phoenixrpa.healing.matching import MIN_SCORE, name_score, selector_hint


@pytest.mark.parametrize("old, new", [
    ("firstName", "first_name"),
    ("email", "emailInput"),
    ("password", "login-password"),
    ("submitOrder", "orderSubmit"),
    ("adress", "address"),
    ("zipcode", "zipCode5"),
])
def test_same_control_is_accepted(old, new):
    assert name_score(old, new) >= MIN_SCORE


@pytest.mark.parametrize("old, new", [
    ("pay", "payLater"),
    ("id", "middleName"),
    ("approve", "disapprove"),
    ("address2", "address1"),
    ("fromAccount", "toAccount"),
    ("deleteSelected", "deleteAll"),
    ("email", ""),
])
def test_different_control_is_rejected(old, new):
    assert name_score(old, new) < MIN_SCORE


@pytest.mark.parametrize("selector, hint", [
    ("#email", "email"),
    ("input#userEmail", "userEmail"),
    ("form .row #zip-code", "zip-code"),
    ("div.login > input[name='user']", "user"),
    ("button", ""),
])
def test_selector_hint(selector, hint):
    assert selector_hint(selector) == hint


@pytest.mark.parametrize("response, selector", [
    ('input[name="email"]', 'input[name="email"]'),
    ('[data-testid="pay"]', '[data-testid="pay"]'),
    ("```css\n#email\n```", "#email"),
])
def test_ai_answer_keeps_attribute_selectors(response, selector):
    assert AIHealingAgent._extract_selector(response) == selector
