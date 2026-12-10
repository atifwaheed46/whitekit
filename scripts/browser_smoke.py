"""Exercise the built demo using Chromium installed for Playwright."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE_URL = os.environ.get("CONSOLE_TEST_URL", "http://localhost:3000")


def sign_in(page):
    page.goto(BASE_URL)
    page.get_by_role("button", name="Open demo workspace").click()
    expect(page.get_by_role("heading", name="Overview")).to_be_visible()


with sync_playwright() as playwright:
    launch_options = (
        {"executable_path": os.environ["CHROMIUM_PATH"]}
        if "CHROMIUM_PATH" in os.environ
        else {}
    )
    browser = playwright.chromium.launch(**launch_options)
    desktop = browser.new_context(viewport={"width": 1440, "height": 1000})
    page = desktop.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    sign_in(page)
    expect(page.get_by_role("heading", name="Recent findings")).to_be_visible()
    screenshots = os.environ.get("BROWSER_SCREENSHOTS")
    if screenshots:
        page.screenshot(path=Path(screenshots, "overview-desktop.png"), full_page=True)
    page.get_by_role("button", name="New research job").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    expect(page.get_by_label("Authorized asset and release")).to_be_visible()
    page.get_by_role("button", name="Cancel", exact=True).click()
    page.get_by_role("textbox", name="Search findings").fill("Cross-account")
    page.get_by_role("textbox", name="Search findings").press("Enter")
    expect(page.get_by_role("heading", name="Findings", exact=True)).to_be_visible()
    expect(page.get_by_role("row")).to_have_count(2)
    page.get_by_role(
        "button", name="Open Cross-account access to draft folders"
    ).click()
    expect(page.get_by_role("heading", name="Private evidence")).to_be_visible()
    with page.expect_download() as download:
        page.get_by_role("link", name="Download", exact=True).click()
    assert download.value.suggested_filename == "review-notes.txt"
    page.get_by_role("button", name="Record review decision").click()
    expect(page.get_by_role("combobox", name="Decision", exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    assert not errors, errors
    mobile = browser.new_page(
        viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True
    )
    sign_in(mobile)
    assert mobile.locator("body").evaluate("(body) => body.scrollWidth") <= 390
    if screenshots:
        mobile.screenshot(path=Path(screenshots, "overview-mobile.png"), full_page=True)
    mobile.get_by_role("button", name="Open navigation").click()
    mobile.get_by_role("link", name="Patchstack engine").click()
    expect(mobile.get_by_role("heading", name="Patchstack engine")).to_be_visible()
    print("Chromium smoke checks passed on desktop and mobile.")
