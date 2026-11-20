"""Source planning retains usable facts and exact offsets without reviving excluded material."""
import uuid
from types import SimpleNamespace

import pytest

from app.schemas.question import allocate_questions_by_matrix
from app.services.llm_generator import LLMGenerator
from app.services.llm_generator import GenerationError
from app.services.job_runner import ensure_source_coverage, failed_source_focus_quotes
from app.services.question_quality import source_can_anchor_question
from app.core.config import settings


def _chunk(content, index=0, start=0):
    return SimpleNamespace(id=uuid.uuid4(), content=content, chunk_index=index, char_start=start)


def _generator():
    generator = LLMGenerator.__new__(LLMGenerator)
    generator.last_diagnostics = []
    generator._catalog_cache = None
    return generator


def _assert_exact_offsets(catalog, chunks):
    by_id = {chunk.id: chunk for chunk in chunks}
    for source in catalog.values():
        chunk = by_id[source["chunk_id"]]
        assert chunk.content[source["evidence_start"]:source["evidence_end"]] == source["evidence_quote"]


def test_blank_line_outline_does_not_swallow_a_usable_declarative_fact():
    fact = ("Tồn tại xã hội quyết định ý thức xã hội thông qua những điều kiện "
            "sinh hoạt vật chất của con người trong quá trình phát triển lịch sử.")
    chunk = _chunk("- Những vấn đề cơ bản của ý thức xã hội\n\n" + fact)
    generator = _generator()
    catalog = generator._build_evidence_catalog([chunk])
    facts = [source for source in catalog.values() if source["evidence_quote"] == fact]
    assert len(facts) == 1
    assert source_can_anchor_question(facts[0]["evidence_quote"])
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "kha",
            "allowed_bloom_levels": ["Apply", "Analyze"]}
    focused = generator.plan_source_focus([slot], [chunk])[0]
    assert catalog[focused["preferred_evidence_ids"][0]]["evidence_quote"] == fact
    _assert_exact_offsets(catalog, [chunk])


def test_study_objectives_and_topic_headings_cannot_anchor_questions():
    excluded = (
        "Khẳng định vai trò của sản xuất đối với sự tồn tại và phát triển của xã hội.",
        "Nắm được nội dung cơ bản của qui luật quan hệ sản xuất phù hợp với lực lượng sản xuất.",
        "Biết vận dụng học thuyết hình thái kinh tế - xã hội vào xây dựng chủ nghĩa xã hội.",
        "Sản xuất vật chất - cơ sở của sự tồn tại và phát triển xã hội.",
        "Biện chứng của lực lượng sản xuất và quan hệ sản xuất.",
    )
    assert all(not source_can_anchor_question(item) for item in excluded)
    assert source_can_anchor_question(
        "Lực lượng sản xuất quyết định quan hệ sản xuất thông qua sự phát triển của công cụ lao động.")


def test_outline_heavy_chapter_fails_before_expensive_ten_question_generation():
    chunk = _chunk(
        "Lý luận hình thái kinh tế - xã hội đem lại quan niệm khoa học về xã hội.\n\n"
        "Lý luận này giúp phê phán quan điểm duy tâm về xã hội.\n\n"
        "Nắm được nội dung cơ bản của qui luật quan hệ sản xuất.\n\n"
        "Biện chứng của lực lượng sản xuất và quan hệ sản xuất.")
    with pytest.raises(GenerationError) as error:
        ensure_source_coverage(_generator(), [chunk], 10)
    assert error.value.code == "INSUFFICIENT_SOURCE_COVERAGE"
    ensure_source_coverage(_generator(), [chunk], 1)


def test_apivn_theory_kha_accepts_analysis_of_sourced_relationship(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    chunk = _chunk(
        "Lực lượng sản xuất quyết định quan hệ sản xuất trong quá trình phát triển xã hội. "
        "Quan hệ sản xuất tác động trở lại lực lượng sản xuất khi điều kiện kinh tế thay đổi.")
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "kha",
            "allowed_bloom_levels": ["Apply", "Analyze"], "exam_profile": "THEORY"}
    task = _generator().plan_source_focus([slot], [chunk])[0]["learning_task"].casefold()
    assert "analy" in task
    assert "legal ruling" not in task


