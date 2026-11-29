"""AI Study Hub layout (owner's choice): the tools page's 2x2 grid (Interactive Quiz, Flip Flashcards,
Smart Summary, Mistake Bank Practice) with icons, ai_hub.css on AI pages only, and the quiz page
telling its finish card how many of its questions are in the Mistake bank. Synthetic data only;
no network (the provider connection is faked)."""
import json
import re
from pathlib import Path
from django.urls import reverse
from academics import services
from tests.test_ai_providers import FakeConnection, gemini_reply, grok_reply
from .test_ai_pages import QUIZ, AiCase

STATIC = Path(__file__).resolve().parents[1] / 'student_web/static/student_web'


class ToolGridTests(AiCase):
    def page(self):
        return self.client_a.get(self.url('ai-tools')).content.decode()

    def test_four_tools_in_order_with_icons_and_the_usage_bar_first(self):
        html = self.page()
        grid = html[html.index('<section class="ai-tool-grid ai-bento"'):html.index('<section class="ai-tool-card ai-ask"')]
        self.assertEqual(re.findall(r'<h2(?: id="[^"]+")?>([^<]+)</h2>', grid),
                         ['Interactive Quiz', 'Flip Flashcards', 'Smart Summary', 'Mistake Bank Practice'])
        for tool in ('quiz', 'cards', 'summary', 'mistakes'):
            self.assertIn(f'class="ai-tool-card tool-{tool}"', grid)
            self.assertTrue((STATIC / f'icons/tool-{tool}.svg').is_file())
            self.assertIn(f'url(icons/tool-{tool}.svg)', (STATIC / 'ai_hub.css').read_text())
        self.assertLess(html.index('class="ai-usage"'), html.index('class="ai-tool-grid ai-bento"'))
        for button in ('Create quiz', 'Create flashcards', 'Create summary'):
            self.assertIn(f'>{button}</button>', grid)

    def test_mistake_practice_card_follows_the_mistake_bank(self):
        self.assertIn(f'href="{reverse("student_web:mistakes")}">Open Mistake bank</a>', self.page())
        self.replies = {'gemini': gemini_reply(json.dumps(QUIZ)), 'grok': grok_reply(json.dumps(QUIZ))}
        self.send(self.token('quiz'), 'quiz')
        quiz = services.ai.results_for(self.identity_a, self.material.pk)[0]
        FakeConnection.made = []
        services.mistakes.add(self.identity_a, quiz.pk, [0, 2], 5)
        html = self.page()
        self.assertIn('2 questions you got wrong, as a new practice quiz. No AI is used.', html)
        self.assertIn(f'href="{reverse("student_web:mistakes-practice")}">Practise my mistakes</a>', html)
        self.assertEqual(FakeConnection.made, [])  # nothing is sent to an AI service

    def test_hub_styles_load_on_ai_pages_only(self):
        self.assertIn('/static/student_web/ai_hub.css', self.page())
        self.assertNotIn('ai_hub.css', self.client_a.get(reverse('student_web:dashboard')).content.decode())
        css = (STATIC / 'ai_hub.css').read_text()
        self.assertNotIn('@import', css)
        self.assertNotIn('http', css)


class QuizFinishDataTests(AiCase):
    def test_the_quiz_page_carries_its_saved_mistake_count(self):
        self.replies = {'gemini': gemini_reply(json.dumps(QUIZ)), 'grok': grok_reply(json.dumps(QUIZ))}
        self.send(self.token('quiz'), 'quiz')
        quiz = services.ai.results_for(self.identity_a, self.material.pk)[0]
        url = reverse('student_web:ai-result', args=[quiz.pk])
        self.assertIn('data-ai-quiz data-saved="0"', self.client_a.get(url).content.decode())
        services.mistakes.add(self.identity_a, quiz.pk, [1, 3, 4], 5)
        self.assertIn('data-ai-quiz data-saved="3"', self.client_a.get(url).content.decode())
        self.assertEqual(services.mistakes.count(self.identity_a), 3)
        self.assertEqual(services.mistakes.count(self.identity_b), 0)  # only your own
        self.assertEqual(self.client_b.get(url).status_code, 404)
