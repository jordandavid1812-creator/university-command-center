"""Build the "Download my data" JSON document from already-read records. No I/O here."""
import json
from academics.services import CLASS_BAND_FIELDS

FORMAT = "university-command-center-export"
VERSION = 2


def _when(value):
    return value.isoformat() if value else None


def document(records, account, exported_at):
    profile = records["profile"]
    data = {
        "format": FORMAT,
        "version": VERSION,
        "exported_at": exported_at.isoformat(),
        "account": {"username": account["username"], "email": account["email"], "full_name": account.get("full_name", "")},
        "profile": None if profile is None else {
            "display_name": profile.display_name, "institution": profile.institution,
            "programme": profile.programme, "level": profile.level,
            "grading_scale": profile.grading_scale, "bio": profile.bio,
            # Own class-of-degree bands as exact decimal strings, or null when the common guide is used.
            "class_bands": None if profile.first_class_min is None else {
                name: str(getattr(profile, name)) for name in CLASS_BAND_FIELDS},
        },
        # The photo itself is not included (like study files), only that there is one.
        "profile_photo": None if not records.get("photo") else {
            "content_type": records["photo"]["content_type"], "size_bytes": records["photo"]["size"],
            "updated_at": _when(records["photo"]["updated_at"])},
        # UniCommand Pro waitlist: when you joined, or null.
        "pro_waitlist_joined_at": _when(records["pro_waitlist"]) if records.get("pro_waitlist") else None,
        "semesters": [{"id": str(s.pk), "label": s.label, "display_order": s.display_order,
                       "created_at": _when(s.created_at)} for s in records["semesters"]],
        "courses": [{"id": str(c.pk), "semester_id": str(c.semester_id), "code": c.original_code,
                     "name": c.name, "credit_units": str(c.credit_units), "actual_grade": c.actual_grade,
                     "created_at": _when(c.created_at)} for c in records["courses"]],
        "assignments": [{"id": str(a.pk), "course_id": str(a.course_id), "title": a.title,
                         "due_date": a.due_date.isoformat(), "completed": a.completed} for a in records["assignments"]],
        "timetable": [{"id": str(c.pk), "course_id": str(c.course_id), "day": c.get_weekday_display(),
                       "start": c.start_time.strftime("%H:%M"), "end": c.end_time.strftime("%H:%M"),
                       "type": c.kind, "venue": c.venue} for c in records.get("classes", [])],
        "study_plans": [{"id": str(p.pk), "course_id": str(p.course_id), "exam_date": p.exam_date.isoformat(),
                         "review_days": p.review_days,
                         "topics": [{"title": t.title, "planned_date": t.planned_date.isoformat(), "done": t.done}
                                    for t in records.get("topics", []) if t.plan_id == p.pk]}
                        for p in records.get("plans", [])],
        "study_materials": [{"id": str(m.pk), "course_id": str(m.course_id), "title": m.title,
                             "original_filename": m.original_filename, "file_type": m.file_type,
                             "size_bytes": m.size_bytes, "file_stored": m.pk in records["stored"],
                             "created_at": _when(m.created_at)} for m in records["materials"]],
        "ai_results": [{"id": str(r.pk), "material_id": str(r.material_id), "request_id": str(r.request_id),
                        "tool": r.tool, "question": r.question, "result": r.result, "shape_version": r.shape_version,
                        "created_at": _when(r.created_at)} for r in records["ai_results"]],
        # Mistake bank: which saved quiz (ai_results id) and which question (1 = first) was saved.
        "quiz_mistakes": [{"id": str(m.pk), "ai_result_id": str(m.result_id), "question_number": m.question_index + 1,
                           "created_at": _when(m.created_at)} for m in records.get("mistakes", [])],
        # Your own daily tasks from the Command Centre (the last 7 days are kept).
        "daily_tasks": [{"id": str(t.pk), "day": t.day.isoformat(), "title": t.title, "done": t.done,
                         "created_at": _when(t.created_at)} for t in records.get("daily_tasks", [])],
        "ai_requests": [{"id": str(r.pk), "tool": r.tool,  # no AI company or model names (owner decision)
                         "status": r.status, "error_category": r.error_category,
                         "characters_sent": r.characters_sent, "truncated": r.truncated,
                         "created_at": _when(r.created_at)} for r in records["ai_requests"]],
        "notes": "Study file contents are not included; download each stored file from Study materials.",
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"
