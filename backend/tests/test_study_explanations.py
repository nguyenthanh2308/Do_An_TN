"""Only explicit study-guide explanatory prose may escape review-section exclusion."""
import uuid
from types import SimpleNamespace

import pytest

from app.services.rag.source_policy import analyze_sources


FACT = ("* Sự thống nhất của các mặt đối lập là sự nương tựa lẫn nhau, tồn tại không tách rời nhau "
        "giữa các mặt đối lập, sự tồn tại của mặt này phải lấy sự tồn tại của mặt kia làm tiền đề.")
SECOND = "Ý thức xã hội có tính độc lập tương đối và tác động trở lại tồn tại xã hội."
REVIEW = "7.4. CÂU HỎI ÔN TẬP\n\n"
GUIDE = "Gợi ý nghiên cứu:\n\n"


def _chunk(content, document_id=None, index=0, start=0):
    return SimpleNamespace(id=uuid.uuid4(), document_id=document_id or uuid.uuid4(), chunk_index=index,
                           char_start=start, content=content)


def _allowed(chunks):
    policy = analyze_sources(chunks)
    return "\n".join(chunk.content[left:right] for chunk in chunks
                     for left, right in policy[chunk.id]["generation_allowed_ranges"])


def test_actual_philosophy_explanation_under_explicit_guide_is_allowed_without_question_or_heading():
    question = "2. Phân tích nội dung quy luật thống nhất và đấu tranh giữa các mặt đối lập."
    chunk = _chunk(REVIEW + question + "\n\n" + GUIDE + "- Khái niệm về sự thống nhất của các mặt đối lập:\n\n" + FACT)
    allowed = _allowed([chunk])
    assert FACT in allowed
    assert question not in allowed and "Gợi ý nghiên cứu" not in allowed
    assert "- Khái niệm" not in allowed


def test_explanation_is_allowed_when_heading_and_bullet_share_one_nonblank_block():
    chunk = _chunk(REVIEW + "Gợi ý nghiên cứu:\n" + FACT)
    assert FACT in _allowed([chunk])
    assert "Gợi ý nghiên cứu" not in _allowed([chunk])


@pytest.mark.parametrize("question", [
    "3. Phân tích các loại mâu thuẫn.",
    "Hãy giải thích vai trò của mâu thuẫn.",
    "Phủ định biện chứng là gì",
    "Tính chất nào sau đây là đúng?",
    "Cho ví dụ về mâu thuẫn trong thực tiễn.",
])
def test_new_question_closes_guide_and_cannot_turn_following_answer_into_source(question):
    answer = "Câu trả lời mẫu có tính độc lập và không được dùng làm căn cứ sinh đề."
    chunk = _chunk(REVIEW + GUIDE + FACT + "\n\n" + question + "\n\n" + answer)
    allowed = _allowed([chunk])
    assert FACT in allowed
    assert question not in allowed and answer not in allowed


@pytest.mark.parametrize("label", ["Đáp án:", "Đáp án mẫu:", "Lời giải:", "Gợi ý trả lời:"])
def test_answer_labels_block_all_following_answers_until_a_new_explicit_guide(label):
    answer = "Mâu thuẫn này là một quan hệ tồn tại trong câu trả lời mẫu cần bị loại."
    later_answer = "Các mặt đối lập có sự liên hệ và câu này vẫn thuộc đáp án cần bị loại."
    chunk = _chunk(REVIEW + GUIDE + FACT + "\n\n" + label + "\n" + answer + "\n\n" + later_answer
                   + "\n\n" + GUIDE + SECOND)
    allowed = _allowed([chunk])
    assert FACT in allowed and SECOND in allowed
    assert label not in allowed and answer not in allowed and later_answer not in allowed


def test_mcq_options_are_never_whitelisted_even_when_they_are_declarative():
    option = "A. Mâu thuẫn là nguồn gốc và động lực của sự phát triển."
    following = "Phương án đúng có một cơ sở lý luận và đây vẫn là đoạn đáp án."
    chunk = _chunk(REVIEW + GUIDE + FACT + "\n\n" + option + "\nB) Ý thức xã hội có tính độc lập.\n\n" + following)
    allowed = _allowed([chunk])
    assert FACT in allowed
    assert option not in allowed and "B)" not in allowed and following not in allowed


def test_question_inside_a_paragraph_cannot_be_hidden_by_a_declarative_last_line():
    chunk = _chunk(REVIEW + GUIDE + "Hãy phân tích nội dung quy luật.\n" + FACT)
    assert _allowed([chunk]).strip() == ""


def test_heading_only_and_unknown_fragments_remain_excluded():
    chunk = _chunk(REVIEW + GUIDE + "+ Các tính chất của mâu thuẫn.\n\n- Tính khách quan.\n\n* Khái niệm mặt đối lập.")
    assert _allowed([chunk]).strip() == ""


def test_unlabelled_review_prose_is_still_excluded_without_an_explicit_study_guide():
    chunk = _chunk(REVIEW + FACT + "\n\n" + SECOND)
    assert _allowed([chunk]).strip() == ""


def test_ordinary_lesson_prose_before_review_and_after_next_chapter_is_unchanged():
    before = "Giao dịch phải lưu toàn bộ thay đổi liên quan trong cùng một lần."
    after = "Khóa ngoại tham chiếu đến hàng đã tồn tại và ngăn thao tác ghi sai liên kết."
    chunk = _chunk("CHƯƠNG 1. GIAO DỊCH\n\n" + before + "\n\n" + REVIEW + "Đáp án:\n" + FACT
                   + "\n\nCHƯƠNG 2. KHÓA NGOẠI\n\n" + after)
    allowed = _allowed([chunk])
    assert before in allowed and after in allowed
    assert FACT not in allowed


