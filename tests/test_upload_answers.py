"""Upload -> GLM-OCR -> student answer only. Hermetic: no Ollama, Lean or network."""
import base64
import io
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from confia_lean_auditor.main import app
from confia_lean_auditor.recognition.glm_ocr import GlmOcrClient, GlmOcrError, GlmOcrPage, PROMPT
from confia_lean_auditor.uploads import service
from confia_lean_auditor.uploads.answer_extraction import extract_answer

PROBLEM = "ITA2025F2Q1"
STATEMENT = ("Encontre os valores reais a e b tais que o polinômio p(x)=x^57+a x^14+b x^7+1, "
             "ao ser dividido por x^2-x+1, deixe resto 2x+1.")
# A GLM-OCR page: header, statement in LaTeX and the handwritten answer.
OCR_PAGE = "\n".join([
    "ITA 2025 - 2ª fase - Matemática",
    "Questão 1",
    "Encontre os valores reais $a$ e $b$ tais que o polinômio $p(x)=x^{57}+a x^{14}+b x^{7}+1$,",
    "ao ser dividido por $x^{2}-x+1$, deixe resto $2x+1$.",
    "Seja $\\omega$ raiz de $x^2-x+1$, então $\\omega^3=-1$.",
    "$p(\\omega) = -\\omega^{2}\\cdot a + \\ldots$",
    "Logo $a = 3$ e $b = -2$.",
])


def png_bytes(size=(40, 30)):
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", size, "white").save(out, format="PNG")
    return out.getvalue()


def pdf_bytes(pages=1):
    import pypdfium2 as pdfium
    document = pdfium.PdfDocument.new()
    for _ in range(pages):
        document.new_page(595, 842)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def body(*files, problem_id=PROBLEM):
    return {"problem_id": problem_id,
            "files": [{"filename": f"f{i}", "data_base64": base64.b64encode(f).decode()} for i, f in enumerate(files)]}


class FakeGlm:
    base_url = "http://ollama.invalid"
    adapter, adapter_version = "confia_glm_ocr_ollama", "1.0.0"
    public_parameters = {"model": "glm-ocr", "prompt": PROMPT, "temperature": 0}

    def __init__(self, pages):
        self.pages, self.calls = list(pages), []

    def transcribe(self, png, deadline=None):
        self.calls.append(png)
        return GlmOcrPage(text=self.pages[len(self.calls) - 1], latency_ms=5.0, output_tokens=40, truncated=False)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("CONFIA_AUTH_ENABLED", "0")
    return TestClient(app)


@pytest.fixture
def fake_glm(monkeypatch):
    def install(*pages):
        fake = FakeGlm(pages)
        monkeypatch.setattr(service, "GlmOcrClient", lambda: fake)
        return fake
    return install



def test_statement_and_header_are_removed_and_kept_for_review():
    result = extract_answer([OCR_PAGE], STATEMENT)
    assert result.statement_found and result.statement_match >= 0.75
    assert result.answer_text.startswith("Seja $\\omega$")
    assert result.answer_text.endswith("Logo $a = 3$ e $b = -2$.")
    assert "Encontre os valores" not in result.answer_text
    kinds = [b.kind for b in result.removed]
    assert kinds == ["before_statement", "statement"]
    assert "Questão 1" in result.removed[0].text


def test_missing_statement_returns_everything_with_warning():
    result = extract_answer(["x = 7", "logo a área é 20"], STATEMENT)
    assert not result.statement_found
    assert result.answer_text == "x = 7\n\nlogo a área é 20"
    assert result.warnings[0].startswith("STATEMENT_NOT_FOUND")


def test_answer_continues_on_following_pages():
    result = extract_answer([OCR_PAGE, "Verificação: p(1) = 3"], STATEMENT)
    assert result.answer_text.endswith("Verificação: p(1) = 3")
    assert result.pages[1].answer_text == "Verificação: p(1) = 3"



def test_upload_png_returns_only_student_answer(client, fake_glm):
    fake = fake_glm(OCR_PAGE)
    response = client.post("/uploads/answers", json=body(png_bytes()))
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "NEEDS_REVIEW" and data["statement_found"] is True
    assert data["answer_text"].startswith("Seja $\\omega$") and "Encontre" not in data["answer_text"]
    assert data["pages"][0]["source_media_type"] == "image/png"
    assert data["upload_id"].startswith("upl_") and response.headers["cache-control"] == "no-store"
    assert len(fake.calls) == 1 and fake.calls[0].startswith(b"\x89PNG")


def test_large_photo_is_reduced_before_ocr(client, fake_glm):
    fake = fake_glm(OCR_PAGE)
    data = client.post("/uploads/answers", json=body(png_bytes((4000, 3000)))).json()
    assert max(data["pages"][0]["width"], data["pages"][0]["height"]) == 1600
    assert len(fake.calls) == 1


