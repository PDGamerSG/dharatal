import { execFileSync } from "node:child_process"
import { readdirSync, readFileSync, writeFileSync } from "node:fs"
import { join } from "node:path"

import { expect, test, type Page } from "@playwright/test"

test.describe.configure({ mode: "serial" })

const FIRST = "Vertical clearance 5 m of the VUP at 5+293 is below 5.5 m."
let r1 = ""
let r2 = ""

async function openFirstObservation(page: Page) {
  await page.goto(`/reviews/${r1}`)
  await page.getByText(FIRST, { exact: true }).first().click()
  await expect(page.getByRole("heading", { name: FIRST })).toBeVisible()
}

test("the demo project loads two reviewed submissions", async ({ page }) => {
  await page.goto("/projects")
  await page.getByRole("button", { name: "Load demo project" }).first().click()
  await expect(page).toHaveURL(/\/reviews\/[a-f0-9]+/, { timeout: 60_000 })
  await expect(page.getByText(/76 observations: 5 critical, 56 major, 11 minor, 4 advisory/)).toBeVisible()
  await expect(page.getByText(/2 crossings without a structure would cost ₹ [\d.,]+ crore to ₹ [\d.,]+ crore at the DPR's own rates if added during construction, up to [\d.]+% of the estimate of ₹ [\d.,]+ crore\./)).toBeVisible()

  await expect(page.getByTestId("estimate-error")).toHaveText(/2 arithmetic errors overstate the estimate by ₹ [\d.]+ crore\./)
  const projects = await (await page.request.get("/api/projects")).json()
  const reviews = projects[0].reviews
  expect(reviews.map((r: { status: string }) => r.status)).toEqual(["done", "done"])
  ;[r1, r2] = reviews.map((r: { id: string }) => r.id)
})

test("an observation shows its cited page and takes the officer's decision", async ({ page }) => {
  await openFirstObservation(page)
  const pageImage = page.locator("article img").first()
  await expect(pageImage).toBeVisible()
  expect(await pageImage.evaluate((img) => (img as unknown as { naturalWidth: number }).naturalWidth)).toBeGreaterThan(100)

  await page.getByLabel("Officer").fill("GM (Tech)")
  await page.getByRole("button", { name: "Reject" }).click()
  await expect(page.getByText("Say why the observation does not hold")).toBeVisible()

  await page.getByRole("button", { name: "Accept", exact: true }).click()
  await expect(page.getByText("Accepted", { exact: true }).first()).toBeVisible()
  await page.reload()
  await expect(page.getByText(/Accepted by GM \(Tech\)/)).toBeVisible()

  const review = await (await page.request.get(`/api/reviews/${r1}/status`)).json()
  await page.goto(`/projects/${review.project_id}`)
  await expect(page.getByText(/Hash chain intact: 1 entry/)).toBeVisible()
})

test("keys move through the list and the export menu offers KML", async ({ page }) => {
  await page.goto(`/reviews/${r1}`)
  await expect(page.locator("[data-observation]").first()).toBeVisible()
  await page.keyboard.press("j")
  const firstTitle = (await page.locator("[data-observation] button").first().innerText()).split("\n")[0]
  await expect(page.getByRole("heading", { name: firstTitle }).first()).toBeVisible()
  await page.keyboard.press("j")
  const second = page.locator("[data-observation]").nth(1).locator("button")
  await expect(second).toHaveAttribute("aria-current", "true")
  await page.keyboard.press("k")
  await expect(page.locator("[data-observation]").first().locator("button")).toHaveAttribute("aria-current", "true")
  await page.keyboard.press("?")
  await expect(page.getByTestId("keyboard-help")).toBeVisible()
  await page.keyboard.press("Escape")

  const kml = await page.request.get(`/api/reviews/${r1}/export/findings.kml`)
  expect(kml.ok()).toBeTruthy()
  expect(await kml.text()).toContain("<LineString>")
})

test("on a phone every menu link and tab can be reached", async ({ browser }) => {
  const phone = await browser.newPage({ viewport: { width: 375, height: 812 } })
  await phone.goto(`/reviews/${r1}`)
  await phone.getByRole("tab", { name: "Observations" }).waitFor()
  expect(await phone.evaluate<number>("document.documentElement.scrollWidth - window.innerWidth")).toBeLessThanOrEqual(0)
  async function fits(target: ReturnType<Page["getByRole"]>) {
    await target.scrollIntoViewIfNeeded()
    const box = await target.boundingBox()
    expect(box).not.toBeNull()
    expect(box!.x + box!.width).toBeLessThanOrEqual(376) // a sub-pixel of font metrics is allowed
    expect(box!.height).toBeLessThan(40) // one line, not wrapped
  }
  await fits(phone.getByRole("tab", { name: "Changes" }))
  // The menu slides in from the left on a phone.
  await phone.getByRole("button", { name: "Toggle Sidebar" }).click()
  const menu = phone.getByRole("dialog")
  for (const name of ["Dashboard", "Needs decision", "Rule pack", "Services"]) await fits(menu.getByRole("link", { name }))
  await menu.getByRole("link", { name: "Rule pack" }).click()
  await expect(phone).toHaveURL(/\/rules$/)
  await expect(phone.getByRole("dialog")).toHaveCount(0)
  await phone.close()
})

test("the corridor map shows forest, sanctuary and water the DPR does not address", async ({ page }) => {
  await page.goto(`/reviews/${r1}?tab=map`)
  const table = page.getByTestId("clearances")
  await expect(table.getByRole("row")).toHaveCount(4)
  await expect(table.getByRole("row", { name: /Synthetic reserve forest/ })).toContainText("Not addressed")
  await expect(table.getByRole("row", { name: /Synthetic wildlife sanctuary/ })).toContainText(/Nearest at 40\+200.*m away/)
  await expect(page.locator("svg path title", { hasText: "Synthetic irrigation tank (water body)" })).toHaveCount(1)
})

test("the rule pack shows when each rule came into force", async ({ page }) => {
  await page.goto("/rules")
  await expect(page.getByText("In force from 2019").first()).toBeVisible()
})

test("the proof page runs the benchmark and lists every check with its clause", async ({ page }) => {
  test.setTimeout(150_000)
  await page.goto("/proof")
  const figures = page.getByTestId("proof-figures")
  await expect(figures).toBeVisible({ timeout: 120_000 })
  await expect(figures).toContainText(/(\d+) of \1/)
  await expect(figures).toContainText("findings on the 4 clean packages")
  expect(await page.getByTestId("proof-check").count()).toBeGreaterThan(80)
  await page.getByRole("group", { name: "Category" }).getByRole("button", { name: "Ground" }).click()
  await expect(page.getByTestId("proof-check")).toHaveCount(9)
})

test("filters narrow the list by severity", async ({ page }) => {
  await page.goto(`/reviews/${r1}`)
  const boxes = page.getByRole("checkbox", { name: /^Select observation:/ })
  await expect(boxes).toHaveCount(76)
  await page.getByRole("group", { name: "Severity" }).getByRole("button", { name: /Critical/ }).click()
  await expect(boxes).toHaveCount(5)
})

test("the resubmission shows what was resolved, what is still open and what is new", async ({ page }) => {
  await page.goto(`/reviews/${r2}?tab=changes`)
  await expect(page.getByRole("heading", { name: /resolved/ })).toBeVisible()
  const diff = await (await page.request.get(`/api/reviews/${r2}/compare/${r1}`)).json()
  expect(diff.resolved.length).toBeGreaterThanOrEqual(10)
  await expect(page.getByRole("heading", { name: `${diff.resolved.length} resolved` })).toBeVisible()
  const open = diff.persisting.length + diff.changed.length
  await expect(page.getByRole("heading", { name: `${open} still open` })).toBeVisible()
  // The LVUP count corrected from 2 to 3 is still wrong: one finding with changed figures,
  // not one resolved and one new.
  expect(diff.changed.length).toBeGreaterThanOrEqual(1)
  await expect(page.getByTestId("changed-figures").first()).toContainText("Earlier:")
})

test("the register, the letter and the bilingual letter export", async ({ page }) => {
  await page.goto(`/reviews/${r1}`)
  await page.getByRole("button", { name: "Export" }).click()
  await expect(page.getByRole("menuitem", { name: /Bilingual letter \(English and हिन्दी\)/ })).toBeVisible()
  await expect(page.getByRole("menuitem", { name: "Site verification sheet (English and हिन्दी)" })).toBeVisible()
  const download = page.waitForEvent("download")
  await page.getByRole("menuitem", { name: /Observation register/ }).click()
  expect((await download).suggestedFilename()).toMatch(/observation-register\.xlsx$/)

  const note = page.waitForEvent("download")
  await page.getByRole("button", { name: "Export" }).click()
  await page.getByRole("menuitem", { name: "Note for approval (Word)" }).click()
  expect((await note).suggestedFilename()).toMatch(/note-for-approval\.docx$/)

  for (const [path, type] of [
    ["note.docx?lang=hi-IN", "wordprocessingml"],
    ["site-visit.docx?lang=hi-IN", "wordprocessingml"],
    ["letter.docx", "wordprocessingml"],
    ["letter.docx?lang=hi-IN", "wordprocessingml"],
    ["result.json", "json"],
  ]) {
    const response = await page.request.get(`/api/reviews/${r1}/export/${path}`)
    expect(response.status(), path).toBe(200)
    expect(response.headers()["content-type"]).toContain(type)
  }
})

test("an observation is translated, read aloud and worded through Sarvam", async ({ page }) => {
  await openFirstObservation(page)
  await page.getByRole("button", { name: "Translate" }).click()
  await expect(page.getByText(`हिन्दी: ${FIRST}`)).toBeVisible()
  await expect(page.getByText("Machine translation, checked for numbers.")).toBeVisible()

  const speech = page.waitForResponse((r) => r.url().includes("/speech") && r.status() === 200)
  await page.getByRole("button", { name: "Listen", exact: true }).click()
  expect((await (await speech).body()).subarray(0, 4).toString()).toBe("RIFF")

  await page.getByRole("button", { name: "Draft wording" }).click()
  await expect(page.getByText(`It is observed that: ${FIRST}`)).toBeVisible()
})

test("a remark is dictated", async ({ page }) => {
  await openFirstObservation(page)
  await page.getByRole("button", { name: "Dictate the remark" }).click()
  await page.waitForTimeout(1200)
  await page.getByRole("button", { name: "Stop dictation" }).click()
  await expect(page.getByRole("textbox", { name: "Remark" })).toHaveValue(/Verified on the drawing/)
})

test("officer decisions show as agreement per check", async ({ page }) => {
  await page.goto(`/reviews/${r1}`)
  await page.getByText("BOQ item appears twice with the same rate: Retro-reflective traffic signs", { exact: false }).first().click()
  await page.getByRole("textbox", { name: "Remark" }).fill("Two sign types share a rate; not a duplicate")
  await page.getByRole("button", { name: "Reject" }).click()
  await expect(page.getByText("Rejected", { exact: true }).first()).toBeVisible()

  await page.goto("/insights")
  const table = page.getByTestId("officer-feedback")
  await expect(table.getByText(/Officers accepted 1 and rejected 1/)).toBeVisible()
  await expect(table.getByText("“Two sign types share a rate; not a duplicate”").first()).toBeVisible()
  await page.goto("/rules")
  await expect(page.getByText("Officers: 1 accepted, 0 rejected, 0 referred")).toBeVisible()
})

test("the coverage tab shows the quantity take-off", async ({ page }) => {
  await page.goto(`/reviews/${r1}?tab=coverage`)
  const table = page.getByTestId("takeoff")
  await expect(table.getByRole("row")).toHaveCount(5)
  await expect(table.getByText("Bituminous Concrete (BC)")).toBeVisible()
})

test("the consultant's returned register is checked against the resubmission", async ({ page }) => {
  const diff = await (await page.request.get(`/api/reviews/${r2}/compare/${r1}`)).json()
  const claims = { [diff.resolved[0].id]: "Complied", [diff.persisting[0].id]: "Complied", [diff.persisting[1].id]: "Not agreed" }
  const work = join(import.meta.dirname, ".work")
  writeFileSync(join(work, "register.xlsx"), await (await page.request.get(`/api/reviews/${r1}/export/register.xlsx`)).body())
  const python = process.env.DHARATAL_PY ? join(process.env.DHARATAL_PY, "python") : join(import.meta.dirname, "../../engine/.venv/bin/python")
  execFileSync(python, [join(import.meta.dirname, "fill_replies.py"), join(work, "register.xlsx"), join(work, "returned.xlsx"), JSON.stringify(claims)])

  await page.goto(`/reviews/${r1}`)
  await page.getByLabel("Consultant's returned register").setInputFiles(join(work, "returned.xlsx"))
  await expect(page.getByText("3 replies imported")).toBeVisible()

  await page.goto(`/reviews/${r2}?tab=changes`)
  const check = page.getByTestId("compliance")
  await expect(check.getByText("1 claimed complied but found again.")).toBeVisible()
  await expect(check.getByRole("heading", { name: "Not agreed, found again: 1" })).toBeVisible()
  await expect(check.getByRole("heading", { name: "Claims borne out: 1" })).toBeVisible()
})

test("the home page shows the demo review and leads to the dashboard and the 3D map", async ({ page }) => {
  await page.goto("/")
  await expect(page.getByRole("heading", { name: "Review a highway DPR in minutes, not months." })).toBeVisible()
  await expect(page.getByText(/R1: first submission/).first()).toBeVisible()
  // The website leads into the workbench and does not carry its menu.
  await expect(page.getByRole("navigation", { name: "Main" })).toHaveCount(0)

  await page.getByRole("main").getByRole("link", { name: "Open the live dashboard" }).click()
  await expect(page).toHaveURL(/\/dashboard$/)
  await expect(page.getByRole("heading", { name: /waiting for your decision/ })).toBeVisible()
  await expect(page.getByRole("link", { name: "Review next" })).toBeVisible()
  await expect(page.getByRole("heading", { name: "What this review found" })).toBeVisible()
  await expect(page.getByRole("heading", { name: "What kind of problems" })).toBeVisible()

  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "3D corridor map" }).click()
  await expect(page).toHaveURL(/\/map$/)
  await expect(page.getByRole("heading", { name: /three dimensions/ })).toBeVisible()
})

