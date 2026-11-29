"""Daily tasks and the interactive CGPA scale on the Command Centre (owner's choice). Your own tasks
are saved to your account and work as plain form posts; ticking one counts as study activity. The
scale, target planner and what-if panels only read numbers the dashboard already has; nothing is
saved. Synthetic data only."""
import json
import re
from datetime import timedelta
from pathlib import Path
from django.urls import reverse
from django.utils import timezone
from academics import services
from academics.models import MAX_DAILY_TASKS
from student_web.data import class_dial, study_streak
from .base import WebsiteCase

STATIC = Path(__file__).resolve().parents[1] / 'student_web/static/student_web'


def mission(html):
    start = html.index('<ol class="cc-steps">')
    return html[start:html.index('</ol>', start)]


class DailyTaskPageTests(WebsiteCase):
    def dashboard(self, client=None):
        return (client or self.client_a).get(reverse('student_web:dashboard')).content.decode()

    def add(self, title, client=None):
        return (client or self.client_a).post(reverse('student_web:daily-task-add'), {'title': title})

    def test_adding_a_task_saves_it_for_today_and_returns_to_the_mission(self):
        self.seed()
        response = self.add('  Revise   chapter 4 ')
        self.assertRedirects(response, reverse('student_web:dashboard') + '#cc-mission-title', fetch_redirect_response=False)
        html = self.dashboard()
        steps = mission(html)
        self.assertIn('<strong>Revise chapter 4</strong>', steps)
        self.assertIn('aria-pressed="false"><span class="cc-tick" aria-hidden="true"></span><span class="sr-only">Done: </span>', steps)
        self.assertIn('aria-label="Today\'s mission: 0 of 4 done"', html)  # three steps and your task
        self.assertIn('Task added to today.', html)
        self.assertNotIn('Revise chapter 4', self.dashboard(self.client_b))

    def test_the_add_form_works_without_javascript(self):
        self.seed()
        html = self.dashboard()
        self.assertIn(f'<details class="cc-add"><summary>+ Add task</summary><form method="post" action="{reverse("student_web:daily-task-add")}" class="cc-add-form">', html)
        self.assertIn('name="title" maxlength="120" required', html)
        self.assertIn('<label class="sr-only" for="cc-task-title">New task for today</label>', html)

    def test_bad_titles_and_the_daily_limit_are_explained_and_nothing_is_saved(self):
        self.seed()
        for bad in ('', '   ', 'x' * 121):
            with self.subTest(title=bad[:5]):
                self.add(bad)
                self.assertIn('Write a task of 1 to 120 characters on one line.', self.dashboard())
        for n in range(MAX_DAILY_TASKS):
            self.add(f'Synthetic task {n}')
        self.add('One too many')
        html = self.dashboard()
        self.assertIn(f'You can add up to {MAX_DAILY_TASKS} tasks a day.', html)
        self.assertNotIn('One too many', html)
        self.assertIn(f'You have added {MAX_DAILY_TASKS} tasks today', html)
        self.assertNotIn('class="cc-add"', html)

    def test_ticking_a_task_counts_as_study_and_earns_the_study_day(self):
        self.seed()
        self.add('Read the handout')
        before = self.dashboard()
        self.assertEqual(re.findall(r'cc-xp-pill">\+(\d+) XP', mission(before)), ['10', '15', '10', '10'])  # study, overdue, upload, your task
        task = services.daily_tasks._tasks(self.identity_a.student_id)  # read back through the service's own filter
        with services.student_transaction(self.identity_a):
            task_id = task.get().pk
        response = self.client_a.post(reverse('student_web:daily-task-toggle', args=[task_id]), {'done': '1'})
        self.assertEqual(response.status_code, 302)
        html = self.dashboard()
        steps = mission(html)
        self.assertIn('class="cc-step is-done" data-key="study"', steps)  # a ticked task is study activity
        self.assertIn('aria-pressed="true"', steps)
        self.assertIn('<input type="hidden" name="done" value="0">', steps)  # the same button unticks it
        self.assertNotIn('cc-xp-pill">+10 XP', steps)  # earned
        self.assertIn('1-day streak', html)
        self.client_a.post(reverse('student_web:daily-task-toggle', args=[task_id]), {'done': '0'})
        self.assertIn('No streak yet', self.dashboard())

    def test_command_js_gets_an_empty_reply_instead_of_the_page(self):
        self.seed()
        self.add('Read the handout')
        with services.student_transaction(self.identity_a):
            task_id = services.daily_tasks._tasks(self.identity_a.student_id).get().pk
        toggle = reverse('student_web:daily-task-toggle', args=[task_id])
        response = self.client_a.post(toggle, {'done': '1'}, headers={'X-UCC-Fetch': '1'})
        self.assertEqual((response.status_code, response.content), (204, b''))
        response = self.client_a.post(reverse('student_web:daily-task-remove', args=[task_id]), headers={'X-UCC-Fetch': '1'})
        self.assertEqual(response.status_code, 204)
        html = self.dashboard()
        self.assertNotIn('Read the handout', html)
        self.assertNotIn('Task removed.', html)  # no message waiting for the next page

    def test_other_students_tasks_and_bad_requests_are_refused(self):
        self.seed()
        self.add('Synthetic A task')
        with services.student_transaction(self.identity_a):
            task_id = services.daily_tasks._tasks(self.identity_a.student_id).get().pk
        for url, data in ((reverse('student_web:daily-task-toggle', args=[task_id]), {'done': '1'}),
                          (reverse('student_web:daily-task-remove', args=[task_id]), {})):
            with self.subTest(url=url):
                self.assertEqual(self.client_b.post(url, data).status_code, 404)
        self.assertEqual(self.client_a.post(reverse('student_web:daily-task-toggle', args=[task_id]), {'done': 'yes'}).status_code, 400)
        self.assertEqual(self.client_a.get(reverse('student_web:daily-task-add')).status_code, 405)
        self.assertIn('Synthetic A task', self.dashboard())
        self.client.logout()
        self.assertEqual(self.client.post(reverse('student_web:daily-task-add'), {'title': 'x'}).status_code, 302)

    def test_only_todays_tasks_show_and_old_ones_go_when_a_task_is_added(self):
        self.seed()
        today = timezone.localdate()
        services.daily_tasks.add(self.identity_a, 'Yesterday task', today - timedelta(days=1))
        services.daily_tasks.add(self.identity_a, 'Old task', today - timedelta(days=9))
        self.assertNotIn('Yesterday task', self.dashboard())
        self.add('Today task')
        data = json.loads(self.client_a.get(reverse('student_web:data-export')).content)
        self.assertEqual(sorted(task['title'] for task in data['daily_tasks']), ['Today task', 'Yesterday task'])
        self.assertEqual(set(data['daily_tasks'][0]), {'id', 'day', 'title', 'done', 'created_at'})

    def test_todays_tasks_come_from_the_dashboards_existing_union_read(self):
        from django.db import connections
        from django.test.utils import CaptureQueriesContext
        from academics import queries
        self.seed()
        today = timezone.localdate()
        services.daily_tasks.add(self.identity_a, 'Second', today)
        services.daily_tasks.add(self.identity_a, 'Yesterday', today - timedelta(days=1))
        with CaptureQueriesContext(connections['runtime']) as captured:
            result = queries.dashboard_reads(self.identity_a, today)
        statements = [query['sql'] for query in captured.captured_queries]
        reads = [sql for sql in statements if 'FROM "academics_dailytask"' in sql]
        self.assertEqual(len(reads), 1)  # no extra query: part of the one checklist UNION
        self.assertIn('UNION ALL', reads[0])
        self.assertEqual(sum('UNION ALL' in sql for sql in statements), 1)
        self.assertEqual([task['title'] for task in result[9]], ['Second'])
        self.assertEqual(set(result[9][0]), {'id', 'title', 'done'})

    def test_privacy_notice_names_daily_tasks(self):
        page = self.client.get(reverse('accounts:privacy')).content.decode()
        self.assertIn('<strong>Daily tasks:</strong>', page)
        self.assertIn('They are never sent to an AI service.', page)


