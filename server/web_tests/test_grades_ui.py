"""Courses and GPA Predictor layout (owner's choice): semester pill tabs, course rows with grade pills
and an "Ungraded (Excluded)" badge, grade pills in the predictor with the live CGPA data, and the
class-standing milestone track. Synthetic data only."""
import json
import re
from django.urls import reverse
from academics import services
from .base import WebsiteCase


def tabs(html):
    start = html.index('<nav class="semester-tabs"')
    return html[start:html.index('</nav>', start)]


class SemesterTabTests(WebsiteCase):
    def test_tabs_list_every_semester_by_its_own_name_and_mark_the_selected_one(self):
        self.seed()
        second = services.semesters.create(self.identity_a, label='Synthetic later semester')
        html = self.client_a.get(reverse('student_web:course-list')).content.decode()
        nav = tabs(html)
        self.assertEqual(re.findall(r'<a href="[^"]*"(?: class="is-active")?>([^<]+)', nav),
                         ['All semesters', 'Synthetic A semester', 'Synthetic later semester'])
        self.assertIn('class="is-active">All semesters<span class="sr-only"> (selected)</span>', nav)
        self.assertNotIn('aria-current', nav)  # the main menu keeps the page's only current link
        self.assertNotIn('name="semester"', html[html.index('<form method="get" class="filter-form"'):])  # the tabs replace it
        page = self.client_a.get(reverse('student_web:course-list'), {'semester': second.pk, 'q': 'syn'}).content.decode()
        self.assertIn(f'href="?semester={second.pk}&amp;q=syn" class="is-active">Synthetic later semester', tabs(page))
        self.assertIn(f'<input type="hidden" name="semester" value="{second.pk}">', page)  # search keeps the tab
        self.assertIn('href="?q=syn">All semesters', tabs(page))

    def test_another_students_semester_is_refused_with_a_clear_message(self):
        self.seed()
        response = self.client_a.get(reverse('student_web:course-list'), {'semester': self.sem_b.pk})
        self.assertContains(response, 'Choose one of your semesters from the tabs.', status_code=400)
        self.assertNotContains(response, 'Synthetic B', status_code=400)


class CourseRowTests(WebsiteCase):
    def test_rows_show_code_title_units_and_a_grade_pill_or_the_excluded_badge(self):
        self.seed()
        services.courses.update(self.identity_a, self.course_a.pk, version=1, actual_grade='B')
        services.courses.create(self.identity_a, semester_id=self.sem_a.pk, original_code='OPEN101',
                                name='Synthetic open course', credit_units=2)
        html = self.client_a.get(reverse('student_web:course-list')).content.decode()
        self.assertIn('<span class="grade-pill grade-b">B</span>', html)
        self.assertIn('<tr class="is-ungraded"><th scope="row"><span class="code">OPEN101</span></th>'
                      '<td class="course-title">Synthetic open course</td>', html)
        self.assertIn('<span class="grade-pill is-ungraded">Ungraded (Excluded)</span></td>', html)
        self.assertIn('They are never counted as F.', html)
        self.assertIn('<th scope="col">Semester</th>', html)  # all semesters: say which one
        one = self.client_a.get(reverse('student_web:course-list'), {'semester': self.sem_a.pk}).content.decode()
        self.assertNotIn('<th scope="col">Semester</th>', one)
        self.assertIn('role="region" aria-label="Your course records" tabindex="0"', one)


class PredictorLayoutTests(WebsiteCase):
    def page(self):
        self.seed()
        services.courses.update(self.identity_a, self.course_a.pk, version=1, actual_grade='B')
        self.open = services.courses.create(self.identity_a, semester_id=self.sem_a.pk, original_code='OPEN101',
                                            name='Synthetic open course', credit_units=2)
        return self.client_a.get(reverse('student_web:predictor')).content.decode()

    def test_ungraded_courses_come_first_with_grade_pills_and_graded_ones_are_folded_away(self):
        html = self.page()
        self.assertLess(html.index('Not graded yet'), html.index('OPEN101'))
        self.assertLess(html.index('OPEN101'), html.index('<details class="predict-group is-graded">'))
        self.assertLess(html.index('<details class="predict-group is-graded">'), html.index('>ONE</span>'))
        name = 'grade_' + self.open.pk.hex
        self.assertIn(f'<input type="radio" name="{name}" value="A"', html)
        self.assertIn(f'<input type="radio" name="{name}" value="" ', html)  # Skip
        self.assertRegex(html, rf'<input type="radio" name="{name}" value="" [^>]*checked')  # skipped until chosen
        self.assertIn('never the live CGPA', html)

    def test_live_bar_data_has_only_ungraded_courses_and_the_saved_totals(self):
        html = self.page()
        data = json.loads(re.search(r'<script id="ucc-predict" type="application/json">(.*?)</script>', html).group(1))
        self.assertEqual(data['courses'], {self.open.pk.hex: 2.0})
        self.assertEqual((data['points'], data['units'], data['max']), (12.0, 3.0, 5.0))
        self.assertEqual(data['bands'][0], {'name': 'First Class', 'low': 4.5})
        self.assertIn('class="live-bar" data-live-bar hidden', html)  # shown by command.js only

    def test_the_server_result_still_works_without_javascript(self):
        self.page()
        response = self.client_a.post(reverse('student_web:predictor'), {'grade_' + self.open.pk.hex: 'A'})
        self.assertEqual(response.context['result']['gpa'], 5)
        self.assertContains(response, 'Hypothetical result')
        self.assertEqual(services.courses.retrieve(self.identity_a, self.open.pk).actual_grade, None)  # nothing saved


class MilestoneTrackTests(WebsiteCase):
    def test_current_band_glows_the_next_goal_is_marked_and_lower_bands_are_reached(self):
        self.seed()
        services.courses.update(self.identity_a, self.course_a.pk, version=1, actual_grade='B')  # CGPA 4.00
        html = self.client_a.get(reverse('student_web:overview')).content.decode()
        track = html[html.index('<table class="class-table milestone-track">'):]
        track = track[:track.index('</table>')]
        self.assertEqual(re.findall(r'<tr class="([^"]+)"><th scope="row">', track),
                         ['is-target', 'is-current', 'is-reached', 'is-reached', 'is-reached'])
        self.assertIn('<span class="badge milestone-target">Next goal · 0.50 more</span>', track)
        self.assertIn('<span class="badge complete">You are here · 4.00</span>', track)
