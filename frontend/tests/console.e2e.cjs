/* global require, process, __dirname, URL, console, document, getComputedStyle, innerWidth */
/* eslint-disable @typescript-eslint/no-require-imports -- The external Playwright runner resolves CommonJS imports without adding a project dependency. */
// Run with Playwright installed, or pass this file to the Playwright skill runner after npm run build.
const assert = require('node:assert/strict')
const path = require('node:path')
const fs = require('node:fs')
const { chromium } = require('playwright')
const fixtures = require('../../backend/benchmark_results/structured_verification/evaluation_final/demonstration_fixtures.json')

const origin = 'http://aegis-preview.test'
const dist = path.join(__dirname, '../dist')
const prompt = 'In what year did the Eiffel Tower open?'
const exactClaim = 'The Eiffel Tower opened in 1889.'
const paraphrase = fixtures.cases[0].claim

async function assertAttachedEdges(page, vertical) {
  await page.waitForFunction(isVertical => {
    const edges = [...document.querySelectorAll('[data-edge]')]
    return edges.length === 4 && edges.every(edge => {
      const [from, to] = edge.dataset.edge.split(':')
      const start = document.querySelector(`[data-graph-node="${from}"]`).getBoundingClientRect()
      const end = document.querySelector(`[data-graph-node="${to}"]`).getBoundingClientRect()
      const matrix = edge.getScreenCTM()
      const a = edge.getPointAtLength(0).matrixTransform(matrix)
      const b = edge.getPointAtLength(edge.getTotalLength()).matrixTransform(matrix)
      const target = isVertical
        ? [start.x + start.width / 2, start.bottom, end.x + end.width / 2, end.top]
        : [start.right, start.y + start.height / 2, end.left, end.y + end.height / 2]
      return [a.x, a.y, b.x, b.y].every((value, i) => Math.abs(value - target[i]) < 2)
    })
  }, vertical)
}

