// Profile photo helper. Source: frontend/src/profile.ts (compiled to profile.js, loaded by site.js).
//
// - Owner's choice: tapping the photo circle (with its pen badge) on the profile page opens the
//   file picker. When a student picks a photo, it is cropped to a centred
//   square, made 512 x 512 and saved as a fresh JPEG in this browser, then shown as a preview. The
//   new picture is smaller and carries no hidden details (location, camera). The form then sends it.
// - Nothing is stored in the browser and nothing is sent until the student presses "Save photo".
// - Without JavaScript, or if the browser cannot read the picture, the original file is sent and
//   the server checks it and removes hidden details itself (academics/photos.py).
const SIZE = 512;
const MAX_BYTES = 1024 * 1024;
function say(form, text) {
    const status = form.querySelector('[data-profile-status]');
    if (status)
        status.textContent = text;
}
async function square(file) {
    let bitmap;
    try {
        bitmap = await createImageBitmap(file); // follows the photo's own rotation
    }
    catch {
        return null;
    }
    const side = Math.min(bitmap.width, bitmap.height);
    if (!side)
        return null;
    const canvas = document.createElement('canvas');
    canvas.width = SIZE;
    canvas.height = SIZE;
    const context = canvas.getContext('2d');
    if (!context)
        return null;
    context.imageSmoothingQuality = 'high';
    context.drawImage(bitmap, (bitmap.width - side) / 2, (bitmap.height - side) / 2, side, side, 0, 0, SIZE, SIZE);
    bitmap.close();
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.88));
    if (!blob || blob.size > MAX_BYTES)
        return null;
    return { file: new File([blob], 'profile.jpg', { type: 'image/jpeg' }), canvas };
}
function start() {
    const form = document.querySelector('form[data-profile-photo]');
    const input = form?.querySelector('input[type="file"][name="photo"]');
    const preview = document.querySelector('[data-profile-preview]');
    const save = form?.querySelector('[data-profile-save]');
    if (!form || !input)
        return;
    // "Save photo" appears once a picture has been chosen (without JavaScript it is always there).
    if (save && !form.querySelector('[aria-invalid="true"]'))
        save.hidden = true;
    input.addEventListener('change', async () => {
        const file = input.files?.[0];
        if (!file)
            return;
        if (!/^image\/(jpeg|png|webp)$/.test(file.type)) {
            say(form, 'Choose a JPG, PNG or WebP photo.');
            return;
        }
        say(form, 'Preparing your photo…');
        const ready = await square(file);
        if (ready && typeof DataTransfer !== 'undefined') {
            const swap = new DataTransfer();
            swap.items.add(ready.file);
            input.files = swap.files;
        }
        const sending = input.files?.[0] ?? file;
        if (sending.size > MAX_BYTES) {
            say(form, 'This photo is larger than 1 MB. Choose a smaller one.');
            return;
        }
        // The preview is the cropped picture drawn on a canvas (the site's CSP allows no blob: images).
        if (preview && ready) {
            document.querySelector('[data-profile-canvas]')?.remove();
            ready.canvas.className = preview.className;
            ready.canvas.dataset.profileCanvas = '';
            ready.canvas.setAttribute('role', 'img');
            ready.canvas.setAttribute('aria-label', 'Preview of your new profile photo');
            preview.hidden = true;
            preview.after(ready.canvas);
        }
        if (save)
            save.hidden = false;
        say(form, ready ? 'Looks good? Press "Save photo" to keep it.' : 'Press "Save photo" to keep it.');
        save?.querySelector('button')?.focus();
    });
}
if (document.readyState === 'loading')
    document.addEventListener('DOMContentLoaded', start);
else
    start();
export {};
