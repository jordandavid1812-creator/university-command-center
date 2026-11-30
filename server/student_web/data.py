"""Adapt PostgreSQL records to the established pure academic engine."""
from datetime import date, time, timedelta
from decimal import Decimal
from academic_logic import academic_summary
from grading_policy import SCALES
from academics.models import WEEKDAYS
from academics.queries import WEEK_DAYS, WEEK_LIMIT, academic_snapshot, dashboard_reads, standing_snapshot


def snapshot(identity, today=None):
    """Records for the analysis pages. Given today (the dashboard), the same verified read also
    returns assignment totals, upcoming work and the greeting name, in one transaction."""
    if today is None:
        return workspace(*academic_snapshot(identity))
    (semesters, courses, totals, upcoming, greeting_name, ai_panel, due, classes, study, tasks,
     scale, bands, studied, started) = dashboard_reads(identity, today)
    return {**workspace(semesters, courses, scale), 'band_values': bands, 'totals': totals, 'upcoming': upcoming, 'greeting_name': greeting_name,
            'ai_panel': ai_panel, 'week': due_this_week(due, today), 'today_classes': classes, 'show_today_classes': True,
            'today_study': study, 'daily_tasks': tasks,
            'getting_started': getting_started(semesters, courses, totals, started, ai_panel),
            'streak': study_streak(studied, today), 'study_day_count': len(studied),
            'has_materials': bool(started.get('materials'))}


STREAK_TIERS = 5


