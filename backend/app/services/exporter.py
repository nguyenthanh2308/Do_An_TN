import io
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape
from unicodedata import normalize
from typing import List
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from app.models.exam import Exam
from app.models.question import Question


@lru_cache(maxsize=1)
def register_exam_fonts():
    """Embed bundled Unicode fonts; never silently fall back to Latin-only Helvetica."""
    directory = Path(__file__).resolve().parents[1] / "assets" / "fonts"
    for suffix, filename in (("", "DejaVuSans.ttf"), ("-Bold", "DejaVuSans-Bold.ttf"),
                             ("-Oblique", "DejaVuSans-Oblique.ttf"),
                             ("-BoldOblique", "DejaVuSans-BoldOblique.ttf")):
        pdfmetrics.registerFont(TTFont("ExamSans" + suffix, str(directory / filename)))
    pdfmetrics.registerFontFamily("ExamSans", normal="ExamSans", bold="ExamSans-Bold",
                                  italic="ExamSans-Oblique", boldItalic="ExamSans-BoldOblique")


class ExporterService:
    def export_docx(self, exam: Exam) -> io.BytesIO:
        """Exports ONLY the exam paper to DOCX.

        Never contains answers, explanations, rubrics, or evidence sources.
        """
        doc = docx.Document()

        # Title
        title_p = doc.add_paragraph()
        title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_run = title_p.add_run(exam.title)
        title_run.font.size = Pt(16)
        title_run.font.bold = True

        # Header metadata
        meta_p = doc.add_paragraph()
        meta_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        meta_run = meta_p.add_run(f"Thời gian làm bài: 60 phút | Tổng số câu hỏi: {len(exam.questions)} câu\n(Đề thi gồm có {len(exam.questions)} câu hỏi)")
        meta_run.font.size = Pt(11)
        meta_run.font.italic = True

        doc.add_paragraph("─" * 55).alignment = WD_ALIGN_PARAGRAPH.CENTER

        # Questions
        for idx, q in enumerate(exam.questions, 1):
            q_p = doc.add_paragraph()
            q_lead = q_p.add_run(f"Câu {idx}: ")
            q_lead.bold = True
            q_p.add_run(q.stem)

            if q.question_type == "MCQ":
                # Options A, B, C, D
                letters = ["A", "B", "C", "D"]
                # Sort options by option_order
                sorted_opts = sorted(q.answers, key=lambda a: a.option_order or 0)
                for opt_idx, opt in enumerate(sorted_opts):
                    opt_letter = letters[opt_idx] if opt_idx < len(letters) else f"({opt_idx+1})"
                    opt_p = doc.add_paragraph()
                    opt_p.paragraph_format.left_indent = Inches(0.4)
                    opt_lead = opt_p.add_run(f"{opt_letter}. ")
                    opt_lead.bold = True
                    opt_p.add_run(opt.answer_text)

            elif q.question_type == "TRUE_FALSE":
                tf_p = doc.add_paragraph()
                tf_p.paragraph_format.left_indent = Inches(0.4)
                tf_p.add_run("[   ] ĐÚNG            [   ] SAI").bold = True

            elif q.question_type == "FILL_BLANK":
                blank_p = doc.add_paragraph()
                blank_p.paragraph_format.left_indent = Inches(0.4)
                blank_p.add_run("Trả lời: .....................................................................................")

            elif q.question_type == "ESSAY":
                essay_p = doc.add_paragraph()
                essay_p.paragraph_format.left_indent = Inches(0.4)
                essay_p.add_run("Phần bài làm:\n\n\n\n\n........................................................................................................................")

            doc.add_paragraph()  # Spacer

        # Footer
        end_p = doc.add_paragraph("───── HẾT ─────")
        end_p.alignment = WD_ALIGN_PARAGRAPH.CENTER

        output_stream = io.BytesIO()
        doc.save(output_stream)
        output_stream.seek(0)
        return output_stream

    def export_pdf(self, exam: Exam) -> io.BytesIO:
        """Exports ONLY the exam paper to PDF using ReportLab.

        Never contains answers, explanations, rubrics, or evidence sources.
        """
        register_exam_fonts()
        output_stream = io.BytesIO()
        doc = SimpleDocTemplate(
            output_stream,
            pagesize=letter,
            rightMargin=40,
            leftMargin=40,
            topMargin=40,
            bottomMargin=40,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ExamTitle",
            parent=styles["Normal"],
            fontName="ExamSans-Bold",
            fontSize=16,
            leading=20,
            alignment=1,  # Center
            spaceAfter=8,
        )
        meta_style = ParagraphStyle(
            "ExamMeta",
            parent=styles["Normal"],
            fontName="ExamSans-Oblique",
            fontSize=10,
            leading=14,
            alignment=1,
            spaceAfter=15,
        )
        q_style = ParagraphStyle(
            "QuestionStem",
            parent=styles["Normal"],
            fontName="ExamSans",
            fontSize=11,
            leading=15,
            spaceAfter=6,
        )
        opt_style = ParagraphStyle(
            "OptionItem",
            parent=styles["Normal"],
            fontName="ExamSans",
            fontSize=10,
            leading=14,
            leftIndent=20,
            spaceAfter=4,
        )

        story = []
        # Title & Meta
        story.append(Paragraph(escape(normalize("NFC", exam.title)), title_style))
        story.append(Paragraph(f"Thời gian: 60 phút | Đề thi gồm {len(exam.questions)} câu hỏi", meta_style))
        story.append(Spacer(1, 10))

        letters = ["A", "B", "C", "D"]
        for idx, q in enumerate(exam.questions, 1):
            stem_escaped = escape(normalize("NFC", q.stem))
            story.append(Paragraph(f"<b>Câu {idx}:</b> {stem_escaped}", q_style))

            if q.question_type == "MCQ":
                sorted_opts = sorted(q.answers, key=lambda a: a.option_order or 0)
                for opt_idx, opt in enumerate(sorted_opts):
                    opt_letter = letters[opt_idx] if opt_idx < len(letters) else f"({opt_idx+1})"
                    opt_escaped = escape(normalize("NFC", opt.answer_text))
                    story.append(Paragraph(f"<b>{opt_letter}.</b> {opt_escaped}", opt_style))

            elif q.question_type == "TRUE_FALSE":
                story.append(Paragraph("<b>[ &nbsp; ] ĐÚNG &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; [ &nbsp; ] SAI</b>", opt_style))

            elif q.question_type == "FILL_BLANK":
                story.append(Paragraph("Trả lời: .....................................................................................", opt_style))

            elif q.question_type == "ESSAY":
                story.append(Paragraph("Phần bài làm: .............................................................................", opt_style))

            story.append(Spacer(1, 12))

        doc.build(story)
        output_stream.seek(0)
        return output_stream


exporter_service = ExporterService()
