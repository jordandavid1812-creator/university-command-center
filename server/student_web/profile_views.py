"""Profile page (owner's choice): the student's own page, reached by tapping their name in the top bar.
It shows their photo, name, bio, school details, an academic snapshot (read from what is already
saved) and their account (email status, member since). Only the owner can see any of it.

The photo is stored through academics.services.ProfilePhotos and checked by academics.photos (real
JPEG/PNG/WebP bytes, at most 1 MB, hidden metadata such as location removed). Without a photo the
picture is the student's initials. See docs/STUDENT_WEBSITE.md "Profile page"."""
import hashlib
from types import SimpleNamespace

from django.contrib import messages
from django.http import HttpResponse, HttpResponseNotModified
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.html import escape
from django.views.decorators.http import require_http_methods

from academics import services
from academics.models import MAX_PHOTO_BYTES
from academics.ownership import OwnershipRequired
from accounts.views import student_required
from . import charts, data, forms
from .views import _bands_of, class_standing_view, error_page, protected, upload_too_large

PHOTO_ERRORS = {
    'type': 'Choose a JPG, PNG or WebP photo.',
    'size': 'Choose a photo no larger than 1 MB.',
    'damaged': 'This photo could not be read. Try another one, or take a screenshot of it and upload that.',
}
# The browser keeps the picture privately but asks every time whether it changed (ETag); the
# answer is usually an empty 304, so a new photo shows at once without resending the old one.
# Vary: Cookie keeps it to this sign-in, so nobody else using the browser sees it.
PHOTO_CACHE = 'private, no-cache'


def initials(name):
    words = [word for word in name.replace('-', ' ').replace('_', ' ').replace('.', ' ').split() if word[:1].isalnum()]
    letters = ''.join(word[0] for word in words[:2]) or name[:1] or '?'
    return letters.upper()


def initials_picture(name):
    """A plain SVG circle with the student's initials (no script, no outside files)."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96" width="96" height="96">'
            '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#10B981"/>'
            '<stop offset="1" stop-color="#064E3B"/></linearGradient></defs><rect width="96" height="96" fill="url(#g)"/>'
            '<text x="48" y="50" text-anchor="middle" dominant-baseline="middle" fill="#ECFDF5" '
            'font-family="system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif" font-size="38" font-weight="700">'
            f'{escape(initials(name))}</text></svg>')


def _picture_response(request, content, content_type, tag):
    if content is None:
        response = HttpResponseNotModified()
    else:
        response = HttpResponse(content, content_type=content_type)
    response['ETag'] = tag
    response['Cache-Control'] = PHOTO_CACHE
    response['Vary'] = 'Cookie'
    # Shown as a picture only: no type guessing, no active content, never embedded by other sites.
    response['X-Content-Type-Options'] = 'nosniff'
    response['Content-Security-Policy'] = "default-src 'none'; sandbox"
    response['Cross-Origin-Resource-Policy'] = 'same-origin'
    response['Content-Disposition'] = 'inline; filename="profile"'
    return response


@require_http_methods(['GET', 'HEAD'])
@student_required
def photo(request, identity):
    """The student's own photo, or their initials. Signed-out visitors are sent to log in."""
    unchanged = request.headers.get('If-None-Match')
    try:
        version = services.profile_photos.version(identity)  # small: the picture itself is not read
        if version:
            updated, size = version
            tag = '"p-%d-%d"' % (int(updated.timestamp() * 1_000_000), size)
            if unchanged == tag:
                return _picture_response(request, None, None, tag)
            stored = services.profile_photos.current(identity)
            if stored:
                return _picture_response(request, stored[1], stored[0], tag)
    except OwnershipRequired:
        return error_page(request, 'Please sign in again', 'Your session is no longer valid. Sign in before continuing.', 403)
    name = request.user.full_name or request.user.username
    picture = initials_picture(name).encode()
    tag = '"i-%s"' % hashlib.sha256(picture).hexdigest()[:32]
    return _picture_response(request, None if unchanged == tag else picture, 'image/svg+xml', tag)


def snapshot(identity):
    """CGPA, class standing, study streak, level and course count: the dashboard's own numbers."""
    today = timezone.localdate()
    workspace = data.snapshot(identity, today)
    values = workspace.pop('band_values')
    profile = SimpleNamespace(grading_scale=workspace['scale']['code'],
                              **dict(zip(services.CLASS_BAND_FIELDS, values or (None,) * 5)))
    bands, custom = _bands_of(profile)
    workspace['standing'] = class_standing_view(workspace['summary']['gpa'], bands, custom, workspace['policy'])
    command = data.command_centre(workspace, today)
    summary = workspace['summary']
    return {'cgpa': summary['gpa'], 'scale': workspace['scale'], 'standing': workspace['standing'],
            'streak': workspace['streak'], 'level': command['level'], 'courses': len(workspace['courses']),
            'graded': summary['graded'], 'greeting_name': workspace.get('greeting_name')}


@protected()
def profile_page(request, identity):
    profile = services.profiles.current(identity)
    stamp = services.profile_photos.stamp(identity)
    student = request.user
    return render(request, 'student_web/profile_page.html', {
        'profile': profile, 'has_photo': stamp is not None,
        'photo_version': int(stamp.timestamp()) if stamp else 0,
        'student': student, 'name': student.full_name or (profile.display_name if profile else '') or student.username,
        'photo_form': forms.PhotoForm(), 'snapshot': snapshot(identity),
        'max_photo_mb': MAX_PHOTO_BYTES // (1024 * 1024)})


@protected(('POST',))
def photo_upload(request, identity):
    if upload_too_large(request):
        return error_page(request, 'Photo too large', PHOTO_ERRORS['size'], 413)
    form = forms.PhotoForm(request.POST, request.FILES)
    if form.is_valid():
        upload = form.cleaned_data['photo']
        content = upload.read(MAX_PHOTO_BYTES + 1)
        try:
            services.profile_photos.replace(identity, content)
        except services.PhotoRejected as rejected:
            form.add_error('photo', PHOTO_ERRORS[rejected.reason])
        else:
            messages.success(request, 'Photo saved. Only you can see it.')
            return redirect('student_web:profile')
    profile = services.profiles.current(identity)
    stamp = services.profile_photos.stamp(identity)
    student = request.user
    return render(request, 'student_web/profile_page.html', {
        'profile': profile, 'has_photo': stamp is not None, 'photo_version': int(stamp.timestamp()) if stamp else 0,
        'student': student, 'name': student.full_name or (profile.display_name if profile else '') or student.username,
        'photo_form': form, 'snapshot': snapshot(identity),
        'max_photo_mb': MAX_PHOTO_BYTES // (1024 * 1024)}, status=400)


@protected(('POST',))
def photo_remove(request, identity):
    if services.profile_photos.remove(identity):
        messages.success(request, 'Photo removed. Your initials show instead.')
    return redirect('student_web:profile')
