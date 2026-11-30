"""Quiz quality for every student (owner's choice: better accuracy for both free and Pro): answer
options are shuffled before a quiz is saved, so the right answer is not usually in one place, and the
AI is told to stay with the material. No network."""
import json
import random
import unittest
from collections import Counter
from server.student_web import ai_providers as ai
from tests.test_ai_providers import NoNetwork


def quiz(n, correct=1):
    return {"questions": [{"question": f"Q{i}?", "options": [f"Option {i}-{k}" for k in range(4)],
                           "correct": correct, "reason": "Because."} for i in range(n)]}


class ShuffleTests(NoNetwork):
    def test_the_right_answer_keeps_its_text_and_questions_are_unchanged(self):
        original = quiz(20)
        shuffled = ai.shuffle_options(original, random.Random(7))
        self.assertEqual(ai.check_result("quiz", shuffled), shuffled)  # still a valid quiz
        for before, after in zip(original["questions"], shuffled["questions"]):
            self.assertEqual(after["options"][after["correct"]], before["options"][before["correct"]])
            self.assertEqual(sorted(after["options"]), sorted(before["options"]))
            self.assertEqual((after["question"], after["reason"]), (before["question"], before["reason"]))
        self.assertEqual(original, quiz(20))  # the input is not changed in place

    def test_answers_end_up_spread_over_all_four_places(self):
        # The AI put every answer in place B; after shuffling, each place gets roughly a quarter.
        places = Counter(q["correct"] for q in ai.shuffle_options(quiz(400), random.Random(1))["questions"])
        self.assertEqual(set(places), {0, 1, 2, 3})
        self.assertTrue(all(60 <= count <= 140 for count in places.values()), places)

    def test_the_real_shuffle_uses_the_system_random_source(self):
        result = ai.shuffle_options(quiz(5))
        self.assertEqual(len(result["questions"]), 5)


class AccuracyPromptTests(NoNetwork):
    def test_quizzes_with_options_get_the_accuracy_rules(self):
        for level in ai.QUIZ_LEVELS:
            with self.subTest(level=level):
                system, _ = ai.build_prompt("quiz", "Notes.", options=f"10:{level}")
                self.assertIn(ai.QUIZ_QUALITY, system)
                self.assertIn("answerable from the material alone", system)

    def test_the_original_quiz_prompt_without_options_is_unchanged(self):
        system, _ = ai.build_prompt("quiz", "Notes.")
        self.assertNotIn("Accuracy rules", system)
        self.assertIn("(5 to 10 questions;", system)

    def test_summaries_and_flashcards_stay_with_the_material(self):
        for tool in ("summary", "flashcards"):
            with self.subTest(tool=tool):
                system, _ = ai.build_prompt(tool, "Notes.")
                self.assertIn("no outside facts", system)


if __name__ == "__main__":
    unittest.main()