def study_streak(days, today):
    """The study streak from the Lagos calendar days with study activity (last 60 days). The streak
    counts back from today, or from yesterday while today is still open ("keep it going"). Also the
    best run in the window and the last seven days for the dashboard dots."""
    from datetime import timedelta
    days = {day for day in days if day <= today}
    end = today if today in days else today - timedelta(days=1)
    current = 0
    while end - timedelta(days=current) in days:
        current += 1
    best = run = 0
    for offset in range(60, -1, -1):
        run = run + 1 if today - timedelta(days=offset) in days else 0
        best = max(best, run)
    week = [{'date': today - timedelta(days=offset), 'active': today - timedelta(days=offset) in days,
             'label': f"{today - timedelta(days=offset):%a}"[:2], 'today': offset == 0} for offset in range(6, -1, -1)]
    # The last four weeks for the dashboard heatmap: 28 days, oldest first, in rows of seven.
    month = [{'date': today - timedelta(days=offset), 'active': today - timedelta(days=offset) in days,
              'today': offset == 0} for offset in range(27, -1, -1)]
    # The flame grows hotter every 10 days of the current streak (owner's choice): tier 1 for days 1-9,
    # 2 for 10-19, 3 for 20-29, 4 for 30-39 and 5 from 40 days. 0 when there is no streak.
    return {'current': current, 'best': best, 'today_done': today in days, 'week': week,
            'tier': min(STREAK_TIERS, current // 10 + 1) if current else 0,
            'active_week': sum(day['active'] for day in week), 'any': bool(days),
            'month': [month[row:row + 7] for row in range(0, 28, 7)], 'active_month': sum(day['active'] for day in month)}


def getting_started(semesters, courses, totals, started, ai_panel):
    """The dashboard's "Get started" checklist for new students: six first steps, each done or not,
    from records the dashboard already read. It disappears once every step is done."""
    steps = [
        ('semester', 'Create your first semester', 'Group your courses by semester.', bool(semesters),
         'student_web:semester-create', 'Create semester'),
        ('course', 'Add a course with its grade', 'Your GPA and CGPA appear straight away.',
         any(course.actual_grade for course in courses), 'student_web:course-create', 'Add course'),
        ('assignment', 'Add an assignment', 'Never miss a deadline: it shows in "Due this week".',
         bool(totals.get('total')), 'student_web:assignment-create', 'Add assignment'),
        ('timetable', 'Add your timetable', "See today's classes here every day.", started['classes'],
         'student_web:session-create', 'Add a class'),
        ('notes', 'Upload your lecture notes', 'PDF or text, up to the size shown on the upload page.',
         started['materials'], 'student_web:material-upload', 'Upload notes'),
        ('ai', 'Make a quiz or flashcards', 'Open a file in Study materials, then choose Study tools.',
         bool(ai_panel.get('recent')), 'student_web:material-list', 'Open study materials'),
    ]
    # A button is offered only when it can work: a course needs a semester; assignments, classes and
    # notes need a course; study tools need an uploaded file. Otherwise the step says what comes first.
    blocked = {'course': None if semesters else 'Create a semester first.',
               'assignment': None if courses else 'Add a course first.',
               'timetable': None if courses else 'Add a course first.',
               'notes': None if courses else 'Add a course first.',
               'ai': None if started['materials'] else 'Upload your notes first.'}
    rows = [{'key': key, 'title': title, 'hint': blocked.get(key) or hint, 'done': done, 'url': url, 'action': action,
             'blocked': bool(blocked.get(key)) and not done}
            for key, title, hint, done, url, action in steps]
    done = sum(row['done'] for row in rows)
    # The next step is the first one that is not done and can be done now.
    upcoming = next((row['key'] for row in rows if not row['done'] and not row['blocked']), None)
    return {'steps': rows, 'done': done, 'total': len(rows), 'percent': round(100 * done / len(rows)),
            'complete': done == len(rows), 'next': upcoming}


def plan_days(plan, topics, today):
    """Each planned day (earliest topic or today, up to the day before the exam) with its topics,
    plus progress and the revision days. Unfinished topics on past days are overdue. An empty
    revision day is shown once, as a revision day, not also as an empty study day."""
    from datetime import timedelta
    from .study_plan import review_dates
    first = min([today] + [topic.planned_date for topic in topics])
    last = max([plan.exam_date - timedelta(days=1)] + [topic.planned_date for topic in topics])
    review = review_dates(today, plan.exam_date, plan.review_days)
    by_day = {}
    for topic in topics:
        by_day.setdefault(topic.planned_date, []).append({'topic': topic, 'overdue': not topic.done and topic.planned_date < today})
    days = []
    day = first
    while day <= last:
        if day in by_day or (day >= today and day not in review):
            days.append({'date': day, 'topics': by_day.get(day, []), 'is_today': day == today, 'past': day < today})
        day += timedelta(days=1)
    done = sum(topic.done for topic in topics)
    return {'days': days, 'done': done, 'total': len(topics),
            'percent': round(100 * done / len(topics)) if topics else 0,
            'overdue': sum(1 for topic in topics if not topic.done and topic.planned_date < today),
            'days_left': (plan.exam_date - today).days,
            'review': [day for day in review if day not in by_day]}


def timetable_days(classes):
    """Monday to Sunday, each with its classes in time order. A class that starts before the
    previous one on the same day has ended is marked as a clash (shown as a warning only)."""
    days = [{'weekday': number, 'name': name, 'classes': []} for number, name in WEEKDAYS]
    for item in classes:
        days[item.weekday]['classes'].append({'item': item, 'clash': False})
    clashes = 0
    for day in days:
        latest_end = None
        for row in day['classes']:
            if latest_end is not None and row['item'].start_time < latest_end:
                row['clash'] = True
                clashes += 1
            latest_end = max(latest_end, row['item'].end_time) if latest_end else row['item'].end_time
    return days, clashes


DAY_START, DAY_END = time(8), time(18)  # the day view's usual window; classes outside it widen it
FREE_WINDOW_MINUTES = 60  # a gap this long or longer is offered as a free study window


def duration_text(minutes):
    """1 h 30 min, 2 h or 45 min."""
    hours, rest = divmod(int(minutes), 60)
    return ' '.join(part for part in (f'{hours} h' if hours else '', f'{rest} min' if rest else '') if part)


def day_timeline(classes):
    """One day's classes in time order with the free gaps between them (owner's choice): a gap of at
    least an hour inside 08:00-18:00 (wider when a class is earlier or later) is a free study window.
    Overlapping classes are marked, as in the week grid. Display only: nothing is stored."""
    from datetime import datetime as moment
    minutes = lambda start, end: (moment.combine(date.min, end) - moment.combine(date.min, start)).seconds // 60
    rows = sorted(classes, key=lambda item: (item.start_time, item.end_time))
    start = min([DAY_START] + [item.start_time for item in rows])
    end = max([DAY_END] + [item.end_time for item in rows])
    entries, cursor = [], start
    for item in rows:
        if item.start_time > cursor and minutes(cursor, item.start_time) >= FREE_WINDOW_MINUTES:
            entries.append({'free': True, 'start': cursor, 'end': item.start_time,
                            'duration': duration_text(minutes(cursor, item.start_time))})
        entries.append({'free': False, 'item': item, 'start': item.start_time, 'end': item.end_time,
                        'clash': item.start_time < cursor,
                        'study': item.kind == 'study', 'duration': duration_text(minutes(item.start_time, item.end_time))})
        cursor = max(cursor, item.end_time)
    if cursor < end and minutes(cursor, end) >= FREE_WINDOW_MINUTES:
        entries.append({'free': True, 'start': cursor, 'end': end, 'duration': duration_text(minutes(cursor, end))})
    return entries


def week_view(days, today, selected, topics):
    """The day strip and day panels for this Monday-to-Sunday week (Lagos dates): each day's timeline
    and the study-plan topics planned for that date."""
    monday = today - timedelta(days=today.weekday())
    week = []
    for day in days:
        on = monday + timedelta(days=day['weekday'])
        week.append({**day, 'date': on, 'short': day['name'][:3], 'today': on == today,
                     'selected': day['weekday'] == selected, 'timeline': day_timeline([row['item'] for row in day['classes']]),
                     'topics': [topic for topic in topics if topic.planned_date == on]})
    return week


def due_this_week(assignments, today):
    """Seven days from today, each with its pending assignments, plus counts for the reminder
    pop-up. The counts hold no titles, so a pop-up never shows course work on a lock screen."""
    more = len(assignments) > WEEK_LIMIT
    assignments = assignments[:WEEK_LIMIT]
    days = []
    for offset in range(WEEK_DAYS):
        day = today + timedelta(days=offset)
        label = 'Today' if offset == 0 else 'Tomorrow' if offset == 1 else f'{day:%a} {day.day} {day:%b}'  # %-d fails on Windows
        items = [item for item in assignments if item.due_date == day]
        # Course codes once each, A to Z (a stable order); titles stay in "Upcoming deadlines" (five at most).
        codes = sorted({item.course.normalized_code for item in items})
        days.append({'date': day, 'label': label, 'items': items, 'codes': codes})
    return {'days': days, 'total': len(assignments), 'more': more,
            'counts': {'date': today.isoformat(), 'today': len(days[0]['items']), 'tomorrow': len(days[1]['items']),
                       'week': len(assignments)}}


def standing(identity):
    """Records for the GPA, print and planner pages, plus the profile holding the class bands."""
    semesters, courses, profile = standing_snapshot(identity)
    return {**workspace(semesters, courses, profile.grading_scale if profile else 'five'), 'profile': profile}


# What each scale looks like on the pages. The 5-point texts are exactly the ones used before.
SCALE_TEXT = {
    'five': {'code': 'five', 'name': '5-point', 'max': '5.00', 'top': 5, 'letters': 'A=5, B=4, C=3, D=2, E=1 and F=0',
             'points': 'A=5, B=4, C=3, D=2, E=1, F=0'},
    'four': {'code': 'four', 'name': '4-point', 'max': '4.00', 'top': 4, 'letters': 'A=4, B=3, C=2, D=1 and F=0',
             'points': 'A=4, B=3, C=2, D=1, F=0'},
}


def scale_of(code):
    """(policy, display texts) for a student's saved scale code."""
    return SCALES[code], SCALE_TEXT[code]


def workspace(semesters, courses, scale='five'):
    # Joined metadata also handles a semester created concurrently with this read.
    labels = {str(item.pk): item for item in semesters}
    labels.update({str(item.semester_id): item.semester for item in courses})
    records = [{'code': item.normalized_code, 'name': item.name, 'credit_units': item.credit_units,
                'grade': item.actual_grade, 'semester': str(item.semester_id)} for item in courses]
    policy, text = scale_of(scale)
    summary = present(academic_summary(records, policy=policy), labels)
    return {'semesters': semesters, 'courses': courses, 'records': records, 'summary': summary, 'labels': labels,
            'policy': policy, 'scale': text}


def present(summary, labels):
    for row in summary['semesters']:
        semester = labels.get(row['semester'])
        row['label'] = semester.label if semester else 'Unassigned'
        row['display_order'] = semester.display_order if semester else None
    return summary



# Scholar levels for the Command Centre: XP thresholds and names (owner's choice).
LEVELS = ((0, 'Fresher'), (100, 'Scholar'), (250, 'Rising Star'), (500, "Dean's List"), (900, 'Distinction'),
          (1500, 'First Class Legend'))


def scholar_level(xp):
    """(level number from 1, name, XP at this level's start, the next level or None)."""
    number = max(i for i, (low, _) in enumerate(LEVELS) if xp >= low)
    low, name = LEVELS[number]
    following = LEVELS[number + 1] if number + 1 < len(LEVELS) else None
    return number + 1, name, low, following


SHORT_TIER_NAMES = {'First Class': 'First', 'Second Class Upper': '2:1', 'Second Class Lower': '2:2',
                    'Third Class': 'Third', 'Pass': 'Pass'}


def class_dial(cgpa, standing, maximum):
    """The Command Centre's class scale: from 1.00 (or 0.00 when the CGPA or a band is lower) to the
    scale's maximum, with one segment per class band (lowest first) and a tick at each whole grade
    point. Percentages are of that range. Display only: the grades and bands are not changed."""
    if cgpa is None:
        return None
    top = float(maximum)
    rows = sorted(standing['bands'], key=lambda row: row['low']) if standing else []
    low = 1.0 if float(cgpa) >= 1 and all(float(row['low']) >= 1 for row in rows) else 0.0
    span = top - low
    place = lambda value: round(100 * (min(max(float(value), low), top) - low) / span, 3)
    segments = []
    for index, row in enumerate(rows):
        end = rows[index + 1]['low'] if index + 1 < len(rows) else top
        segments.append({'name': row['name'], 'short': SHORT_TIER_NAMES.get(row['name'], row['name']),
                         'left': place(row['low']), 'width': round(place(end) - place(row['low']), 3),
                         'top': index == len(rows) - 1})
    return {'low': low, 'high': top, 'value': float(cgpa), 'percent': place(cgpa),
            'first': segments[-1]['left'] if segments else None, 'segments': segments,
            'ticks': [{'label': f'{n:.2f}', 'left': place(n)} for n in range(int(low), int(top) + 1)]}


def command_centre(ws, today):
    """The dashboard's Command Centre: Today's Mission (three small steps), XP and level, and the
    numbers the "what if" grade picker needs. All from records the dashboard already read: nothing
    new is stored and no query is added."""
    from django.urls import reverse
    streak, totals, week, ai = ws['streak'], ws['totals'], ws['week'], ws['ai_panel']
    topics, summary, policy = ws['today_study'], ws['summary'], ws['policy']
    due_today = week['days'][0]['items'] if week else []
    mission = []
    if topics:
        first = topics[0]
        mission.append({'key': 'study', 'done': streak['today_done'], 'title': 'Study one topic',
                        'detail': f'{first.title} ({first.plan.course.normalized_code})',
                        'url': reverse('student_web:study-plan', args=[first.plan_id])})
    else:
        mission.append({'key': 'study', 'done': streak['today_done'], 'title': 'Study for a few minutes',
                        'detail': 'Any quiz, saved mistake, ticked topic or finished task counts',
                        'url': reverse('student_web:material-list')})
    if due_today or totals['overdue']:
        task = due_today[0] if due_today else None
        mission.append({'key': 'deadline', 'done': False,
                        'title': f'Finish {task.title}' if task else 'Clear an overdue task',
                        'detail': task.course.normalized_code if task else f"{totals['overdue']} overdue",
                        'url': reverse('student_web:assignment-list') + ('?status=overdue' if not task else '')})
    else:
        mission.append({'key': 'deadline', 'done': True, 'title': 'No deadline today',
                        'detail': 'A head start on your week', 'url': reverse('student_web:assignment-list')})
    if ws.get('has_materials'):
        mission.append({'key': 'practise', 'done': ai['used_today'] > 0, 'title': 'Practise with a quiz',
                        'detail': '5 questions from your own notes', 'url': reverse('student_web:material-list')})
    else:
        mission.append({'key': 'practise', 'done': False, 'title': 'Upload one lecture note',
                        'detail': 'Then turn it into a quiz in seconds', 'url': reverse('student_web:material-upload')})
    # XP each step can still earn today (the XP rules below): the first study activity of the day adds a
    # study day (+10); finishing an assignment adds +15. Nothing is shown once it is earned or not possible.
    for item in mission:
        if item['key'] in ('study', 'practise'):
            item['xp'] = None if streak['today_done'] else 10
        else:
            item['xp'] = 15 if not item['done'] else None
    due = []
    for offset, day in enumerate(week['days'] if week else []):
        pill = 'Today' if offset == 0 else 'Tomorrow' if offset == 1 else f'In {offset} days'
        tone = 'urgent' if offset == 0 else 'soon' if offset <= 2 else 'later'
        for task in day['items']:
            due.append({'title': task.title, 'code': task.course.normalized_code, 'date': day['date'], 'pill': pill,
                        'tone': tone, 'url': reverse('student_web:assignment-edit', args=[task.pk])})
    # The student's own tasks for today (saved to their account). Ticking one is study activity, so the
    # first tick of the day can still earn the study day's +10 XP; nothing else is added for a task.
    tasks = [{'id': str(task['id']), 'title': task['title'], 'done': task['done'],
              'xp': None if task['done'] or streak['today_done'] else 10,
              'toggle_url': reverse('student_web:daily-task-toggle', args=[task['id']]),
              'remove_url': reverse('student_web:daily-task-remove', args=[task['id']])}
             for task in ws.get('daily_tasks', [])]
    from academics.models import MAX_DAILY_TASKS, MAX_DAILY_TASK_CHARACTERS
    done = sum(item['done'] for item in mission) + sum(task['done'] for task in tasks)
    total = len(mission) + len(tasks)
    xp = (10 * ws.get('study_day_count', 0) + 15 * totals['completed'] + 20 * summary['graded']
          + 5 * len(ws['courses']) + 5 * streak['best'])
    number, name, low, following = scholar_level(xp)
    level = {'number': number, 'name': name, 'xp': xp,
             'next_name': following[1] if following else None,
             'to_next': following[0] - xp if following else 0,
             'percent': round(100 * (xp - low) / (following[0] - low)) if following else 100}
    # The "what if" picker: graded totals and the ungraded courses (first record per code, like the summary).
    graded = {row['code'] for row in ws['records'] if row['grade']}
    seen, open_courses = set(), []
    for row in ws['records']:
        if not row['grade'] and row['code'] not in graded and row['code'] not in seen:
            seen.add(row['code'])
            open_courses.append({'code': row['code'], 'name': row['name'], 'units': float(row['credit_units'])})
    standing = ws.get('standing')
    dial = class_dial(summary['gpa'], standing, policy.maximum)
    # Goals for the target planner, in the student's own scale: the First Class goal is their own band.
    first = next((row['low'] for row in standing['bands'] if row['name'] == 'First Class'), None) if standing else None
    goals = [{'name': "Dean's List", 'value': round(float(policy.maximum) * .85, 2)},
             {'name': 'First Class', 'value': float(first) if first is not None else round(float(policy.maximum) * .9, 2)},
             {'name': 'Top Honors', 'value': round(float(policy.maximum) * .95, 2)}]
    goals.sort(key=lambda goal: goal['value'])
    whatif = {'points': float(summary['points']), 'units': float(summary['units']), 'max': float(policy.maximum),
              'grades': {letter: float(value) for letter, value in policy.grade_points.items()},
              'courses': open_courses[:12],
              'bands': [{'name': row['name'], 'low': float(row['low'])} for row in standing['bands']] if standing else [],
              'low': dial['low'] if dial else 0.0, 'goals': goals,
              'open_units': float(sum(Decimal(str(course['units'])) for course in open_courses))}
    return {'mission': mission, 'tasks': tasks, 'can_add': len(tasks) < MAX_DAILY_TASKS, 'task_limit': MAX_DAILY_TASKS,
            'task_chars': MAX_DAILY_TASK_CHARACTERS, 'add_url': reverse('student_web:daily-task-add'),
            'dial': dial, 'studied_today': streak['today_done'], 'xp_low': low, 'xp_next': following[0] if following else None,
            'done': done, 'total': total, 'left': total - done, 'level': level, 'whatif': whatif,
            'ring': round(100 * done / total), 'due': due[:5], 'due_more': max(len(due) - 5, 0),
            'overdue': totals['overdue']}
