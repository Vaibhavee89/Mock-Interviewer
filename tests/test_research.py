from types import SimpleNamespace as NS

from src.research import company_researcher as cr
from src.research.cache import cache_path, load_cached, save_cached, slug
from src.research.models import Claim, CompanyBrief, NewsItem, Source, TopicNotes


def search_result(*urls):
    return NS(type="web_search_tool_result",
              content=[NS(type="web_search_result", url=u, title=f"T {u}") for u in urls])


def text(t, *cite_urls):
    return NS(type="text", text=t, citations=[NS(url=u, title="c") for u in cite_urls])


def resp(content, stop="end_turn"):
    return NS(content=content, stop_reason=stop)


class FakeClient:
    def __init__(self, handler):
        self.calls = []
        self.handler = handler
        self.messages = NS(create=self._create, parse=self._parse)

    def _create(self, **kw):
        self.calls.append(kw)
        return self.handler(kw)

    def _parse(self, **kw):
        self.calls.append(kw)
        return NS(parsed_output=kw["output_format"].model_validate(self.parse_payload), stop_reason="end_turn")


def brief(**kw):
    base = dict(
        company="Acme", role="SWE",
        what_they_do=Claim(text="Payments", sources=["https://a.com/x", "https://fake.com/invented"]),
        business_model=Claim(text="Fees"),
        tech_stack=[Claim(text="Go", sources=["https://a.com/x"])],
        recent_news=[NewsItem(text="Raised", date="2026-09", sources=["https://b.com/y"])],
    )
    return CompanyBrief(**{**base, **kw})


def test_eight_targeted_topics():
    assert 6 <= len(cr.TOPICS) <= 8
    assert len({t.key for t in cr.TOPICS}) == len(cr.TOPICS)


def test_extract_sources_from_results_and_citations_dedupes():
    content = [search_result("https://a.com", "https://b.com"), text("x", "https://b.com", "https://c.com")]
    assert [s.url for s in cr.extract_sources(content)] == ["https://a.com", "https://b.com", "https://c.com"]


def test_extract_sources_ignores_search_errors():
    err = NS(type="web_search_tool_result", content=NS(type="web_search_tool_result_error", error_code="max_uses_exceeded"))
    assert cr.extract_sources([err]) == []


def test_search_topic_resumes_on_pause_turn_and_merges():
    seq = [
        resp([search_result("https://a.com"), text("part one")], stop="pause_turn"),
        resp([text("part two", "https://b.com")]),
    ]
    client = FakeClient(lambda kw: seq.pop(0))
    notes = cr.search_topic(client, "Acme", "SWE", cr.TOPICS[0])
    assert "part one" in notes.notes and "part two" in notes.notes
    assert {s.url for s in notes.sources} == {"https://a.com", "https://b.com"}
    assert len(client.calls) == 2
    # resume turn carries the assistant content and no extra "continue" user message
    assert [m["role"] for m in client.calls[1]["messages"]] == ["user", "assistant"]
    assert client.calls[0]["tools"][0]["type"].startswith("web_search")


def test_search_topic_stops_after_max_continuations():
    client = FakeClient(lambda kw: resp([text("x")], stop="pause_turn"))
    cr.search_topic(client, "Acme", "SWE", cr.TOPICS[0])
    assert len(client.calls) == cr.MAX_CONTINUATIONS + 1


def test_search_topic_empty_notes_become_nothing_found():
    client = FakeClient(lambda kw: resp([]))
    assert cr.search_topic(client, "Acme", "SWE", cr.TOPICS[0]).notes == "Nothing found."


def test_enforce_sources_strips_invented_urls_and_flags_unverified():
    b = cr.enforce_sources(brief(), {"https://a.com/x", "https://b.com/y"})
    assert b.what_they_do.sources == ["https://a.com/x"]
    assert not b.business_model.verified
    assert b.unverified_claims() == [b.business_model]


def test_enforce_sources_all_invented_makes_claim_unverified():
    b = cr.enforce_sources(brief(), set())
    assert not b.what_they_do.verified and len(b.unverified_claims()) == 4


def test_cache_roundtrip_and_slug(tmp_path):
    assert slug("Acme Corp!") == "acme-corp"
    assert load_cached("Acme", "SWE", tmp_path) is None
    path = save_cached(brief(), tmp_path)
    assert path == cache_path("Acme", "SWE", tmp_path)
    assert load_cached("Acme", "SWE", tmp_path).tech_stack[0].text == "Go"
    path.write_text("{not json")
    assert load_cached("Acme", "SWE", tmp_path) is None


def make_pipeline_client():
    def handler(kw):
        return resp([search_result("https://a.com/x"), text("notes")])
    client = FakeClient(handler)
    client.parse_payload = brief().model_dump()
    return client


def test_research_company_end_to_end_then_cache_hit(tmp_path):
    client = make_pipeline_client()
    b = cr.research_company("Acme", "SWE", client=client, cache_dir=tmp_path, max_workers=1)
    searches = [c for c in client.calls if "tools" in c]
    assert len(searches) == len(cr.TOPICS)
    assert b.what_they_do.sources == ["https://a.com/x"]  # invented URL stripped
    n = len(client.calls)

    again = cr.research_company("Acme", "SWE", client=client, cache_dir=tmp_path)
    assert len(client.calls) == n  # served from cache
    assert again.what_they_do.sources == ["https://a.com/x"]


def test_refresh_bypasses_cache(tmp_path):
    client = make_pipeline_client()
    cr.research_company("Acme", "SWE", client=client, cache_dir=tmp_path, max_workers=1)
    n = len(client.calls)
    cr.research_company("Acme", "SWE", client=client, cache_dir=tmp_path, refresh=True, max_workers=1)
    assert len(client.calls) == 2 * n


def test_synthesis_prompt_lists_only_collected_sources():
    client = make_pipeline_client()
    findings = [TopicNotes(topic="overview", notes="n", sources=[Source(url="https://a.com/x", title="A")])]
    cr.synthesize(client, "Acme", "SWE", findings)
    assert "https://a.com/x" in client.calls[0]["messages"][0]["content"]
