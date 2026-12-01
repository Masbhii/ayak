import { expect, test } from "@playwright/test";

test("sample dataset flows through cleaning, summary, and all three charts", async ({
  page,
}) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: /Sift raw CSVs/i }),
  ).toBeVisible();
  await page
    .getByRole("link", { name: /Open Ayak free/i })
    .first()
    .click();
  await expect(page).toHaveURL(/\/app/);

  // Step 1 -> Step 2: load bundled sample
  await page.getByRole("button", { name: /Pakai data contoh/i }).click();
  await expect(page.locator("#heading-periksa")).toBeVisible({
    timeout: 15_000,
  });

  // Step 2 -> Step 3: guided quality fix (Perbaiki -> dryRun preview -> Terapkan)
  await page.getByRole("button", { name: /Lanjut ke Bersihkan/i }).click();
  await expect(page.locator("#heading-bersihkan")).toBeVisible();
  await page
    .getByRole("button", { name: /^Perbaiki$/i })
    .first()
    .click();
  await expect(page.getByText(/Pratinjau dampak/i)).toBeVisible();
  await page.getByRole("button", { name: /^Terapkan$/i }).click();
  await expect(page.locator('[aria-live="polite"]').first()).toContainText(
    "duplikat dihapus",
  );

  // Step 3 -> Step 4: summary tables
  await page.getByRole("button", { name: /Lanjut ke Ringkasan/i }).click();
  await expect(page.locator("#heading-ringkasan")).toBeVisible();
  await expect(page.locator("table").first()).toBeVisible();

  // Step 4 -> Step 5: render histogram, bar, and line charts + table toggle
  await page.getByRole("button", { name: /Lanjut ke Grafik/i }).click();
  await expect(page.locator("#heading-grafik")).toBeVisible();
  await expect(page.locator(".js-plotly-plot")).toBeVisible({
    timeout: 15_000,
  });

  await page.getByRole("tab", { name: /Batang/i }).click();
  await expect(page.locator(".js-plotly-plot")).toBeVisible();

  await page.getByRole("tab", { name: /Garis/i }).click();
  await expect(page.locator(".js-plotly-plot")).toBeVisible();

  await page.getByRole("button", { name: /Lihat sebagai tabel/i }).click();
  await expect(page.locator("figure table")).toBeVisible();
});
