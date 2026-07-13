const { chromium } = require('playwright');
const path = require('path');

const SAMPLE = {
  verdict: "VERIFIED_FIX",
  verdict_label: "AI fix VERIFIED — it makes failing tests pass.",
  trust: "trust",
  explanation: "The original `average()` divides by len(numbers) with no guard, so it raises ZeroDivisionError on an empty list. I added an early return of 0 for the empty case and used sum() for clarity. The function signature is unchanged.",
  model: "gpt-4o-mini",
  suggested_code: "def average(numbers):\n    if not numbers:\n        return 0\n    return sum(numbers) / len(numbers)",
  diff: "--- original.py\n+++ suggested.py\n@@ -1,6 +1,4 @@\n def average(numbers):\n-    total = 0\n-    for n in numbers:\n-        total += n\n-    return total / len(numbers)\n+    if not numbers:\n+        return 0\n+    return sum(numbers) / len(numbers)\n",
  original: { passed: 1, failed: 1, errors: 0, total: 2, all_passed: false, timed_out: false, output: "" },
  suggested: { passed: 2, failed: 0, errors: 0, total: 2, all_passed: true, timed_out: false, output: "" },
};

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 1000 }, deviceScaleFactor: 2 });

  // Override fetch so the page renders a real verdict offline (file:// origin).
  await page.addInitScript((sample) => {
    window.fetch = async (url) => {
      const body = String(url).includes('/health')
        ? { status: 'ok', mode: 'live', model: 'gpt-4o-mini' }
        : sample;
      return { ok: true, status: 200, json: async () => body };
    };
  }, SAMPLE);

  await page.goto('file://' + path.resolve(__dirname, '../static/index.html'));
  await page.click('#go');
  await page.waitForSelector('.verdict', { timeout: 5000 });
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.resolve(__dirname, 'screenshot.png'), fullPage: true });
  await browser.close();
  console.log('screenshot written');
})();