def test_apivn_apply_prefers_explicit_rule_over_vague_commentary(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    vague = _chunk(
        "Tuy nhiên, cần phải chú ý là không phải khi nào kết quả mà chủ thể vi phạm "
        "đạt được trong thực tế cũng trùng với mục đích ban đầu."
    )
    rule = _chunk(
        "Trong trường hợp các văn bản quy phạm pháp luật do cùng một cơ quan ban hành "
        "có quy định khác nhau về cùng một vấn đề thì áp dụng quy định của văn bản ban hành sau.",
        index=1,
    )
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "kha",
            "allowed_bloom_levels": ["Apply", "Analyze"], "exam_profile": "THEORY"}
    generator = _generator()
    focus = generator.plan_source_focus([slot], [vague, rule])[0]
    chosen = generator._build_evidence_catalog([vague, rule])[focus["preferred_evidence_ids"][0]]
    assert chosen["chunk_id"] == rule.id


def test_apivn_apply_rescue_moves_to_new_chunk_after_used_fact(monkeypatch):
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    used_fact = "Nếu lượng mưa tăng, mực nước sông dâng và vùng trũng có nguy cơ ngập."
    old_topic = _chunk(
        used_fact + "\n\n"
        "Khi mực nước sông dâng cao, khu vực ven sông chịu tác động của ngập lụt."
    )
    new_topic = _chunk(
        "Khi độ dốc địa hình tăng, tốc độ dòng chảy tăng và quá trình xói mòn mạnh hơn.",
        index=1,
    )
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "kha",
            "allowed_bloom_levels": ["Apply", "Analyze"], "exam_profile": "THEORY"}
    generator = _generator()
    focus = generator.plan_source_focus([slot], [old_topic, new_topic], used_quotes=[used_fact])[0]
    chosen = generator._build_evidence_catalog([old_topic, new_topic])[focus["preferred_evidence_ids"][0]]
    assert chosen["chunk_id"] == new_topic.id


def test_review_section_stays_excluded_across_chunks_until_next_chapter():
    first = _chunk(
        "CHƯƠNG 1. TỒN TẠI XÃ HỘI\n\n"
        "Tồn tại xã hội quyết định ý thức xã hội trong quá trình phát triển lịch sử.\n\n"
        "CÂU HỎI ÔN TẬP\n1. Hãy trình bày khái niệm tồn tại xã hội.\n",
    )
    second = _chunk(
        "2. Hãy phân tích các yếu tố cấu thành ý thức xã hội.\n"
        "Đây là nhận định có sẵn trong bài tập và không được dùng làm căn cứ mới.\n",
        index=1, start=len(first.content),
    )
    third = _chunk(
        "CHƯƠNG 2. TÍNH ĐỘC LẬP TƯƠNG ĐỐI\n\n"
        "Ý thức xã hội có tính độc lập tương đối và tác động trở lại tồn tại xã hội.",
        index=2, start=len(first.content) + len(second.content),
    )
    chunks = [first, second, third]
    catalog = _generator()._build_evidence_catalog(chunks)
    quotes = "\n".join(source["evidence_quote"] for source in catalog.values())
    assert "Hãy trình bày" not in quotes and "Hãy phân tích" not in quotes
    assert "nhận định có sẵn" not in quotes
    assert not any(source["chunk_id"] == second.id for source in catalog.values())
    assert "Tồn tại xã hội quyết định" in quotes and "tác động trở lại" in quotes
    _assert_exact_offsets(catalog, chunks)


def test_catalog_cache_invalidates_when_chunk_content_changes():
    chunk = _chunk("Tồn tại xã hội quyết định ý thức xã hội trong quá trình phát triển lịch sử.")
    generator = _generator()
    first = generator._build_evidence_catalog([chunk])
    chunk.content = "Ý thức xã hội tác động trở lại tồn tại xã hội thông qua hoạt động của con người."
    second = generator._build_evidence_catalog([chunk])
    assert [source["evidence_quote"] for source in second.values()] == [chunk.content]
    assert [source["evidence_quote"] for source in first.values()] != [chunk.content]
    _assert_exact_offsets(second, [chunk])


def test_catalog_cache_distinguishes_derived_policy_from_explicit_empty_ranges():
    chunk = _chunk("Tồn tại xã hội quyết định ý thức xã hội trong quá trình phát triển lịch sử.")
    generator = _generator()
    assert generator._build_evidence_catalog([chunk])
    chunk.generation_allowed_ranges = []
    assert generator._build_evidence_catalog([chunk]) == {}


