"""End-to-end check in a real browser, against a running site filled by seed_demo.

Needs a freshly seeded database, because it expects room 207 or 307 to have no complaints.

    python scripts/e2e.py http://localhost:8000 demo-password [desktop|phone] [screenshot dir]

Walks one complaint through student -> second student -> admin -> staff -> student, and fails on
any browser error, failed request or sideways scrolling.
"""

import io
import os
import sys
import time

from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

BASE, PASSWORD = sys.argv[1].rstrip("/"), sys.argv[2]
DEVICE = sys.argv[3] if len(sys.argv) > 3 else "desktop"
SHOTS = sys.argv[4] if len(sys.argv) > 4 else None
SIZE = {"desktop": (1280, 860), "phone": (390, 844)}[DEVICE]
ROOM = {"desktop": "207", "phone": "307"}[DEVICE]
problems = []


def picture():
    buffer = io.BytesIO()
    image = Image.new("RGB", (1200, 900), (205, 214, 222))
    draw = ImageDraw.Draw(image)
    for at in range(0, 1200, 150):
        draw.line([(at, 0), (at, 900)], fill=(236, 240, 244), width=6)
        draw.line([(0, at), (1200, at)], fill=(236, 240, 244), width=6)
    draw.rounded_rectangle([420, 200, 900, 300], 40, fill=(34, 50, 74))
    draw.rectangle([420, 250, 500, 420], fill=(34, 50, 74))
    for top in (470, 590, 720):
        draw.ellipse([432, top, 488, top + 80], fill=(28, 79, 184))
    image.save(buffer, "JPEG")
    return {"name": "leak.jpg", "mimeType": "image/jpeg", "buffer": buffer.getvalue()}


def person(browser, email=None):
    context = browser.new_context(
        viewport={"width": SIZE[0], "height": SIZE[1]}, device_scale_factor=2 if SHOTS else 1
    )
    page = context.new_page()
    page.set_default_timeout(8000)
    page.on("pageerror", lambda e: problems.append(f"JS error on {page.url}: {e}"))
    page.on(
        "console",
        lambda m: (
            problems.append(f"console on {page.url}: {m.text}") if m.type == "error" else None
        ),
    )
    if email:
        page.goto(BASE + "/login/")
        page.get_by_label("Email").fill(email)
        page.get_by_label("Password").fill(PASSWORD)
        page.get_by_role("button", name="Log in").click()
        expect(page.get_by_role("button", name="Log out")).to_be_visible()
    return page


def look(page, name, path=None, full=True):
    if path:
        page.goto(BASE + path)
    page.wait_for_load_state("networkidle")
    extra = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    if extra > 0:
        problems.append(f"{name} scrolls sideways by {extra}px")
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        page.screenshot(path=f"{SHOTS}/{DEVICE}-{name}.png", full_page=full)


