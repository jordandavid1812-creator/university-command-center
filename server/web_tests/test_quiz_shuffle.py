"""Quiz quality (owner's choice): a quiz sent from the website is saved with each question's options
shuffled, and every right answer keeps its text. Synthetic data, no network (fake provider)."""
import json
from tests.test_ai_providers import gemini_reply
from .test_ai_pages import AiCase


def quiz(n):
    # Like a biased AI: the right answer is always the second option.
    return {"questions": [{"question": f"Question {i}?", "options": [f"Wrong {i}a", f"Right {i}", f"Wrong {i}b",
                                                                     f"Wrong {i}c"], "correct": 1,
                           "reason": f"Reason {i}."} for i in range(n)]}


class QuizShuffleTests(AiCase):
    def test_a_sent_quiz_is_saved_shuffled_with_the_right_answers_kept(self):
        self.replies["gemini"] = gemini_reply(json.dumps(quiz(20)))
        token = self.client_a.post(self.url("ai-confirm"), {"tool": "quiz", "question": "", "quiz_count": "20",
                                                             "quiz_level": "exam"}).context["send_form"].initial["token"]
        response = self.client_a.post(self.url("ai-send"), {"token": token, "tool": "quiz", "question": "",
                                                             "provider": "gemini", "quiz_count": "20", "quiz_level": "exam"})
        self.assertEqual(response.status_code, 302)
        page = self.client_a.get(response["Location"], follow=True)
        self.assertContains(page, "20 questions. Choose an answer for each.")
        result = page.context["data"]
        positions = set()
        for i, question in enumerate(result["questions"]):
            self.assertEqual(question["options"][question["correct"]], f"Right {i}")
            self.assertEqual(sorted(question["options"]), sorted(quiz(20)["questions"][i]["options"]))
            positions.add(question["correct"])
        self.assertGreater(len(positions), 1)  # 20 questions all landing in place B again is ~1 in 10^12
