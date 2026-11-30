"""Daily tasks (owner's choice): the student's own short to-do items in Today's mission on the
Command Centre. Plain form posts that return to the dashboard, so they work without JavaScript.
Stored through academics.services.DailyTasks; see docs/STUDENT_WEBSITE.md "Daily tasks"."""
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from academics import services
from .views import protected


def _back(request):
    """command.js sends the same form with X-UCC-Fetch: 1 and updates the page itself, so it gets an
    empty 204 reply; a plain form post goes back to Today's mission."""
    if request.headers.get('X-UCC-Fetch') == '1':
        return HttpResponse(status=204)
    return redirect(reverse('student_web:dashboard') + '#cc-mission-title')


@protected(methods=('POST',))
def add(request, identity):
    try:
        services.daily_tasks.add(identity, request.POST.get('title', ''), timezone.localdate())
    except services.InvalidRecord:
        messages.error(request, 'Write a task of 1 to 120 characters on one line.')
    except services.DailyTaskLimit as error:
        messages.error(request, str(error))
    else:
        messages.success(request, 'Task added to today.')
    return _back(request)


@protected(methods=('POST',))
def toggle(request, identity, identifier):
    done = request.POST.get('done')
    if done not in ('0', '1'):
        raise services.InvalidRecord()
    services.daily_tasks.set_done(identity, identifier, done == '1')
    return _back(request)


@protected(methods=('POST',))
def remove(request, identity, identifier):
    services.daily_tasks.remove(identity, identifier)
    if request.headers.get('X-UCC-Fetch') != '1':
        messages.success(request, 'Task removed.')
    return _back(request)
