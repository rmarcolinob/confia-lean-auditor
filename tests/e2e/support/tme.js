// Casos TME prontos para revisão, montados pela API (foto, reconhecimento, leitura com o item
// marcado, aceite e análise), para os specs que testam a tela seguinte.
const fs = require("fs");
const path = require("path");
const zlib = require("zlib");
const { expect } = require("@playwright/test");
const { ORIGIN } = require("./helpers");

const PHOTO = fs.readFileSync(path.join(__dirname, "../fixtures/folha-tme.jpg"));

function crc32(buffer) {
  let crc = ~0;
  for (const byte of buffer) {
    crc ^= byte;
    for (let k = 0; k < 8; k++) crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
  }
  return ~crc >>> 0;
}

/** PNG RGB branco, 8 bits, sem entrelaçamento: o formato que o servidor valida. */
function whitePng(width, height) {
  const chunk = (type, data) => {
    const body = Buffer.concat([Buffer.from(type), data]);
    const out = Buffer.alloc(8 + data.length + 4);
    out.writeUInt32BE(data.length, 0); body.copy(out, 4); out.writeUInt32BE(crc32(body), 8 + data.length);
    return out;
  };
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0); header.writeUInt32BE(height, 4); header[8] = 8; header[9] = 2;
  const row = Buffer.concat([Buffer.from([0]), Buffer.alloc(width * 3, 255)]);
  const raw = Buffer.concat(Array.from({ length: height }, () => row));
  return Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), chunk("IHDR", header),
    chunk("IDAT", zlib.deflateSync(raw)), chunk("IEND", Buffer.alloc(0))]);
}

async function call(page, method, url, data) {
  const response = await page.request.fetch(url, { method, data, headers: { Origin: ORIGIN } });
  expect(response.ok(), `${method} ${url}: ${response.status()}`).toBeTruthy();
  return response.json();
}

async function preparedCase(page, code, problemId, text) {
  const c = await call(page, "POST", "/tme/cases", { problem_id: problemId, external_candidate_ref: code, source_mode: "IMAGE_SCAN" });
  await call(page, "POST", `/tme/cases/${c.case_id}/scan`, { pages: [{
    original_base64: PHOTO.toString("base64"), original_mime: "image/jpeg", captured_at: new Date().toISOString(),
    rotation_degrees: 0, derived_png_base64: whitePng(400, 500).toString("base64"), derived_width: 400, derived_height: 500 }] });
  await call(page, "POST", `/tme/cases/${c.case_id}/recognize`, {});
  const [summary] = await call(page, "GET", `/tme/cases/${c.case_id}/transcriptions`);
  const tid = summary.transcription.transcription_id;
  await call(page, "POST", `/tme/cases/${c.case_id}/transcriptions/${tid}/revisions`, {
    based_on_revision_number: 1, reviewer_identity_verified: false, change_type: "reading_correction", status: "NEEDS_REVIEW",
    segments: [{ segment_id: "tme-page:0", page_index: 0, order: 0, kind: "text", text }] });
  const accepted = await call(page, "POST", `/tme/cases/${c.case_id}/transcriptions/${tid}/accept`,
    { revision_number: 2, reviewer_identity_verified: false, acceptance_note: "Conferida." });
  const run = await call(page, "POST", `/tme/cases/${c.case_id}/audits`,
    { transcription_id: tid, revision_number: 2, acceptance_id: accepted.acceptance.acceptance_id });
  expect(run.status).toBe("COMPLETED");
  return { ...c, run };
}

module.exports = { preparedCase, whitePng };
