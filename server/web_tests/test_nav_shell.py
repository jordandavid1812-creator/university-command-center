"""Navigation shell (owner's choice): the grouped desktop sidebar with icons and the level badge,
the top utility bar (greeting, notes search, display switch) and the phone dock. Synthetic data only."""
import re
from django.urls import reverse
from .base import WebsiteCase


def sidebar(html):
    start = html.index('<aside class="sidebar">')
    return html[start:html.index('</aside>', start)]


def topbar(html):
    start = html.index('<header class="topbar">')
    return html[start:html.index('</header>', start)]


class SidebarTests(WebsiteCase):
    def test_areas_have_icons_and_their_pages_sit_below_them(self):
        self.login()
        html = sidebar(self.client_a.get(reverse('student_web:course-list')).content.decode())
        nav = html[html.index('<nav aria-label="Primary navigation">'):html.index('</nav>')]
        names = re.findall(r'<span>([^<]+)</span></a>', nav)
        # Only the current area (Courses) lists its own pages; the phone menu keeps every link.
        self.assertEqual(names, ['Command Centre', 'GPA &amp; Planner', 'Courses', 'Semesters', 'Assignments',
                                 'Timetable', 'AI Study Hub', 'Materials', 'Settings'])
        self.assertEqual(html.count('class="nav-icon icon-'), 7)
        self.assertEqual(html.count(' nav-sub'), 2)
        self.assertIn('<a class="nav-link active" href="/courses/" aria-current="page"><i class="nav-icon icon-courses"', html)
        self.assertNotIn('<svg', html)  # icons are CSS masks, so pages keep their own <svg> count

    def test_a_sub_page_opens_its_area_and_is_the_current_link(self):
        self.login()
        html = sidebar(self.client_a.get(reverse('student_web:predictor')).content.decode())
        self.assertIn('<a class="nav-link active nav-sub" href="/predictor/" aria-current="page">', html)
        self.assertIn('Target CGPA Planner', html)
        self.assertNotIn('Semesters', html)

    def test_one_current_link_per_menu_on_the_new_pages(self):
        self.login()
        for name in ('mistakes', 'material-search'):
            with self.subTest(page=name):
                url = reverse('student_web:' + name)
                html = self.client_a.get(url).content.decode()
                self.assertEqual(re.findall(r'href="([^"]+)" aria-current="page"', html), [url, url])

    def test_level_badge_is_real_on_the_dashboard_and_a_link_elsewhere(self):
        self.seed()
        dashboard = sidebar(self.client_a.get(reverse('student_web:dashboard')).content.decode())
        self.assertIn('class="level-badge"', dashboard)
        self.assertRegex(dashboard, r'<strong>Level \d+: [^<]+</strong><span>\d+ XP')
        other = sidebar(self.client_a.get(reverse('student_web:course-list')).content.decode())
        self.assertIn('class="level-badge is-quiet"', other)
        self.assertIn('See them on your Command Centre', other)
        # Logout stays the last control in the sidebar (keyboard order).
        self.assertLess(other.index('level-badge'), other.index('logout-button'))


class TopBarTests(WebsiteCase):
    def test_greeting_search_and_display_switch(self):
        self.login()
        html = topbar(self.client_a.get(reverse('student_web:course-list')).content.decode())
        self.assertRegex(html, r'<strong>Good (morning|afternoon|evening), alpha</strong>')
        self.assertIn(f'<form class="topbar-search" role="search" method="get" action="{reverse("student_web:material-search")}">', html)
        self.assertIn('<label class="sr-only" for="topbar-q">Search your lecture notes</label>', html)
        self.assertIn('name="q"', html)
        self.assertIn(f'action="{reverse("student_web:display-preference")}?next=/courses/"', html)
        self.assertIn('role="group" aria-label="Display mode"', html)
        self.assertIn('value="system" aria-pressed="true"', html)  # System is the default
        self.assertEqual(html.count('aria-pressed="true"'), 1)

    def test_search_from_the_top_bar_reaches_note_search(self):
        self.login()
        response = self.client_a.get(reverse('student_web:material-search'), {'q': 'synthetic words'})
        self.assertEqual(response.status_code, 200)

    def test_display_switch_returns_to_the_same_page_only_on_this_site(self):
        self.login()
        url = reverse('student_web:display-preference')
        response = self.client_a.post(url + '?next=/courses/', {'theme': 'dark'})
        self.assertRedirects(response, '/courses/', fetch_redirect_response=False)
        self.assertEqual(response.cookies['ucc_display'].value, 'dark')
        html = topbar(self.client_a.get('/courses/').content.decode())
        self.assertIn('value="dark" aria-pressed="true"', html)
        for unsafe in ('https://evil.example/', '//evil.example/', '/\\evil.example', 'javascript:alert(1)'):
            with self.subTest(next=unsafe):
                response = self.client_a.post(url + '?next=' + unsafe, {'theme': 'light'})
                self.assertRedirects(response, reverse('student_web:settings'), fetch_redirect_response=False)

    def test_public_pages_have_no_workspace_bar(self):
        html = self.client.get(reverse('accounts:login')).content.decode()
        self.assertNotIn('class="topbar"', html)
        self.assertNotIn('theme-switch', html)


class DockTests(WebsiteCase):
    def test_current_tab_is_announced_without_a_second_aria_current(self):
        self.login()
        html = self.client_a.get(reverse('student_web:overview')).content.decode()
        bar = html[html.index('<nav class="tabbar"'):]
        bar = bar[:bar.index('</nav>')]
        self.assertIn('<span>Grades</span><span class="sr-only"> (current page)</span>', bar)
        self.assertEqual(bar.count('(current page)'), 1)
        self.assertNotIn('aria-current', bar)
