"""UniCommand Pro waitlist (owner's choice). /pro/ shows what Pro is planned to add and its price, and
lets a signed-in student join or leave the waitlist with one tap. Nothing is sold here yet and joining
commits nobody to buy. Only who joined and when is stored (academics.ProWaitlist); everything that is
free today stays free. See docs/STUDENT_WEBSITE.md "UniCommand Pro waitlist"."""
from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from academics import services
from .views import protected

# Owner's choice: one payment per semester (about 4 months), no automatic renewals.
PRO_PRICE = '₦3,500'
FOUNDING_PRICE = '₦2,500'
FOUNDING_MEMBERS = 100


def _context(**extra):
    return {'price': PRO_PRICE, 'founding_price': FOUNDING_PRICE, 'founding_members': FOUNDING_MEMBERS,
            'free_ai': getattr(settings, 'UCC_AI_REQUESTS_PER_DAY', 10), **extra}


@protected()
def _student_page(request, identity):
    return render(request, 'student_web/pro.html', _context(joined=services.pro_waitlist.joined(identity), signed_in=True))


@never_cache
@require_http_methods(['GET', 'HEAD'])
def pro_page(request):
    """Public (owner's choice: the link in posts and emails works for everyone). Signed-in students see
    their waitlist status; visitors see the same page with "Sign up free to join" and "Log in to join",
    which bring them back here afterwards (accounts.views.AFTER_LOGIN). No database read for visitors."""
    if request.user.is_authenticated:
        return _student_page(request)
    return render(request, 'student_web/pro.html', _context(joined=None, signed_in=False))


@protected(('POST',))
def pro_join(request, identity):
    services.pro_waitlist.join(identity)
    messages.success(request, "You're on the UniCommand Pro waitlist. We'll email you when Pro opens.")
    return redirect('student_web:pro')


@protected(('POST',))
def pro_leave(request, identity):
    if services.pro_waitlist.leave(identity):
        messages.success(request, 'You left the UniCommand Pro waitlist. You can join again at any time.')
    return redirect('student_web:pro')
