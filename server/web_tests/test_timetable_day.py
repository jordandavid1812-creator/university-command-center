"""Timetable day view (owner's choice): a 7-day strip, the day's classes and study blocks on a timeline
with free study windows, that day's study-plan topics, the Day View | Week Grid toggle, and study
blocks saved as timetable entries (academics.0033). Synthetic data only."""
import json
import re
from datetime import date, time, timedelta
from types import SimpleNamespace as NS
from unittest.mock import patch
from django.test import SimpleTestCase
from django.urls import reverse
from academics import services
from student_web.data import day_timeline, duration_text
from .base import WebsiteCase

WEDNESDAY = date(2026, 11, 18)


def lesson(start, end, kind='lecture'):
    return NS(start_time=time(*start), end_time=time(*end), kind=kind)


class TimelineTests(SimpleTestCase):
    def test_gaps_of_an_hour_or_more_become_free_study_windows(self):
        entries = day_timeline([lesson((10, 0), (12, 0)), lesson((12, 30), (14, 0), 'study')])
        shape = [('free' if e['free'] else e['item'].kind, e['start'].strftime('%H:%M'), e['end'].strftime('%H:%M'), e['duration'])
                 for e in entries]
        self.assertEqual(shape, [('free', '08:00', '10:00', '2 h'), ('lecture', '10:00', '12:00', '2 h'),
                                 ('study', '12:30', '14:00', '1 h 30 min'), ('free', '14:00', '18:00', '4 h')])
        self.assertTrue(entries[2]['study'])  # the 30-minute gap is too short to offer

    def test_early_and_late_classes_widen_the_day_and_overlaps_are_marked(self):
        entries = day_timeline([lesson((7, 0), (9, 0)), lesson((8, 30), (10, 0)), lesson((18, 0), (20, 0))])
        self.assertEqual([e['free'] for e in entries], [False, False, True, False])
        self.assertEqual([e.get('clash') for e in entries if not e['free']], [False, True, False])
        self.assertEqual((entries[2]['start'], entries[2]['end']), (time(10), time(18)))

    def test_a_day_without_classes_is_one_free_window(self):
        [entry] = day_timeline([])
        self.assertEqual((entry['free'], entry['start'], entry['end'], entry['duration']), (True, time(8), time(18), '10 h'))
        self.assertEqual([duration_text(m) for m in (45, 60, 95)], ['45 min', '1 h', '1 h 35 min'])