def test_cross_chunk_overlap_preserves_exact_offsets_and_guide_answer_state():
    text = REVIEW + GUIDE + FACT + "\n\nĐáp án:\n" + SECOND + "\n\n" + GUIDE + "Mâu thuẫn là nguồn gốc và động lực của sự phát triển."
    document_id = uuid.uuid4()
    split = text.index("nghiên cứu") + 4
    starts = [0, split - 8, text.index("Đáp án") - 8]
    ends = [split + 12, text.index("Đáp án") + 15, len(text)]
    chunks = [_chunk(text[left:right], document_id, index, left) for index, (left, right) in enumerate(zip(starts, ends))]
    policy = analyze_sources(chunks)
    allowed_positions = set()
    for chunk in chunks:
        for left, right in policy[chunk.id]["generation_allowed_ranges"]:
            assert 0 <= left < right <= len(chunk.content)
            assert chunk.content[left:right] == text[chunk.char_start + left:chunk.char_start + right]
            allowed_positions.update(range(chunk.char_start + left, chunk.char_start + right))
    fact_start = text.index(FACT)
    assert set(range(fact_start, fact_start + len(FACT))) <= allowed_positions
    answer_start = text.index(SECOND)
    assert not set(range(answer_start, answer_start + len(SECOND))) & allowed_positions
    final = text.index("Mâu thuẫn là nguồn gốc")
    assert set(range(final, len(text))) <= allowed_positions


def test_study_guide_state_and_local_offsets_cannot_leak_between_documents():
    a = _chunk(REVIEW + GUIDE + FACT)
    b = _chunk(REVIEW + SECOND)
    policy = analyze_sources([a, b])
    assert policy[a.id]["generation_allowed_ranges"]
    assert policy[b.id]["generation_allowed_ranges"] == []


def test_source_policy_has_an_auditable_version_and_narrow_summary():
    from app.services.rag.source_policy import SOURCE_POLICY_VERSION, SOURCE_POLICY_SUMMARY
    assert isinstance(SOURCE_POLICY_VERSION, str) and SOURCE_POLICY_VERSION
    assert SOURCE_POLICY_SUMMARY["review_default"] == "excluded"
    assert SOURCE_POLICY_SUMMARY["document_isolation"] is True


@pytest.mark.parametrize("fragment", [
    "* Sự tồn tại của các mặt đối lập.",
    "* Khả năng tạo ra sự chuyển hóa.",
    "- Khái niệm về sự tác động giữa các mặt đối lập.",
])
def test_nominalized_verbs_in_topic_fragments_are_not_declarative_explanations(fragment):
    chunk = _chunk(REVIEW + GUIDE + fragment)
    assert _allowed([chunk]).strip() == ""


@pytest.mark.parametrize("question", [
    FACT + " Hãy nêu ý nghĩa của sự thống nhất.",
    "Câu 1: Mâu thuẫn là nguồn gốc và động lực của sự phát triển.",
    "Explain the role of contradiction in development.",
])
def test_inline_imperative_or_explicit_question_label_cannot_launder_a_factual_paragraph(question):
    chunk = _chunk(REVIEW + GUIDE + question + "\n\n" + SECOND)
    assert _allowed([chunk]).strip() == ""


@pytest.mark.parametrize("paragraph", [
    "Vật chất là thực tại khách quan. Đáp án: B.",
    "Vật chất là thực tại khách quan. Lời giải: Chọn B vì nguồn nêu điều này.",
    "Vật chất là thực tại khách quan. Gợi ý trả lời: Chọn phương án A.",
    "Vật chất là thực tại khách quan. A. Ý thức có trước. B. Vật chất có trước.",
    "Vật chất là thực tại khách quan. A: Ý thức có trước. B: Vật chất có trước.",
])
def test_inline_answer_or_multiple_option_labels_block_the_whole_paragraph_and_following_answers(paragraph):
    chunk = _chunk(REVIEW + GUIDE + paragraph + "\n\n" + SECOND)
    assert _allowed([chunk]).strip() == ""


def test_normal_prose_about_answer_validation_is_not_an_answer_key_label():
    prose = "Bộ kiểm tra đáp án sử dụng quy tắc đối chiếu để xác định kết quả hợp lệ."
    chunk = _chunk(REVIEW + GUIDE + prose)
    assert prose in _allowed([chunk])


@pytest.mark.parametrize("paragraph", [
    "Vật chất là thực tại khách quan. A:Ý thức có trước. B:Vật chất có trước.",
    "Vật chất là thực tại khách quan. Đáp án – B.",
    "Mâu thuẫn là nguồn gốc và động lực của sự phát triển. Đúng/Sai.",
    "Vật chất là thực tại khách quan – Hãy nêu định nghĩa.",
])
def test_four_known_assessment_format_variants_close_the_guide_and_following_answers(paragraph):
    chunk = _chunk(REVIEW + GUIDE + paragraph + "\n\n" + SECOND)
    assert _allowed([chunk]).strip() == ""


@pytest.mark.parametrize("prose", [
    "Bộ kiểm tra đáp án – được triển khai tại backend – có nhiệm vụ đối chiếu kết quả.",
    "Bộ kiểm tra đáp án có chức năng phân loại nhận định đúng/sai.",
])
def test_dashes_and_true_false_words_in_normal_teaching_prose_remain_allowed(prose):
    chunk = _chunk(REVIEW + GUIDE + prose)
    assert prose in _allowed([chunk])