test("a new project takes an upload and reviews it", async ({ page }) => {
  await page.goto("/projects")
  await page.getByRole("button", { name: "New project" }).click()
  await page.getByLabel("Project name").fill("E2E upload project")
  await page.getByLabel("National Highway number").fill("753B")
  await page.getByLabel("DPR consultant").fill("E2E Consultants")
  await page.getByLabel("Date of the DPR").fill("2017-06-01")
  await page.getByRole("button", { name: "Create project" }).click()
  await expect(page).toHaveURL(/\/projects\//)

  const folder = join(import.meta.dirname, ".work", "upload")
  const files = readdirSync(folder).filter((f) => /\.(pdf|xlsx|kml|json)$/.test(f)).map((f) => join(folder, f))
  expect(files.length).toBeGreaterThan(5)
  await page.getByRole("button", { name: "Upload submission" }).click()
  await page.getByLabel("Files").setInputFiles(files)
  await page.getByRole("button", { name: /^Upload/ }).last().click()

  await expect
    .poll(
      async () => {
        await page.reload()
        return page.getByRole("button", { name: "Open review" }).count()
      },
      { timeout: 60_000, intervals: [1000] },
    )
    .toBe(1)
  await page.getByRole("button", { name: "Open review" }).click()
  await expect(page.getByText(/\d+ observations:/)).toBeVisible()
  // The scanned annexure was read by OCR, and its bridge list was compared with Schedule B.
  await expect(page.getByRole("checkbox", { name: /Minor bridge at 9\+990 is in Annexure 7 scanned\.pdf but not in Schedule B/ })).toBeVisible()
  await page.getByRole("tab", { name: "Coverage" }).click()
  await expect(page.getByText("Read by OCR: page 1")).toBeVisible()
  // A DPR of June 2017 is not held to IRC:SP:84-2019.
  await expect(page.getByText("Rules in force on 2017-06-01")).toBeVisible()
  await expect(page.getByText(/Not in force on the DPR's date \(2017-06-01\): IRC:SP:84-2019 was issued in 2019/).first()).toBeVisible()
})

test("the services page shows and tests the connections", async ({ page }) => {
  await page.goto("/services")
  const table = page.getByTestId("services")
  await expect(table.getByRole("row", { name: /Translation into ten Indian languages/ })).toContainText("On")
  await page.getByRole("button", { name: "Test the connections" }).click()
  await expect(table.getByRole("row", { name: /Translation into ten Indian languages/ })).toContainText(/Answered in \d+ ms/)
  await expect(table.getByRole("row", { name: /Wording and free questions/ })).toContainText(/Answered in \d+ ms/)
})

test("the board moves observations across projects from review to a decision", async ({ page }) => {
  await page.goto("/board")
  const toReview = page.getByRole("region", { name: "To review", exact: true })
  const referred = page.getByRole("region", { name: "Referred", exact: true })
  const rejected = page.getByRole("region", { name: "Rejected", exact: true })
  await expect(toReview.getByRole("listitem").first()).toBeVisible()
  const before = Number(await page.getByTestId("column-referred-count").textContent())

  await page.getByLabel("Officer").fill("SE (Bridges)")
  const card = toReview.getByRole("listitem").first()
  const title = (await card.getByRole("link").textContent()) ?? ""
  await card.getByRole("button", { name: /^Move observation:/ }).click()
  await page.getByRole("menuitem", { name: "Refer" }).click()
  await expect(referred.getByRole("link", { name: title, exact: true })).toBeVisible()
  await expect(page.getByTestId("column-referred-count")).toHaveText(String(before + 1))
  await expect(referred.getByText("Referred by SE (Bridges)").first()).toBeVisible()

  // A rejection needs the officer's remark.
  await toReview.getByRole("listitem").first().getByRole("button", { name: /^Move observation:/ }).click()
  await page.getByRole("menuitem", { name: "Reject…" }).click()
  const dialog = page.getByRole("dialog")
  await expect(dialog.getByRole("button", { name: "Reject" })).toBeDisabled()
  await dialog.getByLabel("Why does it not hold?").fill("Checked on site; the structure exists")
  await dialog.getByRole("button", { name: "Reject" }).click()
  await expect(rejected.getByText("“Checked on site; the structure exists”")).toBeVisible()

  // The decision is on record, and a card opens its review at the observation.
  await page.reload()
  await expect(referred.getByRole("link", { name: title, exact: true })).toBeVisible()
  await referred.getByRole("link", { name: title, exact: true }).click()
  await expect(page).toHaveURL(/\/reviews\/[a-f0-9]+\?o=/)
  await expect(page.getByRole("heading", { name: title })).toBeVisible()
})

test("pages redirect, name the tab and lead back from a missing address", async ({ page }) => {
  await page.goto("/projects")
  await expect(page).toHaveURL(/\/projects$/)
  await expect(page).toHaveTitle("Projects · Dharatal")
  await page.goto("/rule-pack")
  await expect(page).toHaveURL(/\/rules$/)
  await expect(page).toHaveTitle("Rule pack · Dharatal")

  // Inside a review its Findings entry is lit in the sidebar, and the tab names the submission.
  await page.goto(`/reviews/${r1}`)
  await expect(page).toHaveTitle(/^R1 · Demo: .+ · Dharatal$/)
  await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Findings" })).toHaveAttribute("data-active", /.*/)

  // A new page opens at the top, even from the foot of a long one.
  await page.goto("/board")
  const last = page.getByRole("region", { name: "To review", exact: true }).getByRole("listitem").last().getByRole("link")
  await last.scrollIntoViewIfNeeded()
  expect(await page.evaluate<number>("window.scrollY")).toBeGreaterThan(200)
  await last.click()
  await expect(page).toHaveURL(/\/reviews\/[a-f0-9]+\?o=/)
  await expect(page.getByRole("tab", { name: "Observations" })).toBeVisible()
  await expect.poll(() => page.evaluate<number>("window.scrollY")).toBe(0)

  for (const [address, title] of [
    ["/reviews/nonexistent", "Review not found · Dharatal"],
    ["/projects/nonexistent", "Project not found · Dharatal"],
    ["/no/such/page", "Page not found · Dharatal"],
  ]) {
    await page.goto(address)
    await expect(page).toHaveTitle(title)
    await page.getByRole("main").getByRole("link", { name: "Go to the project list" }).click()
    await expect(page).toHaveURL(/\/projects$/)
  }

  const miss = await page.request.get("/api/no-such-call")
  expect(miss.status()).toBe(404)
  expect(await miss.json()).toEqual({ detail: "Not found" })
})

test("a deleted project is not reached again with the back button", async ({ page }) => {
  const project = await (await page.request.post("/api/projects", { data: { name: "E2E project to delete" } })).json()
  await page.goto("/projects")
  await page.getByRole("link", { name: "E2E project to delete" }).click()
  await expect(page).toHaveURL(new RegExp(`/projects/${project.id}$`))
  await page.getByRole("button", { name: "Delete project" }).click()
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete project" }).click()
  await expect(page).toHaveURL(/\/projects$/)
  await expect(page.getByRole("link", { name: "E2E project to delete" })).toHaveCount(0)
  await page.goBack()
  await expect(page).not.toHaveURL(new RegExp(`/projects/${project.id}`))
})

test("a review opened while it runs shows its result when it finishes", async ({ page }) => {
  const project = await (await page.request.post("/api/projects", { data: { name: "E2E running review", nh_number: "753B" } })).json()
  const folder = join(import.meta.dirname, ".work", "upload")
  const form = new FormData()
  for (const name of readdirSync(folder).filter((f) => /\.(pdf|xlsx|kml|json)$/.test(f))) {
    form.append("files", new File([readFileSync(join(folder, name))], name))
  }
  const upload = await page.request.post(`/api/projects/${project.id}/reviews`, { multipart: form })
  expect(upload.ok()).toBeTruthy()
  const review = await upload.json()
  await page.goto(`/reviews/${review.id}`)
  await expect(page.getByText(/\d+ observations:/)).toBeVisible({ timeout: 60_000 })
  await page.request.delete(`/api/projects/${project.id}`)
})

test.describe("with the Neo4j review graph", () => {
  test.skip(!process.env.NEO4J_URI, "NEO4J_URI is not set")

  test("the review draws as a network and structures trace through their lists", async ({ page }) => {
    await page.goto(`/reviews/${r1}?tab=links`)
    await expect(page.getByTestId("review-graph").locator("canvas").first()).toBeVisible()
    await expect(page.getByRole("heading", { name: "Where the findings are" })).toBeVisible()
    await page.getByRole("heading", { name: "Structures with findings" }).locator("..").getByRole("button").first().click()
    await expect(page.getByLabel("Structure trace").getByText("Listed in")).toBeVisible()
  })

  test("insights list the findings carried into the resubmission", async ({ page }) => {
    await page.goto("/insights")
    await expect(page.getByText("Neo4j connected")).toBeVisible()
    await expect(page.getByTestId("carried-over").getByRole("listitem").first()).toBeVisible()
    await expect(page.getByRole("cell", { name: "E2E Consultants" }).first()).toBeVisible()
    const card = page.getByTestId("scorecard")
    await expect(card.getByRole("row", { name: /Demo Consultants \(synthetic\)/ })).toContainText(/\d+\.\d%/)
  })

  test("a suggested question and a free question are answered from the graph", async ({ page }) => {
    await page.goto(`/reviews/${r1}?tab=ask`)
    await page.getByRole("button", { name: "Which crossings on the ground have no structure in the DPR?" }).click()
    const answer = page.getByTestId("ask-answer")
    await expect(answer.getByText("Fixed query")).toBeVisible()
    await expect(answer.getByRole("columnheader", { name: "Kind" })).toBeVisible()

    await page.getByLabel(/Or ask in your own words/).fill("Which critical findings are there?")
    await page.getByRole("button", { name: "Ask", exact: true }).click()
    await expect(answer.getByText("Query written by the language model")).toBeVisible()
    await expect(answer.getByText("The graph returned 5 rows for this question.")).toBeVisible()
    await expect(answer.getByRole("row")).toHaveCount(6)
    const speech = page.waitForResponse((r) => r.url().endsWith("/api/speech") && r.status() === 200)
    await answer.getByRole("button", { name: "Listen to the answer" }).click()
    await speech

    await page.getByLabel(/Or ask in your own words/).fill("please delete everything")
    await page.getByRole("button", { name: "Ask", exact: true }).click()
    await expect(page.getByText(/only reading is allowed/)).toBeVisible()
  })
})