async function checkConsole() {
  const browser = await chromium.launch({ headless: true })
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' })
    page.setDefaultTimeout(6000)
    const errors = [], apiCalls = [], unexpectedRequests = []
    let assetRequests = 0
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    let completeInspection
    const releaseResponse = new Promise(resolve => { completeInspection = resolve })

    const evidence = {
      source_name: 'Wikipedia', title: 'Eiffel Tower', url: 'https://en.wikipedia.org/wiki/Eiffel_Tower',
      snippet: exactClaim, independent: true, retrieval_score: 0.95, ranking_method: 'lexical',
      verifier_error: null, mismatches: {}, nli: { entailment: 0.95, contradiction: 0.01, neutral: 0.04 },
      passage_classification: 'supporting',
    }
    const conflict = {
      ...evidence, snippet: 'The second record was marked as conflicting by the verifier.',
      passage_classification: 'conflicting',
    }
    const makeClaim = (index, text, status) => ({
      claim_id: `claim-${index}`, text, status, risk_score: 0.5, verification_method: 'local_onnx_nli_frozen_policy',
      signals: {}, decision_reasons: ['Fixture decision'], evidence: index === 1 ? [evidence, conflict] : [],
      supporting_evidence_count: index === 1 ? 1 : 0, contradicting_evidence_count: index === 1 ? 1 : 0,
      ambiguous_evidence_count: 0,
    })
    const inspection = {
      request_id: 'browser-test', prompt, threshold: 0.75, primary_response: exactClaim + ' Austen authored the novel.',
      verdict: 'REVIEW', risk_score: 0.5, decision_reasons: ['Some claims remain unsupported'],
      claims: [makeClaim(1, exactClaim, 'SUPPORTED'), makeClaim(2, paraphrase, 'INSUFFICIENT_EVIDENCE')],
      summary: { total_verifiable_claims: 2, supported: 1, contradicted: 0, insufficient_evidence: 1 },
      telemetry: {
        verification_mode: 'three_way_nli', verifier_provider: 'local_onnx', verifier_model: 'cross-encoder/nli-deberta-v3-xsmall',
        provider_failures: ['cloudflare_embeddings: connection_failed'], providers: { local_onnx_nli: 'healthy' },
        retrieval_status: 'healthy', retrieval_ranking: 'lexical_fallback', embedding_provider: 'cloudflare',
        claim_coverage_ratio: 1, total_latency_ms: 1420, generation_latency_ms: 450, coverage_latency_ms: 5,
        retrieval_latency_ms: 490, embedding_latency_ms: 250, ranking_latency_ms: 5, nli_latency_ms: 200,
        verification_latency_ms: 20, shadow_model_status: 'disabled',
      },
    }

    await page.route('**/*', async route => {
      const request = route.request()
      const url = new URL(request.url())
      if (url.pathname.startsWith('/api/')) {
        apiCalls.push(url.pathname)
        if (url.pathname === '/api/health') return route.fulfill({ json: {
          verifier_provider: 'local_onnx', embedding_provider: 'cloudflare', structured_verification_enabled: true,
          providers: { wikipedia: 'configured', groq: 'configured', cloudflare_embeddings: 'configured', local_onnx_nli: 'configured', wikidata: 'configured' },
        } })
        if (url.pathname === '/api/guardrail/inspect') {
          assert.deepEqual(request.postDataJSON(), { prompt, threshold: 0.75 })
          await releaseResponse
          return route.fulfill({ json: inspection })
        }
        if (url.pathname === '/api/guardrail/inspect-structured') {
          assert.deepEqual(request.postDataJSON(), { claims: [paraphrase], use_nli_fallback: false, compare_nli: false })
          return route.fulfill({ json: {
            request_id: 'companion-fixture', latency_ms: 2, extraction_mode: 'provided_claims',
            claims: [{ structured: fixtures.cases[0].result, nli: null, combined_status: 'STRUCTURED_SUPPORTED', disagreement: false }],
          } })
        }
      }
      if (url.origin === origin) {
        if (url.pathname === '/favicon.ico') return route.fulfill({ status: 204 })
        const asset = path.join(dist, url.pathname === '/' ? 'index.html' : url.pathname)
        if (fs.existsSync(asset) && fs.statSync(asset).isFile()) {
          assetRequests += 1
          return route.fulfill({ path: asset })
        }
      }
      unexpectedRequests.push(request.url())
      return route.abort()
    })

    await page.goto(origin + '/?demo=structured')
    const options = page.getByRole('option')
    assert.equal(await options.count(), 13)
    const initialAssets = assetRequests
    for (const [index, record] of fixtures.cases.entries()) {
      await options.nth(index).click()
      await page.getByRole('region', { name: 'Saved case details' }).getByText(record.claim, { exact: true }).waitFor()
      assert.equal(await options.nth(index).getAttribute('aria-selected'), 'true')
    }
    await options.last().press('ArrowUp')
    assert.equal(await options.nth(11).getAttribute('aria-selected'), 'true')
    for (const [label, count] of [['Supported', 5], ['Contradicted', 2], ['Insufficient', 6], ['All', 13]]) {
      const filter = page.getByRole('group', { name: 'Filter saved cases' }).getByRole('button', { name: label, exact: true })
      await filter.click()
      assert.equal(await filter.getAttribute('aria-pressed'), 'true')
      assert.equal(await options.count(), count)
      assert.equal(await page.getByRole('option', { selected: true }).count(), 1)
    }
    assert.deepEqual(apiCalls, [])
    assert.equal(assetRequests, initialAssets)
    assert.deepEqual(unexpectedRequests, [])
    if (process.env.AEGIS_SCREENSHOTS) await page.screenshot({ path: path.join(process.env.AEGIS_SCREENSHOTS, 'aegis-demo.png') })

    await page.getByRole('tab', { name: 'Live Graph' }).click()
    const providers = page.getByLabel('Live provider status')
    await providers.click()
    await page.getByText('Local ONNX NLI', { exact: true }).waitFor()
    await page.getByText(/Findings can be wrong or inconclusive/).waitFor()
    await providers.click()
    const settings = page.getByLabel('Inspection settings')
    await settings.click()
    const threshold = page.getByRole('slider', { name: /Threshold/ })
    assert.equal(await threshold.inputValue(), '0.75')
    await page.getByText(/Local ONNX contradiction gate: 0.98/).waitFor()
    await threshold.press('ArrowRight')
    assert.equal(await threshold.inputValue(), '0.76')
    await threshold.press('ArrowLeft')
    await settings.click()
    const composer = page.getByRole('textbox', { name: 'What would you like to verify?' })
    await page.getByRole('button', { name: 'Historical facts' }).first().click()
    assert.equal(await composer.inputValue(), prompt)
    await composer.press('Enter')
    await page.getByRole('heading', { name: 'Inspection in progress' }).waitFor()
    assert.equal(await page.locator('.pipeline-steps li').count(), 4)
    assert.equal(await page.locator('.pipeline-steps li').first().evaluate(el => getComputedStyle(el).animationName), 'none')
    completeInspection()
    const exactInline = page.getByRole('button', { name: /Inspect inline claim 1:/ })
    await exactInline.waitFor()
    const graph = page.getByRole('region', { name: 'Evidence graph' })
    const edge = graph.locator('[data-edge="claim-0:source-0-0"]')
    await edge.waitFor({ state: 'attached' })
    assert.equal(await graph.locator('[data-edge]').count(), 4)
    assert.match(await edge.getAttribute('d'), /^M .* C /)
    assert.equal(await graph.locator('[data-graph-node="source-0-0"]').count(), 1)
    assert.equal(await graph.locator('.edge-good [data-edge="claim-0:source-0-0"]').count(), 1)
    assert.equal(await graph.locator('.edge-bad [data-edge="claim-0:source-0-1"]').count(), 1)
    await page.getByText(/1 supporting · 1 conflicting/).waitFor()
    assert.equal(await exactInline.evaluate(el => getComputedStyle(el).display), 'inline')
    assert.equal(await exactInline.textContent(), exactClaim + '[1]')
    await assertAttachedEdges(page, false)
    const world = graph.locator('.graph-world')
    const canvas = await graph.boundingBox()
    const beforeDrag = await world.getAttribute('style')
    await page.mouse.move(canvas.x + 26, canvas.y + 80)
    await page.mouse.down()
    await page.mouse.move(canvas.x + 62, canvas.y + 100, { steps: 4 })
    await page.mouse.up()
    assert.notEqual(await world.getAttribute('style'), beforeDrag)
    const zoom = graph.getByLabel('Graph zoom', { exact: true })
    const initialZoom = Number((await zoom.innerText()).replace('%', ''))
    await graph.getByRole('button', { name: 'Zoom in' }).click()
    assert.ok(Number((await zoom.innerText()).replace('%', '')) > initialZoom)
    const buttonZoom = await zoom.innerText()
    await page.mouse.move(canvas.x + 26, canvas.y + 80)
    await page.mouse.wheel(0, 100)
    await page.waitForFunction(previous => document.querySelector('output[aria-label="Graph zoom"]').textContent !== previous, buttonZoom)
    await graph.getByRole('button', { name: 'Fit', exact: true }).click()
    await assertAttachedEdges(page, false)
    assert.equal(await exactInline.getAttribute('aria-pressed'), 'true')
    assert.equal(await page.getByRole('button', { name: /Inspect inline claim 2:/ }).count(), 0)

    const chip = page.getByRole('button', { name: /^Claim 2:/ })
    await chip.click()
    assert.equal(await chip.getAttribute('aria-pressed'), 'true')
    assert.equal(await exactInline.getAttribute('aria-pressed'), 'false')
    assert.equal(await graph.locator('.edge-dim').count(), 3)
    await page.getByRole('article', { name: 'Claim 2 evidence' }).getByText(paraphrase, { exact: true }).waitFor()
    assert.equal(await page.getByRole('article', { name: 'Claim 1 evidence' }).count(), 0)
    await exactInline.click()
    await page.getByRole('article', { name: 'Claim 1 evidence' }).getByText('Entailment', { exact: true }).first().waitFor()
    await page.getByLabel('Evidence focus').selectOption('')
    assert.equal(await graph.locator('.edge-dim').count(), 0)
    await chip.click()
    await page.getByRole('button', { name: 'Check in Wikidata' }).click()
    const companion = page.getByRole('tab', { name: 'Wikidata', exact: true })
    assert.equal(await companion.getAttribute('aria-selected'), 'true')
    assert.equal(await page.getByRole('textbox', { name: /Atomic claim/ }).inputValue(), paraphrase)
    await page.getByRole('button', { name: 'Verify with Wikidata' }).click()
    const statement = page.getByRole('complementary', { name: 'Statement inspector' })
    await statement.getByText(/Request companion-fixture/).waitFor()
    await statement.getByText('Statement match', { exact: true }).waitFor()
    await page.getByRole('button', { name: 'Capitals' }).click()
    assert.match(await page.getByRole('textbox', { name: /Atomic claim/ }).inputValue(), /Canberra/)
    await page.getByRole('button', { name: 'Reuse extracted claim 1' }).click()
    assert.equal(await page.getByRole('textbox', { name: /Atomic claim/ }).inputValue(), exactClaim)

    const history = page.getByRole('button', { name: /^History/ })
    await history.click()
    const drawer = page.getByRole('dialog', { name: 'Inspection history' })
    await drawer.getByRole('button', { name: prompt }).click()
    await drawer.waitFor({ state: 'hidden' })
    assert.equal(await page.getByRole('tab', { name: 'Live Graph' }).getAttribute('aria-selected'), 'true')
    assert.equal(await composer.inputValue(), prompt)
    await exactInline.click()
    if (process.env.AEGIS_SCREENSHOTS) await page.screenshot({ path: path.join(process.env.AEGIS_SCREENSHOTS, 'aegis-live.png') })
    await history.click()
    await drawer.getByRole('button', { name: 'Clear history' }).click()
    await drawer.getByText('Your inspection history starts here.').waitFor()
    await page.keyboard.press('Escape')
    await drawer.waitFor({ state: 'hidden' })
    assert.match(await history.innerText(), /0/)
    const saved = page.getByRole('tab', { name: 'Saved Demo (13)' })
    await companion.focus()
    await companion.press('ArrowRight')
    assert.equal(await saved.getAttribute('aria-selected'), 'true')
    assert.deepEqual(apiCalls, ['/api/health', '/api/guardrail/inspect', '/api/guardrail/inspect-structured'])

    for (const viewport of [{ width: 1440, height: 900 }, { width: 390, height: 844 }]) {
      await page.setViewportSize(viewport)
      for (const name of ['Live Graph', 'Wikidata', 'Saved Demo (13)']) {
        await page.getByRole('tab', { name }).click()
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, name)
        if (name === 'Live Graph') {
          await assertAttachedEdges(page, viewport.width === 390)
          if (viewport.width === 390) {
            await page.getByLabel('Live provider status').click()
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
            await page.getByLabel('Live provider status').click()
          }
        }
      }
    }
    assert.deepEqual(errors, [])
    assert.deepEqual(unexpectedRequests, [])
    console.log(JSON.stringify({ savedRecords: 13, savedApiRequests: 0, savedSelectionAssetRequests: 0, consoleAndPageErrors: errors.length, desktopAndMobileViews: 3, graphAndCompanionFlows: 'passed', historyFlows: 'passed' }))
  } finally {
    await browser.close()
  }
}

checkConsole().catch(error => { console.error(error); process.exitCode = 1 })