class ClassScaleTests(WebsiteCase):
    def dashboard(self):
        return self.client_a.get(reverse('student_web:dashboard')).content.decode()

    def test_the_scale_runs_from_one_to_the_maximum_with_a_segment_per_class(self):
        self.seed()
        services.courses.update(self.identity_a, self.course_a.pk, version=1, actual_grade='B')
        html = self.dashboard()
        scale = html[html.index('<template data-cc-scale>'):html.index('</template>')]
        self.assertIn('style="--value:75.0%;--actual:75.0%;--first:87.5%"', scale)  # 4.00 on 1.00 to 5.00
        self.assertEqual(re.findall(r'<li style="left:[\d.]+%">([\d.]+)</li>', scale), ['1.00', '2.00', '3.00', '4.00', '5.00'])
        self.assertEqual(re.findall(r'<li class="[^"]*" style="[^"]+">([^<]+)</li>', scale), ['Pass', 'Third', '2:2', '2:1', 'First'])
        self.assertIn('>You · 4.00</span>', scale)
        self.assertIn('Plan the grades you need</a>', scale)
        self.assertIn('Reset to Actual (4.00)</button>', scale)
        # Without JavaScript the class ladder stays: a picture of the actual CGPA.
        self.assertIn('<div class="class-ladder"><p class="ladder-class">Second Class Upper</p>', html)

    def test_planner_goals_follow_the_students_own_scale_and_bands(self):
        self.seed()
        services.courses.update(self.identity_a, self.course_a.pk, version=1, actual_grade='B')
        services.courses.create(self.identity_a, semester_id=self.sem_a.pk, original_code='OPEN101',
                                name='Synthetic open course', credit_units=2)
        data = json.loads(re.search(r'<script id="ucc-whatif" type="application/json">(.*?)</script>', self.dashboard()).group(1))
        self.assertEqual(data['goals'], [{'name': "Dean's List", 'value': 4.25}, {'name': 'First Class', 'value': 4.5},
                                         {'name': 'Top Honors', 'value': 4.75}])
        self.assertEqual((data['low'], data['open_units']), (1.0, 2.0))
        services.profiles.create(self.identity_a, first_class_min='4.60', second_upper_min='3.50',
                                 second_lower_min='2.40', third_class_min='1.50', pass_min='1.00')
        data = json.loads(re.search(r'<script id="ucc-whatif" type="application/json">(.*?)</script>', self.dashboard()).group(1))
        self.assertEqual(data['goals'][1], {'name': 'First Class', 'value': 4.6})  # their own First Class band

    def test_dial_geometry(self):
        standing = {'bands': [{'name': 'First Class', 'low': 4.5}, {'name': 'Pass', 'low': 1.0}]}
        dial = class_dial(0.5, standing, 5)  # below 1.00: the scale starts at 0.00
        self.assertEqual((dial['low'], dial['percent'], dial['ticks'][0]['label']), (0.0, 10.0, '0.00'))
        self.assertEqual([(s['short'], s['left'], s['width'], s['top']) for s in dial['segments']],
                         [('Pass', 20.0, 70.0, False), ('First', 90.0, 10.0, True)])
        self.assertIsNone(class_dial(None, standing, 5))
        four = class_dial(3.2, None, 4)  # 4-point without bands: no segments, ticks 1.00 to 4.00
        self.assertEqual((four['segments'], [t['label'] for t in four['ticks']]), ([], ['1.00', '2.00', '3.00', '4.00']))

    def test_dashboard_fonts_are_local_small_and_loaded_on_the_dashboard_only(self):
        fonts = sorted((STATIC / 'fonts-cc').glob('*.woff2'))
        self.assertEqual(len(fonts), 6)
        self.assertLessEqual(sum(font.stat().st_size for font in fonts), 105_000)
        css = (STATIC / 'command.css').read_text()
        for font in fonts:
            self.assertIn(f'url(fonts-cc/{font.name})', css)
        for licence in ('OFL-Fraunces.txt', 'OFL-PlusJakartaSans.txt', 'OFL-JetBrainsMono.txt'):
            self.assertIn('SIL Open Font License', (STATIC / 'fonts-cc' / licence).read_text())
        self.assertFalse([line for line in css.splitlines() if '@font-face' in line and '//' in line])  # no web fonts from elsewhere
        self.assertNotIn('fonts-cc', (STATIC / 'brand.css').read_text() + (STATIC / 'site.css').read_text())
        self.assertNotIn('gradient(', css.split('/* ---------- Dashboard cards')[0])  # flat surfaces (owner's choice)


