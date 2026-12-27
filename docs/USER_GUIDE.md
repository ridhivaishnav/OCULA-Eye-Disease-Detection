# Using OCULA

A plain-language guide for visitors and for the site's owner. No technical knowledge needed.

- [Screen an eye photo](#screen-an-eye-photo)
- [Understand the result](#understand-the-result)
- [Use the admin page](#use-the-admin-page)
- [Look after the site](#look-after-the-site)
- [Accounts and access](#accounts-and-access)
- [Common questions](#common-questions)
- [Words used in these docs](#words-used-in-these-docs)

> OCULA is an educational demo. It does not diagnose anything. For any eye problem, see an eye doctor.

## Screen an eye photo

1. Open <https://ocula-eye-detection.vercel.app>.
2. Choose **Detection Console** at the top, or **Start Eye Screening**.
3. Drag in a JPG or PNG photo, choose **Upload Eye Image**, or pick one of the five samples.
4. Wait for the result. It usually takes a few seconds, and longer if nobody has used the site for a while.
5. To keep a copy, choose **Download PDF Screening Report**.

**For the best result,** use a sharp, well-lit photo of one eye, taken close up and centred.

Your photo is used to produce the result and is not kept by the site.

## Understand the result

| Result | Meaning |
|---|---|
| **Cataract**, **Conjunctivitis**, **Eyelid** or **Uveitis** | The photo looks most like this condition to the model |
| **Normal** | The photo looks most like a healthy eye. It does not rule out a problem |
| **Inconclusive** | The photo was too dark, bright, blurry or flat, or the model found nothing it recognised. Try a clearer photo |
| **Non-Ocular** | The picture does not look like a photo of an eye |

**Confidence** is the model's own score for its answer. It is not the chance of having the condition, and the model can be confidently wrong. The box shows what the model looked at, which is usually the whole photo, not the exact problem area.

## Use the admin page

1. Open <https://ocula-eye-detection.vercel.app/admin>. Bookmark it, because the site does not link to it.
2. Enter the username `admin` and your admin password.
3. Choose **Sign In to Admin View**.

| Part | What it shows |
|---|---|
| **Total Eye Images Analysed** | Every scan in the history, including samples and rejected photos |
| **Disease-wise Detection Statistics** | How many scans gave each of the five conditions |
| **Detection Summary & Proportions** | The same split as a bar, plus average confidence |
| **Recent Scan History** | The latest 100 scans, newest first, in your own time zone |

- **Find a scan:** type a condition or file name in the filter box. It searches the scans shown on the page.
- **See new scans:** choose **Refresh**.
- **Delete a scan:** choose **Delete** and confirm. This is permanent.
- **Finish:** choose **Logout**. You are also signed out after 8 hours.

Visitors' uploads all appear as "Uploaded image", because their file names are not saved.

## Look after the site

There is no daily work. These are worth doing now and then:

| When | What |
|---|---|
| Monthly | Open the site, screen a sample, and check that it appears in the admin page |
| Before deleting many scans | [Back up the history](DEPLOYMENT.md#look-after-the-database) |
| If you think someone knows the password | Change it, as below |

**Change or reset the admin password**

A forgotten password cannot be looked up, only replaced.

1. Sign in to [Vercel](https://vercel.com) and open the `ocula-eye-detection` project.
2. Open **Settings > Environment Variables**.
3. Edit `OCULA_ADMIN_PASSWORD`, type a new value of at least 10 characters, and save.
4. Choose **Redeploy** if Vercel offers it. Otherwise open **Deployments**, then the menu on the latest one, then **Redeploy**.
5. After about a minute, sign in with the new password. Everyone who was signed in is signed out.

**Take the site offline:** in the Vercel project, open **Settings > General** and look for the option to pause the project. Pausing deletes nothing.

## Accounts and access

The live site uses three accounts, all belonging to the repository owner. Each has its own sign-in.

| Account | What it holds | If it is lost |
|---|---|---|
| GitHub (`ridhivaishnav`) | The code, model and these docs | The live site keeps running, but cannot be updated |
| Vercel (`ridhivaishnav`) | The website and its settings, including the admin password | The site cannot be changed or restarted |
| Cloudflare | The scan history | Scans still work, but the history cannot be managed directly |

- Turn on two-factor authentication for all three.
- Never put a password in the code, a commit, an issue or a chat. The repository is public.
- **Do not delete** the `ocula-eye-detection` project in Vercel, or the `ocula-history` database and Worker in Cloudflare. They are the live site.
- The Vercel app on GitHub only needs this one repository. Check or limit it in GitHub under **Settings > Applications > Vercel > Configure**.

## Common questions

**Does it cost anything?** The site runs on free plans, which have usage limits. If a limit is reached, part of the site may stop until it resets.

**Can someone find the admin page?** Yes, its address is in this public repository. They cannot get in without the password.

**Why is the first scan slow?** The site goes to sleep when unused, then has to load the model again.

**Why does it say "Too many requests"?** Each visitor can make about 30 requests a minute. Wait a minute and try again.

**The admin page says "Not Found".** No valid password is set in Vercel, or the site was not redeployed after setting one.

**Something else is wrong.** See [Troubleshooting](DEPLOYMENT.md#troubleshooting).

## Words used in these docs

| Word | Meaning |
|---|---|
| Repository | The folder of code on GitHub |
| Commit and push | Save a change to the code, then send it to GitHub |
| Deploy | Publish a version of the site |
| Environment variable | A setting kept in Vercel instead of in the code |
| Database | Where the scan history is stored |
| Worker or gateway | A small program that guards the database |
| Model | The trained AI that looks at the photo |
