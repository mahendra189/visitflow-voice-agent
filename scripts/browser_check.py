"""Local Playwright smoke test; run with uv run --with playwright python scripts/browser_check.py."""
from playwright.sync_api import sync_playwright, expect
from pathlib import Path
import json
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",headless=True)
    page=browser.new_page(viewport={"width":1440,"height":1100},device_scale_factor=1)
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto("http://127.0.0.1:8766")
    page.locator("#preset option").first.wait_for(state="attached")
    assert page.locator("#preset option").count()==12
    page.locator("#run").click()
    page.locator("#decision").get_by_text("Visit cancelled").wait_for()
    assert page.locator("#scheduleTable").get_by_text("WL-W01").count()==1
    page.screenshot(path="artifacts/Shramii_Workbench_Desktop.png",full_page=False)
    page.select_option("#preset","success_hindi")
    page.locator("#run").click()
    page.locator("#decision").get_by_text("Visit rescheduled").wait_for()
    assert "16:00" in page.locator("#json").text_content()
    page.locator("#testAll").click()
    expect(page.locator("#caseList .badge.pass")).to_have_count(8)
    page.locator("#cases").screenshot(path="artifacts/Shramii_Workbench_Tests.png")
    page.locator("#batch").click();expect(page.locator("#batchRows .log-row")).to_have_count(10)
    page.locator("#scheduleTable").screenshot(path="artifacts/Shramii_Workbench_Schedule.png")
    assert page.locator("#waitCount").inner_text()=="2"
    page.locator("#schedule").scroll_into_view_if_needed()
    page.screenshot(path="artifacts/Shramii_Workbench_FullDay.png",full_page=True)
    page.locator("#reset").click()
    assert page.locator("#holdCount").inner_text()=="0"
    page.set_viewport_size({"width":390,"height":844});page.evaluate("window.scrollTo(0,0)");page.screenshot(path="artifacts/Shramii_Workbench_Mobile.png",full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#preset").select_option("success_hindi")
    page.locator('input[name="mode"][value="model"]').check()
    page.locator("#run").click()
    page.locator("#decision").get_by_text("Visit rescheduled").wait_for(timeout=90000)
    assert "16:00" in page.locator("#json").text_content()
    page.set_viewport_size({"width":1440,"height":1250})
    page.locator("#jsonDetails summary").click()
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path="artifacts/Shramii_Workbench_Qwen.png",full_page=False)
    assert not errors,errors
    browser.close()
    Path("artifacts/web-checks.json").write_text(json.dumps({"desktop_cancel":"pass","hindi_baseline":"pass","eight_cases":"pass","full_day":"pass","reset":"pass","mobile_no_overflow":"pass","local_qwen":"pass","page_errors":errors},indent=2))
    print("Browser: desktop cancellation, Hindi baseline, 8 cases, full day, reset, mobile no overflow, actual Qwen: PASS")