def test_catalog_cache_invalidates_when_allowed_ranges_change():
    first_fact = "Tồn tại xã hội quyết định ý thức xã hội trong quá trình phát triển lịch sử."
    second_fact = "Ý thức xã hội tác động trở lại tồn tại xã hội thông qua hoạt động của con người."
    chunk = _chunk(first_fact + "\n\n" + second_fact)
    chunk.generation_allowed_ranges = [(0, len(first_fact))]
    generator = _generator()
    first = generator._build_evidence_catalog([chunk])
    assert [source["evidence_quote"] for source in first.values()] == [first_fact]
    start = len(first_fact) + 2
    chunk.generation_allowed_ranges = [(start, len(chunk.content))]
    second = generator._build_evidence_catalog([chunk])
    assert [source["evidence_quote"] for source in second.values()] == [second_fact]
    _assert_exact_offsets(second, [chunk])


def test_catalog_preserves_pdf_wrapping_and_exact_offsets_inside_allowed_range():
    fact = ("Tồn tại xã hội quyết định ý thức xã hội thông qua\n"
            "những điều kiện sinh hoạt vật chất của con người.")
    content = "BỎ PHẦN NÀY\n\n   " + fact + "   \n\nBỎ PHẦN CUỐI"
    chunk = _chunk(content)
    start = content.index(fact) - 3
    chunk.generation_allowed_ranges = [(start, content.index(fact) + len(fact) + 3)]
    catalog = _generator()._build_evidence_catalog([chunk])
    assert len(catalog) == 1
    source = next(iter(catalog.values()))
    assert source["evidence_quote"] == fact
    assert source["evidence_start"] == content.index(fact)
    assert source["evidence_end"] == content.index(fact) + len(fact)
    _assert_exact_offsets(catalog, [chunk])


def test_learning_task_is_assigned_per_slot_without_mutating_requested_matrix():
    chunk = _chunk(
        "Tồn tại xã hội quyết định ý thức xã hội thông qua điều kiện sinh hoạt vật chất của con người. "
        "Vì điều kiện kinh tế thay đổi, quan niệm và tập quán có thể biến chuyển trong các cộng đồng. "
        "Ý thức xã hội có tính độc lập tương đối và tác động trở lại tồn tại xã hội."
    )
    slots = allocate_questions_by_matrix(10, {"trung_binh": 20, "kha": 60, "gioi": 20}, ["MCQ", "TRUE_FALSE"])
    focused = _generator().plan_source_focus(slots, [chunk])
    assert len(focused) == len(slots)
    assert all("learning_task" not in slot for slot in slots)
    tasks = {}
    for original, planned in zip(slots, focused):
        assert all(planned[key] == value for key, value in original.items())
        assert isinstance(planned["learning_task"], str) and planned["learning_task"].strip()
        tasks.setdefault(planned["ability_level"], set()).add(planned["learning_task"])
    assert set(tasks) == {"trung_binh", "kha", "gioi"}
    assert all(values for values in tasks.values())
    assert not tasks["trung_binh"] & tasks["kha"]
    assert not tasks["kha"] & tasks["gioi"]


def test_reasoning_packet_keeps_related_premise_across_paragraphs_but_not_unrelated_fact():
    rule = "Ý thức xã hội có tính độc lập tương đối so với tồn tại xã hội trong từng giai đoạn lịch sử."
    premise = "Ngược lại, ý thức xã hội tác động trở lại tồn tại xã hội thông qua hoạt động thực tiễn của con người."
    unrelated = "Bảo toàn năng lượng quy định tổng năng lượng trong hệ kín không đổi theo thời gian."
    chunk = _chunk(rule + "\n\n" + premise + "\n\n" + unrelated)
    generator = _generator()
    catalog = generator._build_evidence_catalog([chunk])
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "gioi",
            "allowed_bloom_levels": ["Evaluate"]}
    focused = generator.plan_source_focus([slot], [chunk])[0]
    packet = {catalog[key]["evidence_quote"] for key in focused["supporting_evidence_ids"]}
    assert {rule, premise} <= packet
    assert unrelated not in packet
    _assert_exact_offsets(catalog, [chunk])