def test_pdf_pages_are_rendered_in_order(client, fake_glm):
    fake = fake_glm(OCR_PAGE, "answer continues")
    data = client.post("/uploads/answers", json=body(pdf_bytes(2))).json()
    assert [p["page_in_source"] for p in data["pages"]] == [0, 1]
    assert data["answer_text"].endswith("answer continues")
    assert len(fake.calls) == 2


@pytest.mark.parametrize("payload, status", [
    (lambda: body(b"GIF89a....."), 415),
    (lambda: body(png_bytes(), problem_id="NAO_EXISTE"), 422),
    (lambda: body(pdf_bytes(4)), 422),
    (lambda: {"problem_id": PROBLEM, "files": [{"data_base64": "%%%"}]}, 422),
])
def test_invalid_uploads_are_rejected_before_ocr(client, fake_glm, payload, status):
    fake = fake_glm(OCR_PAGE)
    response = client.post("/uploads/answers", json=payload())
    assert response.status_code == status
    assert fake.calls == []


def test_not_configured_is_503(client, monkeypatch):
    monkeypatch.delenv("CONFIA_GLM_OCR_URL", raising=False)
    response = client.post("/uploads/answers", json=body(png_bytes()))
    assert response.status_code == 503 and response.json()["detail"] == "PROVIDER_NOT_CONFIGURED"


def test_status_reports_configuration(client, monkeypatch):
    monkeypatch.setenv("CONFIA_GLM_OCR_URL", "http://localhost:11434")
    assert client.get("/uploads/status").json()["configured"] is True



def test_audit_route_sends_answer_to_the_existing_engine(client, fake_glm, monkeypatch):
    fake_glm(OCR_PAGE)
    received = []

    def engine(request):
        received.append(request)
        raise NotImplementedError()

    monkeypatch.setattr("confia_lean_auditor.main.execute_audit", engine)
    data = client.post("/uploads/audits", json=body(png_bytes())).json()
    assert received[0].problem_id == PROBLEM
    assert received[0].solution == data["ocr"]["answer_text"]
    assert data["audit"] is None and data["audit_error"]["status"] == 501
    assert data["warnings"][0].startswith("AUTOMATIC_AUDIT_OF_UNREVIEWED_OCR")


def test_audit_route_skips_engine_when_answer_is_empty(client, fake_glm, monkeypatch):
    fake_glm("Encontre os valores reais a e b tais que o polinômio p(x)=x^57+a x^14+b x^7+1, "
             "ao ser dividido por x^2-x+1, deixe resto 2x+1.")
    monkeypatch.setattr("confia_lean_auditor.main.execute_audit", lambda r: pytest.fail("engine must not run"))
    data = client.post("/uploads/audits", json=body(png_bytes())).json()
    assert data["audit_error"]["error_code"] == "EMPTY_ANSWER"



def test_glm_client_calls_ollama_with_official_prompt():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"response": " texto lido ", "eval_count": 12, "done_reason": "stop"})

    client = GlmOcrClient(base_url="http://ollama.test", transport=httpx.MockTransport(handler))
    page = client.transcribe(b"\x89PNGfake")
    assert page.text == "texto lido" and page.output_tokens == 12 and not page.truncated
    assert seen["model"] == "glm-ocr" and seen["prompt"] == PROMPT and seen["options"]["temperature"] == 0
    assert base64.b64decode(seen["images"][0]) == b"\x89PNGfake"


def test_glm_client_flags_truncation_and_hides_http_errors():
    long = GlmOcrClient(base_url="http://t", transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"response": "100\n" * 50, "done_reason": "length"})))
    assert long.transcribe(b"x").truncated
    failing = GlmOcrClient(base_url="http://t", transport=httpx.MockTransport(
        lambda r: httpx.Response(500, text="server secret")))
    with pytest.raises(GlmOcrError) as info:
        failing.transcribe(b"x")
    assert str(info.value) == "http_5xx"


# --- TME questions, raw transcription and statement removal over text (whole-exam flow) ---

TME_PROBLEM = "TME2026P1"


def tme_statement():
    return service.problem_statement(TME_PROBLEM)


def tme_page(*answer_lines):
    # A TME answer sheet as the OCR returns it: header, printed statement, then the handwriting.
    return "\n".join(["TME² 2026 · 2ª fase — Folha de resposta", "Problema 1",
                      *tme_statement().replace("\\(", "$").replace("\\)", "$").splitlines(), *answer_lines])


