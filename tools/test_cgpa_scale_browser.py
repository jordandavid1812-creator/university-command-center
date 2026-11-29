"""The interactive CGPA scale, target planner, what-if panel and daily tasks on the Command Centre
(owner's choice; frontend/src/command.ts) in a real browser. Real templates and static files,
synthetic data, no network: the task form posts are answered here with the website's 204 reply."""
import os
import re
import sys
import unittest

import test_command_centre_browser as cc
import test_dashboard_browser as dashboard
import test_frontend_foundation_browser as foundation
import test_redesign_browser as redesign
from playwright.sync_api import sync_playwright

TYPES = {**redesign.TYPES, '.woff2': 'font/woff2'}


def page_html(tasks=()):
    """The graded dashboard with a full Command Centre: CGPA 4.50 (27 points over 6 units)."""
    sys.path.insert(0, str(redesign.ROOT / 'server'))
    from academic_logic import DEFAULT_CLASS_BANDS
    from student_web.data import class_dial
    from student_web.views import class_standing_view
    original = dashboard.render_to_string

    def with_command(template, context):
        standing = class_standing_view(context['summary']['gpa'], DEFAULT_CLASS_BANDS, False)
        context['standing'] = standing
        context['streak'] = None
        mission = [{'key': k, 'done': False, 'title': f'Synthetic step {i + 1}', 'detail': 'Synthetic', 'url': '/',
                    'xp': 10 if k != 'deadline' else 15} for i, k in enumerate(('study', 'deadline', 'practise'))]
        items = [{'id': str(n), 'title': title, 'done': False, 'xp': 10, 'toggle_url': f'/tasks/{n}/toggle/',
                  'remove_url': f'/tasks/{n}/remove/'} for n, title in enumerate(tasks)]
        total = len(mission) + len(items)
        context['command'] = {
            'mission': mission, 'tasks': items, 'can_add': True, 'task_limit': 10, 'task_chars': 120, 'add_url': '/tasks/add/',
            'done': 0, 'total': total, 'left': total, 'ring': 0, 'studied_today': False, 'xp_low': 100, 'xp_next': 300,
            'level': {'number': 2, 'name': 'Scholar', 'xp': 200, 'next_name': 'Rising Star', 'to_next': 100, 'percent': 50},
            'dial': class_dial(context['summary']['gpa'], standing, 5),
            'whatif': {**cc.WHATIF, 'low': 1.0, 'open_units': 3.0, 'goals': [
                {'name': "Dean's List", 'value': 4.25}, {'name': 'First Class', 'value': 4.5}, {'name': 'Top Honors', 'value': 4.75}]}}
        return original(template, context)
    dashboard.render_to_string = with_command
    try:
        return redesign.served(dashboard.html_for('graded'))
    finally:
        dashboard.render_to_string = original


class CgpaScaleBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = sync_playwright().start()
        cls.browser = cls.driver.chromium.launch(headless=True, executable_path=os.environ.get('UCC_CHROMIUM_EXECUTABLE'))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.driver.stop()

    def open(self, html, width=1280, scheme='light', script=True):
        context = self.browser.new_context(viewport={'width': width, 'height': 900}, reduced_motion='reduce',
                                           color_scheme=scheme, java_script_enabled=script)
        self.addCleanup(context.close)
        context.set_default_timeout(15000)
        context.add_init_script("localStorage.setItem('ucc-celebrated', '[\"level-2\"]')")
        self.posts = []

        def respond(route):
            path = route.request.url.split('localhost', 1)[1].split('?')[0]
            if route.request.method == 'POST' and path.startswith('/tasks/'):
                self.posts.append((path, route.request.headers.get('x-ucc-fetch'), route.request.post_data or ''))
                return route.fulfill(status=204, body='')
            match = re.fullmatch(r'/static/(student_web|accounts)/([a-z_-]+(?:/[a-z0-9_-]+)?\.(?:css|js|woff2))', path)
            if match:
                file = redesign.STATIC_DIRS[match.group(1)] / match.group(2)
                if not file.is_file():
                    return route.fulfill(status=404, body='')
                return route.fulfill(status=200, content_type=TYPES[file.suffix], body=file.read_bytes())
            return route.fulfill(status=200, content_type='text/html', body=html)
        context.route('http://localhost/**', respond)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(errors, []))
        page.goto('http://localhost/')
        page.wait_for_load_state('networkidle')
        return page

    def test_keys_move_the_cgpa_class_and_distance_and_reset_brings_it_back(self):
        page = self.open(page_html())
        number = page.locator('[data-cc-cgpa]')
        slider = page.get_by_role('slider', name='Try a CGPA on the class scale')
        self.assertEqual((slider.get_attribute('aria-valuemin'), slider.get_attribute('aria-valuemax'),
                          slider.get_attribute('aria-valuenow')), ('1.00', '5.00', '4.50'))
        slider.focus()
        for _ in range(5):
            page.keyboard.press('Shift+ArrowLeft')
        self.assertEqual(number.inner_text(), '4.00')
        self.assertEqual(slider.get_attribute('aria-valuetext'), '4.00, Second Class Upper, a what-if')
        self.assertEqual(page.locator('.cc-kpi-class .ladder-class').inner_text(), 'Second Class Upper')
        self.assertIn('0.50 more would reach First Class.', page.locator('.cc-kpi-class .ladder-next').inner_text())
        self.assertTrue(page.locator('[data-cc-badge]').is_visible())
        self.assertTrue(page.locator('[data-cc-ghost]').is_visible())
        self.assertEqual(page.locator('[data-cc-tip]').inner_text(), 'What if · 4.00')
        page.keyboard.press('ArrowRight')
        self.assertEqual(number.inner_text(), '4.01')
        page.keyboard.press('Home')
        self.assertEqual((number.inner_text(), page.locator('.cc-kpi-class .ladder-class').inner_text()), ('1.00', 'Pass'))
        page.keyboard.press('End')
        self.assertEqual(number.inner_text(), '5.00')
        page.get_by_role('button', name='Reset to Actual (4.50)').click()
        self.assertEqual(number.inner_text(), '4.50')
        self.assertFalse(page.locator('[data-cc-badge]').is_visible())
        self.assertFalse(page.locator('[data-cc-ghost]').is_visible())
        self.assertEqual(page.locator('.cc-kpi-class .ladder-next').inner_text(), 'You are in the top class.')

    def test_clicking_dragging_and_the_wheel_move_the_handle(self):
        page = self.open(page_html())
        number = page.locator('[data-cc-cgpa]')
        track = page.locator('[data-cc-track]').bounding_box()
        y = track['y'] + track['height'] / 2
        page.mouse.click(track['x'] + track['width'] / 2, y)
        self.assertEqual(number.inner_text(), '3.00')  # the middle of 1.00 to 5.00
        page.mouse.move(track['x'] + track['width'] / 2, y)
        page.mouse.down()
        page.mouse.move(track['x'] + track['width'] * .75, y, steps=4)
        page.mouse.up()
        self.assertEqual(number.inner_text(), '4.00')
        page.mouse.wheel(0, -50)  # two notches up on a trackpad
        self.assertEqual(number.inner_text(), '4.02')
        self.assertTrue(page.get_by_role('slider').evaluate('e => e === document.activeElement'))

    def test_planner_works_out_the_semester_gpa_needed(self):
        page = self.open(page_html())
        page.get_by_role('button', name='Plan the grades you need').click()
        self.assertEqual(page.get_by_role('button', name='Plan the grades you need').get_attribute('aria-expanded'), 'true')
        self.assertEqual(page.locator('#cc-next-units').input_value(), '3')  # the open courses' credits
        page.fill('#cc-next-units', '18')
        page.get_by_role('button', name="Dean's List 4.25").click()
        self.assertEqual(page.get_by_role('button', name="Dean's List 4.25").get_attribute('aria-pressed'), 'true')
        result = page.locator('[data-cc-plan-result]')
        self.assertEqual(result.inner_text(), 'You need a semester GPA of 4.17 on 18 credits to reach 4.25.')  # (4.25 x 24 - 27) / 18
        page.fill('#cc-next-units', '1')
        page.get_by_role('button', name='Top Honors 4.75').click()
        self.assertIn('Not reachable this semester', result.inner_text())
        page.fill('#cc-target', '3.80')
        self.assertIn('no minimum', result.inner_text())  # 3.80 x 7 is below the 27 points already earned
        page.fill('#cc-target', '4.123456')
        self.assertEqual(result.inner_text(), 'Enter a target CGPA from 0 to 5.00.')  # more than four decimals is refused, not rounded
        page.fill('#cc-target', '4.75')
        page.get_by_role('button', name='Preview the goal on the scale').click()
        self.assertEqual(page.locator('[data-cc-cgpa]').inner_text(), '4.75')

    def test_what_if_slider_and_credits_project_the_cgpa(self):
        page = self.open(page_html())
        page.get_by_role('button', name='Plan the grades you need').click()
        page.get_by_role('button', name='What if? Try grades for this semester').click()
        self.assertFalse(page.locator('#cc-plan').is_visible())  # one panel at a time
        page.fill('#cc-sem-units', '3')
        page.locator('#cc-sem').fill('2')
        self.assertEqual(page.locator('[data-cc-sem-out]').inner_text(), '2.00')
        self.assertIn('Your CGPA would be 3.67.', page.locator('[data-cc-sem-result]').inner_text())  # (27 + 6) / 9
        self.assertEqual(page.locator('[data-cc-cgpa]').inner_text(), '3.67')
        page.get_by_role('button', name='What if? Try grades for this semester').click()
        self.assertEqual(page.locator('[data-cc-cgpa]').inner_text(), '4.50')  # closing goes back to the actual CGPA

    def test_without_javascript_the_ladder_and_task_forms_remain(self):
        page = self.open(page_html(('Synthetic task',)), script=False)
        self.assertEqual(page.get_by_role('slider').count(), 0)
        self.assertTrue(page.locator('.cc-kpi-class .ladder-track').is_visible())
        self.assertEqual(page.locator('.cc-kpi-class .ladder-next a').inner_text(), 'Plan to stay there')
        self.assertFalse(page.locator('#cc-plan').is_visible())
        self.assertTrue(page.get_by_role('button', name='Done: Synthetic task').is_visible())
        page.locator('.cc-add summary').click()
        self.assertTrue(page.get_by_role('textbox', name='New task for today').is_visible())

    def test_ticking_a_task_saves_it_and_updates_the_ring_and_xp_in_place(self):
        page = self.open(page_html(('Synthetic task', 'Second synthetic task')))
        page.get_by_role('button', name='Done: Synthetic task').click()
        page.wait_for_function("document.querySelector('[data-cc-ring]').getAttribute('aria-label').includes('2 of 5')")
        path, header, body = self.posts[-1]
        self.assertEqual((path, header), ('/tasks/0/toggle/', '1'))
        self.assertIn('synthetic-token', body)  # the form's CSRF token goes with it
        self.assertEqual(page.get_by_role('button', name='Done: Synthetic task').get_attribute('aria-pressed'), 'true')
        self.assertIn('is-done', page.locator('[data-key="study"]').get_attribute('class'))  # a ticked task is study
        self.assertEqual(page.locator('[data-cc-xp-text]').inner_text(), '210 XP')
        self.assertEqual(page.locator('.cc-xp-bar').get_attribute('aria-valuenow'), '55')
        self.assertEqual(page.locator('[data-cc-next]').inner_text(), '90 XP to Rising Star')
        page.get_by_role('button', name='Remove Synthetic task').click()
        page.wait_for_function("document.querySelectorAll('.cc-task').length === 1")
        self.assertEqual(page.locator('[data-cc-ring]').get_attribute('aria-label'), "Today's mission: 0 of 4 done")
        self.assertEqual(page.locator('[data-cc-xp-text]').inner_text(), '200 XP')
        self.assertTrue(page.get_by_role('button', name='Done: Second synthetic task').evaluate('e => e === document.activeElement'))

    def test_phones_have_no_sideways_scroll_and_the_text_is_readable_in_both_modes(self):
        for scheme in ('light', 'dark'):
            for width in (320, 1280):
                with self.subTest(scheme=scheme, width=width):
                    page = self.open(page_html(('Synthetic task',)), width=width, scheme=scheme)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                    page.get_by_role('button', name='Plan the grades you need').click()
                    for selector in ('.cc-number', '.cc-kpi-class .ladder-class', '.cc-units', '.cc-ticks li', '.cc-tiers li.is-top',
                                     '.cc-panel-title', '.cc-xp-pill', '.cc-check strong', '.cc-next', '.cc-mission-title'):
                        pair = foundation.FoundationBrowserTests.painted_colors(self, page.locator(selector).first)
                        self.assertGreaterEqual(redesign.contrast(pair), 4.5, (scheme, selector, pair))
                    solid = page.get_by_role('button', name='Plan the grades you need')
                    self.assertGreaterEqual(solid.bounding_box()['height'], 44)
                    self.assertEqual(page.locator('.cc-number').evaluate('e => getComputedStyle(e).fontFamily').split(',')[0].strip('"'), 'Fraunces')
                    self.assertTrue(page.evaluate("document.fonts.check('600 16px Fraunces')"))


    def test_the_streak_flame_flickers_grows_with_the_tier_and_rests_for_reduced_motion(self):
        html = page_html().replace('No streak yet', '23-day streak').replace(
            '<span aria-hidden="true">✨</span>', '<i class="streak-fire tier-3" aria-hidden="true"></i>')
        for motion in ('no-preference', 'reduce'):
            with self.subTest(motion=motion):
                context = self.browser.new_context(viewport={'width': 1280, 'height': 900}, reduced_motion=motion)
                self.addCleanup(context.close)
                context.route('http://localhost/**', lambda route: self.serve(route, html))
                page = context.new_page()
                page.goto('http://localhost/')
                page.wait_for_load_state('networkidle')
                fire = page.locator('.cc-streak .streak-fire')
                name = fire.evaluate("e => getComputedStyle(e, '::before').animationName")
                self.assertEqual(name, 'fire-flicker' if motion == 'no-preference' else 'none')
                self.assertEqual(fire.evaluate("e => getComputedStyle(e, '::before').backgroundColor"), 'rgb(239, 68, 68)')  # red at 20-29 days
                self.assertGreater(fire.bounding_box()['width'], 20)  # 1.55em of 16px: bigger than the first tier
                if motion == 'no-preference':
                    first = fire.evaluate("e => getComputedStyle(e, '::before').transform")
                    page.wait_for_timeout(300)
                    self.assertNotEqual(first, fire.evaluate("e => getComputedStyle(e, '::before').transform"))

    def serve(self, route, html):
        path = route.request.url.split('localhost', 1)[1].split('?')[0]
        match = re.fullmatch(r'/static/(student_web|accounts)/([a-z_-]+(?:/[a-z0-9_-]+)?\.(?:css|js|woff2|svg))', path)
        if match:
            file = redesign.STATIC_DIRS[match.group(1)] / match.group(2)
            kind = {**TYPES, '.svg': 'image/svg+xml'}[file.suffix]
            return route.fulfill(status=200 if file.is_file() else 404, content_type=kind, body=file.read_bytes() if file.is_file() else b'')
        return route.fulfill(status=200, content_type='text/html', body=html)


if __name__ == '__main__':
    unittest.main()