def test_reasoning_focus_uses_relation_instead_of_definition_only_when_available():
    definition = "Ý thức xã hội là đời sống tinh thần của xã hội trong một thời kỳ lịch sử nhất định."
    relation = "Khi điều kiện sinh hoạt vật chất thay đổi, ý thức xã hội có thể biến đổi theo."
    chunk = _chunk(definition + "\n\n" + relation)
    generator = _generator()
    catalog = generator._build_evidence_catalog([chunk])
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "kha",
            "allowed_bloom_levels": ["Apply", "Analyze"]}
    focused = generator.plan_source_focus([slot], [chunk])[0]
    assert catalog[focused["preferred_evidence_ids"][0]]["evidence_quote"] == relation
    _assert_exact_offsets(catalog, [chunk])


def test_learning_task_does_not_force_analyze_from_packet_size():
    first = "Tồn tại xã hội quyết định ý thức xã hội do điều kiện vật chất của cộng đồng quy định."
    second = "Ngược lại, ý thức xã hội tác động trở lại tồn tại xã hội qua hành động thực tiễn của con người."
    rich = _chunk(first + "\n\n" + second)
    simple = _chunk("Khi khóa ngoại tham chiếu hàng không tồn tại, cơ sở dữ liệu từ chối ghi hàng mới.")
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "kha",
            "allowed_bloom_levels": ["Apply", "Analyze"]}
    rich_task = _generator().plan_source_focus([slot], [rich])[0]["learning_task"]
    simple_task = _generator().plan_source_focus([slot], [simple])[0]["learning_task"]
    assert rich_task == simple_task
    assert "Apply" in rich_task and "analyze" in rich_task
    assert "ONLY when their relationship is explicitly supported" in rich_task


def test_shared_course_name_does_not_bridge_unrelated_paragraphs():
    first = "Triết học Mác Lênin phân tích quy luật vận động của xã hội trong lịch sử."
    second = "Triết học Mác Lênin giải thích nguồn gốc của nhận thức thông qua thực tiễn."
    chunk = _chunk(first + "\n\n" + second)
    generator = _generator()
    catalog = generator._build_evidence_catalog([chunk])
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "gioi",
            "allowed_bloom_levels": ["Evaluate"]}
    focused = generator.plan_source_focus([slot], [chunk])[0]
    packet = {catalog[key]["evidence_quote"] for key in focused["supporting_evidence_ids"]}
    assert len(packet) == 1


def test_shared_course_name_late_in_both_paragraphs_does_not_bridge():
    first = "Trong chương trình đào tạo hiện đại, triết học Mác Lênin giải thích nguồn gốc nhận thức của con người."
    second = "Ở khoa học giáo dục hiện đại, triết học Mác Lênin được giới thiệu như một học phần bắt buộc."
    chunk = _chunk(first + "\n\n" + second)
    generator = _generator()
    catalog = generator._build_evidence_catalog([chunk])
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "gioi",
            "allowed_bloom_levels": ["Evaluate"]}
    focused = generator.plan_source_focus([slot], [chunk])[0]
    assert len(focused["supporting_evidence_ids"]) == 1
    assert catalog[focused["supporting_evidence_ids"][0]]["evidence_quote"] in {first, second}


def test_unrelated_same_paragraph_facts_do_not_force_analyze():
    chunk = _chunk(
        "Khóa ngoại bảo đảm giá trị tham chiếu tồn tại trong bảng đích. "
        "Sao lưu định kỳ giúp phục hồi dữ liệu sau lỗi ổ đĩa."
    )
    slot = {"slot_index": 1, "question_type": "MCQ", "ability_level": "kha",
            "allowed_bloom_levels": ["Apply", "Analyze"]}
    focused = _generator().plan_source_focus([slot], [chunk])[0]
    assert len(focused["supporting_evidence_ids"]) == 2
    assert "ONLY when their relationship is explicitly supported" in focused["learning_task"]


@pytest.mark.parametrize("malformed_slot", [[], {}, [1], {"slot": 1}])
def test_unhashable_provider_slot_does_not_crash_alternative_collection_or_drop_valid_peer(malformed_slot):
    quote = "Tồn tại xã hội quyết định ý thức xã hội."
    source = {"chunk_id": uuid.uuid4(), "evidence_quote": quote, "evidence_start": 0, "evidence_end": len(quote)}
    valid = {"slot_index": 1, "question_type": "TRUE_FALSE", "ability_level": "trung_binh",
             "bloom_level": "Remember", "stem": quote, "options": [], "answer_text": "TRUE",
             "explanation": "Nguồn nêu rõ quan hệ này.", "rubric": [], "sources": [source]}
    malformed = {**valid, "slot_index": malformed_slot}
    slot = {"slot_index": 1, "question_type": "TRUE_FALSE", "ability_level": "trung_binh",
            "allowed_bloom_levels": ["Remember", "Understand"]}
    generator = _generator()
    questions = generator._validate_partial_output(
        {"questions": [malformed, valid]}, [slot], collect_alternatives=True,
    )
    assert len(questions) == 1 and questions[0].slot_index == 1
    assert generator.last_diagnostics[0]["code"] == "INVALID_SLOT_INDEX"