def test_tme_question_is_accepted_and_its_statement_is_removed(client, fake_glm):
    fake_glm(tme_page("(a) 731 - 137 = 594", "(d) 3 · 10 = 30 números"))
    response = client.post("/uploads/answers", json=body(png_bytes(), problem_id=TME_PROBLEM))
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["statement_found"] is True and data["statement_match"] >= 0.95
    assert data["answer_text"] == "(a) 731 - 137 = 594\n(d) 3 · 10 = 30 números"
    assert [block["kind"] for block in data["removed"]] == ["before_statement", "statement"]
    assert "Uma máquina recebe" in data["removed"][1]["text"]


def test_tme_statement_keeps_every_item_of_the_question():
    statement = tme_statement()
    assert all(marker in statement for marker in ("(a)", "(b)", "(c)", "(d)"))


@pytest.mark.parametrize("problem_id", ["TME2026P9", "TME2026P1x", "tme2026p1"])
def test_unknown_tme_question_is_rejected_before_ocr(client, fake_glm, problem_id):
    fake = fake_glm(OCR_PAGE)
    response = client.post("/uploads/answers", json=body(png_bytes(), problem_id=problem_id))
    assert response.status_code == 422 and response.json()["detail"] == "UNKNOWN_PROBLEM"
    assert fake.calls == []


def test_broken_tme_catalog_is_unknown_problem_not_a_500(client, fake_glm, monkeypatch):
    def broken(_root):
        raise service.ProblemCatalogError("TME content and auditor registries must match exactly")
    monkeypatch.setattr(service, "list_tme_problem_catalog", broken)
    fake = fake_glm(OCR_PAGE)
    response = client.post("/uploads/answers", json=body(png_bytes(), problem_id=TME_PROBLEM))
    assert response.status_code == 422 and response.json()["detail"] == "UNKNOWN_PROBLEM"
    assert fake.calls == []


def files_only(*files):
    return {"files": body(*files)["files"]}


def test_transcriptions_return_page_text_without_a_question(client, fake_glm):
    fake = fake_glm("Problema 1\n(a) 594", "Problema 2\n(a) pares")
    response = client.post("/uploads/transcriptions", json=files_only(pdf_bytes(2)))
    assert response.status_code == 200, response.text
    data = response.json()
    assert [page["text"] for page in data["pages"]] == ["Problema 1\n(a) 594", "Problema 2\n(a) pares"]
    assert [(p["page_index"], p["page_in_source"], p["source_media_type"]) for p in data["pages"]] == [
        (0, 0, "application/pdf"), (1, 1, "application/pdf")]
    assert data["status"] == "NEEDS_REVIEW" and data["parameters"]["model"] == "glm-ocr"
    assert response.headers["cache-control"] == "no-store"
    assert len(fake.calls) == 2 and all(png.startswith(b"\x89PNG") for png in fake.calls)
    # Nothing is cut here: there is no statement to look for.
    assert "answer_text" not in data and "removed" not in data


def test_transcriptions_flag_a_truncated_page(client, monkeypatch):
    class Truncating(FakeGlm):
        def transcribe(self, png, deadline=None):
            return GlmOcrPage(text="1 1 1 1", latency_ms=5.0, output_tokens=4096, truncated=True)
    monkeypatch.setattr(service, "GlmOcrClient", lambda: Truncating([]))
    data = client.post("/uploads/transcriptions", json=files_only(png_bytes())).json()
    assert data["pages"][0]["truncated"] is True
    assert any(warning.startswith("OCR_TRUNCATED") for warning in data["warnings"])


@pytest.mark.parametrize("payload, status, detail", [
    (lambda: files_only(b"GIF89a....."), 415, "UNSUPPORTED_MEDIA_TYPE"),
    (lambda: files_only(pdf_bytes(4)), 422, "INVALID_UPLOAD:too_many_pages"),
    (lambda: {"files": [{"data_base64": "%%%"}]}, 422, "INVALID_BASE64"),
    (lambda: {"files": []}, 422, "INVALID_REQUEST"),
    (lambda: {}, 422, "INVALID_REQUEST"),
    # A question is not part of this route: extra fields are refused, never ignored.
    (lambda: {**files_only(png_bytes()), "problem_id": PROBLEM}, 422, "INVALID_REQUEST"),
])
def test_invalid_transcription_requests_are_rejected_before_ocr(client, fake_glm, payload, status, detail):
    fake = fake_glm(OCR_PAGE)
    response = client.post("/uploads/transcriptions", json=payload())
    assert response.status_code == status and response.json()["detail"] == detail
    assert fake.calls == []


def test_transcriptions_without_configuration_are_503(client, monkeypatch):
    monkeypatch.delenv("CONFIA_GLM_OCR_URL", raising=False)
    response = client.post("/uploads/transcriptions", json=files_only(png_bytes()))
    assert response.status_code == 503 and response.json()["detail"] == "PROVIDER_NOT_CONFIGURED"