class StreakFlameTests(WebsiteCase):
    def test_the_flame_gets_hotter_every_ten_days(self):
        today = timezone.localdate()
        tier = lambda length: study_streak({today - timedelta(days=n) for n in range(length)}, today)['tier']
        self.assertEqual([tier(n) for n in (0, 1, 9, 10, 19, 20, 30, 39, 40, 59)], [0, 1, 1, 2, 2, 3, 4, 4, 5, 5])

    def test_both_streak_places_draw_the_flame_and_say_the_streak_in_words(self):
        self.seed()
        self.client_a.post(reverse('student_web:daily-task-add'), {'title': 'Synthetic'})
        with services.student_transaction(self.identity_a):
            task_id = services.daily_tasks._tasks(self.identity_a.student_id).get().pk
        self.client_a.post(reverse('student_web:daily-task-toggle', args=[task_id]), {'done': '1'})
        html = self.client_a.get(reverse('student_web:dashboard')).content.decode()
        self.assertEqual(html.count('<i class="streak-fire tier-1" aria-hidden="true"></i>'), 2)
        self.assertIn('1-day streak', html)
        self.assertIn('1-day study streak', html)
        self.assertNotIn('🔥', html)
        css = (STATIC / 'command.css').read_text()
        for n in range(2, 6):
            self.assertIn(f'.streak-fire.tier-{n}{{', css)
        self.assertIn('url(icons/flame.svg)', css)
        self.assertTrue((STATIC / 'icons/flame.svg').is_file())