def test_named_law_heading_is_not_a_rule_that_proves_an_answer():
    from app.services.question_quality import source_is_proposition
    assert not source_is_proposition("Quy luật thống nhất và đấu tranh của các mặt đối lập.")
    assert not source_is_proposition("Mối quan hệ giữa sự thay đổi về lượng và sự thay đổi về chất.")
    assert source_is_proposition("Mâu thuẫn là nguồn gốc và động lực của sự phát triển.")
    assert source_is_proposition("Quy luật bảo toàn quy định tổng năng lượng của hệ kín không đổi.")


def test_study_objectives_and_broken_outline_lines_cannot_anchor_exam_questions():
    assert not source_can_anchor_question("Hiểu biết được những vấn đề cơ bản về tự nhiên, xã hội.")
    assert not source_can_anchor_question("Vai trò dân số và môi trường đối với sự phát triển xã hội.")
    assert not source_can_anchor_question("- Để nhận thức qui luật xã hội cần có phương pháp khái quát hoá và")
    assert source_can_anchor_question(
        "Thực tiễn là tiêu chuẩn đánh giá tính xác thực của những kết luận nhận thức về sự vật."
    )


def test_lesson_plan_sample_answers_are_excluded_but_teacher_explanation_remains():
    from app.services.rag.source_policy import analyze_sources

    sample = "| - HS trả lời: Vùng có mùa đông lạnh, ít mưa và mùa hạ nóng, mưa nhiều."
    objective = "- Mục tiêu: Nêu được đặc điểm khí hậu của vùng Đồng bằng Bắc Bộ."
    explanation = "- GV chốt: Khí hậu vùng Đồng bằng Bắc Bộ có sự phân hóa theo mùa rõ rệt."
    chunk = _chunk(sample + "\n" + objective + "\n" + explanation)
    ranges = analyze_sources([chunk])[chunk.id]["generation_allowed_ranges"]
    allowed = "".join(chunk.content[left:right] for left, right in ranges)

    assert "HS trả lời" not in allowed
    assert "Mục tiêu" not in allowed
    assert "Khí hậu vùng Đồng bằng Bắc Bộ có sự phân hóa theo mùa rõ rệt." in allowed
    assert "GV chốt" not in allowed
    assert not source_can_anchor_question(sample)
    assert not source_can_anchor_question(objective)
    assert source_can_anchor_question(explanation)


def test_lesson_plan_classroom_steps_cannot_become_evidence():
    from app.services.rag.source_policy import analyze_sources

    steps = "| - Đại diện nhóm trình bày; nhóm khác lắng nghe, nhận xét và bổ sung."
    explanation = ("- Sau khi HS trình bày, GV mở rộng: Sông Hồng có lượng phù sa lớn, "
                   "góp phần bồi đắp nên đồng bằng màu mỡ.")
    chunk = _chunk(steps + "\n" + explanation)
    ranges = analyze_sources([chunk])[chunk.id]["generation_allowed_ranges"]
    allowed = "".join(chunk.content[left:right] for left, right in ranges)
    assert "Đại diện nhóm" not in allowed
    assert "Sau khi HS trình bày" not in allowed
    assert "Sông Hồng có lượng phù sa lớn" in allowed
    assert not source_can_anchor_question(steps)


def test_inline_table_student_reply_cannot_become_evidence():
    from app.services.rag.source_policy import analyze_sources

    chunk = _chunk(
        "- GV mời HS trình bày kết quả. | - HS trình bày: Địa hình bằng phẳng thuận lợi cho giao thông.\n\n"
        "- GV chốt: Địa hình thấp, bằng phẳng tạo thuận lợi cho giao thông và cư trú."
    )
    ranges = analyze_sources([chunk])[chunk.id]["generation_allowed_ranges"]
    allowed = "".join(chunk.content[left:right] for left, right in ranges)
    assert "HS trình bày:" not in allowed
    assert "Địa hình thấp, bằng phẳng tạo thuận lợi" in allowed