def test_answer_extraction_cuts_the_statement_without_any_ocr(client, monkeypatch):
    # No OCR configuration and no OCR client: this route only reads text.
    monkeypatch.delenv("CONFIA_GLM_OCR_URL", raising=False)
    monkeypatch.setattr(service, "GlmOcrClient", lambda: pytest.fail("OCR must not be called"))
    payload = {"problem_id": TME_PROBLEM, "page_texts": [tme_page("(a) 731 - 137 = 594"), "(d) 30 números", ""]}
    response = client.post("/uploads/answer-extractions", json=payload)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["statement_found"] is True
    # One entry per page sent, in order, including the empty one.
    assert [(p["page_index"], p["answer_text"]) for p in data["pages"]] == [
        (0, "(a) 731 - 137 = 594"), (1, "(d) 30 números"), (2, "")]
    assert data["answer_text"] == "(a) 731 - 137 = 594\n\n(d) 30 números"
    assert response.headers["cache-control"] == "no-store"


def test_answer_extraction_without_the_statement_returns_everything(client):
    payload = {"problem_id": TME_PROBLEM, "page_texts": ["(a) 731 - 137 = 594\n(b) 99(a - c)"]}
    data = client.post("/uploads/answer-extractions", json=payload).json()
    assert data["statement_found"] is False
    assert data["pages"][0]["answer_text"] == "(a) 731 - 137 = 594\n(b) 99(a - c)"
    assert any(warning.startswith("STATEMENT_NOT_FOUND") for warning in data["warnings"])


@pytest.mark.parametrize("payload, detail", [
    ({"problem_id": "NAO_EXISTE", "page_texts": ["x"]}, "UNKNOWN_PROBLEM"),
    ({"problem_id": TME_PROBLEM, "page_texts": []}, "INVALID_REQUEST"),
    ({"problem_id": TME_PROBLEM, "page_texts": ["x"] * 4}, "INVALID_REQUEST"),  # one question: 3 pages
    ({"problem_id": TME_PROBLEM, "page_texts": ["x" * 12_001]}, "INVALID_REQUEST"),
    ({"problem_id": TME_PROBLEM, "page_texts": [7]}, "INVALID_REQUEST"),
    ({"problem_id": TME_PROBLEM, "page_texts": ["x"], "files": []}, "INVALID_REQUEST"),
    ({"page_texts": ["x"]}, "INVALID_REQUEST"),
])
def test_invalid_answer_extraction_requests_are_422(client, payload, detail):
    response = client.post("/uploads/answer-extractions", json=payload)
    assert response.status_code == 422 and response.json()["detail"] == detail
    # The body is never echoed back.
    assert "page_texts" not in response.text


def test_answer_extraction_body_above_the_limit_is_413(client):
    huge = json.dumps({"problem_id": TME_PROBLEM, "page_texts": ["x" * (600 * 1024)]})
    response = client.post("/uploads/answer-extractions", content=huge, headers={"Content-Type": "application/json"})
    assert response.status_code == 413


def test_new_routes_require_a_session_when_auth_is_on(monkeypatch):
    monkeypatch.setenv("CONFIA_AUTH_ENABLED", "1")
    monkeypatch.setenv("CONFIA_COOKIE_SECURE", "0")
    anonymous = TestClient(app, base_url="http://testserver")
    origin = {"Origin": "http://testserver"}
    assert anonymous.post("/uploads/transcriptions", json=files_only(png_bytes()), headers=origin).status_code == 401
    assert anonymous.post("/uploads/answer-extractions", headers=origin,
                          json={"problem_id": TME_PROBLEM, "page_texts": ["x"]}).status_code == 401


def test_answer_extraction_accepts_the_largest_real_question(client):
    # Boundary: 3 pages of 12,000 characters are accepted (and fast: the statement is there).
    filler = ("(a) 731 - 137 = 594\n" * 600)[:12_000 - len(tme_page()) - 1]
    payload = {"problem_id": TME_PROBLEM, "page_texts": [tme_page() + "\n" + filler, "x" * 12_000, "y" * 12_000]}
    response = client.post("/uploads/answer-extractions", json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["statement_found"] is True


def test_answer_extraction_is_503_when_every_slot_is_busy(client, monkeypatch):
    monkeypatch.setattr(service, "EXTRACTION_WAIT_SECONDS", 0.05)
    held = [service.EXTRACTION_SLOTS.acquire(blocking=False) for _ in range(2)]
    try:
        assert all(held)
        response = client.post("/uploads/answer-extractions", json={"problem_id": TME_PROBLEM, "page_texts": ["x"]})
        assert response.status_code == 503 and response.json()["detail"] == "EXTRACTION_BUSY"
    finally:
        for _ in held:
            service.EXTRACTION_SLOTS.release()
    # The slots come back: the next request works.
    assert client.post("/uploads/answer-extractions",
                       json={"problem_id": TME_PROBLEM, "page_texts": ["x"]}).status_code == 200