def fill_report(page, title):
    page.goto(BASE + "/complaints/new/")
    page.locator("[data-level='0']").select_option("South Hostel")
    page.locator("[data-level='1']").select_option("B")
    page.locator("[data-level='2']").select_option(ROOM[0])
    page.locator("[data-level='3']").select_option(label=ROOM)
    page.locator(".cats").get_by_text("Plumbing").click()
    page.get_by_label("What is wrong?").fill(title)
    page.get_by_label("Details").fill("Started this morning, water under the bed.")
    page.get_by_label("Photos").set_input_files(picture())


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
    stamp = str(int(time.time()))[-5:]

    visitor = person(browser)
    look(visitor, "landing", "/")
    # The broken things fall and can be picked up.
    visitor.locator("#pit").scroll_into_view_if_needed()
    expect(visitor.locator(".pile .thing").first).to_have_css("opacity", "1")
    # The demo phone reports a made-up problem and follows it to the end.
    # Sections stack as you scroll, so stop where this one fills the screen.
    visitor.evaluate("""() => {
        const slabs = [...document.querySelectorAll("main > .slab")];
        const last = slabs.findIndex((slab) => slab.id === "try");
        const end = slabs.slice(0, last + 1).reduce((sum, slab) => sum + slab.offsetHeight, 0);
        scrollTo(0, end - innerHeight);
    }""")
    phone = visitor.locator("#phone")
    for step in ("Washroom", "Wi-Fi", "Blocks daily use", "Send report"):
        phone.get_by_role("button", name=step).click()
    expect(phone.get_by_role("heading", name="Fixed!")).to_be_visible(timeout=12_000)
    # Everything on the hostel can be repaired, also on a device with animation switched off.
    visitor.emulate_media(reduced_motion="reduce")
    visitor.goto(BASE + "/")
    expect(visitor.get_by_role("button", name="Play animations")).to_be_visible()
    visitor.get_by_role("button", name="Play animations").click(trial=True)
    for spot in visitor.locator(".spot").all():
        spot.click()
    expect(visitor.get_by_text("All five fixed.")).to_be_visible()
    look(visitor, "landing-night", full=False)
    visitor.get_by_role("button", name="Break it all again").click()
    expect(visitor.get_by_text("Five things are broken in here.")).to_be_visible()
    visitor.emulate_media(reduced_motion="no-preference")
    look(visitor, "login", "/login/")
    look(visitor, "register", "/register/")
    visitor.get_by_label("Full name").fill("New Student")
    visitor.get_by_label("Campus email").fill(f"new{stamp}{DEVICE}@demo.invalid")
    visitor.get_by_label("Password").fill("long-enough-pass-77")
    visitor.get_by_role("button", name="Create account").click()
    expect(visitor.get_by_text("You have not reported anything yet.")).to_be_visible()

    # The new student reports. Danger 5 shows the "get help first" notice.
    fill_report(visitor, "Tap leaking in my room")
    visitor.get_by_text("Emergency: immediate danger").click()
    expect(visitor.get_by_text("Get help first.")).to_be_visible()
    visitor.get_by_text("Medium: blocks daily use").click()
    expect(visitor.get_by_text("Get help first.")).to_be_hidden()
    look(visitor, "report")
    visitor.get_by_role("button", name="Send report").click()
    expect(visitor.get_by_text("Reported. We will tell you")).to_be_visible()
    url = visitor.url
    expect(visitor.get_by_role("img", name="Photo of the problem 1")).to_be_visible()

    # A second student describes it differently, is shown the match and joins, photo included.
    student = person(browser, "student@demo.invalid")
    fill_report(student, "faucet dripping badly")
    student.get_by_role("button", name="Send report").click()
    expect(student.get_by_role("heading", name="Is it one of these?")).to_be_visible()
    look(student, "duplicate")
    student.get_by_role("button", name="Same problem: me too").click()
    expect(student).to_have_url(url)
    expect(student.get_by_role("heading", name="2 reports")).to_be_visible()
    expect(student.get_by_role("img", name="Photo of the problem 1")).to_have_count(2)
    expect(student.get_by_role("button", name="Me too")).to_have_count(0)
    look(student, "student-home", "/home/")
    look(student, "board", "/complaints/")

    # The admin assigns it.
    admin = person(browser, "admin@demo.invalid")
    look(admin, "admin-overview", "/manage/")
    admin.goto(url)
    staff_box = admin.get_by_label("Staff member")
    value = staff_box.locator("option", has_text="Suresh").get_attribute("value")
    staff_box.select_option(value)
    admin.get_by_role("button", name="Assign", exact=True).click()
    expect(admin.get_by_role("status").get_by_text("Assigned.")).to_be_visible()
    look(admin, "admin-detail")
    for name, path in [
        ("queue", "/manage/complaints/"),
        ("analytics", "/manage/analytics/"),
        ("pilot", "/manage/pilot/"),
        ("people", "/manage/users/"),
        ("places", "/manage/locations/"),
    ]:
        look(admin, name, path)
    if DEVICE == "desktop":
        look(admin, "qr", "/manage/locations/qr/?building=Lecture+Hall")

    # The plumber starts it and finishes with a note and a photo.
    staff = person(browser, "staff@demo.invalid")
    look(staff, "staff-jobs", "/jobs/")
    card = staff.locator("li", has_text=ROOM).filter(has_text="Tap leaking in my room")
    card.get_by_role("button", name="Start").click()
    expect(staff.get_by_text("Status updated.")).to_be_visible()
    staff.get_by_role("radio", name="Resolved").check()
    staff.get_by_label("Note").fill("Replaced the washer and tested for ten minutes.")
    staff.get_by_label("Photos of the repair").set_input_files(picture())
    look(staff, "staff-update")
    staff.get_by_role("button", name="Save update").click()
    expect(staff.get_by_role("img", name="Repair photo 1")).to_be_visible()
    look(staff, "staff-done", "/jobs/done/")

    # The student sees it, rates it, then reopens it.
    look(student, "notifications", "/notifications/")
    student.goto(url)
    student.get_by_text("★").nth(1).click()
    student.get_by_role("button", name="Send rating").click()
    expect(student.get_by_text("Thanks for rating")).to_be_visible()
    look(student, "resolved")
    student.get_by_text("No, it is still broken").click()
    student.get_by_label("What is still wrong?").fill("It drips again.")
    student.get_by_role("button", name="Reopen").click()
    expect(student.get_by_text("Reopened. The team has been told.")).to_be_visible()
    look(staff, "staff-reopened", url.removeprefix(BASE))
    browser.close()

print(f"{DEVICE}: " + ("FAILED\n  " + "\n  ".join(problems) if problems else "all steps passed"))
sys.exit(bool(problems))
