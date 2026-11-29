"""UI1 browser regression tests on real templates, with no DB or real students.

Requires test-only Playwright. Use --screenshots-dir to retain synthetic visual evidence.
Native favicon loading uses a loopback-only static fixture with the existing CSP.
This is CSS/HTML evidence; real PostgreSQL workflow tests run separately in web_tests.
"""
import argparse
import json
import uuid
from importlib.metadata import version
import os
import re
from pathlib import Path
import sys
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / 'server'), str(REPO)]
from django.conf import settings

settings.configure(
    SECRET_KEY='synthetic-ui-rendering-only-not-a-runtime-key', DEBUG=False,
    INSTALLED_APPS=['django.contrib.auth', 'django.contrib.contenttypes',
                    'django.contrib.staticfiles', 'accounts', 'academics', 'student_web'],
    AUTH_USER_MODEL='accounts.Student', ROOT_URLCONF='config.web_urls',
    STATIC_URL='/static/', USE_TZ=True,
    DATABASES={'default': {'ENGINE': 'django.db.backends.dummy'}},
    TEMPLATES=[{'BACKEND': 'django.template.backends.django.DjangoTemplates',
                'APP_DIRS': True, 'OPTIONS': {'context_processors': []}}],
)
import django
django.setup()
from django.template.loader import render_to_string
from django.test import RequestFactory, override_settings
from django.urls import resolve
from student_web.context import navigation
from student_web.forms import SemesterFilter, CourseFilter, CourseForm
from accounts.forms import BoundedAuthenticationForm
from playwright.sync_api import sync_playwright, Error as PlaywrightError
from types import SimpleNamespace


def fixture_html(public=False, scene=None, theme=None):
    """Real navigation context and templates, explicitly empty synthetic workspace."""
    request = RequestFactory().get('/accounts/login/' if public else '/')
    if theme:
        request.COOKIES['ucc_display'] = theme
    request.resolver_match = resolve(request.path)
    request.student_identity = object()
    request.user = SimpleNamespace(username='Synthetic UI fixture')
    # Only enable the existing context function while constructing the static fixture.
    with override_settings(STUDENT_WEBSITE_ENABLED=True):
        context = navigation(request)
    context.update(request=request, csrf_token='synthetic-render-only', messages=[],
                   summary={'gpa': None, 'units': 0, 'graded': 0, 'ungraded': 0,
                            'semesters': [], 'warnings': []},
                   semesters=[], courses=[], totals={}, upcoming=[],
                   selector=SemesterFilter(semesters=[]), current_selected=False)
    template = 'student_web/dashboard.html'
    if public:
        context.update(workspace_authenticated=False, title='Login', submit='Login',
                       form=BoundedAuthenticationForm())
        template = 'accounts/form.html'
    if scene in ('courses', 'errors'):
        semester = SimpleNamespace(pk=uuid.UUID(int=1), label='Synthetic test semester')
        course = SimpleNamespace(pk=uuid.UUID(int=2), original_code='SYN-101', normalized_code='SYN-101',
                                 name='Synthetic course for responsive testing', semester=semester,
                                 credit_units='3.0000', actual_grade=None)
        if scene == 'courses':
            template = 'student_web/courses.html'
            context.update(page=SimpleNamespace(items=[course], number=1, pages=1, total=1,
                                                has_previous=False, has_next=False),
                           filter=CourseFilter(semesters=[semester]))
        else:
            template = 'student_web/edit.html'
            form = CourseForm(data={'name': '', 'original_code': 'SYN-101', 'credit_units': '0',
                                    'semester_id': str(semester.pk), 'actual_grade': ''}, semesters=[semester])
            form.is_valid()
            context.update(kind='course', form=form, cancel_url='/courses/')
    html = render_to_string(template, context)
    asset = REPO / 'server/student_web/static/student_web'
    # Inline unchanged entry assets for static browser inspection; no external requests.
    html = html.replace('<link rel="stylesheet" href="/static/student_web/site.css">',
                        '<style>' + (asset / 'site.css').read_text() + '</style>')
    html = html.replace('<link rel="stylesheet" href="/static/student_web/dashboard.css">',
                        '<style>' + (REPO / 'server/student_web/static/student_web/dashboard.css').read_text() + '</style>')
    html = html.replace('<link rel="stylesheet" href="/static/accounts/auth.css">',
                        '<style>' + (REPO / 'server/accounts/static/accounts/auth.css').read_text() + '</style>')
    dark = (asset / 'theme-dark.css').read_text()
    html = re.sub(r'<link rel="stylesheet" href="/static/student_web/theme-dark.css" media="([^"]*)">',
                  lambda match: '<style media="' + match.group(1) + '">' + dark + '</style>', html)
    return html.replace('<script defer src="/static/student_web/site.js"></script>',
                        '<script>' + (asset / 'site.js').read_text() + '</script>')


class FoundationBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = sync_playwright().start()
        executable = os.environ.get('UCC_CHROMIUM_EXECUTABLE')
        cls.browser = cls.driver.chromium.launch(headless=True, executable_path=executable,
                                                args=['--disable-background-networking'])
        print('Browser:', cls.browser.version, 'Django:', django.get_version(), 'Playwright:', version('playwright'))
        if SCREENSHOTS:
            (SCREENSHOTS / 'browser-metadata.json').write_text(json.dumps({
                'browser': cls.browser.version, 'executable': executable or 'Playwright-managed Chromium',
                'django': django.get_version(), 'playwright': version('playwright'),
                'fixture': 'synthetic static templates, no live database',
            }, indent=2) + '\n')
        cls.html = fixture_html()
        cls.public = fixture_html(public=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.driver.stop()

    def page(self, width, height, public=False, javascript=True, text_percent=100, scene=None, theme=None):
        context = self.browser.new_context(viewport={'width': width, 'height': height},
                                           java_script_enabled=javascript)
        self.addCleanup(context.close)
        context.set_default_timeout(3000)
        page = context.new_page()
        if theme:
            html = fixture_html(public=public, scene=scene, theme=theme)
        else:
            html = fixture_html(scene=scene) if scene else (self.public if public else self.html)
        html = html.replace("</head>", f"<style>html {{font-size:{text_percent}%}}</style></head>")
        page.set_content(html)
        return page

    def test_brand_icons_decode_without_javascript_from_same_origin(self):
        import mimetypes
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from urllib.parse import urlsplit
        from django.contrib.staticfiles import finders
        from accounts.middleware import CONTENT_SECURITY_POLICY

        assets = ('favicon.svg', 'favicon.ico', 'apple-touch-icon.png')
        images = ''.join(f'<img data-brand-fixture="{name}" alt="Synthetic icon decoding fixture" '
                         f'src="/static/accounts/brand/{name}">' for name in assets)
        pages = {}
        for public in (False, True):
            html = render_to_string('accounts/message.html', {
                'website_enabled': True, 'workspace_authenticated': not public,
                'navigation': [], 'message': 'Synthetic icon fixture.', 'csrf_token': 'synthetic',
            })
            pages[f'/synthetic-{public}/'] = html.replace('</body>', images + '</body>').encode()

        served = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                path = urlsplit(self.path).path
                body, mime, status = b'', 'text/plain', 404
                if path in pages:
                    body, mime, status = pages[path], 'text/html; charset=utf-8', 200
                elif path.startswith('/static/'):
                    local = finders.find(path[len('/static/'):])
                    if local:
                        body, mime, status = Path(local).read_bytes(), mimetypes.guess_type(local)[0], 200
                served.append((path, status, mime, len(body)))
                self.send_response(status)
                self.send_header('Content-Type', mime or 'application/octet-stream')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Content-Security-Policy', CONTENT_SECURITY_POLICY)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass  # Synthetic local fixture; do not add URL/header logging.

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            origin = f'http://127.0.0.1:{server.server_port}'
            for public in (False, True):
                with self.subTest(public=public):
                    context = self.browser.new_context(viewport={'width': 390, 'height': 900},
                                                       java_script_enabled=False)
                    self.addCleanup(context.close)
                    outside = []

                    # Chromium/Playwright interception special-cases favicon.ico. Use
                    # genuine loopback HTTP with the real same-origin CSP, not Fetch routing.
                    context.on('request', lambda request, observed=outside:
                               observed.append(request.url) if not request.url.startswith(origin + '/') else None)
                    page = context.new_page()
                    response = page.goto(f'{origin}/synthetic-{public}/', wait_until='networkidle')
                    self.assertEqual(response.headers['content-security-policy'], CONTENT_SECURITY_POLICY)
                    links = page.locator('head link[rel="icon"], head link[rel="apple-touch-icon"]')
                    self.assertEqual(links.count(), 3)
                    for i in range(links.count()):
                        self.assertTrue(links.nth(i).get_attribute('href').startswith('/static/accounts/brand/'))
                    for name in assets:
                        image = page.locator(f'img[data-brand-fixture="{name}"]')
                        state = image.evaluate('(image) => ({complete:image.complete, width:image.naturalWidth, height:image.naturalHeight})')
                        self.assertTrue(state['complete'] and state['width'] > 0 and state['height'] > 0,
                                        json.dumps({'asset': name, 'image': state, 'served': served}))
                    self.assertEqual(outside, [])
                    context.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_branded_email_reflows_and_needs_no_external_assets(self):
        from accounts.email_content import branded_html

        body = ('Your University Command Center sign-up code is 012345\n\n'
                'It works for 1 minute. Enter it on the page that opened after you registered.\n\n'
                'Ignore this email if you did not request it.')
        original = branded_html(body, code='012345', action_url='https://ucc.example.invalid/accounts/verify/code/')
        self.assertIsNotNone(original)
        for width, scale in ((320, 100), (320, 200), (390, 100), (390, 200), (1280, 100)):
            with self.subTest(width=width, text_percent=scale):
                context = self.browser.new_context(viewport={'width': width, 'height': 1000},
                                                   java_script_enabled=False)
                self.addCleanup(context.close)
                requests = []
                context.route('**/*', lambda route: (requests.append(route.request.url), route.abort()))
                page = context.new_page()
                html = original.replace('</head>',
                    f'<style>body {{font-size:{16 * scale / 100}px !important;}}</style></head>')
                page.set_content(html)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                self.assertIn('012345', page.locator('body').inner_text())
                self.assertIn('It works for 1 minute.', page.locator('body').inner_text())
                self.assertEqual(requests, [])
                self.assertEqual(page.locator('img,script,iframe,form').count(), 0)
                if SCREENSHOTS and (width, scale) in ((390, 100), (320, 200)):
                    page.screenshot(path=str(SCREENSHOTS / f'otp-email-{width}-text-{scale}.png'), full_page=True)

    def test_reflow_and_shared_auth_shell(self):
        for width, height in [(320, 800), (360, 800), (390, 844), (768, 1024),
                              (820, 1180), (1024, 768), (1280, 500), (1440, 900)]:
            for public in (False, True):
                with self.subTest(width=width, public=public):
                    page = self.page(width, height, public)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                    if not public:
                        self.assertEqual(page.locator('.sidebar').is_visible(), width >= 1024)
                        self.assertEqual(page.locator('.mobile-nav').is_visible(), width < 1024)
                    self.assertEqual(page.locator('h1').count(), 1)
                    if SCREENSHOTS and width in (360, 1440):
                        page.screenshot(path=str(SCREENSHOTS / f'{"login" if public else "workspace"}-{width}.png'), full_page=True)
                    page.close()

    def test_short_desktop_tab_focus_and_text_resize(self):
        for scale in (100, 200):
            with self.subTest(text_percent=scale):
                page = self.page(1280, 500, javascript=False, text_percent=scale)
                # Real Tab navigation must expose every sidebar action, including Logout.
                expected = page.locator('.sidebar a, .sidebar button').count()
                seen = 0
                for _ in range(expected + 3):
                    page.keyboard.press('Tab')
                    focused = page.evaluate('''() => {
                        const e=document.activeElement;
                        if(!e.closest('.sidebar')) return null;
                        const r=e.getBoundingClientRect(), s=getComputedStyle(e);
                        return {top:r.top,bottom:r.bottom,left:r.left,right:r.right,
                                sidebarRight:e.closest('.sidebar').getBoundingClientRect().right,
                                outline:s.outlineStyle,width:parseFloat(s.outlineWidth),
                                offset:parseFloat(s.outlineOffset)};
                    }''')
                    if focused:
                        seen += 1
                        ring = focused['width'] + focused['offset']
                        self.assertGreaterEqual(focused['top'] - ring, 0)
                        self.assertLessEqual(focused['bottom'] + ring, 500)
                        self.assertGreaterEqual(focused['left'] - ring, 0)
                        self.assertLessEqual(focused['right'] + ring, focused['sidebarRight'] - 1)
                        self.assertEqual(focused['outline'], 'solid')
                        self.assertGreaterEqual(focused['width'], 3)
                        if page.locator('.sidebar .logout-button').evaluate('(e)=>e===document.activeElement'):
                            break
                self.assertEqual(seen, expected)
                self.assertGreater(page.locator('.sidebar').evaluate('(e)=>e.scrollTop'), 0)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 1280)
                if SCREENSHOTS:
                    page.screenshot(path=str(SCREENSHOTS / f'focus-1280x500-text-{scale}.png'))

    def test_native_mobile_disclosure_and_skip_link_without_javascript(self):
        page = self.page(360, 800, javascript=False)
        page.keyboard.press('Tab')
        self.assertEqual(page.locator(':focus').inner_text(), 'Skip to main content')
        page.keyboard.press('Enter')
        self.assertEqual(page.locator(':focus').get_attribute('id'), 'main-content')
        # Reload fixture to test native disclosure from its initial collapsed state.
        page = self.page(360, 800, javascript=False)
        page.keyboard.press('Tab')
        page.keyboard.press('Tab')
        self.assertEqual(page.locator(':focus').evaluate('(e)=>e.tagName'), 'SUMMARY')
        self.assertFalse(page.locator('.mobile-nav nav').is_visible())
        page.keyboard.press('Enter')
        self.assertTrue(page.locator('.mobile-nav nav').is_visible())
        page.keyboard.press('Tab')
        self.assertEqual(page.locator(':focus').inner_text(), 'Dashboard')
        routes = page.locator('.mobile-nav nav a').count()
        self.assertGreaterEqual(routes, 9)
        for _ in range(routes):  # the remaining routes, then the POST Logout button
            page.keyboard.press('Tab')
            self.assertTrue(page.locator(':focus').evaluate('(e)=>!!e.closest(".mobile-nav nav")'))
        self.assertEqual(page.locator(':focus').inner_text(), 'Logout')
        # Native close restores hidden content's exclusion from keyboard navigation.
        page.locator('summary').focus()
        page.keyboard.press('Enter')
        page.keyboard.press('Tab')
        self.assertFalse(page.locator(':focus').evaluate('(e)=>!!e.closest(".mobile-nav nav")'))

    def test_long_identity_reflows_on_phone_and_resized_desktop(self):
        for width, scale in ((320, 100), (1280, 200)):
            page = self.page(width, 800, text_percent=scale)
            page.set_content(self.html.replace('Synthetic UI fixture', 'Synthetic-Student-Long-Name-1234')
                             .replace('</head>', f'<style>html {{font-size:{scale}%}}</style></head>'))
            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)

    def painted_colors(self, locator, foreground='color'):
        return locator.evaluate(r"""(e, foreground) => {
            const parse = value => {
                const m=value.match(/^rgba?\(([^)]+)\)$/);
                if(!m) throw Error('Unsupported color: '+value);
                const c=m[1].split(',').map(Number); if(c.length===3)c.push(1);
                return c;
            };
            const blend=(front, back)=>front.slice(0,3).map((v,i)=>v*front[3]+back[i]*(1-front[3]));
            let background=[255,255,255];
            // An opaque descendant hides ancestor gradients, but not ancestor opacity.
            for(let n=e;n;n=n.parentElement){
                if(getComputedStyle(n).opacity!=='1')throw Error('Unsupported compositing effect');
            }
            const ancestors=[];
            for(let n=e;n;n=n.parentElement){
                const s=getComputedStyle(n);
                ancestors.unshift(n);
                if(s.backgroundImage!=='none')throw Error('Unsupported compositing effect');
                if(parse(s.backgroundColor)[3]===1)break;
            }
            for(const n of ancestors){
                const s=getComputedStyle(n);
                if(s.backgroundImage!=='none'||s.opacity!=='1')throw Error('Unsupported compositing effect');
                background=blend(parse(s.backgroundColor),background);
            }
            const ink=blend(parse(getComputedStyle(e)[foreground]),background);
            return [ink,background].map(c=>'rgb('+c.join(',')+')');
        }""", foreground)

    def test_rendered_shell_contrast_in_default_hover_and_focus_states(self):
        def luminance(value):
            if value.startswith('#'):
                channels = [int(value[i:i+2], 16) / 255 for i in (1, 3, 5)]
            else:
                channels = [float(n) / 255 for n in re.findall(r'[\d.]+', value)[:3]]
            linear = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in channels]
            return sum(c * weight for c, weight in zip(linear, (.2126, .7152, .0722)))

        def contrast(a, b):
            low, high = sorted((luminance(a), luminance(b)))
            return (high + .05) / (low + .05)

        page = self.page(1440, 900)
        for selector in ('body', '.nav-link.active', '.button:not(.secondary)', '.button.secondary'):
            with self.subTest(selector=selector):
                colors = self.painted_colors(page.locator(selector).first)
                self.assertGreaterEqual(contrast(*colors), 4.5)
        # Unselected navigation has a transparent background; resolve the sidebar beneath it.
        self.assertGreaterEqual(contrast(*self.painted_colors(page.locator('.nav-link').nth(1))), 4.5)
        for selector in ('.nav-link', '.button:not(.secondary)', '.button.secondary'):
            page.locator(selector).first.hover()
            colors = self.painted_colors(page.locator(selector).first)
            self.assertGreaterEqual(contrast(*colors), 4.5)
        page.locator('.nav-link.active').hover()
        self.assertIn('underline', page.locator('.nav-link.active').evaluate('(e)=>getComputedStyle(e).textDecorationLine'))
        focus = page.locator('html').evaluate('(e)=>getComputedStyle(e).getPropertyValue("--color-focus").trim()')
        for selector in ('body', '.sidebar', '.nav-link.active'):
            background = self.painted_colors(page.locator(selector))[1]
            self.assertGreaterEqual(contrast(focus, background), 3)
        page = self.page(360, 800, public=True)
        colors = self.painted_colors(page.locator('input[name=username]'), 'borderTopColor')
        self.assertGreaterEqual(contrast(*colors), 3)

    def test_contrast_composites_alpha_and_rejects_unsupported_effects(self):
        page = self.page(1280, 800)
        page.set_content('<body style="background:rgb(100,100,100)"><div style="background:transparent">'
                         '<span style="color:rgba(0,0,0,.5)">Synthetic contrast probe</span></div></body>')
        self.assertEqual(self.painted_colors(page.locator('span')), ['rgb(50,50,50)', 'rgb(100,100,100)'])
        page.locator('span').evaluate('(e)=>e.style.backgroundImage="linear-gradient(black,white)"')
        with self.assertRaises(PlaywrightError):
            self.painted_colors(page.locator('span'))

    def test_dashboard_heading_remains_readable_at_text_zoom(self):
        for width in (1280, 1440):
            for scale in (150, 200):
                with self.subTest(width=width, text_percent=scale):
                    page = self.page(width, 900, text_percent=scale)
                    metrics = page.locator('.dashboard-heading').evaluate("""e => {
                        const h=e.querySelector('h1'), r=h.getBoundingClientRect();
                        const a=e.querySelector('.action-row').getBoundingClientRect();
                        return {width:r.width, parent:e.clientWidth, height:r.height,
                                line:parseFloat(getComputedStyle(h).lineHeight),
                                headingBottom:r.bottom, actionsTop:a.top};
                    }""")
                    # A wide heading and at most three lines, not a narrow seven-line column.
                    self.assertGreaterEqual(metrics['width'], metrics['parent'] * .7)
                    self.assertLessEqual(metrics['height'], metrics['line'] * 3 + 1)
                    self.assertGreaterEqual(metrics['actionsTop'], metrics['headingBottom'])
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                    for button in page.locator('.dashboard-heading .button').all():
                        r = button.bounding_box()
                        self.assertGreaterEqual(r['x'], 0)
                        self.assertLessEqual(r['x'] + r['width'], width)
                    if SCREENSHOTS:
                        page.screenshot(path=str(SCREENSHOTS / f'heading-{width}-text-{scale}.png'))

    def test_populated_table_and_invalid_form_reflow(self):
        for width in (320, 768, 1280):
            for scene in ('courses', 'errors'):
                with self.subTest(width=width, scene=scene):
                    page = self.page(width, 800, scene=scene)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                    if scene == 'courses':
                        region = page.get_by_role('region', name='Your course records')
                        region.focus()
                        self.assertTrue(region.evaluate('(e)=>e===document.activeElement'))
                        self.assertEqual(page.get_by_role('link', name='Edit SYN-101').count(), 1)
                        if width == 320:
                            # Owner's choice (mobile no-scroll): phones show each course as a stacked card,
                            # so the region no longer scrolls sideways; it stays focusable.
                            self.assertLessEqual(region.evaluate('(e)=>e.scrollWidth'), region.evaluate('(e)=>e.clientWidth'))
                    else:
                        summary = page.locator('#error-summary')
                        self.assertTrue(summary.evaluate('(e)=>e===document.activeElement'))
                        for link in summary.locator('a[href^="#"]').all():
                            self.assertTrue(page.locator(link.get_attribute('href')).is_visible())
                        self.assertTrue(page.locator('[name=name]').is_visible())
                    if SCREENSHOTS and width == 320:
                        page.screenshot(path=str(SCREENSHOTS / f'{scene}-320.png'), full_page=True)

    def test_reduced_motion_overrides_an_actual_motion_probe(self):
        page = self.page(1280, 800)
        # Test-only motion proves the preference rule, even while app CSS has no animation.
        html = self.html.replace('<style>', '<style>#motion-probe {transition:transform 1s;scroll-behavior:smooth}</style><style>', 1)
        html = html.replace('</body>', '<div id="motion-probe">Synthetic motion probe</div></body>')
        page.set_content(html)
        probe = page.locator('#motion-probe')
        page.emulate_media(reduced_motion='no-preference')
        self.assertEqual(probe.evaluate('(e)=>getComputedStyle(e).transitionDuration'), '1s')
        self.assertEqual(probe.evaluate('(e)=>getComputedStyle(e).scrollBehavior'), 'smooth')
        page.emulate_media(reduced_motion='reduce')
        self.assertEqual(probe.evaluate('(e)=>getComputedStyle(e).transitionDuration'), '0s')
        self.assertEqual(probe.evaluate('(e)=>getComputedStyle(e).scrollBehavior'), 'auto')

    def test_forced_colors_focus_and_system_theme_scope(self):
        page = self.page(1280, 500)
        page.emulate_media(color_scheme='dark', reduced_motion='reduce')
        # Display mode System (the default) follows the device; Light/Dark are tested separately.
        self.assertEqual(page.locator('html').evaluate('(e)=>getComputedStyle(e).colorScheme'), 'dark')
        page.emulate_media(forced_colors='active')
        page.keyboard.press('Tab')
        page.keyboard.press('Tab')
        self.assertEqual(page.locator(':focus').evaluate('(e)=>getComputedStyle(e).outlineStyle'), 'solid')
        # Forced-colors is browser-owned and may itself override color-scheme.
        self.assertEqual(page.locator('body').evaluate('(e)=>getComputedStyle(e).transitionDuration'), '0s')

    def low_contrast_text(self, page):
        """Every visible text element: painted colour against everything painted behind it."""
        return page.evaluate(r"""() => {
            const parse = value => { const m = value.match(/^rgba?\(([^)]+)\)$/);
                const c = m[1].split(',').map(Number); if (c.length === 3) c.push(1); return c; };
            const blend = (front, back) => front.slice(0, 3).map((v, i) => v * front[3] + back[i] * (1 - front[3]));
            const lum = c => c.map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; })
                .reduce((sum, v, i) => sum + v * [.2126, .7152, .0722][i], 0);
            const ratio = (a, b) => { const [lo, hi] = [lum(a), lum(b)].sort((x, y) => x - y); return (hi + .05) / (lo + .05); };
            const failures = [];
            for (const e of document.querySelectorAll('body *')) {
                const own = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
                const box = e.getBoundingClientRect();
                const style = getComputedStyle(e);
                if (!own || !box.width || !box.height || style.visibility === 'hidden' || e.closest('.sr-only')) continue;
                const chain = [];
                for (let n = e; n; n = n.parentElement) { chain.unshift(n); if (parse(getComputedStyle(n).backgroundColor)[3] === 1) break; }
                let back = [255, 255, 255];
                for (const n of chain) back = blend(parse(getComputedStyle(n).backgroundColor), back);
                const ink = blend(parse(style.color), back);
                const size = parseFloat(style.fontSize), bold = parseInt(style.fontWeight) >= 700;
                const needed = size >= 24 || (bold && size >= 18.66) ? 3 : 4.5;
                const value = ratio(ink, back);
                if (value < needed) failures.push(e.tagName + '.' + e.className + ' "' + e.textContent.trim().slice(0, 30) + '" ' + value.toFixed(2));
            }
            return failures;
        }""")

    def test_dark_mode_text_meets_contrast_on_every_page_type(self):
        for public, scene in ((False, None), (False, 'courses'), (False, 'errors'), (True, None)):
            with self.subTest(public=public, scene=scene):
                page = self.page(1440, 900, public=public, scene=scene, theme='dark')
                self.assertEqual(page.locator('html').evaluate('(e)=>getComputedStyle(e).colorScheme'), 'dark')
                self.assertEqual(self.low_contrast_text(page), [])

    def test_dark_mode_controls_meet_contrast_in_default_and_hover_states(self):
        def contrast(colors):
            values = [[float(n) for n in re.findall(r'[\d.]+', c)[:3]] for c in colors]
            lum = [sum((v / 255 / 12.92 if v / 255 <= .04045 else ((v / 255 + .055) / 1.055) ** 2.4) * w
                       for v, w in zip(c, (.2126, .7152, .0722))) for c in values]
            low, high = sorted(lum)
            return (high + .05) / (low + .05)

        page = self.page(1440, 900, theme='dark')
        for selector in ('.nav-link.active', '.button:not(.secondary)', '.button.secondary', '.nav-link'):
            with self.subTest(selector=selector):
                self.assertGreaterEqual(contrast(self.painted_colors(page.locator(selector).first)), 4.5)
                page.locator(selector).first.hover()
                self.assertGreaterEqual(contrast(self.painted_colors(page.locator(selector).first)), 4.5)

    def test_light_choice_stays_light_and_system_follows_the_device(self):
        light = self.page(1280, 500, theme='light')
        light.emulate_media(color_scheme='dark')
        self.assertEqual(light.locator('html').evaluate('(e)=>getComputedStyle(e).colorScheme'), 'light')
        system = self.page(1280, 500, theme='system')
        system.emulate_media(color_scheme='light')
        self.assertEqual(system.locator('html').evaluate('(e)=>getComputedStyle(e).colorScheme'), 'light')
        system.emulate_media(color_scheme='dark')
        self.assertEqual(system.locator('html').evaluate('(e)=>getComputedStyle(e).colorScheme'), 'dark')

    def test_empty_pagination_placeholders_take_no_space_on_phones(self):
        page = self.page(360, 800, scene='courses')
        placeholders = page.locator('.pagination > span:empty')
        self.assertEqual(placeholders.count(), 2)
        for index in range(2):
            self.assertEqual(placeholders.nth(index).evaluate('(e)=>getComputedStyle(e).display'), 'none')
        wide = self.page(1280, 800, scene='courses')
        self.assertEqual(wide.locator('.pagination > span:empty').first.evaluate('(e)=>getComputedStyle(e).display'), 'block')

    def test_common_wider_phones_also_stack_pagination(self):
        for width in (393, 412, 430, 480):
            with self.subTest(width=width):
                page = self.page(width, 800, scene='courses')
                self.assertEqual(page.locator('.pagination').evaluate('(e)=>getComputedStyle(e).flexDirection'), 'column')
                self.assertEqual(page.locator('.pagination > span:empty').first.evaluate(
                    '(e)=>getComputedStyle(e).display'), 'none')
        tablet = self.page(481, 800, scene='courses')
        self.assertEqual(tablet.locator('.pagination').evaluate('(e)=>getComputedStyle(e).flexDirection'), 'row')

    def test_printing_stays_light_in_dark_mode(self):
        page = self.page(1280, 500, theme='dark')
        page.emulate_media(media='print')
        self.assertEqual(page.locator('html').evaluate('(e)=>getComputedStyle(e).colorScheme'), 'light')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screenshots-dir', type=Path)
    args, remaining = parser.parse_known_args()
    SCREENSHOTS = args.screenshots_dir
    if SCREENSHOTS:
        SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    unittest.main(argv=[sys.argv[0], *remaining])