def test_lesson_learning_outcomes_are_not_source_facts():
    from app.services.rag.source_policy import analyze_sources

    objectives = (
        "I. YÊU CẦU CẦN ĐẠT\n"
        "- Kể được tên một số dân tộc ở vùng Đồng bằng Bắc Bộ.\n"
        "- Nhận xét và giải thích được sự phân bố dân cư qua bản đồ.\n"
        "- Đưa ra được một số biện pháp bảo vệ thiên nhiên.\n\n"
    )
    fact = "Vùng Đồng bằng Bắc Bộ có nhiều khu dân cư và hoạt động nông nghiệp phát triển."
    chunk = _chunk(objectives + fact)
    ranges = analyze_sources([chunk])[chunk.id]["generation_allowed_ranges"]
    allowed = "".join(chunk.content[left:right] for left, right in ranges)
    assert "Kể được" not in allowed
    assert "giải thích được" not in allowed
    assert "Đưa ra được" not in allowed
    assert fact in allowed


def test_rescue_rotates_source_for_unsupported_bloom_but_keeps_source_for_wrong_answer():
    catalog = {"C1S1": {"evidence_quote": "First fact"},
               "C2S1": {"evidence_quote": "Second fact"}}
    slots = [{"slot_index": 1, "preferred_evidence_ids": ["C1S1"]},
             {"slot_index": 2, "preferred_evidence_ids": ["C2S1"]}]
    rejected = {1: {"SEMANTIC_CLAIM_INSUFFICIENT": 1},
                2: {"SEMANTIC_WRONG_ANSWER": 1}}
    assert failed_source_focus_quotes(slots, set(), rejected, catalog) == ["First fact"]
    assert failed_source_focus_quotes(slots, {1}, rejected, catalog) == []


def test_bibliography_entries_are_not_subject_knowledge_anchors():
    assert not source_can_anchor_question(
        "Hoàng Thị Kim Quế, Một số suy nghĩ về trách nhiệm pháp lý và trách nhiệm đạo đức, "
        "tạp chí Nhà nước và Pháp luật."
    )
    assert not source_can_anchor_question(
        "4 Xem: Giáo trình Lịch sử Nhà nước và pháp luật thế giới, Trường Đại học Luật Hà Nội, Nxb."
    )
    assert source_can_anchor_question(
        "Nhà nước là hiện tượng xã hội quan trọng và phức tạp trong thượng tầng chính trị pháp lý."
    )


def test_multidocument_reasoning_uses_rule_rich_source_and_recall_spreads_paragraphs(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "GENERATION_PRIMARY_PROVIDER", "apivn")
    history = _chunk(
        "Triết học A đã mở rộng đối tượng từ nghiên cứu tự nhiên sang xã hội con người. "
        "Bước ngoặt ấy là sự thay đổi quan trọng trong lịch sử của tư tưởng triết học."
    )
    history.document_id = uuid.uuid4()
    rule = _chunk(
        "Khi bằng chứng thực nghiệm trái với giả thuyết, nhà nghiên cứu phải sửa giả thuyết.\n\n"
        "Thực nghiệm là tiêu chuẩn đánh giá tính đúng đắn của những giả thuyết khoa học.\n\n"
        "Nếu dữ liệu đo thiếu điều kiện kiểm soát, kết luận chỉ có giá trị tạm thời."
    )
    rule.document_id = uuid.uuid4()
    slots = allocate_questions_by_matrix(4, {"trung_binh": 50, "kha": 25, "gioi": 25}, ["MCQ"])
    for slot in slots:
        slot["exam_profile"] = "THEORY"
    generator = _generator()
    catalog = generator._build_evidence_catalog([history, rule])
    focused = generator.plan_source_focus(slots, [history, rule])
    for slot in focused:
        source = catalog[slot["preferred_evidence_ids"][0]]
        if slot["ability_level"] != "trung_binh":
            assert source["document_id"] == rule.document_id
    recall_quotes = [catalog[slot["preferred_evidence_ids"][0]]["evidence_quote"]
                     for slot in focused if slot["ability_level"] == "trung_binh"]
    assert len(set(recall_quotes)) == 2
