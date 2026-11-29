"""Command Centre bento (owner's choice): three key-number cards on top (CGPA, class standing, rank and
streak), then the GPA trend and a 4-week study heatmap beside Today's mission and what is due this week.
Everything comes from records the dashboard already reads. Synthetic data only."""
import re
from datetime import date, timedelta
from unittest.mock import patch
from django.test import SimpleTestCase
from django.urls import reverse
from academics import services
from student_web.data import study_streak
from .base import WebsiteCase

TODAY = date(2026, 11, 10)


class HeatmapTests(SimpleTestCase):
    def test_four_weeks_of_seven_days_oldest_first_with_today_last(self):
        days = {TODAY, TODAY - timedelta(days=2), TODAY - timedelta(days=27), TODAY - timedelta(days=28)}
        streak = study_streak(days, TODAY)
        cells = [cell for row in streak['month'] for cell in row]
        self.assertEqual([len(row) for row in streak['month']], [7, 7, 7, 7])
        self.assertEqual((cells[0]['date'], cells[-1]['date']), (TODAY - timedelta(days=27), TODAY))
        self.assertTrue(cells[-1]['today'] and cells[-1]['active'])
        self.assertEqual(streak['active_month'], 3)  # day 28 is outside the four weeks
        self.assertEqual(sum(cell['today'] for cell in cells), 1)


class BentoPageTests(WebsiteCase):
    def dashboard(self):
        with patch('student_web.views.timezone.localdate', return_value=TODAY):
            return self.client_a.get(reverse('student_web:dashboard'))

    def test_key_number_cards_with_scale_units_class_and_rank(self):
        self.seed()
        services.courses.update(self.identity_a, self.course_a.pk, version=1, actual_grade='A')
        html = self.dashboard().content.decode()
        for card in ('cc-kpi-cgpa', 'cc-kpi-class', 'cc-kpi-rank'):
            self.assertIn(f'class="cc-card cc-kpi {card}"', html)
        self.assertIn('<span class="cc-scale">5.0 Scale</span>', html)
        self.assertIn('<p class="cc-units">3 graded units · 1 course</p>', html)
        self.assertIn('class="ladder-class">First Class</p>', html)
        self.assertRegex(html, r'<span class="cc-level-name">Level \d: [^<]+</span>')
        self.assertIn('No streak yet', html)

    def test_trend_chart_only_once_a_semester_has_a_gpa(self):
        self.login()  # a new student: nothing graded yet
        html = self.dashboard().content.decode()
        self.assertIn('Your semester GPAs appear here once a course has a grade.', html)
        self.assertNotIn('class="standing-chart"', html)
        self.assertIn('Show my CGPA in a minute', html)  # the Quick Start invitation sits in the CGPA card
        self.seed()  # a graded course
        html = self.dashboard().content.decode()
        self.assertIn('<figure class="standing-chart">', html)
        self.assertIn('Bar chart of GPA for each semester', html)

    def test_heatmap_has_28_days_and_says_each_one_in_words(self):
        self.seed()
        html = self.dashboard().content.decode()
        heat = html[html.index('<ol class="cc-heat"'):]
        heat = heat[:heat.index('</ol>')]
        self.assertEqual(heat.count('<li'), 28)
        self.assertIn('Tue 10 Nov (today): no study', heat)

    def test_due_this_week_has_urgency_pills_and_links(self):
        self.seed()  # task_a is due 11 Nov, the day after TODAY
        html = self.dashboard().content.decode()
        due = html[html.index('id="cc-due-title"'):]
        due = due[:due.index('</article>')]
        self.assertIn('<span class="cc-pill tone-soon">Tomorrow</span>', due)
        self.assertIn(f'href="{reverse("student_web:assignment-edit", args=[self.task_a.pk])}"', due)
        self.assertIn('<time datetime="2026-11-11">Wed 11 Nov</time>', due)
        self.assertNotIn('Synthetic B', due)

    def test_mission_shows_the_xp_each_step_can_still_earn(self):
        self.seed()
        html = self.dashboard().content.decode()
        steps = html[html.index('<ol class="cc-steps">'):]
        steps = steps[:steps.index('</ol>')]
        self.assertEqual(re.findall(r'cc-xp-pill">\+(\d+) XP', steps), ['10', '10'])  # study, upload; no deadline today
        self.assertIn('No deadline today', steps)
