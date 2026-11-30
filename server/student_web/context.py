import uuid
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

DISPLAY_COOKIE = 'ucc_display'
DISPLAY_CHOICES = ('system', 'light', 'dark')
# Essential-cookie notice (owner's choice): '1' once the student presses OK. Nothing else is stored.
COOKIE_NOTICE_COOKIE = 'ucc_cookie_ok'


def display_theme(request):
    """This browser's display choice; anything unexpected falls back to System."""
    value = request.COOKIES.get(DISPLAY_COOKIE)
    return value if value in DISPLAY_CHOICES else 'system'


def greeting():
    """Good morning / afternoon / evening, by the site's local time (Africa/Lagos)."""
    hour = timezone.localtime().hour
    return 'Good morning' if hour < 12 else 'Good afternoon' if hour < 17 else 'Good evening'


def ai_prefixes():
    """URL prefixes of the AI request and result pages, taken from the routes themselves."""
    sample = uuid.UUID(int=0)
    return tuple(reverse('student_web:' + name, args=[sample]).split(str(sample))[0]
                 for name in ('ai-request', 'ai-result'))


def navigation(request):
    enabled = getattr(settings, 'STUDENT_WEBSITE_ENABLED', False)
    authenticated = enabled and getattr(request, 'student_identity', None) is not None
    items = []
    if authenticated:
        search = reverse('student_web:material-search')
        # (route, label, side, icon, group). "label" is used in the phone drawer and the page title bar;
        # "side" is the shorter name in the desktop sidebar. Links without an icon are indented under
        # the link above them. A group caption is shown in the phone drawer above the first link of each group.
        for name, label, side, icon, group in (
            ('dashboard', 'Dashboard', 'Command Centre', 'home', ''),
            ('overview', 'GPA & CGPA', 'GPA & Planner', 'grades', 'Grades'),
            ('predictor', 'What-If Predictor', 'What-If Predictor', '', 'Grades'),
            ('planner', 'Target CGPA Planner', 'Target CGPA Planner', '', 'Grades'),
            ('course-list', 'Courses', 'Courses', 'courses', 'Records'),
            ('semester-list', 'Semesters', 'Semesters', '', 'Records'),
            ('assignment-list', 'Assignments', 'Assignments', '', 'Records'),
            ('timetable', 'Timetable', 'Timetable', 'plan', 'Planning'),
            ('study-plans', 'Study planner', 'Study planner', '', 'Planning'),
            ('mistakes', 'Mistake Bank', 'AI Study Hub', 'ai', 'AI Study Hub'),
            ('material-list', 'Materials', 'Materials', 'materials', 'AI Study Hub'),
            ('material-search', 'Search notes', 'Search notes', '', 'AI Study Hub'),
            ('settings', 'Settings', 'Settings', 'settings', 'Account'),
        ):
            url = reverse('student_web:' + name)
            active = request.path == url if name == 'dashboard' else request.path.startswith(url)
            if name == 'material-list':
                # AI requests and results belong to Study materials; note search has its own link.
                active = (active and not request.path.startswith(search)) or request.path.startswith(ai_prefixes())
            starts_group = bool(group) and (not items or items[-1]['group'] != group)
            items.append({'url': url, 'label': label, 'side': side, 'icon': icon, 'active': active,
                          'group': group, 'starts_group': starts_group})
    # Desktop sidebar: an area's own pages are listed under it only while the student is in that area.
    for index, item in enumerate(items):
        if item['icon']:
            item['shown'] = True
        else:
            head = max(i for i in range(index) if items[i]['icon'])
            end = next((i for i in range(head + 1, len(items)) if items[i]['icon']), len(items))
            item['shown'] = any(other['active'] for other in items[head:end])
    # The phone's bottom tab bar: four of the same links, with the same "current page" rule.
    by_label = {item['label']: item for item in items}
    tabbar = [{**by_label[label], 'tab': tab, 'icon': icon} for label, tab, icon in (
        ('Dashboard', 'Home', 'home'), ('GPA & CGPA', 'Grades', 'grades'),
        ('Materials', 'Study', 'study'), ('Study planner', 'Plan', 'plan')) if label in by_label]
    return {'website_enabled': enabled, 'workspace_authenticated': authenticated,
            'navigation': items, 'tabbar': tabbar,
            'page_section': next((item['label'] for item in items if item['active']), ''),
            'student_username': request.user.username if authenticated else '',
            'greeting': greeting() if authenticated else '',
            'display_theme': display_theme(request),
            'theme_options': (('system', 'System'), ('light', 'Light'), ('dark', 'Dark')) if authenticated else (),
            'cookie_notice': (enabled and getattr(settings, 'UCC_COOKIE_NOTICE', False) is True
                              and request.COOKIES.get(COOKIE_NOTICE_COOKIE) != '1')}