class DayViewPageTests(WebsiteCase):
    def setUp(self):
        super().setUp()
        self.seed()

    def add(self, weekday=2, start='10:00', end='12:00', kind='lecture', venue='LT1'):
        return self.client_a.post(reverse('student_web:session-create'), {
            'course_id': str(self.course_a.pk), 'weekday': str(weekday), 'start_time': start, 'end_time': end,
            'kind': kind, 'venue': venue})

    def page(self, **query):
        with patch('student_web.views.timezone.localdate', return_value=WEDNESDAY):
            return self.client_a.get(reverse('student_web:timetable'), query)

    def test_today_is_selected_with_this_weeks_dates_and_the_week_grid_waits_behind_the_toggle(self):
        self.add()
        html = self.page().content.decode()
        strip = html[html.index('<nav class="day-strip"'):html.index('</nav>', html.index('<nav class="day-strip"'))]
        self.assertEqual(re.findall(r'day-strip-name">(\w+)</span><span class="day-strip-date">(\d+)', strip),
                         [('Mon', '16'), ('Tue', '17'), ('Wed', '18'), ('Thu', '19'), ('Fri', '20'), ('Sat', '21'), ('Sun', '22')])
        self.assertIn('class="is-active is-today"', strip)
        self.assertIn('Wednesday 18 November, today (selected)', strip)
        self.assertIn('<div class="day-panel" id="day-2" data-tt-panel="2">', html)  # the shown day
        self.assertIn('<div class="day-panel" id="day-0" data-tt-panel="0" hidden>', html)
        self.assertIn('data-week-grid hidden>', html)
        self.assertIn('href="?view=day&amp;day=2" data-tt-view="day" class="is-active">Day View<span class="sr-only"> (selected)</span>', html)
        self.assertEqual(html.count('aria-current="page"'), 2)  # still only the two menus

    def test_timeline_cards_free_windows_and_the_schedule_link(self):
        self.add(start='10:00', end='12:00', venue='LT1')
        self.add(start='13:00', end='14:30', kind='study', venue='Library')
        panel = self.page().content.decode()
        panel = panel[panel.index('id="day-2"'):panel.index('id="day-3"')]
        self.assertIn('<strong class="tl-code">ONE</strong><span class="tl-kind">Lecture</span>', panel)
        self.assertIn('<li class="tl-entry tl-study"', panel)
        self.assertIn('<span>Room: Library</span><span>1 h 30 min</span>', panel)
        self.assertEqual(panel.count('<strong>Free Study Window</strong>'), 3)  # 08-10, 12-13, 14:30-18
        link = reverse('student_web:session-create') + '?weekday=2&amp;start_time=08:00&amp;end_time=10:00&amp;kind=study'
        self.assertIn(f'href="{link}"', panel)

    def test_other_days_and_the_week_grid_are_plain_links(self):
        self.add(weekday=4)
        friday = self.page(day='4').content.decode()
        self.assertIn('<div class="day-panel" id="day-4" data-tt-panel="4">', friday)
        week = self.page(view='week').content.decode()
        self.assertIn('data-day-view hidden>', week)
        self.assertNotIn('data-week-grid hidden', week)
        for bad in ({'day': '7'}, {'day': 'x'}, {'view': 'month'}, {'day': '1', 'extra': '1'}):
            with self.subTest(query=bad):
                self.assertEqual(self.page(**bad).status_code, 400)

    def test_study_plan_topics_show_on_their_day(self):
        services.study_plans.create_with_topics(self.identity_a, course_id=self.course_a.pk, exam_date=WEDNESDAY + timedelta(days=20),
                                                review_days=0, topics=[('Synthetic topic', WEDNESDAY), ('Later topic', WEDNESDAY + timedelta(days=9))])
        html = self.page().content.decode()
        panel = html[html.index('id="day-2"'):html.index('id="day-3"')]
        self.assertIn('Study plan topics', panel)
        self.assertIn('Synthetic topic', panel)
        self.assertNotIn('Later topic', html)  # next week
        self.assertNotIn('Synthetic topic', self.client_b.get(reverse('student_web:timetable')).content.decode())


class StudyBlockTests(WebsiteCase):
    def setUp(self):
        super().setUp()
        self.seed()

    def test_the_free_window_link_fills_in_the_add_form_and_bad_values_are_ignored(self):
        url = reverse('student_web:session-create')
        form = self.client_a.get(url, {'weekday': '1', 'start_time': '12:00', 'end_time': '14:00', 'kind': 'study'}).context['form']
        self.assertEqual((form.initial['weekday'], form.initial['start_time'], form.initial['end_time'], form.initial['kind']),
                         (1, time(12), time(14), 'study'))
        page = self.client_a.get(url, {'weekday': '9', 'start_time': 'x', 'kind': 'party'})
        self.assertEqual(page.status_code, 200)
        self.assertNotIn('weekday', page.context['form'].initial)

    def test_a_study_block_is_saved_shown_exported_and_owner_only(self):
        response = self.client_a.post(reverse('student_web:session-create'), {
            'course_id': str(self.course_a.pk), 'weekday': '1', 'start_time': '12:00', 'end_time': '14:00',
            'kind': 'study', 'venue': 'Library'})
        self.assertRedirects(response, reverse('student_web:timetable'), fetch_redirect_response=False)
        [block] = services.class_sessions.list(self.identity_a)
        self.assertEqual(block.kind, 'study')
        self.assertContains(self.client_a.get(reverse('student_web:timetable'), {'view': 'week'}), 'Study block · Library')
        data = json.loads(self.client_a.get(reverse('student_web:data-export')).content)
        self.assertEqual([c['type'] for c in data['timetable']], ['study'])
        self.assertEqual(services.class_sessions.list(self.identity_b), [])

    def test_privacy_notice_names_study_blocks(self):
        self.assertContains(self.client.get(reverse('accounts:privacy')), 'classes and study blocks in your timetable')
