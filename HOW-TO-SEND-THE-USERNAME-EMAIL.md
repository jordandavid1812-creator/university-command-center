# How to send the username email to every student (with Resend)

You need three things, all ready:

| What | Where |
|---|---|
| The email (HTML) | `unicommand-username-email.html`, in the project folder |
| The banner picture | Already on your website: https://unicommand.com.ng/static/accounts/email/username-banner.jpg |
| Your students' email list | You download it yourself in step 1, so nobody else ever handles it |

Subject line: **You can now choose your UniCommand username**
Preview text (the grey line after the subject in Gmail) is already inside the email.

---

## Step 1: Download your students' email list from Supabase

1. Open supabase.com, then your project, then **SQL Editor**, then **New query**.
2. Paste this and press **Run**:

```sql
SELECT email,
       split_part(trim(full_name), ' ', 1) AS first_name
FROM accounts_student
WHERE is_active
  AND email_verified_at IS NOT NULL
  AND email <> ''
ORDER BY created_at;
```

3. Above the results, choose **Export, then Download CSV**. Save it as `unicommand-students.csv`.
   Keep this file private, and delete it from your computer when you are done.

This list only includes students who confirmed their email. `first_name` is used for "Hi Tolu,". Anyone without a name gets "Hi there,".

## Step 2: Put the list into Resend

1. Open resend.com and go to **Audiences** (Resend may call this **Contacts** or **Segments**).
2. Create one called **UniCommand students**.
3. Choose **Add contacts, then Import CSV**, and pick `unicommand-students.csv`.
4. Match the columns: `email` to **Email**, and `first_name` to **First name**. Import.

## Step 3: Create the broadcast

1. In Resend, open **Broadcasts** and choose **Create broadcast**.
2. **From:** use the same sender as your website's emails. It must be an address on `unicommand.com.ng`, never a Gmail address.
   **Reply-to:** your public contact address.
3. **To:** the **UniCommand students** audience.
4. **Subject:** `You can now choose your UniCommand username`
5. **Content:** open `unicommand-username-email.html` in Notepad, select everything (Ctrl+A), copy it (Ctrl+C) and paste it into Resend's HTML or code option.
   - If the editor only has a visual mode, look for **Import HTML**, **Code** or the `</>` button.
   - Keep `{{{FIRST_NAME|there}}}` and `{{{RESEND_UNSUBSCRIBE_URL}}}` exactly as they are. Resend fills them in for each student.
   - If your Resend shows a different placeholder for first names in its "insert variable" menu, use that instead.

## Step 4: Test, then send

1. Use **Send test** to your own email. Check it on your phone: the green banner shows at the top, "Hi …," has a name, and the button opens UniCommand.
2. If Gmail hides the picture, tap **Display images** once. That is normal for a new sender.
3. When it looks right, press **Send** (or schedule it, for example for 6 pm).

---

## Optional: make a different banner with an AI image tool

The banner is already made and online, so this is only if you want another look. Paste this prompt into an image tool (ChatGPT, Gemini, Ideogram and similar):

> A clean, modern email header banner, 1200×600, for a student study app called "UniCommand". Deep emerald-green background with a soft light glow in the top right and a faint square grid. On the left, large bold white sans-serif text: "Your name. Your way." and below it, smaller pale-mint text: "Pick the username you want, right from your profile." On the right, a slightly tilted white profile card with rounded corners and a soft shadow: a round golden avatar with the letter "T", the name "Tolu Adebayo", a crossed-out grey username "@student4821", and below it a highlighted username "@tolu.codes" with a green tick. Flat, professional, Nigerian university student audience, no photos of real people, no other text, high contrast, crisp edges.

AI tools often misspell words in pictures, so check the text before using it. To use a new picture, send it to me and I'll put it on the website in place of the current one. The email will pick it up automatically.
