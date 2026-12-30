"""After a deploy, what a signed-out visitor sees (conftest.py says how these stay read-only): the sign-in page with the
deployment's own label and museums, every other page sending you there first, the browser tab's title, where the
keyboard starts, and no errors in the console. Nothing here signs in, types or clicks."""
from __future__ import annotations

from selenium.common.exceptions import WebDriverException
from selenium.webdriver.remote.webdriver import WebDriver

from bmut.pages.page import Page, by_id
from bmut.pages.sign_in_page import SignInPage
from bmut.readonly.conftest import browser_errors

INTRO = "Sign in with your CollectionSpace account. Your password is used only for your uploads and is deleted when they finish."


class ReadOnlyPage(SignInPage):
    """The sign-in page, for looking only: anything that types, clicks or chooses files is refused."""

    def _refuse(self, *args: object, **kwargs: object) -> None:
        raise WebDriverException("bmut read-only: this check may only look, never type or click")

    click = type = choose_files = sign_in = fill_in = _refuse  # type: ignore[assignment]


def opened(driver: WebDriver, base_url: str, path: str = "login") -> ReadOnlyPage:
    page = ReadOnlyPage(driver, base_url)
    page.open(path)
    page.wait_for(page.TITLE)
    return page


def test_the_guard_refuses_everything_but_get(driver: WebDriver, base_url: str) -> None:
    """The page's guard (conftest.GUARD) works before anything else runs: a POST by fetch, XMLHttpRequest, a beacon
    and each way of submitting a form are all refused. They aim at a dead local address (127.0.0.1:9), never at the
    deployment, so even a broken guard couldn't send a write anywhere real."""
    opened(driver, base_url)
    tried = driver.execute_async_script("""
        const done = arguments[arguments.length - 1], url = 'http://127.0.0.1:9/bmut-guard', out = [];
        try { await fetch(url, {method: 'POST', body: 'x'}); out.push('fetch sent'); } catch (e) { out.push(String(e.message).includes('bmut read-only') ? 'fetch refused' : 'fetch other: ' + e.message); }
        try { const x = new XMLHttpRequest(); x.open('POST', url); x.send('x'); out.push('xhr sent'); } catch (e) { out.push('xhr refused'); }
        out.push(navigator.sendBeacon(url, 'x') ? 'beacon sent' : 'beacon refused');
        const f = document.createElement('form'); f.method = 'post'; f.action = url; document.body.appendChild(f);
        try { f.submit(); out.push('submit sent'); } catch (e) { out.push('submit refused'); }
        try { f.requestSubmit(); out.push('requestSubmit sent'); } catch (e) { out.push('requestSubmit refused'); }
        f.remove();
        const refused = window.__bmutRefused.length; window.__bmutRefused.length = 0;  // only this test's own tries
        done({out, refused});
    """)
    assert tried["out"] == ["fetch refused", "xhr refused", "beacon refused", "submit refused", "requestSubmit refused"]
    assert tried["refused"] == 5


def test_the_sign_in_page(driver: WebDriver, base_url: str) -> None:
    """The heading, the note about the password, both fields with their labels, and Sign in ready."""
    page = opened(driver, base_url)
    assert page.text_of(page.TITLE) == "Bulk Media Uploader"
    assert INTRO in driver.find_element("tag name", "main").text
    for field, label in ((page.USERNAME, "CollectionSpace username"), (page.PASSWORD, "Password")):
        element = page.wait_for(field)
        assert element.accessible_name == label
        assert element.get_attribute("value") == ""
    assert page.wait_for(page.PASSWORD).get_attribute("type") == "password"
    assert page.is_enabled(page.BUTTON)
    assert not page.is_shown(page.ERROR) and not page.is_shown(page.NOTICE)


def test_the_environment_label(driver: WebDriver, base_url: str, env: dict) -> None:
    """The label /api/env gives, and the build (none before that was added), above the sign-in card: a warning colour, and a tooltip saying records stay, where
    the CollectionSpace is real (production and QA)."""
    page = opened(driver, base_url)
    chip = page.wait_for(page.ENVIRONMENT)
    assert chip.text == " · ".join(filter(None, [env["label"], env.get("build")]))
    if env["realCollectionSpace"]:
        assert chip.get_attribute("title") == "Records you create here are created in a real CollectionSpace, and stay there"
        assert "bg-warning" in (chip.get_attribute("class") or "")
    else:
        assert chip.get_attribute("title") == "Uses the simulated CollectionSpace: nothing reaches a real server"


def test_the_museums(driver: WebDriver, base_url: str, env: dict) -> None:
    """One museum: its name, and no museum list. Several: a list with each one /api/env names."""
    page = opened(driver, base_url)
    keys = [t["key"] for t in env["tenants"]]
    assert keys, "/api/env lists no museum"
    if len(keys) == 1:
        assert page.text_of(by_id("museum-name")) == f"Museum: {env['tenants'][0]['name']}"
        assert not page.is_shown(by_id("museum"))
    else:
        page.wait_for(by_id("museum"))
        for key in keys:
            assert driver.find_elements(*by_id(f"museum-{key}")), f"no museum-{key} in the list"


def test_the_browser_tabs_title(driver: WebDriver, base_url: str, env: dict) -> None:
    """For example "Sign in | BMU · AWS · UC Berkeley production"."""
    page = opened(driver, base_url)
    page.wait_for_title(f"Sign in | BMU · {env['label']}" if env["label"] else "Sign in | BMU")


def test_the_keyboard_starts_at_the_username(driver: WebDriver, base_url: str) -> None:
    page = opened(driver, base_url)
    page.wait_for_focus("username")


def test_signed_out_every_page_asks_to_sign_in_first(driver: WebDriver, base_url: str) -> None:
    """Each tab's address opens the sign-in page, remembering the page to return to (not for Create / edit job, where
    signing in leads anyway). An address that isn't a page does too, by way of Page not found (/404), which isn't
    remembered either (auth.ts, NO_REDIRECT)."""
    page = Page(driver, base_url)
    for path, back_to in (("queue", "/queue"), ("drafts", "/drafts"), ("finished", "/finished"),
                          ("job/no-such-job", "/job/no-such-job"), ("job", None), ("no-such-page", None)):
        page.open(path)
        page.wait_for(SignInPage.TITLE)
        assert "/login" in driver.current_url, path
        query = driver.execute_script("return new URLSearchParams(location.search).get('redirect')")
        assert query == back_to, f"{path}: redirect={query!r}"


def test_no_errors_in_the_console(driver: WebDriver, base_url: str) -> None:
    """Loading the sign-in page logs no error (scripts, styles, the security policy), apart from GET /api/me's 401,
    which is how a signed-out page learns it is signed out."""
    page = opened(driver, base_url)
    page.wait_for_focus("username")
    assert browser_errors(driver) == []
